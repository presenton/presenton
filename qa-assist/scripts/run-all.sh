#!/usr/bin/env bash
# One entry point for humans and agents:
#   stack -> playwright -> k6 -> judge -> scrub -> collect
#
#   --free        no paid calls (QA_RUN_PAID=0); judge is skipped automatically (no decks)
#   --judge       run the LLM judge on recorded decks
#   --load        run the k6 smoke
#   --skip-build  reuse the existing QA image (QA_IMAGE, default presenton-qa:local)
#   --only <arg>  pass a file filter to Playwright (e.g. tests/api/document-*.spec.ts)
#
# Env (shell values win over qa-assist/.env.qa): QA_PORT, QA_CONTAINER, QA_IMAGE, ...
# Every run writes to reports/runs/<date>-<sha>/ (exported as QA_RUN_DIR);
# reports/latest points at the newest one.
#
# Exit code: Playwright's code if it failed, else k6's; 2 bad usage, 3 stack did not
# start, 4 a secret survived scrubbing. Judge findings never fail the run.
set -uo pipefail
cd "$(dirname "$0")/.."           # qa-assist/

JUDGE=0; LOAD=0; ONLY=()
while [ $# -gt 0 ]; do
  case "$1" in
    --free) export QA_RUN_PAID=0 ;;
    --judge) JUDGE=1 ;;
    --load) LOAD=1 ;;
    --skip-build) export QA_SKIP_BUILD=1 ;;
    --only)
      [ $# -ge 2 ] || { echo "--only needs a value" >&2; exit 2; }
      ONLY+=("$2"); shift ;;
    -h|--help) sed -n '2,16p' "$0"; exit 0 ;;
    *) echo "unknown flag $1" >&2; exit 2 ;;
  esac; shift
done
[ -f .env.qa ] || { echo "qa-assist/.env.qa missing: cp .env.qa.example .env.qa and fill it in" >&2; exit 2; }

# Loads .env.qa (shell values win) and resolves QA_PORT / QA_CONTAINER / QA_IMAGE defaults.
. scripts/lib.sh
export QA_PORT QA_CONTAINER QA_IMAGE QA_SKIP_BUILD
export QA_RUN_PAID="${QA_RUN_PAID:-1}"

SHA="$(git rev-parse --short HEAD)"
RUN_ID="$(date +%Y%m%d-%H%M%S)-$SHA"
export QA_RUN_DIR="$PWD/reports/runs/$RUN_ID"
mkdir -p "$QA_RUN_DIR"
ln -sfn "runs/$RUN_ID" reports/latest
rm -rf .state   # setup projects recreate it; prevents reusing a stale base deck

cat > "$QA_RUN_DIR/run.json" <<EOF
{"runId":"$RUN_ID","sha":"$(git rev-parse HEAD)","branch":"$(git rev-parse --abbrev-ref HEAD)",
 "dirty":$([ -z "$(git status --porcelain -- ..)" ] && echo false || echo true),
 "startedAt":"$(date -Iseconds)","paid":"$QA_RUN_PAID","judge":$JUDGE,"load":$LOAD,
 "port":"$QA_PORT","container":"$QA_CONTAINER"}
EOF
echo "run dir: $QA_RUN_DIR"

bash scripts/stack-up.sh || { echo "stack failed to start" >&2; exit 3; }

npx playwright test "${ONLY[@]}"; PW=$?

K6=0
if [ "$LOAD" = 1 ]; then
  if [ -f k6/smoke.js ] && command -v k6 >/dev/null; then
    k6 run --summary-export "$QA_RUN_DIR/k6-summary.json" k6/smoke.js > "$QA_RUN_DIR/k6.log" 2>&1; K6=$?
  else
    echo "--load: k6/smoke.js or the k6 binary is missing; skipping load smoke" | tee "$QA_RUN_DIR/k6.log" >&2
  fi
fi

if [ "$JUDGE" = 1 ]; then
  if [ -f judge/judge.mjs ]; then
    node judge/judge.mjs > "$QA_RUN_DIR/judge.log" 2>&1 || echo "judge exited non-zero; see judge.log" >&2
  else
    echo "--judge: judge/judge.mjs is missing; skipping" | tee "$QA_RUN_DIR/judge.log" >&2
  fi
fi

docker logs "$QA_CONTAINER" > "$QA_RUN_DIR/container.log" 2>&1 || true
node scripts/scrub.mjs "$QA_RUN_DIR" || { echo "SECRET FOUND IN ARTIFACTS - see scrub output" >&2; exit 4; }
node scripts/collect.mjs "$QA_RUN_DIR"

echo "run dir: $QA_RUN_DIR"
[ "$PW" -ne 0 ] && exit "$PW"
exit "$K6"
