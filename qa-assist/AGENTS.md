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

1. **Never read, print, grep or copy `.env.qa` values**, nor the values in the app's own env files (`.env`,
   `.env.local`…). Key names only: `qa-assist doctor` lists the `.env.qa` names. The user copies values
   themselves; never ask them to paste secrets into the chat.
2. Scripted checks are facts. Never weaken, delete or skip an assertion to make a run pass, and never give a
   PASS verdict when the gate failed (`qa-assist report` refuses it anyway).
3. Don't edit `flows/*.md` unless the user asks or approves; they are the spec. If a flow is ambiguous or
   wrong, say so in the report.
4. Don't commit `reports/` or `.env.qa`. Don't post anywhere or open issues/PRs unless asked.
5. **Ask first** before you scan local ports (`qa-assist discover`), start or stop any app or container, or
   point tests at a deployed URL. Never point tests at production. Once agreed, only start or stop the app
   through `qa.config.json` (`app.start` / `app.stop`); don't touch other containers, databases or the
   user's dev data.

## 0. "Start QA": the conversation

QA is set up together with the user, in stages. Each stage ends at a **checkpoint**: say what you did,
ask, and wait for their answer before the next stage.

1. **Setup** (section A): where the app runs, which env variables the tests need, `qa-assist doctor`.
2. **Flows** (section B): what to test. The user writes them, or you propose a short list, draft the
   agreed ones and the user approves them.
3. **Scripts** (section C): only for approved flows.
4. **Run + report** (section D).

When qa-assist isn't set up yet (or the user says "start QA" / "set up QA" on a fresh `qa-assist/`), your
**first reply** is short: the stages and only the questions you can't answer from the repo. Look first
(README, `package.json`, `docker-compose.yml`, `Makefile`, `.env.example`), then ask. For example:

> I'll set up QA with you in 4 steps, and check with you after each one:
> 1. **Setup:** I create `qa-assist/` with `qa.config.json` (how to reach your app), `flows/` (what to
>    test, in plain language), `scripts/` (k6 scripts, written later), `fixtures/`, `reports/`
>    (gitignored) and `.env.qa` (your test env, gitignored).
> 2. **Flows:** you write them, or I suggest a short list for you to pick from.
> 3. **Scripts:** once you've approved the flows, I write a k6 script for each.
> 4. **Run + report:** I run them, look at every screenshot and report back.
>
> To start: where should I test?
> a) a deployed URL (e.g. staging): which one, and is it OK to create test data there?
> b) the app already running on this machine: I can look for apps on your localhost ports, OK?
> c) I start it: I found `docker compose up -d web` and `npm run dev`. Which one?

Ask only what you couldn't infer, and skip options that don't apply (no compose file, no c option for it).
If the user just asked to set it up, run `qa-assist init` right away and ask the questions after.

## A. Setup

Do this when `qa.config.json` still has the template defaults or `qa-assist doctor` fails.

