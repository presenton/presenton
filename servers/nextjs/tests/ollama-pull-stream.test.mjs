import assert from "node:assert/strict";
import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { pathToFileURL } from "node:url";

import { build } from "esbuild";

const INTERRUPTED = "Model download was interrupted before it finished";

let providerUtils;
let temporaryDirectory;

test.before(async () => {
  temporaryDirectory = await mkdtemp(
    path.join(tmpdir(), "presenton-ollama-pull-"),
  );
  const entryFile = path.join(temporaryDirectory, "entry.ts");
  const outputFile = path.join(temporaryDirectory, "bundle.mjs");
  await writeFile(
    entryFile,
    `export { pullOllamaModel } from ${JSON.stringify(path.resolve("utils/providerUtils.ts"))};`,
  );
  await build({
    entryPoints: [entryFile],
    outfile: outputFile,
    bundle: true,
    platform: "node",
    format: "esm",
    tsconfig: path.resolve("tsconfig.json"),
    logLevel: "silent",
  });
  providerUtils = await import(
    `${pathToFileURL(outputFile).href}?cache=${Date.now()}`
  );
});

test.after(async () => {
  if (temporaryDirectory) {
    await rm(temporaryDirectory, { recursive: true, force: true });
  }
});

const frame = (event, data) =>
  `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`;

const progressFrame = frame("progress", {
  type: "progress",
  status: "pulling",
  progress: 40,
  completed: 40,
  total: 100,
});

// Serves the given SSE chunks over a 200 response, then ends the stream cleanly.
async function pullWithChunks(chunks, signal) {
  const oldFetch = globalThis.fetch;
  const encoder = new TextEncoder();
  globalThis.fetch = async () =>
    new Response(
      new ReadableStream({
        start(controller) {
          for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
          controller.close();
        },
      }),
      { status: 200, headers: { "Content-Type": "text/event-stream" } },
    );
  const events = [];
  try {
    await providerUtils.pullOllamaModel(
      "llama3.2:3b",
      "http://localhost:11434",
      (event) => events.push(event),
      signal,
    );
  } finally {
    globalThis.fetch = oldFetch;
  }
  return events;
}

const errors = (events) => events.filter((event) => event.type === "error");

test("a stream that ends after progress without a terminal event reports one error", async () => {
  const events = await pullWithChunks([progressFrame]);
  assert.equal(events[0].type, "progress");
  assert.deepEqual(errors(events), [{ type: "error", detail: INTERRUPTED }]);
  assert.equal(events.at(-1).type, "error");
});

test("an empty stream reports one error", async () => {
  const events = await pullWithChunks([]);
  assert.deepEqual(events, [{ type: "error", detail: INTERRUPTED }]);
});

test("an explicit complete event reports no error", async () => {
  const events = await pullWithChunks([
    progressFrame,
    frame("complete", { type: "complete", status: "success" }),
  ]);
  assert.deepEqual(
    events.map((event) => event.type),
    ["progress", "complete"],
  );
});

test("a final complete event without a trailing newline still counts", async () => {
  const events = await pullWithChunks([
    progressFrame,
    `event: complete\ndata: ${JSON.stringify({ type: "complete" })}`,
  ]);
  assert.deepEqual(
    events.map((event) => event.type),
    ["progress", "complete"],
  );
});

test("an explicit error event reports exactly one error", async () => {
  const events = await pullWithChunks([
    progressFrame,
    frame("error", { type: "error", detail: "model not found" }),
  ]);
  assert.deepEqual(errors(events), [
    { type: "error", detail: "model not found" },
  ]);
});

test("a cancelled pull whose stream ends reports no error", async () => {
  const controller = new AbortController();
  controller.abort();
  const events = await pullWithChunks([progressFrame], controller.signal);
  assert.deepEqual(errors(events), []);
});

test("a pull cancelled mid-stream rejects without reporting an error", async () => {
  const oldFetch = globalThis.fetch;
  const controller = new AbortController();
  const encoder = new TextEncoder();
  globalThis.fetch = async (_url, init) =>
    new Response(
      new ReadableStream({
        start(streamController) {
          streamController.enqueue(encoder.encode(progressFrame));
          init.signal.addEventListener("abort", () =>
            streamController.error(init.signal.reason),
          );
        },
      }),
      { status: 200 },
    );
  const events = [];
  try {
    const pull = providerUtils.pullOllamaModel(
      "llama3.2:3b",
      "http://localhost:11434",
      (event) => {
        events.push(event);
        if (event.type === "progress") controller.abort();
      },
      controller.signal,
    );
    await assert.rejects(pull, { name: "AbortError" });
  } finally {
    globalThis.fetch = oldFetch;
  }
  assert.deepEqual(errors(events), []);
});
