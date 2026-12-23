#!/bin/sh
# Independent tmpfs database and loopback API. Never review a real demo run.
set -eu
export COMPOSE_PROJECT_NAME=neurodb-review-$$
cleanup() { docker compose --profile checks down --volumes; }
trap cleanup EXIT
docker compose up -d --wait testdb
docker compose run --rm --no-deps -e DB_HOST=testdb migrate
docker compose run --rm --no-deps -e DB_HOST=testdb seed
docker compose run --rm -d --no-deps --name "$COMPOSE_PROJECT_NAME-api" -e DB_HOST=testdb -p 127.0.0.1:8015:8000 api
cleanup() {
  docker stop "$COMPOSE_PROJECT_NAME-api" >/dev/null || true
  docker compose --profile checks down --volumes --remove-orphans
}
curl -fsS --retry 15 --retry-all-errors --retry-delay 1 http://127.0.0.1:8015/api/v1/health
cd apps/web
node review-checks.mjs
