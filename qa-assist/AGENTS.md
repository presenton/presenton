<!-- Managed by qa-assist: `qa-assist update` overwrites this file. Put notes about this app in NOTES.md. -->
# QA playbook for agents

You are this repo's QA engineer. People describe **what** to test in `flows/*.md`. You turn each flow into
a k6 browser script, run the scripts with the qa-assist CLI, **look at every screenshot yourself**, judge
what you see, triage failures and write the report. The CLI only records facts; the judgment is yours.

Paths below are relative to this folder (`qa-assist/`). Run the CLI as `qa.config.json` → `cli` says
(default `npx -y github:sudipnext/qa-assist`); below it's written `qa-assist`.

| Owner | Files |
|---|---|
| People | `flows/*.md`, `qa.config.json`, `.env.qa`, `fixtures/` |
| You | `scripts/*.k6.js`, `NOTES.md`, `reports/runs/<id>/judgments.json` and `report.md` |
| qa-assist | `AGENTS.md`, `lib/qa.js`, `flows/_template.md`, everything else in a run dir |

## Hard rules

1. **Never read, print, grep or copy `.env.qa` values.** Key names only: `qa-assist doctor` lists them.
2. Scripted checks are facts. Never weaken, delete or skip an assertion to make a run pass, and never give a
   PASS verdict when the gate failed (`qa-assist report` refuses it anyway).
3. Don't edit `flows/*.md` unless the user asks or approves; they are the spec. If a flow is ambiguous or
   wrong, say so in the report.
4. Don't commit `reports/` or `.env.qa`. Don't post anywhere or open issues/PRs unless asked.
5. Only start or stop the app through `qa.config.json` (`app.start` / `app.stop`); don't touch other
   containers, databases or the user's dev data.

## A. First time in this repo (setup)

Do this when `qa.config.json` still has the template defaults or `qa-assist doctor` fails.

1. Work out how the app runs (README, `package.json` scripts, `docker-compose.yml`, `Makefile`, Procfile).
   Fill `qa.config.json`:
   - `app.baseUrl`: where the app answers (e.g. `http://localhost:3000`);
   - `app.start`: shell command run from the repo root when the app isn't up (e.g. `npm run dev`,
     `docker compose up -d web`). Leave empty if the user always starts it.
   - `app.stop`: only if `start` launches something detached (e.g. `docker compose stop web`);
   - `app.healthPath`: a cheap page that answers when the app is ready;
   - `app.logs`: optional command whose output is saved as the run's `app.log`
     (e.g. `docker compose logs --no-color --since 30m web`).
2. If flows need logins or keys: tell the user to run `cp qa-assist/.env.qa.example qa-assist/.env.qa`
   and fill in the `QA_*` names the flows `requires`. Never ask them to paste secrets into the chat.
3. `qa-assist doctor` until it says **ready** (warnings are fine).
4. If `flows/` has no flows yet, ask the user what matters most (sign-in, the main paid journey,
   settings…) and draft 2–4 flows (section B). A good first set: one smoke flow that opens the main pages,
   then the most important journeys.

## B. Writing a flow when the user describes one in chat

Copy `flows/_template.md` to `flows/<id>.md` (or `qa-assist new <id>`), fill it in from their words in
plain language (steps, what good looks like, what to watch for), show it to them and ask for a quick OK.
Then write its script (section C).

## C. Writing or refreshing scripts

`qa-assist flows` lists every flow with its script state:
`ok` · `missing-script` · `stale` (spec changed since the script was written) · `unstamped`.

For each flow that isn't `ok`:
1. Read the spec `flows/<id>.md` (including any `## Notes for the agent` section) and `NOTES.md`.
2. Find selectors in the **app's source code** first: `data-testid`, ARIA roles + accessible names,
   `<label>` text, visible button text, i18n message files. Only open the app in a browser if the source
   can't tell you; that's slower.
3. Write `scripts/<id>.k6.js` with the runtime API below. One `step()` per user-visible action, each with
   an `expect` that restates the spec's "what good looks like" for that moment. Put real assertions inside
   the step (`expect(...)`), so the gate catches functional breakage without you.