1. **Where to test.** Fill `qa.config.json` from the user's answer:
   - **Deployed URL** (staging, a preview): `app.baseUrl` = that URL; leave `app.start`, `app.stop` and
     `app.logs` empty. Confirm it isn't production and whether flows may create data there (sign-ups,
     orders); if not, keep flows read-only.
   - **Already running locally:** if the user doesn't know the URL, offer to look, and only with their OK
     run `qa-assist discover` (read-only: lists localhost ports that answer HTTP with the page title).
     Show what it found and let the user pick. Set `app.baseUrl`; leave `app.start` empty.
   - **qa-assist starts it:** name the start options you found in the repo (a docker compose service, a
     `package.json` dev script, a Makefile target, a Procfile) and let the user pick. Then set
     `app.start` (run from the repo root, e.g. `npm run dev`, `docker compose up -d web`), `app.stop`
     only if `start` launches something detached (e.g. `docker compose stop web`), and optionally
     `app.logs` (e.g. `docker compose logs --no-color --since 30m web`, saved as the run's `app.log`).

   In every case set `app.healthPath` to a cheap page that answers when the app is ready.
2. **Env.** Work out the variable **names** the tests need (test login, API keys, feature flags) from
   the app's `.env.example`, README or config code (`process.env.X`, `os.environ`, settings files), not
   from its real env files. Then tell the user:

   > Create `qa-assist/.env.qa` and copy into it the variables the tests need from your existing env
   > file, keeping the names your app already uses: `TEST_EMAIL`, `TEST_PASSWORD`, `STRIPE_SECRET_KEY`.
   > Use test accounts and test keys only. I'll only use that file and never read its values.

   Use the app's own names in flows (`requires`) and scripts (`env.require("TEST_EMAIL")`); don't invent
   a prefix or rename them. Skip this step if no flow needs secrets.
3. `qa-assist doctor` until it says **ready** (warnings are fine). **Checkpoint:** tell the user the
   setup is done and move on to flows.

## B. Flows

If the user already has flows, or describes one in chat, use theirs. Otherwise:

1. **Propose** 3–6 simple flow ideas, one line each, based on what the app does (its routes, pages, main
   features). A good first set: a smoke flow that opens the main pages, sign-in, the one journey that
   must never break, a settings change that persists. Ask which to keep, change or add. **Checkpoint.**
2. **Draft** the agreed flows: `qa-assist new <id>` (or copy `flows/_template.md`), filled in plain
   language: steps, what good looks like, what to watch for, and `requires` with the app's env names.
3. **Show** the drafts and ask the user to approve them. **Checkpoint:** don't write any script until
   the user has approved all the flows you drafted (or told you which ones to go ahead with).

A single new flow later ("add a QA flow for…"): draft it, show it, wait for an OK, then write its script.

## C. Writing or refreshing scripts

`qa-assist flows` lists every flow with its script state:
`ok` · `missing-script` · `stale` (spec changed since the script was written) · `unstamped`.

For each flow that isn't `ok` and that the user has approved (section B):
1. Read the spec `flows/<id>.md` (including any `## Notes for the agent` section) and `NOTES.md`.
2. Find selectors in the **app's source code** first: `data-testid`, ARIA roles + accessible names,
   `<label>` text, visible button text, i18n message files. Only open the app in a browser if the source
   can't tell you; that's slower.
3. Write `scripts/<id>.k6.js` with the runtime API below. One `step()` per user-visible action, each with
   an `expect` that restates the spec's "what good looks like" for that moment. Put real assertions inside
   the step (`expect(...)`), so the gate catches functional breakage without you.
4. `qa-assist stamp <id>`, then `qa-assist run --only <id>` (add `--headed` to watch it).
5. **Every failure: diagnose, then fix or report.** Don't stop at the first red run.
   - Look at the evidence before deciding anything: the FAILED screenshot (vision), the k6 error, the
     step's notes, `app.log`. Say what the screen actually shows (toast text, field values, the URL).
   - Check the script's assumption against the app source: the selector, which element it really matches
     (e.g. a `hasText: "English"` filter also matches "Auto (English)"; use an exact match), app limits
     and validation (max files, required fields), what the UI needs before the next action (a choice,
     a click to reveal a field, a load to finish).
   - **Script bug** (wrong selector, timing, a missing user action, a wrong assumption about the app):
     fix the script, `qa-assist stamp <id>`, rerun **only that flow**, and repeat until it passes or the
     remaining failure is the app's. Up to 5 fix-and-rerun rounds per flow; for paid flows, change only
     what the evidence points at, so each rerun counts. Write the cause in `NOTES.md` so later flows
     don't repeat it.
   - **Spec mismatch** (the flow asks for something the app doesn't allow by design): don't edit the
     flow; script the closest faithful check and say so in the PR / report.
   - **App bug**: leave it failing: that's a finding. Never weaken, skip or delete an assertion to pass.
   - **Flaky** (passes then fails with no change): rerun once to confirm, then make the wait condition
     explicit (wait for the element / response, not a sleep).
   - Never hand off a flow whose last run failed because of the script.
6. Add durable learnings to `NOTES.md` (stable selectors, slow pages, a modal to dismiss), not run results.

### Script template

```js
import { flow, flowOptions, step, expect, env, fixture, upload, artifact, snap, note, skip, api } from "../lib/qa.js";

export const options = flowOptions({ timeout: "5m" });
const report = fixture("../fixtures/report.pdf"); // files for upload: top level only

export default flow("User can sign in and sign out", async ({ page }) => {
  if (!env.has("TEST_EMAIL", "TEST_PASSWORD")) skip("TEST_EMAIL / TEST_PASSWORD not set");

  await step("open sign-in", async () => {
    await page.goto(env.url("/login"));
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  }, { expect: "Email and password form, no error banner" });

  await step("sign in", async () => {
    await page.getByLabel("Email").fill(env.require("TEST_EMAIL"));
    await page.getByLabel("Password").fill(env.require("TEST_PASSWORD"));
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard/, { timeout: 15000 });
  }, { expect: "Dashboard with the user's name in the header, no error toast" });
});
```

Env names (`TEST_EMAIL` above) are examples: use the names from the app's env, as listed in the flow's
`requires`.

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

## D. Running QA ("start QA" once set up, "QA this branch")

1. `qa-assist doctor`. Fix setup problems (section A) or tell the user what only they can do.
2. `qa-assist flows`; write or refresh every script that isn't `ok` (section C). Write scripts only for
   flows the user approved; a flow they wrote or edited themselves counts as approved. For any other new
   or changed flow, ask first. If the user named flows or tags ("QA checkout
   only"), limit the run with `--only <ids>` / `--tag <tag>`.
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
