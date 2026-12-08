#!/bin/sh
# LR6 static analysis: quality, security and secret scans.
# Fails the build on a quality BLOCKER, a security HIGH (CRITICAL) or any secret.
set -eu

mkdir -p reports

echo "== Ruff: BLOCKER rules (E9, F63, F7, F82) =="
ruff check app --select E9,F63,F7,F82 | tee reports/ruff-blocker.txt

echo "== Ruff: full quality report =="
if ! ruff check app --output-format concise > reports/ruff.txt 2>&1; then
    cat reports/ruff.txt
    exit 1
fi
cat reports/ruff.txt

echo "== Bandit: security, HIGH severity =="
if ! bandit -q -r app -lll -f txt > reports/bandit.txt 2>&1; then
    cat reports/bandit.txt
    exit 1
fi
cat reports/bandit.txt

echo "== detect-secrets: credentials and secrets =="
detect-secrets scan app ci scripts deploy --all-files > reports/secrets.json
python3 - <<'PY'
import json
import sys

data = json.load(open("reports/secrets.json", encoding="utf-8"))
results = data.get("results") or {}
if results:
    for path, items in results.items():
        for item in items:
            print(f"SECRET {path}:{item['line_number']} {item['type']}")
    sys.exit(1)
print("No secrets found")
PY

echo "Static analysis passed"
