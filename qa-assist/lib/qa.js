// qa-assist k6 runtime. Copied into <repo>/qa-assist/lib/qa.js by `qa-assist init`; refresh with
// `qa-assist update`. Runs inside k6 (not Node): no npm imports, only k6 modules.
//
//   import { flow, flowOptions, step, expect, fixture, upload, artifact, env } from "../lib/qa.js";
//   export const options = flowOptions({ timeout: "5m" });
//   export default flow("login", async ({ page }) => {
//     await step("open login", async () => { await page.goto(env.url("/login")); },
//       { expect: "Email + password form, no error banner" });
//   });
//
// Each step: runs, then takes a masked screenshot (viewport JPEG, written at once as
// screens/<flow>/NN-<step>.jpg or NN-<step>-FAILED.jpg) and records URL, title, visible text,
// console errors, failed requests and timing. Everything is emitted as `QA_EVENT {json}` log lines
// (step-start when a step begins, step when it ends), which the qa-assist runner shows live and
// turns into results.json. The runner, not this file, decides pass/fail.
import { browser } from "k6/browser";
import { check } from "k6";
import encoding from "k6/encoding";
import exec from "k6/execution";
import http from "k6/http";

export const VERSION = "0.3.0";

const E = __ENV;
const RUN_DIR = E.QA_RUN_DIR || ".";
const FLOW_ID = E.QA_FLOW_ID || "flow";
const MODE = E.QA_MODE === "load" ? "load" : "functional";
const FAIL_FAST = E.QA_FAIL_FAST === "1"; // run --fail-fast: a failed soft step ends the flow too
const TEXT_LIMIT = Number(E.QA_TEXT_LIMIT || 2000);
const SECRET_WORDS = ["key", "token", "secret", "password", "passwd", "credential"];
const SECRET_ATTRS = ["name", "id", "placeholder", "aria-label", "autocomplete"];
const MASK_SELECTOR = [
  "input[type=password]",
  "[data-qa-mask]",
  ...SECRET_ATTRS.flatMap((a) => SECRET_WORDS.map((w) => `input[${a}*="${w}" i]`)),
  ...(E.QA_MASK_SELECTORS ? E.QA_MASK_SELECTORS.split("||") : []),
].join(", ");

// ---------------------------------------------------------------- env

/** Environment helpers. Values come from qa-assist/.env.qa (loaded by the runner) and the shell. */
export const env = {
  baseUrl: (E.QA_BASE_URL || "http://localhost:3000").replace(/\/$/, ""),
  mode: MODE,
  /** Absolute URL for a path on the app under test. */
  url(path = "/") {
    return /^https?:/.test(path) ? path : `${this.baseUrl}${path.startsWith("/") ? "" : "/"}${path}`;
  },
  /** Value of an env var, or `fallback`. */
  get(name, fallback = undefined) {
    return E[name] !== undefined && E[name] !== "" ? E[name] : fallback;
  },
  /** Value of an env var; throws (failing the step) when missing. */
  require(name) {
    const v = E[name];
    if (v === undefined || v === "") throw new QaSkip(`${name} is not set in qa-assist/.env.qa`);
    return v;
  },
  has(...names) {
    return names.every((n) => E[n] !== undefined && E[n] !== "");
  },
};

// ---------------------------------------------------------------- events

let seq = 0;
function emit(type, data) {
  if (MODE === "load" && !(type === "flow-end" || data.status === "failed")) return;
  if (MODE === "load" && exec.vu.idInTest !== 1 && type !== "flow-end") return;
  console.log(
    "QA_EVENT " +
      JSON.stringify({ type, flow: FLOW_ID, seq: seq++, vu: exec.vu.idInTest, iter: exec.vu.iterationInScenario, t: Date.now(), ...data }),
  );
}

/** Thrown to skip the rest of a flow with a reason (missing key, feature off). Not a failure. */
export class QaSkip extends Error {
  constructor(reason) {
    super(reason);
    this.name = "QaSkip";
  }
}
/** Skip the rest of this flow: `skip("needs STRIPE_SECRET_KEY")`. */
export function skip(reason) {
  throw new QaSkip(reason);
}

// ---------------------------------------------------------------- options

/**
 * k6 options for a flow script. Functional mode: one VU, one iteration. Load mode (runner --load):
 * QA_VUS virtual users for QA_DURATION, with Web Vitals thresholds from QA_LCP_MS etc.
 */
