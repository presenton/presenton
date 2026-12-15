#!/usr/bin/env bash
# Build the current checkout and run it as an isolated QA container.
#
# Env (shell values win over qa-assist/.env.qa):
#   QA_PORT        host port for the app               (default 5055)
#   QA_CONTAINER   container name                      (default presenton-qa)
#   QA_IMAGE       image tag to build / run            (default presenton-qa:local)
#   QA_CODEX_PORT  host port for the ChatGPT OAuth callback (container 1455);
#                  empty = not mapped. Set to 1455 to enable ChatGPT sign-in.
#   QA_SKIP_BUILD  1 = reuse QA_IMAGE instead of building
#
# Data lives in qa-assist/.data of this checkout. Never touches ./app_data.
set -euo pipefail
cd "$(dirname "$0")/.."           # qa-assist/
ROOT="$(cd .. && pwd)"
. scripts/lib.sh

if [ "$QA_SKIP_BUILD" != "1" ]; then
  docker build -t "$QA_IMAGE" "$ROOT"
fi

mkdir -p .data
docker rm -f "$QA_CONTAINER" >/dev/null 2>&1 || true

args=(-d --name "$QA_CONTAINER"
  -p "$QA_PORT:80"
  -v "$PWD/.data:/app_data"
  -e MIGRATE_DATABASE_ON_STARTUP=true
  -e DISABLE_ANONYMOUS_TRACKING=true
  -e PRESENTON_COMMUNITY_ENABLED=false)
if [ -n "$QA_CODEX_PORT" ]; then
  args+=(-p "$QA_CODEX_PORT:1455")
fi
# The app seeds the first admin from these, but rejects empty or short values,
# so pass them only when set.
if [ -n "${QA_ADMIN_USER:-}" ] && [ -n "${QA_ADMIN_PASSWORD:-}" ]; then
  args+=(-e AUTH_USERNAME="$QA_ADMIN_USER" -e AUTH_PASSWORD="$QA_ADMIN_PASSWORD")
fi

docker run "${args[@]}" "$QA_IMAGE" >/dev/null

echo "waiting for http://localhost:$QA_PORT ..."
if qa_wait_healthy 120; then
  echo "$QA_CONTAINER is up on :$QA_PORT"
  exit 0
fi
echo "$QA_CONTAINER did not become healthy" >&2
docker logs --tail 80 "$QA_CONTAINER" >&2
exit 1
