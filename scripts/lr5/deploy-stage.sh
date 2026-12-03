#!/bin/sh
# Deploy the published image to STAGE over SSH (LR5).
# Runs on the TeamCity agent; the image is pulled from Docker Hub on STAGE.
set -eu

STAGE_HOST="${STAGE_HOST:-192.168.56.12}"
STAGE_USER="${STAGE_USER:-student}"
STAGE_DIR="${STAGE_DIR:-/home/student/studentledger-stage}"
IMAGE="${IMAGE:-ahdyshba/studentledger:dev}"
KEY="${STAGE_SSH_KEY:-/root/.ssh/lr5_deploy}"
COMPOSE_SRC="${COMPOSE_SRC:-deploy/docker-compose.stage.yml}"
SSH_OPTS="-i $KEY -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null"

ssh $SSH_OPTS "$STAGE_USER@$STAGE_HOST" "mkdir -p '$STAGE_DIR'"
scp $SSH_OPTS "$COMPOSE_SRC" "$STAGE_USER@$STAGE_HOST:$STAGE_DIR/docker-compose.stage.yml"
ssh $SSH_OPTS "$STAGE_USER@$STAGE_HOST" "
  set -eu
  cd '$STAGE_DIR'
  export IMAGE='$IMAGE'
  docker compose -f docker-compose.stage.yml pull app
  docker compose -f docker-compose.stage.yml up -d --remove-orphans
  for attempt in 1 2 3 4 5 6 7 8 9 10; do
    if curl -fsS http://127.0.0.1:8000/health >/dev/null; then
      echo 'STAGE health: OK'
      exit 0
    fi
    sleep 3
  done
  echo 'STAGE health check failed' >&2
  docker compose -f docker-compose.stage.yml ps
  exit 1
"
