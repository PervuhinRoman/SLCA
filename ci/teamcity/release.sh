#!/bin/bash
# Run on the Docker-enabled TEST agent after publishing the numbered image.
set -euo pipefail

environment=${1:?Usage: release.sh stage|prod NUMBERED_IMAGE [check]}
image=${2:?A numbered, published image is required}
mode=${3:-deploy}
[[ "$mode" == deploy || "$mode" == check ]]
case "$environment" in
    stage) host=192.168.56.12 ;;
    prod) host=192.168.56.13 ;;
    *) exit 2 ;;
esac
[[ "$image" =~ ^[a-z0-9][a-z0-9._-]*/studentledger:(prod-)?[0-9]+$ ]]

exec 9>/tmp/studentledger-release.lock
flock -w 120 9

deploy_dir="/home/student/studentledger-$environment"
compose="docker-compose.$environment.yml"
remote_db="studentledger-$environment-db"
remote_app="studentledger-$environment-app"
known_hosts=/root/.ssh/lr8_known_hosts
key="/root/.ssh/lr8_$environment"
ssh_opts=(-i "$key" -o BatchMode=yes -o ConnectTimeout=10 -o IdentitiesOnly=yes
          -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$known_hosts")
remote() {
    ssh -T "${ssh_opts[@]}" "student@$host" "$@"
}

workdir=$(mktemp -d)
build_suffix=${workdir##*.}
checker="studentledger-release-sql:$build_suffix"
network="studentledger-release-$build_suffix"
check_db=
cleanup() {
    if [[ -n "$check_db" ]]; then docker rm -fv "$check_db" >/dev/null 2>&1 || true; fi
    docker network rm "$network" >/dev/null 2>&1 || true
    docker image rm "$checker" >/dev/null 2>&1 || true
    rm -rf "$workdir"
}
trap cleanup EXIT

compare() {
    local left=$1 right=$2
    local compare_sql='tar -xf -; exec python /opt/studentledger/compare_schema.py "$1" "$2"'
    tar -C "$workdir" -cf - "$left" "$right" |
        docker run --rm -i --network none --entrypoint sh "$checker" -ec "$compare_sql" compare "$left" "$right"
}

schema_dump() {
    local env=$1 address=$2
    ssh -T -i "/root/.ssh/lr8_$env" -o BatchMode=yes -o IdentitiesOnly=yes \
        -o ConnectTimeout=10 -o StrictHostKeyChecking=yes -o "UserKnownHostsFile=$known_hosts" \
        "student@$address" "docker exec studentledger-$env-db sh -ec \
        'exec pg_dump --schema-only --no-owner --no-acl -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\"'"
}

read_db() {
    remote "docker exec -i $remote_db sh -ec 'exec psql -X -v ON_ERROR_STOP=1 -At -U \"\$POSTGRES_USER\" -d \"\$POSTGRES_DB\"'" <<< "$1"
}

existing_data() {
    local table present
    for table in users students grades; do
        present=$(read_db "SELECT to_regclass('public.$table') IS NOT NULL;") || return
        if [[ "$present" == t ]]; then
            read_db "SELECT '$table', count(*), encode(sha256(convert_to(
                COALESCE(jsonb_agg(to_jsonb(row_data) ORDER BY id)::text, '[]'), 'UTF8')), 'hex')
                FROM $table row_data;" || return
        elif [[ "$table" != grades ]]; then
            printf 'Expected existing table %s\n' "$table" >&2
            return 1
        fi
    done
}

candidate_upgrade() {
    docker run --rm --network "$network" --env APP_ENV=test \
        --env DATABASE_URL=postgresql+psycopg://postgres@database:5432/release_check \
        --entrypoint alembic "$image" upgrade "$1"
}

candidate_dump() {
    docker exec "$check_db" pg_dump --schema-only --no-owner --no-acl -U postgres -d release_check
}

head_info=$(docker run --rm --network none --entrypoint alembic "$image" heads)
[[ "$head_info" =~ ^([0-9]{4})\ \(head\)$ ]]
target=${BASH_REMATCH[1]}
before=$(read_db 'SELECT version_num FROM alembic_version;')
[[ "$before" =~ ^[0-9]{4}$ ]]
[[ "$before" == "$target" || "$before" < "$target" ]]
expected_image=$(docker image inspect -f '{{.Id}}' "$image")

docker build --tag "$checker" ci/database
docker network create --internal "$network" >/dev/null
check_db=$(docker run -d --network "$network" --network-alias database \
    --env POSTGRES_DB=release_check --env POSTGRES_HOST_AUTH_METHOD=trust postgres:16-alpine)
for attempt in {1..30}; do
    if docker exec "$check_db" pg_isready -q -h 127.0.0.1 -U postgres -d release_check; then break; fi
    sleep 1
done
docker exec "$check_db" pg_isready -q -h 127.0.0.1 -U postgres -d release_check

printf 'TEST/%s before migration: %s\n' "$environment" "$before"
candidate_upgrade "$before"
candidate_dump > "$workdir/test-before.sql"
schema_dump "$environment" "$host" > "$workdir/live-before.sql"
compare test-before.sql live-before.sql

printf 'TEST target schema: %s\n' "$target"
candidate_upgrade "$target"
candidate_dump > "$workdir/test-target.sql"
cp db/schema/studentledger.sql "$workdir/repository.sql"
compare repository.sql test-target.sql
if [[ "$environment" == prod ]]; then
    echo 'STAGE/TEST release schema'
    schema_dump stage 192.168.56.12 > "$workdir/stage.sql"
    compare test-target.sql stage.sql
fi
if [[ "$mode" == check ]]; then exit 0; fi

remote "cd '$deploy_dir' && IMAGE='$image' docker compose -f '$compose' pull app"
actual_image=$(remote "docker image inspect -f '{{.Id}}' '$image'")
[[ "$expected_image" == "$actual_image" ]]
if [[ "$before" != "$target" ]]; then
    retained_rows=$(existing_data)
    printf 'Verified backup before %s migration\n' "$environment"
    remote "sh -s -- '$remote_db' '$deploy_dir/backups'" < scripts/lr8/backup-db.sh
    [[ "$(read_db 'SELECT version_num FROM alembic_version;')" == "$before" ]]
    remote "cd '$deploy_dir' && IMAGE='$image' docker compose -f '$compose' run --rm --no-deps -T --entrypoint alembic app upgrade '$target'"
    current_rows=$(existing_data)
    while IFS= read -r retained; do
        grep -Fxq "$retained" <<< "$current_rows"
    done <<< "$retained_rows"
    echo 'Existing rows match their pre-migration checksums'
fi

[[ "$(read_db 'SELECT version_num FROM alembic_version;')" == "$target" ]]
schema_dump "$environment" "$host" > "$workdir/live-after.sql"
printf 'TEST/%s after migration: %s\n' "$environment" "$target"
compare test-target.sql live-after.sql
remote "cd '$deploy_dir' && IMAGE='$image' docker compose -f '$compose' up -d --no-deps app"
for attempt in {1..20}; do
    if app_state=$(remote "docker inspect -f '{{.Image}} {{.State.Health.Status}}' '$remote_app'") &&
        [[ "$app_state" == "$expected_image healthy" ]]; then
        printf '%s health: OK (%s)\n' "$environment" "$target"
        exit 0
    fi
    sleep 3
done
printf '%s health check failed\n' "$environment" >&2
exit 1
