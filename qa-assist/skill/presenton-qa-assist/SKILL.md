---
name: presenton-qa-assist
description: "Run Presenton's automated QA (Playwright + k6 + LLM vision judge) against an isolated Docker build of the current checkout, triage failures, review deck quality, and write a release QA report. Use when asked to QA, regression-test, smoke-test or release-check Presenton."
version: 1.0.0
metadata:
  hermes:
    tags: [qa, testing, presenton, release]
---

# Presenton QA assist

You run the suite, read its artifacts, judge what machines can't, and write the report.
Tests decide PASS/FAIL. The judge and you only add findings; you never turn a red gate green.

All paths below are relative to the repo root unless they start with `<run dir>`.

## 0. Pick the run type from the user's words

| User says | Command (from repo root) |
|---|---|
| "quick / free / no spend" | `bash qa-assist/scripts/run-all.sh --free` |
| "QA this branch" (default) | `bash qa-assist/scripts/run-all.sh --judge` |
| "release QA / full" | `bash qa-assist/scripts/run-all.sh --judge --load` |
| "watch / show me the browser" | add `--headed` (browser windows open on the desktop; see below) |
| "only documents / templates / export…" | add `--only tests/api/document-*.spec.ts` (a Playwright file filter, relative to `qa-assist/`) |

- Add `--skip-build` only when the user says the image is current, or nothing outside `qa-assist/` changed
  since the last build and `docker image inspect presenton-qa:local` succeeds (or `$QA_IMAGE` if set).
  Without it, the run rebuilds the Docker image from this checkout first.
- `--free` sets `QA_RUN_PAID=0`: paid tests skip with a reason and there are no decks to judge.
- `--headed` sets `QA_HEADED=1`: UI tests run in visible Chromium windows, slowed by `QA_SLOWMO` ms per
  action (default 300). From a shell without `DISPLAY` it uses the desktop's Xwayland (`:0`, auth file
  `/run/user/<uid>/.mutter-Xwaylandauth.*`). Combine it with any other flags.
- If unsure about spending money on paid models, ask once. A standard run costs roughly 20 cheap
  generations, plus about 11 more for the document matrix unless `QA_RUN_DOC_MATRIX=0`.

## 1. Preflight (stop and tell the user if any step fails)

1. `docker info` works.
2. `test -f qa-assist/.env.qa`. NEVER cat, print, grep values from, or paste this file. If it is missing,
   tell the user to run `cp qa-assist/.env.qa.example qa-assist/.env.qa` (a free run needs no keys; paid
   runs need the `QA_*_API_KEY` values filled). To see which keys are set without showing them:
   `grep -E '^QA_[A-Z_]+_API_KEY=.+' qa-assist/.env.qa | cut -d= -f1`.
3. The QA port is free: `ss -ltn | grep -E ':5055 '` prints nothing (use `$QA_PORT` if set). Port 1455 matters
   only if `QA_CODEX_PORT` is set. If the port is in use, check who holds it:
   `docker ps -a --filter name=presenton-qa --format '{{.Names}} {{.Ports}}'`.
   - It's the QA container (`presenton-qa` on that port, e.g. left over from the last run): that's fine.
     run-all replaces it (`docker rm -f` then `docker run`), so carry on with the default port.
   - `docker ps` shows nothing but the port is in use: check `docker context show` and
     `echo $DOCKER_CONTEXT`. Another Docker context (e.g. `default` vs `desktop-linux`) may hold it. Run
     `docker context ls` and repeat the check with `DOCKER_CONTEXT=<other>`.
   - Anything else: ask the user before stopping it, or run on another port:
     `QA_PORT=5067 QA_CONTAINER=presenton-qa-2 bash qa-assist/scripts/run-all.sh …`.
4. First time on this machine (no `qa-assist/node_modules`): `cd qa-assist && npm ci && npx playwright install chromium`.
5. If the run includes `--judge`:
   - `qa-assist/judge/judge.mjs` must exist (otherwise run-all skips the judge; say so in the report);
   - `command -v pdftoppm` must work (poppler-utils; the judge renders PDF pages with it);
   - `cd qa-assist && node judge/judge.mjs --self-test` must print `judge self-test passed`. If it prints
     `not set; skipping` or `FAILED`, run without `--judge` and say why in the report.
6. If the run includes `--load`: `command -v k6` must work, or run-all skips the load smoke (say so).

## 2. Run

Run the command in the background with completion notification (a full run takes 25–60 min). Don't poll in
a loop. It prints `run dir: <abs path>` at the start and the end; `qa-assist/reports/latest` points at it.

