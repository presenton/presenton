/**
 * Every HTTP helper the specs use. Specs never hand-roll polling or downloads.
 * Shapes checked against servers/fastapi/api/ (see comments per helper).
 */
import { expect, type APIRequestContext, type APIResponse } from "@playwright/test";
import { readFileSync } from "node:fs";
import { env } from "./env";

/** Short body excerpt for assertion messages; never used on settings responses (they hold keys). */
const excerpt = async (res: APIResponse) => (await res.text()).slice(0, 500);

// ---------------------------------------------------------------- auth (api/v1/auth/router.py)

/** 200 sets the httponly session cookie on `api`. 401 = bad credentials, 428 = no account yet. */
export async function login(api: APIRequestContext, user = env.adminUser, password = env.adminPassword) {
  const res = await api.post("/api/v1/auth/login", { data: { username: user, password } });
  expect(res.status(), `login: ${await excerpt(res)}`).toBe(200);
}

// ---------------------------------------------------------------- settings (api/v1/admin/router.py)

/** GET /admin/provider-settings: flat dict, admin only. Contains API keys: don't log it. */
export async function getSettings(api: APIRequestContext): Promise<Record<string, unknown>> {
  const res = await api.get("/api/v1/admin/provider-settings");
  expect(res.status(), "GET provider-settings").toBe(200);
  return res.json();
}

/**
 * PUT /admin/provider-settings. The server merges the body into the stored
 * settings (services/provider_settings.py merge_provider_settings), so send
 * only the keys to change. Returns the saved settings.
 */
export async function putSettings(api: APIRequestContext, patch: Record<string, unknown>) {
  const res = await api.put("/api/v1/admin/provider-settings", { data: patch });
  // The body echoes secrets on success; only include it in the message on failure.
  if (res.status() !== 200) expect(res.status(), `PUT provider-settings: ${await excerpt(res)}`).toBe(200);
  return (await res.json()) as Record<string, unknown>;
}

/** Text = OpenAI-compatible "custom" provider (DeepSeek via OpenRouter); images = Pexels. */
export const openAiCompatibleSettings = () => ({
  LLM: "custom",
  CUSTOM_LLM_URL: env.llm.baseUrl,
  CUSTOM_LLM_API_KEY: env.llm.apiKey,
  CUSTOM_MODEL: env.llm.model,
  IMAGE_PROVIDER: "pexels",
  PEXELS_API_KEY: env.pexelsKey,
  DISABLE_IMAGE_GENERATION: false,
});

export const fluxImageSettings = () => ({
  IMAGE_PROVIDER: "openai_compatible",
  OPENAI_COMPAT_IMAGE_BASE_URL: env.image.baseUrl,
  OPENAI_COMPAT_IMAGE_API_KEY: env.image.apiKey,
  OPENAI_COMPAT_IMAGE_MODEL: env.image.model,
});

// ---------------------------------------------------------------- async tasks (models/sql/async_task.py)

export type Task = {
  id: string;
  type?: string;
  status: "pending" | "completed" | "error";
  message?: string | null;
  error?: Record<string, unknown> | null;
  data?: { path?: string; edit_path?: string; presentation_id?: string; [k: string]: unknown } | null;
};

/** Poll a task status URL until it completes; throws on `error` or timeout. */
export async function pollTask(
  api: APIRequestContext,
  statusUrl: string,
  { timeoutMs = 6 * 60_000, intervalMs = 3_000 } = {},
): Promise<Task> {
  const deadline = Date.now() + timeoutMs;
  for (;;) {
    const res = await api.get(statusUrl);
    expect(res.status(), `${statusUrl}: ${await excerpt(res)}`).toBe(200);
    const task = (await res.json()) as Task;
    if (task.status === "completed") return task;
    if (task.status === "error") throw new Error(`task failed: ${JSON.stringify(task.error ?? task.message)}`);
    if (Date.now() > deadline) throw new Error(`task timed out after ${timeoutMs} ms: ${statusUrl} (${task.message})`);
    await new Promise((r) => setTimeout(r, intervalMs));
  }
}

// ---------------------------------------------------------------- generation (models/generate_presentation_request.py)

export type SmartGenerateBody = {
  content: string;
  n_slides: number;
  language?: string;
  instructions?: string;
  export_as?: "pptx" | "pdf";
  include_title_slide?: boolean;
  files?: string[];
};

/** GeneratePresentationRequest. Smart mode has no `template` field. */
export type GenerateBody = SmartGenerateBody & { template?: string };

