import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const here = path.dirname(fileURLToPath(import.meta.url));
const envFile = path.join(here, "..", ".env.qa");
// loadEnvFile never overwrites variables already set in the shell, so
// `QA_PORT=5056 npx playwright test` beats the value in .env.qa.
if (existsSync(envFile)) process.loadEnvFile(envFile);

/** Empty values count as unset, so `QA_BASE_URL=` in .env.qa falls back to the default. */
const opt = (name: string, fallback = "") => process.env[name] || fallback;

function req(name: string): string {
  const v = process.env[name];
  if (!v) throw new Error(`Missing ${name} in qa-assist/.env.qa`);
  return v;
}

const port = opt("QA_PORT", "5055");

export const env = {
  port,
  container: opt("QA_CONTAINER", "presenton-qa"),
  baseURL: opt("QA_BASE_URL", `http://localhost:${port}`),
  // Required values are read lazily so `playwright test --list` and type checks
  // work before .env.qa exists; the first test that needs them fails clearly.
  get adminUser() {
    return req("QA_ADMIN_USER");
  },
  get adminPassword() {
    return req("QA_ADMIN_PASSWORD");
  },
  llm: { baseUrl: opt("QA_LLM_BASE_URL"), apiKey: opt("QA_LLM_API_KEY"), model: opt("QA_LLM_MODEL") },
  image: { baseUrl: opt("QA_IMAGE_BASE_URL"), apiKey: opt("QA_IMAGE_API_KEY"), model: opt("QA_IMAGE_MODEL") },
  pexelsKey: opt("QA_PEXELS_API_KEY"),
  codexModel: opt("QA_CODEX_MODEL"),
  judge: { baseUrl: opt("QA_JUDGE_BASE_URL"), apiKey: opt("QA_JUDGE_API_KEY"), model: opt("QA_JUDGE_MODEL") },
  runPaid: opt("QA_RUN_PAID", "1") === "1",
  runCodex: opt("QA_RUN_CODEX", "1") === "1",
  runDocMatrix: opt("QA_RUN_DOC_MATRIX", "1") === "1",
  /** Per-run artifact folder; run-all.sh sets it, ad-hoc runs fall back to reports/runs/adhoc. */
  runDir: path.resolve(opt("QA_RUN_DIR", path.join(here, "..", "reports", "runs", "adhoc"))),
};

export const hasLlm = () => env.runPaid && !!env.llm.apiKey && !!env.llm.model;
export const hasImageModel = () => env.runPaid && !!env.image.apiKey && !!env.image.model;
export const hasPexels = () => !!env.pexelsKey;
