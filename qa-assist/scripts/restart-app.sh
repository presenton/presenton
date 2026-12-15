#!/usr/bin/env bash
# Restart the QA container and wait until the app answers again
# (used by the settings persistence test).
set -euo pipefail
cd "$(dirname "$0")/.."           # qa-assist/
. scripts/lib.sh

docker restart "$QA_CONTAINER" >/dev/null
if qa_wait_healthy 90; then
  echo restarted
  exit 0
fi
echo "restart of $QA_CONTAINER timed out" >&2
exit 1