/** POST /api/v1/ppt/presentation/generate/async, polled at /presentation/status/{id}. */
export async function generateStandard(api: APIRequestContext, body: GenerateBody, opts?: { timeoutMs?: number }) {
  const res = await api.post("/api/v1/ppt/presentation/generate/async", { data: { language: "English", ...body } });
  expect(res.status(), `generate/async: ${await excerpt(res)}`).toBe(200);
  const { id } = (await res.json()) as Task;
  return pollTask(api, `/api/v1/ppt/presentation/status/${id}`, opts);
}

/** POST /api/v2/ppt/presentation/generate/smart/async, polled at /api/v1/async-tasks/status/{id}. */
export async function generateSmart(api: APIRequestContext, body: SmartGenerateBody, opts?: { timeoutMs?: number }) {
  const res = await api.post("/api/v2/ppt/presentation/generate/smart/async", {
    data: { language: "English", ...body },
  });
  expect(res.status(), `generate/smart/async: ${await excerpt(res)}`).toBe(200);
  const { id } = (await res.json()) as Task;
  return pollTask(api, `/api/v1/async-tasks/status/${id}`, opts);
}

/** Task data carries presentation_id; fall back to the `?id=` in edit_path. */
export function presentationIdOf(task: Task): string {
  const fromEdit = task.data?.edit_path ? new URL(String(task.data.edit_path), env.baseURL).searchParams.get("id") : null;
  const id = task.data?.presentation_id ?? fromEdit;
  expect(id, `no presentation id in ${JSON.stringify(task.data)}`).toBeTruthy();
  return String(id);
}

export type Slide = { id?: string; index?: number; layout?: string; content: unknown; [k: string]: unknown };
export type Presentation = { id: string; title?: string | null; slides: Slide[]; [k: string]: unknown };

/** GET /api/v1/ppt/presentation/{id} (PresentationWithSlides). */
export async function getPresentation(api: APIRequestContext, id: string): Promise<Presentation> {
  const res = await api.get(`/api/v1/ppt/presentation/${id}`);
  expect(res.status(), `GET presentation ${id}: ${await excerpt(res)}`).toBe(200);
  return res.json();
}

/** POST /api/v1/ppt/presentation/{id}/export -> {presentation_id, path, edit_path}. No LLM call. */
export async function exportPresentation(api: APIRequestContext, id: string, exportAs: "pptx" | "pdf") {
  const res = await api.post(`/api/v1/ppt/presentation/${id}/export`, {
    data: { export_as: exportAs },
    timeout: 3 * 60_000,
  });
  expect(res.status(), `export ${exportAs}: ${await excerpt(res)}`).toBe(200);
  return (await res.json()) as { presentation_id: string; path: string; edit_path: string };
}

/**
 * Fetch an export/image through nginx and return the bytes. Export returns
 * `/app_data/exports/users/<owner>/<file>` (seen on the QA container); also
 * accepts an absolute URL or any container path containing `/app_data/`.
 */
export async function download(api: APIRequestContext, pathOrUrl: string): Promise<Buffer> {
  // Filesystem paths may hold spaces from the deck title; URLs are already encoded.
  const asIs = /^https?:\/\//.test(pathOrUrl) || pathOrUrl.startsWith("/app_data/") || !pathOrUrl.includes("/app_data/");
  const url = asIs ? pathOrUrl : encodeURI(`/app_data/${pathOrUrl.split("/app_data/").pop()}`);
  const res = await api.get(url, { timeout: 2 * 60_000 });
  expect(res.status(), `GET ${url}`).toBe(200);
  return Buffer.from(await res.body());
}

/** Every value under keys __image_url__ / __icon_url__ anywhere in the slide tree. */
export function collectAssetUrls(node: unknown, key: "__image_url__" | "__icon_url__", out: string[] = []): string[] {
  if (Array.isArray(node)) node.forEach((n) => collectAssetUrls(n, key, out));
  else if (node && typeof node === "object") {
    for (const [k, v] of Object.entries(node)) {
      if (k === key && typeof v === "string" && v) out.push(v);
      else collectAssetUrls(v, key, out);
    }
  }
  return out;
}

// ---------------------------------------------------------------- templates (api/v1/ppt/endpoints/template.py)

/** FontsUploadAndSlidesPreviewResponse (templates/fonts_and_slides_preview.py). */
export type TemplatePreview = {
  slide_image_urls: string[];
  pptx_url: string;
  modified_pptx_url: string;
  /** Font family -> served font URL, for fonts found in or uploaded with the PPTX. */
  fonts: Record<string, string>;
};

const PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation";

