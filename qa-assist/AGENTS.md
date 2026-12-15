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
   PASS verdict when the gate failed, or when the run didn't do what the flow spec describes
   (`qa-assist report` refuses both).
3. Don't edit `flows/*.md` unless the user asks or approves (approving the drafted set once counts, section
   B); they are the spec. If a flow is ambiguous or wrong, say so in the report.
4. Don't commit `reports/` or `.env.qa`. Don't post anywhere or open issues/PRs unless asked.
5. **Ask only when it's serious.** Everything else: find out from the repo, pick a sensible default, do it,
   and state what you chose in your next summary. Ask only for:
   - what **only the user** can do or give: secret values (they copy them into `.env.qa` themselves), a
     manual sign-in, 2FA or a captcha;
   - **serious, hard-to-undo** actions: deleting or overwriting real data, testing against production or
     a shared environment (a staging others use), spending real money on a paid provider the first time.

   Never point tests at production. Start and stop the app only through `qa.config.json` (`app.start` /
   `app.stop`); don't touch other containers, databases or the user's dev data.
6. **Don't check in.** No "shall I continue?", no questions between flows, no re-asking what the user
   already answered (in this chat, `qa.config.json` or `NOTES.md`). Batch what's left into one message at
   the start (section 0); the only other checkpoint is one yes for the drafted flow set (section B).
7. **Two commands: "build scripts" and "run QA".** Scripts are built only when the user asks.
   - **"build scripts"** / "build <flow>" → section C: write, watch, fix, `qa-assist stamp`. Build new
     flows (`missing-script`), `stale` and `drift` ones, `unstamped` ones, and any script the user says
     broke.
   - **"run QA"** / "start QA" once set up → section D: run the built scripts and report. A QA run never
     builds or fixes anything and asks nothing mid-run. Flows that aren't built are skipped and listed
     with one line: `Not built: <ids>. Say "build scripts" to build them.`
   - First-time setup (section 0) is the one exception: it builds the approved set once, then runs QA.

## 0. "Start QA": one message, then work

When qa-assist isn't set up yet (or the user says "start QA" / "set up QA" on a fresh `qa-assist/`), do the
groundwork **before** your first reply:

1. `qa-assist init --link-agents` if `qa-assist/` doesn't exist.
2. Read the repo: README, `package.json`, `docker-compose.yml`, `Makefile`, `.env.example`, routes and
   pages. Run `qa-assist discover` (read-only) to see whether the app is already running locally.
3. Do section A (setup) with your best defaults, and draft the flows (section B) unless the user has some.
4. `qa-assist doctor`.

Then send **one** message: what you set up, the drafted flows, and every question that's left, batched,
each with the default you'll use if they don't answer that point. Always include the browser question.
For example:

> QA is set up in `qa-assist/`. Reply "go" to accept all of this, or tell me what to change:
> - **App:** the one already running at http://localhost:3000 (`qa-assist discover` found it). If it's
>   down, I start it with `docker compose up -d web`.
> - **Flows** (drafted in `qa-assist/flows/`): `smoke` main pages load · `login` sign in and out ·
>   `create-project` the main journey · `settings` a change persists · `bad-password` shows an error.
>   One "go" approves the whole set.
> - **Browser:** headless (faster) or headed (a window you can watch)? Headless unless you say so; I save
>   it in `qa.config.json` and won't ask again.
> - **Env:** `login` needs `TEST_EMAIL` and `TEST_PASSWORD`: copy them from your env file into
>   `qa-assist/.env.qa` (test account only; I never read the values). Without them it's skipped.
> - **Paid:** `create-project` calls OpenAI with `OPENAI_API_KEY`, a few cents per run. OK to run it?

Leave out every point that doesn't apply. Only the hard rule 5 cases, the browser and the flow set belong
in this message. After the answer: write `browser.headed` (and anything else they said) into
`qa.config.json`, then go straight through building the scripts (C), then the run and the report (D),
without stopping. This first build is part of setup; after it, scripts are built only when the user says
"build scripts" (hard rule 7).

QA already set up but `qa.config.json` has no `browser.headed` (set up before qa-assist 0.3.0)? Ask the
browser question once, together with anything else left to ask, and save the answer.

