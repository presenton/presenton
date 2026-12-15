# qa-assist: automated QA for Presenton

Builds the current checkout into an isolated Docker container (`presenton-qa` on :5055, data in `.data/`),
then runs a **gate** (Playwright API/UI tests and an optional k6 load smoke) and an advisory **LLM vision
judge** on the generated decks. An **agent** triages failures, reviews deck quality and writes the report.

## Setup (once)

1. `cd qa-assist && npm ci && npx playwright install chromium`
2. `cp .env.qa.example .env.qa` and fill it in (a free run needs no keys). Never commit `.env.qa`.
3. `bash scripts/install-skill.sh` links the agent skill into `.agents/skills/` and `.claude/skills/`.

## Run (from the repo root)

| Run | Command |
|---|---|
| Quick, no spend | `bash qa-assist/scripts/run-all.sh --free` |
| Standard (default) | `bash qa-assist/scripts/run-all.sh --judge` |
| Release / full | `bash qa-assist/scripts/run-all.sh --judge --load` |
| One area | add `--only tests/api/document-*.spec.ts` |

Add `--headed` to watch the UI tests in real browser windows (sets `QA_HEADED=1`; each action is slowed by
`QA_SLOWMO` ms, default 300 when headed, 0 otherwise). Without `DISPLAY` set, run-all uses the desktop's
Xwayland on `:0`. Add `--skip-build` to reuse the existing image. Each run writes `reports/runs/<date>-<sha>/` (`reports/latest`
points at the newest) with `summary.md`, `findings.json` and all evidence: masked step screenshots of every UI
test in `screens/`, slide images of every generated deck in `decks/<name>/pages/`, and `gallery.html` showing
them all. Key and password fields are masked when a screenshot is taken. Exit code 0 means the gate is green.

## With an agent

Say: *"Use the presenton-qa-assist skill to QA this branch."* Hermes needs `hermes skills trust <repo root>` once (pass the path: in a git worktree the bare command fails with "Not inside a git checkout").
For agents without skills support: *"Read qa-assist/skill/presenton-qa-assist/SKILL.md and follow it."*
