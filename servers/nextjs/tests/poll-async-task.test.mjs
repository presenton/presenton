import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";

import { build } from "esbuild";

let poll;
let temporaryDirectory;

test.before(async () => {
  temporaryDirectory = await mkdtemp(
    path.join(tmpdir(), "presenton-poll-async-task-"),
  );
  const outputFile = path.join(temporaryDirectory, "poll-async-task.mjs");

  await build({
    entryPoints: [path.resolve("utils/pollAsyncTask.ts")],
    outfile: outputFile,
    bundle: true,
    platform: "node",
    format: "esm",
    tsconfig: path.resolve("tsconfig.json"),
    logLevel: "silent",
  });

  poll = await import(`${pathToFileURL(outputFile).href}?cache=${Date.now()}`);
});

test.after(async () => {
  if (temporaryDirectory) {
    await rm(temporaryDirectory, { recursive: true, force: true });
  }
});

const PREVIEW_DATA = {
  slide_image_urls: ["/app_data/images/1.png", "/app_data/images/2.png"],
  pptx_url: "/app_data/uploads/deck.pptx",
  modified_pptx_url: "/app_data/uploads/deck-modified.pptx",
  fonts: { Inter: "/app_data/fonts/inter.ttf" },
};

function task(status, extra = {}) {
  return {
    id: "task-1",
    type: "template.preview",
    status,
    message: null,
    data: null,
    error: null,
    ...extra,
  };
}

/** Returns a getTask stub that replays the given results (tasks or errors) in order. */
function scripted(results) {
  const calls = [];
  const getTask = async (taskId, signal) => {
    calls.push({ taskId, signal });
    const next = results[Math.min(calls.length - 1, results.length - 1)];
    if (next instanceof Error) throw next;
    return typeof next === "function" ? next() : next;
  };
  return { getTask, calls };
}

function instantSleep(delays) {
  return async (ms) => {
    delays.push(ms);
  };
}

test("resolves with the completed task after pending polls", async () => {
  const delays = [];
  const updates = [];
  const { getTask, calls } = scripted([
    task("pending", { message: "Queued" }),
    task("pending", { message: "Rendering slide previews" }),
    task("pending", { message: "Rendering slide previews" }),
    task("completed", { message: "Completed", data: PREVIEW_DATA }),
  ]);

  const result = await poll.pollAsyncTask("task-1", {
    getTask,
    sleep: instantSleep(delays),
    onUpdate: (update) => updates.push(update.status),
  });

  assert.deepEqual(result.data, PREVIEW_DATA);
  assert.equal(calls.length, 4);
  assert.ok(calls.every((call) => call.taskId === "task-1"));
  assert.deepEqual(delays, [2000, 2000, 2000, 2000]);
  assert.deepEqual(updates, ["pending", "pending", "pending", "completed"]);
});

test("error status throws the backend detail", async () => {
  const { getTask, calls } = scripted([
    task("pending"),
    task("error", {
      message: "Slide preview failed",
      error: { status_code: 400, detail: "The PPTX file could not be opened." },
    }),
  ]);

  await assert.rejects(
    poll.pollAsyncTask("task-1", { getTask, sleep: instantSleep([]) }),
    (error) => {
      assert.equal(error.name, "AsyncTaskFailedError");
      assert.equal(error.message, "The PPTX file could not be opened.");
      assert.equal(error.status, 400);
      return true;
    },
  );
  assert.equal(calls.length, 2);
});

test("error status without a detail falls back to the task message", async () => {
  const { getTask } = scripted([
    task("error", { message: "Slide preview failed", error: null }),
  ]);

  await assert.rejects(
    poll.pollAsyncTask("task-1", { getTask, sleep: instantSleep([]) }),
    { name: "AsyncTaskFailedError", message: "Slide preview failed" },
  );
});

test("a transient poll failure is retried", async () => {
  const { getTask, calls } = scripted([
    task("pending"),
    new Error("Could not reach Presenton."),
    new Error("Bad gateway"),
    task("completed", { data: PREVIEW_DATA }),
  ]);

  const result = await poll.pollAsyncTask("task-1", {
    getTask,
    sleep: instantSleep([]),
  });

  assert.equal(result.status, "completed");
  assert.equal(calls.length, 4);
});

test("gives up after the retry budget is spent", async () => {
  const failure = new Error("Server unavailable");
  const { getTask, calls } = scripted([failure]);

  await assert.rejects(
    poll.pollAsyncTask("task-1", {
      getTask,
      sleep: instantSleep([]),
      maxRetries: 2,
    }),
    (error) => error === failure,
  );
  assert.equal(calls.length, 3);
});

test("a non-retryable poll failure fails immediately", async () => {
  const notFound = Object.assign(new Error("Not found"), { status: 404 });
  const { getTask, calls } = scripted([notFound]);

  await assert.rejects(
    poll.pollAsyncTask("task-1", {
      getTask,
      sleep: instantSleep([]),
      isRetryableError: (error) => error.status !== 404,
    }),
    (error) => error === notFound,
  );
  assert.equal(calls.length, 1);
});

test("abort stops polling", async () => {
  const controller = new AbortController();
  let polls = 0;
  const getTask = async () => {
    polls += 1;
    if (polls === 2) controller.abort();
    return task("pending");
  };

  await assert.rejects(
    poll.pollAsyncTask("task-1", {
      getTask,
      sleep: instantSleep([]),
      signal: controller.signal,
    }),
    { name: "AbortError" },
  );
  assert.equal(polls, 2);
});

test("abort during the real sleep stops polling without another request", async () => {
  const controller = new AbortController();
  let polls = 0;
  const pending = poll.pollAsyncTask("task-1", {
    getTask: async () => {
      polls += 1;
      return task("pending");
    },
    signal: controller.signal,
    intervalMs: 60_000,
  });
  setTimeout(() => controller.abort(), 10);

  await assert.rejects(pending, { name: "AbortError" });
  assert.equal(polls, 0);
});

test("times out after the overall cap", async () => {
  let clock = 0;
  const { getTask, calls } = scripted([task("pending")]);

  await assert.rejects(
    poll.pollAsyncTask("task-1", {
      getTask,
      now: () => clock,
      sleep: async (ms) => {
        clock += ms;
      },
      intervalMs: 2000,
      timeoutMs: 10_000,
      timeoutMessage: "Took too long",
    }),
    { name: "AsyncTaskTimeoutError", message: "Took too long" },
  );
  assert.equal(calls.length, 5);
});

test("defaults poll every 2s with a 15 minute cap", () => {
  assert.equal(poll.DEFAULT_POLL_INTERVAL_MS, 2000);
  assert.equal(poll.DEFAULT_POLL_TIMEOUT_MS, 15 * 60 * 1000);
});