## A. Setup

Do this when `qa.config.json` still has the template defaults or `qa-assist doctor` fails. Decide, don't
ask; report what you picked.

1. **Where to test.** Fill `qa.config.json`, in this order of preference:
   - **Already running locally:** `qa-assist discover` lists localhost ports that answer HTTP, with the
     page title and process. Pick the one that is this repo's app. Set `app.baseUrl`; leave `app.start`
     empty.
   - **qa-assist starts it:** pick the repo's documented way to run it (README instructions first, then
     the web service in `docker-compose.yml`, a `package.json` dev script, a Makefile target, a
     Procfile). Set `app.start` (run from the repo root, e.g. `npm run dev`, `docker compose up -d web`),
     `app.stop` only if `start` launches something detached (e.g. `docker compose stop web`), and
     `app.logs` when you can (e.g. `docker compose logs --no-color --since 30m web`, saved as the run's
     `app.log`).
   - **Deployed URL** (staging, a preview): only when the user named one or the app can't run locally.
     Set `app.baseUrl`; leave `app.start`, `app.stop` and `app.logs` empty. Whether it's shared and
     whether flows may create data there goes into the one opening question; until then, keep flows
     read-only. Never production.

   In every case set `app.healthPath` to a cheap page that answers when the app is ready.
2. **Env.** Work out the variable **names** the tests need (test login, API keys, feature flags) from
   the app's `.env.example`, README or config code (`process.env.X`, `os.environ`, settings files), not
   from its real env files. List them in the opening message: the user copies them from their env file
   into `qa-assist/.env.qa`, keeping the names their app already uses, test accounts and keys only.
   Use the app's own names in flows (`requires`) and scripts (`env.require("TEST_EMAIL")`); don't invent
   a prefix or rename them. A missing name doesn't block anything: the flows that need it are skipped.
3. **Browser.** `browser.headed` in `qa.config.json`: `false` (headless, the default) or `true` (a visible
   window). Set it from the user's answer; never ask again once it's set. Load runs are always headless.
4. `qa-assist doctor` until it says **ready** (warnings are fine). Fix what you can yourself (base URL,
   health path, start command); only what only the user can do goes to them.

## B. Flows

If the user already has flows, or describes one in chat, use theirs. Otherwise:

1. **Pick** 3–6 flows yourself, based on what the app does (its routes, pages, main features). A good
   first set: a smoke flow that opens the main pages, sign-in, the one journey that must never break,
   a settings change that persists, one negative case.