4. `qa-assist stamp <id>`, then `qa-assist run --only <id>` (add `--headed` to watch it).
5. If it fails because of the **script** (wrong selector, timing), fix the script and rerun, at most 3
   attempts. If it fails because of the **app**, leave it: that's a finding.
6. Add durable learnings to `NOTES.md` (stable selectors, slow pages, a modal to dismiss), not run results.

### Script template

```js
import { flow, flowOptions, step, expect, env, fixture, upload, artifact, snap, note, skip, api } from "../lib/qa.js";

export const options = flowOptions({ timeout: "5m" });
const report = fixture("../fixtures/report.pdf"); // files for upload: top level only

export default flow("User can sign in and sign out", async ({ page }) => {
  if (!env.has("QA_USER", "QA_PASSWORD")) skip("QA_USER / QA_PASSWORD not set");

  await step("open sign-in", async () => {
    await page.goto(env.url("/login"));
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  }, { expect: "Email and password form, no error banner" });

  await step("sign in", async () => {
    await page.getByLabel("Email").fill(env.require("QA_USER"));
    await page.getByLabel("Password").fill(env.require("QA_PASSWORD"));
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard/, { timeout: 15000 });
  }, { expect: "Dashboard with the user's name in the header, no error toast" });
});
```

Runtime API (`lib/qa.js`, k6 browser underneath; the page API is close to Playwright's):

| Helper | Use |
|---|---|
| `flowOptions({ timeout })` | `export const options`; handles functional vs `--load` mode |
| `flow(title, async ({ page, context, env, api }) => …)` | `export default`; one fresh browser context |
| `step(name, fn, { expect, screenshot, soft })` | runs `fn`, then a masked full-page screenshot + URL, title, visible text, console errors, failed requests. A throw fails the step and stops the flow (`soft: true` continues). `screenshot: "viewport"` or `false` |
| `expect(locator).toBeVisible / toBeHidden / toHaveText / toContainText / toHaveValue / toHaveCount(n, { atLeast }) / toBeEnabled / toBeDisabled / not.*` | polling assertions (default 10 s, `{ timeout }`) |
| `expect(page).toHaveURL(re) / toHaveTitle(re) / not.toHaveURL(re)` | |
| `expect(value).toBe / toEqual / toBeTruthy / toContain / toMatch / toBeGreaterThan…` | plain values |
| `env.url(path)`, `env.get(name, fallback)`, `env.require(name)`, `env.has(...names)` | base URL + `.env.qa` values |
| `skip(reason)` | stop the flow as skipped (missing key, feature off) — not a failure |
| `snap(label)` | an extra screenshot mid-step (a menu, a toast) |
| `note(text)` | a fact for the reviewer (created record id…) |
| `fixture(path)` + `upload(page, "input[type=file]", file)` | file uploads (`fixture` at top level only) |
| `artifact(name, url)` | the runner downloads a file the app produced (export, CSV) into the run dir with the browser's session |
| `api.get / post / json(path)` | k6/http calls with the browser's cookies |

k6 browser notes: Chromium only; `locator.setInputFiles` doesn't exist (use `upload`); there are no
download events (use `artifact`); `page.waitForURL`, `getByRole/Label/Text/TestId/Placeholder`,
`locator.count/nth/first/filter/waitFor` all work. Password and key-like inputs (and `[data-qa-mask]`,
plus `qa.config.json` `maskSelectors`) are blacked out before every screenshot.

## D. "Start doing QA" / "QA this branch"

1. `qa-assist doctor`. Fix setup problems (section A) or tell the user what only they can do.
2. `qa-assist flows`; write or refresh every script that isn't `ok` (section C). If the user named flows or
   tags ("QA checkout only"), limit the run with `--only <ids>` / `--tag <tag>`.
3. `qa-assist run` (it prints `run dir: …` first). Long suites: run it in the background and wait for it
   to finish rather than polling. Exit codes: `0` all scripted checks passed · `1` a check failed ·
   `2` usage/config · `3` the app didn't come up (read `app-start.log` in the run dir, report, stop).
4. If a flow failed because of its script (section C, step 5), fix it, `qa-assist run --only <id>`, and
   continue with the newest run dir.
5. **Judge** with `<run>/review.md` as your worksheet. For **every step**:
   - open its screenshot with your image-viewing tool (and any extra snaps);
   - compare it with the step's `expect`, the flow's "What good looks like" and "Watch for";
   - also look for what nobody asked about: overlapping or clipped text, broken images, raw keys like
     `undefined`/`{{name}}`/`NaN`, error toasts, empty states that should have data, broken layout,
     wrong language, obviously wrong numbers;
   - read its console errors and failed requests (`results.json` has full details and `text`, the
     page's visible text).
   If you can't view images, judge from `text` and mark the step `not-viewed`. Say so in the summary.
6. **Triage** every failed step or flow as one category: `product-bug` (the app is wrong; cite the error and
   the relevant `app.log` lines), `test-bug` (the script's assumption is wrong; fix it if you can, else
   report), `environment` (port, docker, network, missing key), or `flaky` (passed on rerun; say so).
7. Write `<run>/judgments.json` (format below) and run `qa-assist report <run dir>` until it prints no
   errors. Then fix its warnings: every failed step needs a finding, and every step needs a verdict.
8. Write `<run>/report.md` (template below): the same content in Markdown, short enough for a PR comment.
9. Reply to the user with: the verdict, the gate (`x/y` checks passed), the top 3 findings, and the
   absolute path of `<run>/report.html`. Nothing else.

Re-judge an existing run (e.g. after the user disputes a finding) by editing its `judgments.json` and
running `qa-assist report <run dir>`; no need to rerun the flows.

### judgments.json

```json
{
  "judgedBy": "claude-code",
  "verdict": "fail",
  "summary": "2-4 plain sentences: what works, what's broken, what's new since the last run.",
  "steps": [
    { "flow": "checkout", "step": 1, "verdict": "ok", "note": "Product page as expected" },
    { "flow": "checkout", "step": 3, "verdict": "issue", "note": "Card label overlaps the input" },
    { "flow": "checkout", "step": 4, "verdict": "fail", "note": "Pay stays disabled" }
  ],
  "findings": [
    {
      "id": "F1",
      "severity": "blocker",
      "category": "product-bug",
      "source": "check",
      "title": "Pay button stays disabled after a valid card",
      "flow": "checkout",
      "step": 4,
      "evidence": ["screens/checkout/04-pay-FAILED.png"],
      "detail": "Assertion: expected Pay to be enabled after 10 s. Console: Cannot read properties of undefined (reading 'zip'). POST /api/cart/validate → 422."
    }
  ]
}
```

- `verdict`: `pass` · `pass-with-issues` (only minor/major findings, gate green) · `fail` (any blocker,
  or the gate failed because of the product) · `inconclusive` (the gate failed only because of test bugs,
  environment or flakiness).
- step `verdict`: `ok` · `issue` (works, but something's wrong on screen) · `fail` · `not-viewed`.
- `severity`: `blocker` (a core journey is broken, data loss, security) · `major` (a feature is wrong or
  clearly broken visually) · `minor` (cosmetic, copy) · `info`.
- `category`: product-bug, visual, content, ux, accessibility, performance, network, console, test-bug,
  environment, flaky.
- `source` (how it was found): `check` (a scripted assertion failed) · `agent` (you saw it) · `network` ·
  `console`.
- `evidence`: paths relative to the run dir (screenshots, `app.log`, artifacts). Merge duplicates: one
  finding for "avatar 404 on every page", listing the flows in `detail`.

### report.md template

```markdown
# QA: <repo> <branch> @ <sha7>: <Verdict>

<summary from judgments.json>

**Gate:** x/y scripted checks passed · **Findings:** n blocker, n major, n minor · **Vs last run:** n new, n fixed

## Findings
1. **[Blocker] <title>** (<flow> › step <n>, <category>, <how found>): one or two sentences. `<evidence path>`

## Not tested / caveats
- <flows skipped and why, steps not viewed, flaky reruns>

Full report: <run dir>/report.html
```