// timeout: the script's own value, else the flow's `timeout:` front matter / qa.config.json flowTimeout.
export function flowOptions({ timeout = E.QA_FLOW_TIMEOUT || "10m", thresholds = {} } = {}) {
  const browserOpts = { type: "chromium" };
  const base = {
    // The runner reads results from events; k6's own summary is exported for load numbers.
    summaryTrendStats: ["avg", "min", "med", "max", "p(75)", "p(90)", "p(95)"],
  };
  if (MODE === "load") {
    return {
      ...base,
      scenarios: {
        ui: {
          executor: "constant-vus",
          vus: Number(E.QA_VUS || 5),
          duration: E.QA_DURATION || "1m",
          options: { browser: browserOpts },
        },
      },
      thresholds: {
        checks: ["rate>0.95"],
        browser_web_vital_lcp: [`p(75)<${E.QA_LCP_MS || 2500}`],
        browser_web_vital_cls: [`p(75)<${E.QA_CLS || 0.1}`],
        ...thresholds,
      },
    };
  }
  return {
    ...base,
    scenarios: {
      ui: { executor: "shared-iterations", vus: 1, iterations: 1, maxDuration: timeout, options: { browser: browserOpts } },
    },
    thresholds,
  };
}

// ---------------------------------------------------------------- flow + step

let current = null; // { page, context, stepIndex, collectors, aborted }

/**
 * Wrap a flow body. `fn` receives { page, context, env, api }. One browser context per iteration.
 * Use as `export default flow("Title", async ({ page }) => { ... }, { viewport: { width, height } })`.
 */
export function flow(title, fn, { viewport } = {}) {
  return async function () {
    const vp = viewport || { width: Number(E.QA_VIEWPORT_WIDTH || 1366), height: Number(E.QA_VIEWPORT_HEIGHT || 900) };
    const context = await browser.newContext({ viewport: vp, ignoreHTTPSErrors: true });
    await context.addInitScript(
      `window.addEventListener("error",e=>console.error("[pageerror] "+(e.message||e)));` +
        `window.addEventListener("unhandledrejection",e=>console.error("[unhandledrejection] "+((e.reason&&e.reason.message)||e.reason)));`,
    );
    const page = await context.newPage();
    const state = { page, context, stepIndex: 0, console: [], failed: [], aborted: false };
    current = state;
    page.on("console", (m) => {
      const type = m.type();
      if (type === "error" || type === "warning" || type === "assert")
        state.console.push({ type, text: String(m.text()).slice(0, 500) });
    });
    page.on("response", (r) => {
      const s = r.status();
      if (s >= 400) state.failed.push({ status: s, method: safe(() => r.request().method()), url: r.url().slice(0, 300) });
    });
    try {
      page.on("requestfailed", (r) => state.failed.push({ status: 0, method: safe(() => r.method()), url: r.url().slice(0, 300), error: safe(() => r.failure()?.errorText) }));
    } catch (_) {
      /* older k6 */
    }

    const started = Date.now();
    emit("flow-start", { title, baseUrl: env.baseUrl, viewport: vp, runtime: VERSION });
    let status = "passed";
    let error;
    try {
      await fn({ page, context, env, api });
    } catch (e) {
      if (e instanceof QaSkip || e?.name === "QaSkip") {
        status = "skipped";
        error = e.message;
      } else if (e?.name === "QaStepFailed") {
        status = "failed";
        error = e.message;
      } else {
        status = "failed";
        error = errText(e);
        await shot(state, "flow-error", { full: true, png: true }).catch(() => {});
      }
    } finally {
      emit("flow-end", { title, status, error, ms: Date.now() - started });
      check(null, { [`flow ${FLOW_ID}`]: () => status !== "failed" });
      current = null;
      await page.close().catch(() => {});
      await context.close().catch(() => {});
    }
  };
}

class QaStepFailed extends Error {
  constructor(msg) {
    super(msg);
    this.name = "QaStepFailed";
  }
}

/**
 * One user-visible action. Options:
 *   expect      what the screen should show afterwards, in plain words. The agent judges the
 *               screenshot against it; scripted assertions inside `fn` are what pass/fail the step.
 *   screenshot  true (default: the viewport) | false | "full" (the whole page)
 *   soft        true: a failure is recorded but the flow continues (not with run --fail-fast)
 *   skip        a reason: the step is recorded as skipped and `fn` doesn't run; the flow goes on.
 *               For a build-only reuse switch: `QA_REUSE_<THING>=<id>` (`qa-assist run --only <id>
 *               --env QA_REUSE_DECK=<id>`) skips the steps that create the costly item, e.g.
 *               `{ skip: REUSE && "reusing deck " + REUSE }`, and a `setup:` step opens it instead.
 *               (`skip()` inside a step skips the whole flow: that's for a missing key or feature.)
 */