/**
 * POST /template/fonts-upload-and-slides-preview/async (what the UI calls), polled
 * at /async-tasks/status/{id}. Renders slide images; no LLM call. `font` replaces
 * `originalName` in the PPTX with the uploaded file.
 */
export async function previewTemplate(
  api: APIRequestContext,
  pptxPath: string,
  font?: { file: string; originalName: string },
): Promise<TemplatePreview> {
  const form = new FormData();
  form.append("pptx_file", new Blob([readFileSync(pptxPath)], { type: PPTX_MIME }), "template.pptx");
  if (font) {
    const name = font.file.split("/").pop()!;
    form.append("font_files", new Blob([readFileSync(font.file)], { type: "font/ttf" }), name);
    form.append("original_font_names", font.originalName);
  }
  const res = await api.post("/api/v1/ppt/template/fonts-upload-and-slides-preview/async", {
    multipart: form,
    timeout: 2 * 60_000,
  });
  expect(res.status(), `template preview: ${await excerpt(res)}`).toBe(202);
  const { id } = (await res.json()) as Task;
  const done = await pollTask(api, `/api/v1/async-tasks/status/${id}`, { timeoutMs: 5 * 60_000 });
  return done.data as unknown as TemplatePreview;
}

/**
 * POST /template/async (CreateTemplateRequest), polled at /async-tasks/status/{id}.
 * Sends modified_pptx_url and the preview fonts, like CustomTemplatePage.tsx.
 * Calls the LLM once per slide. Returns the template id (task data template_v2_id).
 */
export async function createTemplate(api: APIRequestContext, preview: TemplatePreview, name: string): Promise<string> {
  const res = await api.post("/api/v1/ppt/template/async", {
    data: {
      pptx_url: preview.modified_pptx_url,
      slide_image_urls: preview.slide_image_urls,
      fonts: preview.fonts,
      name,
    },
  });
  expect(res.status(), `template/async: ${await excerpt(res)}`).toBe(201);
  const task = (await res.json()) as Task;
  const templateId = task.data?.template_v2_id;
  expect(templateId, `no template_v2_id in ${JSON.stringify(task.data)}`).toBeTruthy();
  await pollTask(api, `/api/v1/async-tasks/status/${task.id}`, { timeoutMs: 10 * 60_000 });
  return String(templateId);
}

/** DELETE /template/{id} -> 204. */
export async function deleteTemplate(api: APIRequestContext, templateId: string) {
  const res = await api.delete(`/api/v1/ppt/template/${templateId}`);
  expect(res.status(), `DELETE template ${templateId}: ${await excerpt(res)}`).toBe(204);
}

// ---------------------------------------------------------------- documents (api/v1/ppt/endpoints/files.py)

/**
 * POST /api/v1/ppt/files/upload, multipart field `files` (repeatable).
 * Returns the raw response: 200 -> string[] of temp paths, 4xx for rejected types.
 */
export async function uploadDocs(api: APIRequestContext, files: { path: string; name: string; mime: string }[]) {
  // A multipart object can't repeat a field, so build FormData.
  const form = new FormData();
  for (const f of files) form.append("files", new Blob([readFileSync(f.path)], { type: f.mime }), f.name);
  return api.post("/api/v1/ppt/files/upload", { multipart: form, timeout: 2 * 60_000 });
}

/** POST /api/v1/ppt/files/decompose -> [{name, file_path}] (file_path is a .txt of the extracted text). */
export async function decomposeDocs(api: APIRequestContext, filePaths: string[], language = "English") {
  return api.post("/api/v1/ppt/files/decompose", {
    data: { file_paths: filePaths, language },
    timeout: 5 * 60_000, // OCR at 300 DPI is slow
  });
}

/** POST /api/read-file (Next.js) {filePath} -> {content}. Needs a session. */
export async function readExtracted(api: APIRequestContext, filePath: string): Promise<string> {
  const res = await api.post("/api/read-file", { data: { filePath } });
  expect(res.status(), `read-file: ${await excerpt(res)}`).toBe(200);
  return ((await res.json()) as { content: string }).content;
}

/** All visible text in a presentation's slides, flattened (for marker checks). Skips `__*__` keys. */
export function slideText(p: { slides: Array<{ content: unknown }> }): string {
  const out: string[] = [];
  const walk = (n: unknown, key = "") => {
    if (typeof n === "string") {
      if (!key.startsWith("__")) out.push(n);
    } else if (Array.isArray(n)) n.forEach((x) => walk(x, key));
    else if (n && typeof n === "object") for (const [k, v] of Object.entries(n)) walk(v, k);
  };
  p.slides.forEach((s) => walk(s.content));
  return out.join("\n");
}