Exit codes: `0` gate green; Playwright's code if a test failed, else k6's code if a threshold failed;
`2` bad usage or missing `.env.qa`; `3` the QA container did not start (read the `docker logs` tail it
printed, classify as environment or product, and stop); `4` a secret survived scrubbing: stop, do not
read or quote anything from the run dir, and tell the user.

Re-score decks of an existing run (new rubric or judge model) without regenerating:
`cd qa-assist && QA_RUN_DIR="$PWD/reports/runs/<id>" node judge/judge.mjs && node scripts/collect.mjs reports/runs/<id>`.

## 3. Read the machine summary

In the run dir, read `summary.md` and `findings.json`. `findings.json` is
`{ runId, previousRun, gate: { status, failed }, verdict, counts, findings: [...] }`; each finding has
`id, source (test|judge|k6|annotation), severity (blocker|major|minor|info), title, where, evidence[]`
(paths relative to the run dir), optional `detail`, and `newSinceLastRun` (set only when a previous run with
the same paid flag exists). Note the `GATE`, the `Suggested verdict`, and every finding with
`newSinceLastRun: true`. Other files: `run.json` (sha, branch, dirty, flags), `results.json` and `html/`
(Playwright), `test-results/` (failure traces), `container.log`, `k6-summary.json`, `judge/`, `decks/`
(`decks/<name>/pages/p-NN.png` slide images on every run), `screens/<spec>/<test>/NN-<label>.png` (masked
step screenshots of every UI test) and `gallery.html` (all of them on one page; `summary.md` has the counts).

## 4. Triage every failed test (references/triage.md)

For each `source: "test"` finding, classify it as exactly one of:
- **product bug**: the app behaved wrongly; cite the failing assertion and the `container.log` lines around it;
- **provider issue**: rate limit, quota (`provider_quota_exceeded`), 5xx from the model API, upstream timeout;
- **environment**: docker, port, disk or network on this machine;
- **test bug**: the test's assumption is wrong (selector drift, changed API shape). Say what the test should do.

A failed `stack` or `setup-*` project is a blocker: everything depending on it did not run. Find the root
cause there first. Use `grep -n` on `<run dir>/container.log` for the presentation or task id from the
error. Quote at most 20 lines, and keep `[REDACTED]` markers as they are.

## 5. Review deck quality yourself (calibrating the judge)

Skip this section when no decks were judged (`--free`, or no `judge/index.json`); say so in the report.
For every deck with a judge blocker or major, open the cited `<run dir>/decks/<name>/pages/p-NN.png` with
your image-viewing tool and mark each issue **confirmed** or **rejected (judge false positive)**. Also open
3 slides the judge rated clean (from different decks) and check that they really are clean. Record any
missed issue in the report as a finding with source `agent`; don't edit `findings.json`. Use the issue codes
in `qa-assist/judge/rubric.md`. For decks generated from documents (`doc-*`), check the deck mentions the
`expectTerms` from `decks/<name>/meta.json` (read `slides.json`). If you can't view images, say so in the
report and list the judge's issues as unreviewed.

## 6. Compare with the previous run

Use the `newSinceLastRun` flags. Call out regressions first. For things that got fixed, list the ids in
`qa-assist/reports/runs/<previousRun>/findings.json` that are missing from this run's `findings.json`.

## 7. Write the report

Copy `templates/report.md` (next to this file) to `<run dir>/report.md` and fill every section; write
"not run" with the reason rather than deleting a section. Verdict: start from the suggested verdict and
change it only with a stated reason (see the inconclusive rule in references/triage.md). Keep it factual,
without praise or filler. In `## Evidence`, pick 4–6 screenshots that show the run (failures first, then
the login, settings, RTL and deck pages) and embed them by path relative to the run dir.

## 8. Reply to the user

Reply with the verdict, the gate result, the top 3 findings, and the absolute paths to `report.md` and
`gallery.html` (in the run dir). Nothing else.

## Rules

- Never weaken, skip or delete a test to make a run pass. If a test is wrong, report it as a test bug.
- Never print or store API keys. The run dir is already scrubbed; don't copy `.env.qa` anywhere.
- Never commit `qa-assist/reports/` or `.env.qa`. Don't open issues or PRs, or post anywhere, unless asked.
- Don't touch the main `docker compose` stack or `./app_data`. The QA stack lives in container
  `presenton-qa` with data in `qa-assist/.data`; stop it with `bash qa-assist/scripts/stack-down.sh` only if asked.
- Quality findings are advisory; say so in the report.
- The ChatGPT (Codex) test is skipped unless the QA container is signed in. A human must sign in once at
  http://localhost:5055/settings (with `QA_CODEX_PORT=1455` set so the OAuth callback reaches the
  container); the login persists in `qa-assist/.data`. Report it as skipped, not failed.