export async function step(name, fn, opts = {}) {
  const s = current;
  if (!s) throw new Error("step() called outside flow()");
  const index = ++s.stepIndex;
  s.console = [];
  s.failed = [];
  emit("step-start", { index, name, expect: opts.expect });
  if (opts.skip) {
    emit("step", { index, name, status: "skipped", error: String(opts.skip), ms: 0, expect: opts.expect });
    return;
  }
  const started = Date.now();
  let status = "passed";
  let error;
  try {
    await fn(s.page);
  } catch (e) {
    if (e instanceof QaSkip || e?.name === "QaSkip") {
      emit("step", { index, name, status: "skipped", error: e.message, ms: Date.now() - started, expect: opts.expect });
      throw e;
    }
    status = "failed";
    error = errText(e);
  }
  const ms = Date.now() - started;
  // Let late console errors / responses arrive before collecting.
  await sleepMs(150);
  let screenshot;
  if (opts.screenshot !== false && MODE === "functional") {
    screenshot = await shot(s, `${pad(index)}-${slug(name)}${status === "failed" ? "-FAILED" : ""}`, { full: opts.screenshot === "full" }).catch(
      (e) => (console.warn(`screenshot failed: ${errText(e)}`), undefined),
    );
  }
  const page = await pageInfo(s.page);
  emit("step", {
    index,
    name,
    status,
    error,
    ms,
    expect: opts.expect,
    screenshot,
    ...page,
    console: s.console.slice(0, 30),
    failedRequests: s.failed.slice(0, 30),
  });
  check(null, { [`step ${FLOW_ID} #${index} ${name}`]: () => status === "passed" });
  if (status === "failed" && (!opts.soft || FAIL_FAST)) throw new QaStepFailed(`step ${index} "${name}": ${error}`);
}

/** Extra evidence screenshot inside a step (e.g. a modal mid-way). Returns the run-dir-relative path. */
export async function snap(label) {
  const s = current;
  if (!s || MODE !== "functional") return undefined;
  const path = await shot(s, `${pad(s.stepIndex)}-${slug(label)}`);
  emit("snap", { index: s.stepIndex, label, screenshot: path });
  return path;
}

/** Free-form note for the agent (e.g. "deck id 42"). */
export function note(text, data) {
  emit("note", { index: current?.stepIndex ?? 0, text: String(text), data });
}

// ---------------------------------------------------------------- expect (polling)

/**
 * Small polling assertion helper (k6 has no auto-retrying expect).
 *   await expect(page.getByText("Saved")).toBeVisible();
 *   await expect(page).toHaveURL(/\/dashboard/);
 *   await expect(page.locator("li")).toHaveCount(3, { atLeast: true });
 *   expect(value).toBe(3)            // plain values: synchronous
 */
