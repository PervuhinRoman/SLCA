#!/bin/sh
# Run from the repository root on the TeamCity Docker agent.
set -eu

run_id="$(cat /proc/sys/kernel/random/uuid)"
network="studentledger-test-${run_id}"
database="${network}-db"
suite="${network}-pytest"
image="${network}:local"
db_name="studentledger_test"
db_password="$(cat /proc/sys/kernel/random/uuid)"
report="reports/lr7/pytest.xml"

cleanup() {
    docker rm -fv "$suite" "$database" >/dev/null 2>&1 || true
    docker network rm "$network" >/dev/null 2>&1 || true
    docker image rm "$image" >/dev/null 2>&1 || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

mkdir -p "$(dirname "$report")"
rm -f "$report"
docker build --file ci/testing/Dockerfile --tag "$image" .
docker network create --internal "$network" >/dev/null
docker run --detach --name "$database" --network "$network" \
    --env "POSTGRES_DB=$db_name" --env POSTGRES_USER=studentledger \
    --env "POSTGRES_PASSWORD=$db_password" postgres:16 >/dev/null

attempt=0
until docker exec "$database" pg_isready -q -h 127.0.0.1 -U studentledger -d "$db_name"; do
    attempt=$((attempt + 1))
    if [ "$attempt" -ge 30 ]; then
        echo "Test PostgreSQL did not become ready." >&2
        docker logs "$database" >&2
        exit 1
    fi
    sleep 1
done

test_status=0
docker run --name "$suite" --network "$network" \
    --env "TEST_DATABASE_URL=postgresql+psycopg://studentledger:$db_password@$database/$db_name" \
    "$image" || test_status=$?
docker cp "$suite:/tmp/pytest.xml" "$report"
python3 ci/testing/teamcity_report.py "$report" || true
exit "$test_status"
