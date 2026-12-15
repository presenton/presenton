#!/usr/bin/env bash
# Stop and remove the QA container. Keeps qa-assist/.data unless --wipe is given.
set -euo pipefail
cd "$(dirname "$0")/.."           # qa-assist/
. scripts/lib.sh

docker rm -f "$QA_CONTAINER" >/dev/null 2>&1 || true
if [ "${1:-}" = "--wipe" ]; then
  # Files in .data are created by root inside the container, so delete them
  # from a container too. Reuses the QA image to avoid pulling another one.
  if [ -d .data ]; then
    docker run --rm --entrypoint sh -v "$PWD/.data:/d" "$QA_IMAGE" \
      -c 'rm -rf /d/* /d/.[!.]* /d/..?*'
  fi
  rm -rf .state
fi
echo "stopped $QA_CONTAINER"