export function expect(target, message) {
  const isPage = target && typeof target.goto === "function";
  const isLocator = target && !isPage && typeof target.waitFor === "function";
  const label = message ? `${message}: ` : "";
  const fail = (m) => {
    throw new Error(label + m);
  };

  async function poll(get, ok, describe, timeout = Number(E.QA_EXPECT_TIMEOUT || 10000)) {
    const end = Date.now() + timeout;
    let last;
    for (;;) {
      try {
        last = await get();
        if (ok(last)) return last;
      } catch (e) {
        last = `error: ${errText(e)}`;
      }
      if (Date.now() > end) fail(`${describe} (last: ${JSON.stringify(last)?.slice(0, 200)}) after ${timeout}ms`);
      await sleepMs(200);
    }
  }
  const match = (actual, expected) =>
    expected instanceof RegExp ? expected.test(actual ?? "") : String(actual ?? "").includes(String(expected));

  if (isPage) {
    return {
      toHaveURL: (re, o = {}) => poll(() => target.url(), (u) => (re instanceof RegExp ? re.test(u) : u === re), `expected URL ${re}`, o.timeout),
      toHaveTitle: (re, o = {}) => poll(() => target.title(), (t) => match(t, re), `expected title ${re}`, o.timeout),
      not: {
        toHaveURL: (re, o = {}) => poll(() => target.url(), (u) => !(re instanceof RegExp ? re.test(u) : u === re), `expected URL not ${re}`, o.timeout),
      },
    };
  }
  if (isLocator) {
    return {
      toBeVisible: (o = {}) => poll(() => target.first().isVisible(), (v) => v === true, "expected element to be visible", o.timeout),
      toBeHidden: (o = {}) => poll(() => target.first().isVisible(), (v) => v === false, "expected element to be hidden", o.timeout),
      toHaveText: (t, o = {}) =>
        poll(() => target.first().innerText(), (v) => (t instanceof RegExp ? t.test(v) : String(v).trim() === String(t)), `expected text ${t}`, o.timeout),
      toContainText: (t, o = {}) => poll(() => target.first().innerText(), (v) => match(v, t), `expected text containing ${t}`, o.timeout),
      toHaveValue: (t, o = {}) => poll(() => target.first().inputValue(), (v) => (t instanceof RegExp ? t.test(v) : v === String(t)), `expected value ${t}`, o.timeout),
      toHaveCount: (n, o = {}) =>
        poll(() => target.count(), (c) => (o.atLeast ? c >= n : c === n), `expected ${o.atLeast ? "at least " : ""}${n} elements`, o.timeout),
      toBeEnabled: (o = {}) => poll(() => target.first().isEnabled(), (v) => v === true, "expected element to be enabled", o.timeout),
      toBeDisabled: (o = {}) => poll(() => target.first().isDisabled(), (v) => v === true, "expected element to be disabled", o.timeout),
      not: {
        toBeVisible: (o = {}) => poll(() => target.first().isVisible(), (v) => v === false, "expected element not visible", o.timeout),
        toContainText: (t, o = {}) => poll(() => target.first().innerText(), (v) => !match(v, t), `expected text not containing ${t}`, o.timeout),
      },
    };
  }
  const val = target;
  return {
    toBe: (x) => (Object.is(val, x) ? true : fail(`expected ${JSON.stringify(val)} to be ${JSON.stringify(x)}`)),
    toEqual: (x) => (JSON.stringify(val) === JSON.stringify(x) ? true : fail(`expected ${JSON.stringify(val)} to equal ${JSON.stringify(x)}`)),
    toBeTruthy: () => (val ? true : fail(`expected truthy, got ${JSON.stringify(val)}`)),
    toContain: (x) => (val != null && val.includes(x) ? true : fail(`expected ${JSON.stringify(val)?.slice(0, 200)} to contain ${JSON.stringify(x)}`)),
    toMatch: (re) => (re.test(String(val)) ? true : fail(`expected ${JSON.stringify(val)?.slice(0, 200)} to match ${re}`)),
    toBeGreaterThan: (n) => (val > n ? true : fail(`expected ${val} > ${n}`)),
    toBeGreaterThanOrEqual: (n) => (val >= n ? true : fail(`expected ${val} >= ${n}`)),
    toBeLessThan: (n) => (val < n ? true : fail(`expected ${val} < ${n}`)),
  };
}

// ---------------------------------------------------------------- files

/**
 * Load a file for upload. MUST be called at the top level of the script (k6 only reads files in
 * the init stage). Path is relative to the script file, e.g. fixture("../fixtures/report.pdf").
 */
export function fixture(path, mimeType) {
  // eslint-disable-next-line no-undef
  const bytes = open(path, "b");
  const name = path.split("/").pop();
  return { name, mimeType: mimeType || guessMime(name), buffer: encoding.b64encode(bytes) };
}

/** Put fixture(s) into a file input. `target` is a CSS selector or a locator for the <input type=file>. */
export async function upload(page, target, files) {
  const sel = typeof target === "string" ? target : null;
  const handle = sel ? await page.waitForSelector(sel, { state: "attached" }) : await target.elementHandle?.();
  if (!handle) throw new Error("upload(): pass a CSS selector for the <input type=file>");
  const list = Array.isArray(files) ? files : [files];
  await handle.setInputFiles(list.length === 1 ? list[0] : list);
}

/**
 * Ask the runner to download a file the app produced (PDF export, CSV...) into
 * <run dir>/artifacts/<flow>/<name> after the flow, using the browser's cookies. k6 can't write
 * files itself. Cookies are used for the download and then dropped; they are never saved.
 */
export async function artifact(name, urlOrPath, { method = "GET", headers = {}, body } = {}) {
  const s = current;
  const cookies = s ? await s.context.cookies().catch(() => []) : [];
  const cookie = cookies.map((c) => `${c.name}=${c.value}`).join("; ");
  emit("artifact", {
    index: s?.stepIndex ?? 0,
    name: slugFile(name),
    url: env.url(urlOrPath),
    method,
    body,
    __secretHeaders: { ...headers, ...(cookie ? { Cookie: cookie } : {}) },
  });
}

