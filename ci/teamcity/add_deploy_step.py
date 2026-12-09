#!/usr/bin/env python3
"""Add the LR5 deploy step to the StudentLedger TeamCity build configuration."""
import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("TEAMCITY_URL", "http://192.168.56.11:8111").rstrip("/")
TOKEN = os.environ["TEAMCITY_TOKEN"]
BUILD_ID = "StudentLedger_Build"

SCRIPT = """set -e
BRANCH="%teamcity.build.branch%"
if [ "$BRANCH" != "dev" ]; then
  echo "Ветка $BRANCH: деплой на STAGE не требуется."
  exit 0
fi
KEY=/root/.ssh/lr5_deploy
HOST=192.168.56.12
USER=student
DIR=/home/student/studentledger-stage
IMAGE=%DOCKERHUB_USER%/studentledger:dev
SSH_OPTS="-i $KEY -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"
ssh $SSH_OPTS "$USER@$HOST" "mkdir -p $DIR"
scp $SSH_OPTS /opt/lr5/docker-compose.stage.yml "$USER@$HOST:$DIR/docker-compose.stage.yml"
ssh $SSH_OPTS "$USER@$HOST" "cd $DIR && export IMAGE=$IMAGE && docker compose -f docker-compose.stage.yml pull app && docker compose -f docker-compose.stage.yml up -d --remove-orphans"
for attempt in 1 2 3 4 5 6 7 8 9 10; do
  if ssh $SSH_OPTS "$USER@$HOST" "curl -fsS http://127.0.0.1:8000/health >/dev/null"; then
    echo "STAGE health: OK"
    exit 0
  fi
  sleep 3
done
echo "STAGE health check failed" >&2
exit 1
"""


def request(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Authorization", "Bearer " + TOKEN)
    req.add_header("Accept", "application/json")
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            return response.status, response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")


status, text = request("GET", f"/app/rest/buildTypes/id:{BUILD_ID}/steps")
existing = []
if status == 200:
    try:
        existing = [step.get("name") for step in json.loads(text).get("step", [])]
    except json.JSONDecodeError:
        pass
if "Deploy STAGE" in existing:
    print("[skip] step Deploy STAGE already exists")
    sys.exit(0)

payload = {
    "name": "Deploy STAGE",
    "type": "simpleRunner",
    "properties": {"property": [
        {"name": "use.custom.script", "value": "true"},
        {"name": "script.content", "value": SCRIPT},
        {"name": "teamcity.step.mode", "value": "default"},
    ]},
}
status, text = request("POST", f"/app/rest/buildTypes/id:{BUILD_ID}/steps", payload)
print(status, text[:500])
sys.exit(0 if status in (200, 201) else 1)
