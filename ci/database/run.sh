#!/bin/sh
# Run from the checkout root on the TeamCity Docker agent.
set -eu

workdir=$(mktemp -d "${TMPDIR:-/tmp}/studentledger-sql.XXXXXXXX")
image="studentledger-sql-analysis:${workdir##*.}"
cleanup() {
    docker image rm "$image" >/dev/null 2>&1 || true
    rm -rf -- "$workdir"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

git ls-files -z --cached --others --exclude-standard -- '*.sql' > "$workdir/paths"
if [ ! -s "$workdir/paths" ]; then
    echo "SQL security check failed: no SQL files found"
    exit 1
fi

tar -cf "$workdir/sql.tar" --null -T "$workdir/paths"
docker build --tag "$image" ci/database
docker run --rm --interactive --network none "$image" < "$workdir/sql.tar"
