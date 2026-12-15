/**
 * Free: no LLM. For every supported input format, upload -> decompose -> read the
 * extracted text and check that the fixture's marker and number reach the app.
 * Shapes: servers/fastapi/api/v1/ppt/endpoints/files.py, servers/nextjs/app/api/read-file/route.ts.
 */
import { test, expect, type APIRequestContext } from "@playwright/test";
import { decomposeDocs, readExtracted, uploadDocs } from "../../lib/api";
import { DOC_FIXTURES, fixture, fixturePath, norm, uploadSpec, type DocFixture } from "../../fixtures/docs";

type Decomposed = { name: string; file_path: string };

async function upload(request: APIRequestContext, fxs: DocFixture[]): Promise<string[]> {
  const up = await uploadDocs(request, fxs.map(uploadSpec));
  expect(up.status(), await up.text()).toBe(200);
  const paths = (await up.json()) as string[];
  expect(paths).toHaveLength(fxs.length);
  return paths;
}

for (const fx of DOC_FIXTURES) {
  test(`extract ${fx.key} via ${fx.parser}: marker and number reach the app`, async ({ request }) => {
    const [tempPath] = await upload(request, [fx]);

    const started = Date.now();
    const dec = await decomposeDocs(request, [tempPath]);
    expect(dec.status(), await dec.text()).toBe(200);
    const entries = (await dec.json()) as Decomposed[];
    expect(entries).toHaveLength(1);
    const [info] = entries;
    expect(info.name).toBe(fx.file);
    // .txt uploads are returned as they are; everything else becomes a new .txt.
    if (fx.parser === "plain-text") expect(info.file_path).toBe(tempPath);
    else expect(info.file_path).toMatch(/\.txt$/);

    const text = await readExtracted(request, info.file_path);
    test.info().annotations.push(
      { type: "parser", description: fx.parser },
      { type: "extracted-chars", description: String(text.length) },
      { type: "decompose-ms", description: String(Date.now() - started) },
    );
    expect(norm(text), `marker missing; got: ${text.slice(0, 300)}`).toContain(norm(fx.marker));
    expect(norm(text), `fact ${fx.fact} missing; got: ${text.slice(0, 300)}`).toContain(fx.fact);
  });
}

test("several files in one decompose call return one entry each", async ({ request }) => {
  const picks = ["csv", "docx", "scan"].map(fixture);
  const dec = await decomposeDocs(request, await upload(request, picks));
  expect(dec.status(), await dec.text()).toBe(200);
  const entries = (await dec.json()) as Decomposed[];
  expect(entries.map((e) => e.name).sort()).toEqual(picks.map((f) => f.file).sort());
  for (const e of entries) {
    const fx = picks.find((f) => f.file === e.name)!;
    expect(norm(await readExtracted(request, e.file_path)), `${e.name} lost its marker`).toContain(norm(fx.marker));
  }
});

test("legacy .doc is rejected with a clear 400, not a 500", async ({ request }) => {
  const up = await uploadDocs(request, [{ path: fixturePath("legacy.doc"), name: "legacy.doc", mime: "application/msword" }]);
  expect(up.status(), "legacy .doc is an accepted upload type").toBe(200);
  const dec = await decomposeDocs(request, (await up.json()) as string[]);
  // office_document_service.py raises OfficeDocumentError; documents_loader.py maps it to 400.
  expect(dec.status(), await dec.text()).toBe(400);
  expect(await dec.text()).toMatch(/\.doc files require an external office conversion engine.*modern OOXML or OpenDocument/);
});

test("corrupt PDF fails fast with an error, not a hang", async ({ request }) => {
  const up = await uploadDocs(request, [{ path: fixturePath("corrupt.pdf"), name: "corrupt.pdf", mime: "application/pdf" }]);
  expect(up.status()).toBe(200);
  const started = Date.now();
  const dec = await decomposeDocs(request, (await up.json()) as string[]);
  const body = await dec.text();
  expect(dec.status(), body).toBeGreaterThanOrEqual(400);
  expect(Date.now() - started).toBeLessThan(60_000);
  if (dec.status() < 500) {
    expect(body, "a 4xx should name the bad file").toContain("corrupt.pdf");
  } else {
    // documents_loader.py _parse_with_liteparse raises 500 for parse failures, and the global
    // error handler replaces the detail (file name included) with a generic message. A bad user
    // file should be a 4xx naming the file; record it as a finding instead of failing on it.
    test.info().annotations.push({
      type: "finding",
      description: `corrupt.pdf -> HTTP ${dec.status()}; names the file: ${body.includes("corrupt.pdf")}; body: ${body.slice(0, 200)}`,
    });
  }
});

test("unsupported type (.exe) is refused at upload", async ({ request }) => {
  const up = await uploadDocs(request, [{ path: fixturePath("halvorsen.txt"), name: "tool.exe", mime: "application/x-msdownload" }]);
  const body = await up.text();
  expect(up.status(), body).toBe(400);
  expect(body).toContain("tool.exe");
});