// ---------------------------------------------------------------- api

/** k6/http helpers that reuse the browser's session cookies. */
export const api = {
  async headers(extra = {}) {
    const cookies = current ? await current.context.cookies().catch(() => []) : [];
    const cookie = cookies.map((c) => `${c.name}=${c.value}`).join("; ");
    return { ...(cookie ? { Cookie: cookie } : {}), ...extra };
  },
  async get(path, params = {}) {
    return http.get(env.url(path), { ...params, headers: await this.headers(params.headers) });
  },
  async post(path, body, params = {}) {
    const json = body !== undefined && typeof body !== "string";
    return http.post(env.url(path), json ? JSON.stringify(body) : body, {
      ...params,
      headers: await this.headers({ ...(json ? { "Content-Type": "application/json" } : {}), ...params.headers }),
    });
  },
  async json(path, params = {}) {
    const r = await this.get(path, params);
    if (r.status >= 400) throw new Error(`GET ${path} -> HTTP ${r.status}`);
    return r.json();
  },
};

// ---------------------------------------------------------------- internals

// Step screenshots are cheap by default (viewport, JPEG) so watching a run sees each one at once.
async function shot(state, name, { full = false, png = false } = {}) {
  const rel = `screens/${FLOW_ID}/${name}.${png ? "png" : "jpg"}`;
  const masked = await state.page
    .evaluate((sel) => {
      const els = Array.from(document.querySelectorAll(sel));
      for (const lbl of Array.from(document.querySelectorAll("label"))) {
        if (/key|token|secret|password/i.test(lbl.textContent || "") && lbl.control) els.push(lbl.control);
      }
      let n = 0;
      for (const el of els) {
        const r = el.getBoundingClientRect();
        if (!r.width || !r.height) continue;
        const d = document.createElement("div");
        d.setAttribute("data-qa-overlay", "");
        d.style.cssText = `position:absolute;left:${r.left + scrollX}px;top:${r.top + scrollY}px;width:${r.width}px;height:${r.height}px;background:#111;z-index:2147483647;pointer-events:none`;
        document.body.appendChild(d);
        n++;
      }
      return n;
    }, MASK_SELECTOR)
    .catch(() => 0);
  try {
    await state.page.screenshot({ path: `${RUN_DIR}/${rel}`, fullPage: full, ...(png ? { type: "png" } : { type: "jpeg", quality: 80 }) });
  } finally {
    if (masked) await state.page.evaluate(() => document.querySelectorAll("[data-qa-overlay]").forEach((d) => d.remove())).catch(() => {});
  }
  return rel;
}

async function pageInfo(page) {
  const out = {};
  out.url = safe(() => page.url());
  out.title = await page.title().catch(() => undefined);
  if (MODE === "functional") {
    out.text = await page
      .evaluate(
        (args) => {
          const [limit, sel] = args;
          const clone = document.body ? document.body.innerText : "";
          let t = clone.replace(/\n{3,}/g, "\n\n").trim();
          // Never ship values typed into secret fields.
          for (const el of Array.from(document.querySelectorAll(sel))) if (el.value) t = t.split(el.value).join("[MASKED]");
          return t.slice(0, limit);
        },
        [TEXT_LIMIT, MASK_SELECTOR],
      )
      .catch(() => undefined);
  }
  return out;
}

function safe(f) {
  try {
    return f();
  } catch (_) {
    return undefined;
  }
}
function errText(e) {
  return String(e?.message ?? e).split("\n").slice(0, 6).join("\n").slice(0, 1200);
}
function sleepMs(ms) {
  return new Promise((r) => setTimeout(r, ms));
}
function pad(n) {
  return String(n).padStart(2, "0");
}
export function slug(s) {
  return (
    String(s)
      .toLowerCase()
      .normalize("NFKD")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 60) || "x"
  );
}
function slugFile(s) {
  return String(s).replace(/[^A-Za-z0-9._-]+/g, "-").slice(0, 100) || "file";
}
function guessMime(name) {
  const ext = (name.split(".").pop() || "").toLowerCase();
  return (
    {
      pdf: "application/pdf",
      png: "image/png",
      jpg: "image/jpeg",
      jpeg: "image/jpeg",
      gif: "image/gif",
      svg: "image/svg+xml",
      txt: "text/plain",
      csv: "text/csv",
      json: "application/json",
      docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
      pptx: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    }[ext] || "application/octet-stream"
  );
}
