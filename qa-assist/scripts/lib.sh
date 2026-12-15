# Sourced by the stack scripts (run from qa-assist/). Loads .env.qa without
# letting it override values already set in the shell, then applies defaults.
_qa_shell_vars="$(export -p | grep -E '^declare -x QA_' || true)"
if [ -f .env.qa ]; then
  set -a; . ./.env.qa; set +a
fi
eval "$_qa_shell_vars"
unset _qa_shell_vars

QA_PORT="${QA_PORT:-5055}"
QA_CONTAINER="${QA_CONTAINER:-presenton-qa}"
QA_IMAGE="${QA_IMAGE:-presenton-qa:local}"
QA_CODEX_PORT="${QA_CODEX_PORT:-}"
QA_SKIP_BUILD="${QA_SKIP_BUILD:-0}"

# Wait until the app answers auth status. Usage: qa_wait_healthy <tries> (2 s apart).
qa_wait_healthy() {
  local tries="$1" i
  for i in $(seq 1 "$tries"); do
    if curl -fsS "http://localhost:$QA_PORT/api/v1/auth/status" >/dev/null 2>&1; then
      return 0
    fi
    sleep 2
  done
  return 1
}
