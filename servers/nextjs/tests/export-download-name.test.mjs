import assert from "node:assert/strict";
import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import test from "node:test";
import { build } from "esbuild";

const require = createRequire(import.meta.url);
const { NextRequest } = require("next/server");
const originalFetch = globalThis.fetch;
const savedEnv = { ...process.env };
// Name the export runtime gives a Chinese-titled deck: ASCII-only slug + uuid.
const STORED_NAME = "-_f19ce633-bcfd-42e3-93f2-8e53f580d83d.pptx";
const STORED_RELATIVE = `users/user-1/${STORED_NAME}`;
let route, directory;

test.before(async () => {
  directory = await fs.mkdtemp(path.join(os.tmpdir(), "presenton-export-download-"));
  const output = path.join(directory, "route.cjs");
  await build({
    entryPoints: [path.resolve("app/api/export-presentation/file/route.ts")],
    outfile: output,
    bundle: true,
    platform: "node",
    format: "cjs",
    tsconfig: path.resolve("tsconfig.json"),
    logLevel: "silent",
    plugins: [{
      name: "next-runtime",
      setup(builder) {
        builder.onResolve({ filter: /^next\/server$/ }, () => ({ path: require.resolve("next/server"), external: true }));
      },
    }],
  });
  route = require(output);
  process.env.APP_DATA_DIRECTORY = path.join(directory, "app_data");
  const ownerDirectory = path.join(process.env.APP_DATA_DIRECTORY, "exports", "users", "user-1");
  await fs.mkdir(ownerDirectory, { recursive: true });
  await fs.writeFile(path.join(ownerDirectory, STORED_NAME), "pptx-bytes");
});

test.beforeEach(() => {
  globalThis.fetch = async () => ({
    ok: true,
    json: async () => ({ configured: true, authenticated: true, username: "admin", user_id: "user-1", role: "admin" }),
  });
});

test.after(async () => {
  globalThis.fetch = originalFetch;
  for (const key of Object.keys(process.env)) if (!(key in savedEnv)) delete process.env[key];
  Object.assign(process.env, savedEnv);
  await fs.rm(directory, { recursive: true, force: true });
});

const request = (params) =>
  new NextRequest(`http://localhost:3000/api/export-presentation/file?${new URLSearchParams(params)}`);
const dispositionOf = (response) => response.headers.get("content-disposition") ?? "";

test("saves the export under the title-based name instead of the stored slug", async () => {
  const response = await route.GET(request({ name: STORED_RELATIVE, download: "季度报告-Q1.pptx" }));
  assert.equal(response.status, 200);
  assert.equal(await response.text(), "pptx-bytes");
  assert.match(
    dispositionOf(response),
    /filename\*=UTF-8''%E5%AD%A3%E5%BA%A6%E6%8A%A5%E5%91%8A-Q1\.pptx/,
  );
});

test("keeps ASCII titles byte-identical to the stored export", async () => {
  const response = await route.GET(request({ name: STORED_RELATIVE, download: "Presenton-Demo.pptx" }));
  assert.equal(response.status, 200);
  assert.match(dispositionOf(response), /filename\*=UTF-8''Presenton-Demo\.pptx/);
});

test("falls back to the stored name when the download name is unusable", async () => {
  const unusable = [
    undefined,
    "",
    "   ",
    "../escape.pptx",
    "nested/name.pptx",
    "back\\slash.pptx",
    "line\r\nbreak.pptx",
    "notes.txt",
    `${"a".repeat(121)}.pptx`,
    "..",
  ];
  for (const download of unusable) {
    const params = { name: STORED_RELATIVE };
    if (download !== undefined) params.download = download;
    const response = await route.GET(request(params));
    assert.equal(response.status, 200, `download=${JSON.stringify(download)}`);
    assert.match(
      dispositionOf(response),
      /filename\*=UTF-8''-_f19ce633-bcfd-42e3-93f2-8e53f580d83d\.pptx/,
      `download=${JSON.stringify(download)}`,
    );
    await response.body?.cancel();
  }
});

test("the download name never relaxes access checks on the stored path", async () => {
  const response = await route.GET(
    request({ name: "../outside.pptx", download: "季度报告-Q1.pptx" }),
  );
  assert.equal(response.status, 400);
});
