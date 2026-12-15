#!/usr/bin/env bash
# Link the repo's QA skill where agents look for project skills (one source of truth, no copies).
# Hermes and Codex read .agents/skills; Claude Code reads .claude/skills. Both links are gitignored.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SRC="qa-assist/skill/presenton-qa-assist"
for dir in .agents/skills .claude/skills; do
  mkdir -p "$ROOT/$dir"
  ln -sfn "../../$SRC" "$ROOT/$dir/presenton-qa-assist"
  echo "linked $dir/presenton-qa-assist -> $SRC"
done
if command -v hermes >/dev/null; then
  echo "Hermes: run 'hermes skills trust $ROOT' once (project skills load only in trusted repos; pass the path, as a git worktree is not detected without it)."
fi