2. **Each flow is one whole user journey, start to finish.** If one flow needs state another creates (a
   deck, a template, saved settings), or they are steps of the same user task, merge them into **one**
   flow that does the whole journey. E.g. for a slide app: set up the model → prompt → outline → deck →
   check its elements → generate an image into a slide → export PDF and PPTX → verify both files. Never
   write separate flows where a later one looks for "the newest X" an earlier one left behind: that
   proves nothing about the journey and breaks when run alone or out of order. Split a journey only when
   it can't fit one time limit (raise `timeout:` first); then chain the parts explicitly with front
   matter `after: [<id>]` (runs after it; skipped when it didn't pass), and use `restart: before` when
   a part must prove its state survives an app restart (needs `app.restart`, or `app.stop` +
   `app.start`).
3. **Draft** them right away: `qa-assist new <id>` (or copy `flows/_template.md`), filled in plain
   language: steps, what good looks like, what to watch for, and `requires` with the app's env names.
4. **One yes for the set.** List the drafts (one line each) and ask once for approval of the whole set,
   in the opening message when you can. "Go" / "yes" approves every drafted flow; "yes, but drop X /
   change Y" means apply that and carry on, without asking again. Never ask flow by flow. Until the set
   is approved, write no scripts for those drafts.

A single new flow later ("add a QA flow for…"): the request is the approval. Draft it from their words,
write and run its script, and show the flow in your summary so they can correct it.

## C. Build scripts ("build scripts", "build <flow>")

All the work on scripts happens here, and only when the user asks: "build scripts" (every approved flow
that isn't `ok`), "build <flow>" (that one, or a script they say broke, even when it shows `ok`), a new
flow they ask for, or first-time setup (section 0). A QA run (section D) never builds.

`qa-assist flows` lists every flow in run order (`after`, ties by id) with its script state:
`ok` · `missing-script` · `stale` (spec changed since the script was written) · `unstamped` · `drift`
(the script's steps no longer match the spec's numbered steps; the reasons are listed under it); plus
`after`, `restart` and `timeout` when a flow sets them.

**Review the flow set first** when it already exists (the user's flows, or an older set): flows that
share state or are steps of one user task (one creates what the next looks for, "open the newest X")
should be one end-to-end flow (section B, step 2). Propose those merges together, in **one** flow-set
message with your other questions (one yes covers them, as in section B), not flow by flow, and don't
edit `flows/*.md` before that yes. Until then, script the flows as written.

For each flow that isn't `ok` and is approved (section B: the user wrote it, asked for it, or approved
the set):
1. Read the spec `flows/<id>.md` (including any `## Notes for the agent` section) and `NOTES.md`.
2. Find selectors in the **app's source code** first: `data-testid`, ARIA roles + accessible names,
   `<label>` text, visible button text, i18n message files. Only open the app in a browser if the source
   can't tell you; that's slower. **Read the repo before the first run:** for every spec step, find the
   real route, component and element (aria-label, role, visible text from the i18n files, and the
   dialogs, overlays and tours that pop up) and write the locators from that, not from memory. Put a
   short step → element map in the script's header comment. Runs confirm a script; they aren't how you
   find selectors.
3. **Intent before code.** First restate each numbered spec step as: the user action · where it happens
   (page and element) · the observable result that proves it worked (from "What good looks like" /
   "Watch for"). Then write `scripts/<id>.k6.js` from that, with the runtime API below:
   - **One `step()` per numbered spec step**, titled with the same number and in the spec's order: spec
     `3. Generate the deck` → `step("3. Generate the deck", …)`. Sub-checks go inside it. Helper steps
     the spec doesn't describe (sign in first, put a setting back) start with `setup:` or `0.`.
   - **Drive the UI the way the spec says:** no API shortcut, `page.goto` jump or pre-seeded state where
     the spec describes a user action, except steps the spec calls setup.
   - **Make every choice a user would make, explicitly** (language, provider, template, model…), with
     exact matches, and assert the chosen value: a `hasText: "English"` filter also matches
     "Auto (English)"; use e.g. `getByRole("option", { name: "English", exact: true })`, then check what
     is selected.
   - **Assert the observable result**, not just "no error" or "the element exists". Each step's `expect`
     restates what good looks like at that moment. Real assertions (`expect(...)`) inside the step let
     the gate catch functional breakage without you.
   - Every "What good looks like" and "Watch for" line maps to at least one assertion or a `note()` you
     check when judging. List the lines that can't be automated in the script's header comment.
   - If the flow changes a setting or creates data, end with a `setup:` step that puts it back where the
     flow allows. A flow that needs a manual sign-in, 2FA or a captcha: `skip()` with that reason rather
     than asking mid-run.
4. `qa-assist stamp <id>`. It refuses, listing why, when spec steps are missing from the script,
   duplicated or out of order, or when the script has steps the spec doesn't: fix the script. Then run
   it **and watch it** (`--headed` / `--headless` override `browser.headed` for one run):
   - start `qa-assist run --only <id> --fail-fast` in the background, then `qa-assist watch latest
     --follow` (`--fail-fast` also ends the flow at a failed `soft` step: leave it off once a soft step
     fails on a known app bug, or the later steps never run): it prints each step as it ends, with its screenshot path (`<run>/live.md` has the current
     flow, step, last failure and newest screenshot);
   - open each new step screenshot with your image tool as it appears and compare the screen with what
     the step expects;
   - when a step is wrong because of the script (wrong element, wrong page, a required choice not made,
     waiting on the wrong thing), run `qa-assist stop latest` right away (the flow is recorded as
     stopped, not failed), then fix it as in step 5;
   - once the script behaves, do one full run without `--fail-fast` for the record.

   Paid flows: watch them closely, so a broken script doesn't spend credits on later steps.
5. **Every failure: diagnose, then fix or report.** Don't stop at the first red run.
   - Look at the evidence before deciding anything: the FAILED screenshot (vision), the k6 error, the
     step's notes, `app.log`. Say what the screen actually shows (toast text, field values, the URL).
   - Check the script's assumption against the app source: the selector, which element it really matches
     (e.g. a `hasText: "English"` filter also matches "Auto (English)"; use an exact match), app limits
     and validation (max files, required fields), what the UI needs before the next action (a choice,
     a click to reveal a field, a load to finish).
   - **Script bug** (wrong selector, timing, a missing user action, a wrong assumption about the app):
     fix the script, `qa-assist stamp <id>`, rerun **only that flow** (`--fail-fast`, watched as in
     step 4), and repeat on your own until it
     passes or the remaining failure is the app's. Up to 5 fix-and-rerun rounds per flow; for paid
     flows, change only what the evidence points at, so each rerun counts. Write the cause in
     `NOTES.md` so later flows don't repeat it.
   - **Passed, but not the spec's journey** (intent review, section D: the wrong item, a skipped
     choice, a check that passed on the wrong element): a script bug. Fix it and rerun like any other.
   - **Spec mismatch** (the flow asks for something the app doesn't allow by design): don't edit the
     flow; script the closest faithful check and say so in the PR / report.
   - **App bug**: leave it failing: that's a finding. Never weaken, skip or delete an assertion to pass.
   - **Flaky** (passes then fails with no change): rerun once to confirm, then make the wait condition
     explicit (wait for the element / response, not a sleep).
   - Never hand off a flow whose last run failed because of the script.
6. Add durable learnings to `NOTES.md` (stable selectors, slow pages, a modal to dismiss), not run results.

**Costly flows** (`paid` / `expensive` tags, long jobs, big uploads): build them cheaply. Every run that
recreates the costly state spends the user's money or time, so:
- **Reuse costly state while fixing later steps.** Once a run has made the costly item (a generated
  deck, an upload, a finished job), give the script an optional build switch, by convention
  `QA_REUSE_<THING>=<id>`: the steps that create the item get `{ skip: … }` (recorded as skipped; the
  flow goes on) and a `setup:` step opens the existing item. Run it with
  `qa-assist run --only <id> --env QA_REUSE_<THING>=<id>`; that run is a "build run (reused state)",
  never frozen and never a QA result. A flow with several costly items: get one right first.
  ```js
  const REUSE = env.get("QA_REUSE_DECK", ""); // build only: an id from an earlier run
  await step("4. Generate the deck", async () => { /* … */ }, { skip: REUSE && `reusing deck ${REUSE}`, expect: "…" });
  if (REUSE) await step("setup: open the reused deck", async () => { await page.goto(env.url(`/deck/${REUSE}`)); });
  ```
- **Cap:** at most 3 runs per paid/expensive flow that recreate the costly state, the final recorded
  run included. Past that, commit and report what's left instead of spending more.
- **Final recorded run:** the full flow from the start, once, with no reuse switch.

### Script template

```js
import { flow, flowOptions, step, expect, env, fixture, upload, artifact, snap, note, skip, api } from "../lib/qa.js";
// Not automated (judged on the screenshots): "the header shows the user's avatar, not initials"

export const options = flowOptions({ timeout: "5m" });
const report = fixture("../fixtures/report.pdf"); // files for upload: top level only

export default flow("User can sign in and sign out", async ({ page }) => {
  if (!env.has("TEST_EMAIL", "TEST_PASSWORD")) skip("TEST_EMAIL / TEST_PASSWORD not set");

  await step("1. Open sign-in", async () => {
    await page.goto(env.url("/login"));
    await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
  }, { expect: "Email and password form, no error banner" });

  await step("2. Sign in", async () => {
    await page.getByLabel("Email").fill(env.require("TEST_EMAIL"));
    await page.getByLabel("Password").fill(env.require("TEST_PASSWORD"));
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(page).toHaveURL(/\/dashboard/, { timeout: 15000 });
  }, { expect: "Dashboard with the user's name in the header, no error toast" });
});
```

Env names (`TEST_EMAIL` above) are examples: use the names from the app's env, as listed in the flow's
`requires`.

Step titles start with the spec step's number (`"1. …"`), or `setup:` / `0.` for helper steps.

Runtime API (`lib/qa.js`, k6 browser underneath; the page API is close to Playwright's):

| Helper | Use |
|---|---|
| `flowOptions({ timeout })` | `export const options`; handles functional vs `--load` mode |
| `flow(title, async ({ page, context, env, api }) => …)` | `export default`; one fresh browser context |
| `step(name, fn, { expect, screenshot, soft, skip })` | runs `fn`, then a masked screenshot written the moment the step ends (`screens/<flow>/NN-<step>.jpg`, `NN-<step>-FAILED.jpg` when it failed; the viewport, as a JPEG) + URL, title, visible text, console errors, failed requests. A throw fails the step and stops the flow (`soft: true` continues, except with `run --fail-fast`). `screenshot: "full"` (the whole page) or `false`. `skip: "<reason>"` records the step as skipped without running `fn` and the flow goes on (a reuse switch); `skip()` inside a step skips the whole flow |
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

## D. Running QA ("run QA", "start QA" once set up, "QA this branch")

Run the built scripts and report, to the end on your own. Don't ask anything: not before the run, not
between flows or steps. **The scripts are frozen for the run:** never write, edit, stamp or rebuild a
script here, never use `--fail-fast` or a reuse switch (`--env QA_REUSE_*`: `qa-assist run` refuses
it without `--only <one id>`), and never rerun a flow to get a pass. Judging adds findings; it
never changes a result.

1. `qa-assist doctor`. Fix setup problems yourself (section A). If something only the user can do is
   missing (a key, a manual sign-in), don't stop: the flows that need it are skipped; say so in the reply.
2. Don't build anything. `qa-assist run` goes ahead with the built (`ok`) flows and skips the rest:
   `missing-script`, `unstamped`, `drift`, `no-spec` as `not built`, `stale` as `spec changed, rebuild`.
   They are listed at the end of the run and the report (`Not built: <ids>. Say "build scripts" to build
   them.`); they don't fail the run (in CI, `--strict` makes them fail the gate). If you want to add a
   new flow they haven't seen, draft it and list it in the report for approval; don't hold the run for
   it. If the user named flows or tags ("QA checkout only"), limit the run with `--only <ids>` /
   `--tag <tag>` (`--only` with one id runs it even when unbuilt: that's for building, section C).
3. **Browser:** `qa-assist run` uses `browser.headed` from `qa.config.json`. Add `--headed` only when the
   user asked to watch this run, `--headless` when they asked not to. If `doctor` warns that headed has
   no display, run with `--headless` and say so in the reply.
4. `qa-assist run` (it prints `run dir: …` first, then one line per finished step). It runs every
   selected flow even when one fails. Long suites: run it in the background; `qa-assist watch latest`
   shows where it is (exit 0 finished, 1 still running), and `qa-assist watch latest --follow` prints
   each step until the run ends. Exit codes: `0` all scripted checks passed (skipped unbuilt flows don't
   count) · `1` a check failed, a flow was stopped, or (`--strict`) a flow isn't built · `2`
   usage/config · `3` the app didn't come up (read `app-start.log` in the run dir; fix the config if
   that's the cause and rerun, else report and stop).
5. **One run is the result.** Diagnose every failed or errored flow from its evidence (the FAILED
   screenshot, the k6 error, the step's notes, `app.log`, the app source), as in section C step 5, but
   don't fix anything: each failure is one of
   - **failed because of the app**: a finding, with the screenshot and error as evidence;
   - **the script's fault** (the app changed, a selector out of date, a wrong assumption): `test-bug`,
     listed as **needs rebuild** in the report, for the next "build scripts";
   - **environment** or **flaky**: say why; don't rerun to turn it green;
   - **skipped for a stated reason**: a missing key, a manual sign-in or 2FA, a paid flow not approved,
     or not built.

   `results.json` → `run.frozen` is `true` when every flow that ran used its built script and none
   changed during the run; `qa-assist report` warns "scripts changed during the run" otherwise. Run QA
   again only after the user asks (e.g. after "build scripts").
6. **Leave things as you found them.** A flow that changes a setting or creates data ends with a step
   that puts it back where the flow allows (switch the language back, delete the record it made). The CLI
   stops an app it started and leaves an app that was already running alone.
7. **Judge** with `<run>/review.md` as your worksheet. For **every step**:
   - open its screenshot with your image-viewing tool (and any extra snaps);
   - compare it with the step's `expect`, the flow's "What good looks like" and "Watch for";
   - also look for what nobody asked about: overlapping or clipped text, broken images, raw keys like
     `undefined`/`{{name}}`/`NaN`, error toasts, empty states that should have data, broken layout,
     wrong language, obviously wrong numbers;
   - read its console errors and failed requests (`results.json` has full details and `text`, the
     page's visible text);
   - **intent review** (every passed flow): walk its step screenshots in order beside the spec steps
     (the table at the top of the flow in `review.md`) and confirm the journey is the one the spec
     describes: the right page, the right data, the choice the spec names, the result it asks for.
     Record `matches_spec` and `spec_reason` for every step. A "no" is a script bug: triage it
     `test-bug` and list the flow as **needs rebuild**; don't fix it during the run.
   If you can't view images, judge from `text` and mark the step `not-viewed`. Say so in the summary.
8. **Triage** every failed step or flow as one category: `product-bug` (the app is wrong; cite the error and
   the relevant `app.log` lines), `test-bug` (the script's assumption is wrong, or it passed without
   doing the spec's journey; say why and list the flow as **needs rebuild**), `environment` (port,
   docker, network, missing key), or `flaky` (the evidence points to timing, not the app; say why).
9. Write `<run>/judgments.json` (format below) and run `qa-assist report <run dir>` until it prints no
   errors. Then fix its warnings: every failed step needs a finding, and every step needs a verdict.
10. Write `<run>/report.md` (template below): the same content in Markdown, short enough for a PR comment.
11. Reply to the user with: the verdict, the gate (`x/y` checks passed), the top 3 findings, flows skipped
    and why, the flows that need a rebuild, choices you made on your own that they should know about (one
    line), and the absolute path of `<run>/report.html`. When flows were skipped as unbuilt, end with the
    line `qa-assist run` printed: `Not built: <ids>. Say "build scripts" to build them.` Nothing else, and
    no closing question.

Re-judge an existing run (e.g. after the user disputes a finding) by editing its `judgments.json` and
running `qa-assist report <run dir>`; no need to rerun the flows.

### judgments.json

```json
{
  "judgedBy": "claude-code",
  "verdict": "fail",
  "summary": "2-4 plain sentences: what works, what's broken, what's new since the last run.",
  "steps": [
    { "flow": "checkout", "step": 1, "verdict": "ok", "note": "Product page as expected", "matches_spec": "yes", "spec_reason": "The first product on /shop is open, as spec step 1 says" },
    { "flow": "checkout", "step": 3, "verdict": "issue", "note": "Card label overlaps the input", "matches_spec": "yes", "spec_reason": "Guest checkout with the test card" },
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
      "evidence": ["screens/checkout/04-pay-FAILED.jpg"],
      "detail": "Assertion: expected Pay to be enabled after 10 s. Console: Cannot read properties of undefined (reading 'zip'). POST /api/cart/validate → 422."
    }
  ]
}
```

- `verdict`: `pass` · `pass-with-issues` (only minor/major findings, gate green) · `fail` (any blocker,
  or the gate failed because of the product) · `inconclusive` (the gate failed only because of test bugs,
  environment or flakiness).
- step `verdict`: `ok` · `issue` (works, but something's wrong on screen) · `fail` · `not-viewed`.
- step `matches_spec`: `"yes"` · `"no"`, with `spec_reason`: one line on what the screenshot shows against
  the spec step. Required for every step of a passed flow. `qa-assist report` refuses `pass` /
  `pass-with-issues` when any step is `"no"` or a passed flow's step has none.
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

## Needs rebuild
- <flow>: <why the script, not the app, is wrong>

## Not tested / caveats
- <flows skipped and why, steps not viewed, flaky>

Full report: <run dir>/report.html

Not built: <ids>. Say "build scripts" to build them.   ← only when the run skipped unbuilt flows
```
