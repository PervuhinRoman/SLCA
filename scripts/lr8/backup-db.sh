#!/bin/sh
# Run on the Docker host. Verify a full backup in an isolated temporary database.
set -eu

db_container=${1:?Usage: backup-db.sh DB_CONTAINER BACKUP_DIRECTORY}
backup_dir=${2:?Usage: backup-db.sh DB_CONTAINER BACKUP_DIRECTORY}
umask 077
mkdir -p "$backup_dir"
backup_prefix="studentledger-$(date -u +%Y%m%dT%H%M%SZ)"
staging_file=$(mktemp "$backup_dir/.$backup_prefix.XXXXXXXX")
backup_file="$backup_dir/$backup_prefix-${staging_file##*.}.dump"
restore_id=

cleanup() {
    rm -f -- "$staging_file"
    if [ -n "$restore_id" ]; then
        docker rm -fv "$restore_id" >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

verify_sql='SELECT version_num, (SELECT count(*) FROM users), (SELECT count(*) FROM students) FROM alembic_version;'
source_summary() {
    docker exec "$db_container" sh -ec 'exec psql -X -v ON_ERROR_STOP=1 -At -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "$1"' verify-source "$verify_sql"
}

source_before=$(source_summary)
image=$(docker inspect --format '{{.Image}}' "$db_container")
docker exec "$db_container" sh -ec 'exec pg_dump --format=custom -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > "$staging_file"
test -s "$staging_file"
docker exec -i "$db_container" pg_restore --list < "$staging_file" >/dev/null
mv -- "$staging_file" "$backup_file"
printf 'backup=%s\n' "$backup_file"
sha256sum "$backup_file"

restore_id=$(docker run --detach --network none \
    --env POSTGRES_DB=restore_test --env POSTGRES_HOST_AUTH_METHOD=trust "$image")
attempt=0
until docker exec "$restore_id" pg_isready -q -h 127.0.0.1 -U postgres -d restore_test; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 30 ]; then
        echo "Temporary restore database did not become ready." >&2
        exit 1
    fi
    sleep 1
done
docker exec -i "$restore_id" pg_restore --no-owner --no-acl --exit-on-error --single-transaction \
    -U postgres -d restore_test < "$backup_file"
restored=$(docker exec "$restore_id" psql -X -v ON_ERROR_STOP=1 -At -U postgres -d restore_test -c "$verify_sql")
source_after=$(source_summary)
printf 'source_before=%s\nrestored=%s\nsource_after=%s\n' "$source_before" "$restored" "$source_after"
if [ -z "$restored" ] || [ "$source_before" != "$restored" ] || [ "$source_after" != "$restored" ]; then
    echo "Restore verification returned different revision or row counts. Migration must not start." >&2
    exit 1
fi
echo "Backup restored and verified (Alembic revision | users | students)."
