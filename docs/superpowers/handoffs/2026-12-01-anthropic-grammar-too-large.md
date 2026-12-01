# Handoff — "compiled grammar is too large" on Anthropic models (template import)

Date: 2026-12-01 · Status: fixed on `fix/anthropic-grammar-too-large` (`bdc00598`), live-verified 2026-12-01

## Outcome

- Proposed fix step 1 does not work: the compact Gemini schema (8 KB) is **also** too large for Claude. Claude now gets no `response_format` for the visual-data plan and `SlideLayout`; the JSON Schema goes in the system prompt (`with_json_contract`).
- The other schemas (semantic manifest, flexible plan, text capacity, clustering, theme, presenter planner and reviewer) compile on `anthropic/claude-haiku-5.5` and are still sent.
- A grammar-too-large error from any provider drops the schema once, within the same attempt, with one WARNING line.
- Live: 15/15 visual-data passes validated on the first attempt, no grammar errors; `/template/layouts/generate` returned 200. Compared with the source slides: the deck has no native charts or tables. The visual pass turned the area chart image on slide 7 into a chart element. The attention heatmap (slide 5) and the flowcharts (slides 11, 14) stayed images; the neural-net, transformer and embedding illustrations (2, 6, 4) also did, as expected.
- Open question: whether 5, 11 and 14 should have converted. That is a model-judgement or prompt matter, not a request failure; no other model was compared.

The sections below are the original diagnosis.

## Symptom

During **template import from .pptx** (task `template.create`) the logs fill with repeated tracebacks:

```
WARNING:  [templates.v2.llm] request failed label=slide N visual data regions provider=anthropic/claude-haiku-5.5 attempt=k/5
openai.BadRequestError: Error code: 400 - ... "The compiled grammar is too large, which would cause
performance issues. Simplify your tool schemas or reduce the number of strict tools." (Azure + Google Vertex upstreams)
ERROR:    [templates.v2.generate] visual-data pass failed; preserving source regions slide=N
```

The import still **completes**. Every slide's visual-data pass fails 5/5 attempts, then falls back.

## Impact

- **Lost feature**: charts, tables and diagrams in the uploaded .pptx are not converted into editable chart, table or infographic elements. They stay as the source shapes or images ("preserving source regions").
- **Wasted time and cost**: 5 failing requests per slide, each multiplied by the provider fallback, plus very noisy logs.
- Affects every Anthropic model (`is_anthropic_model`: name contains "claude" or starts with "anthropic/") when structured output is enforced. The environment where it was seen:
  - `LLM=openrouter`
  - `CUSTOM_MODEL=anthropic/claude-haiku-5.5`
  - OpenRouter routes to the Azure and Google Vertex upstreams.
- It has been in the code since `94d98e7a` (2026-09-02, "add certified generation and retries"). It is **not** caused by the presenter-layouts feature.

## Root cause

`servers/fastapi/templates/v2/certified_generation.py`
- The visual-data pass is `generate_slide_layout`, around lines 3668–3680. It calls `_generate_structured_with_provider_fallback(... response_name="VisualDataReplacementPlanResponse", label="slide N visual data regions")`.
- `_response_schema_for_model` (around line 4233) picks the schema to send:
  - **Gemini** + `VisualDataReplacementPlanResponse` gets the **compact** `visual_data_replacement_plan_llm_json_schema()`. `_messages_for_structured_provider` (around line 4251) also appends `GEMINI_VISUAL_DATA_TABLE_ENCODING_PROMPT` to the system message so the compact encoding is explained.
  - **Anthropic** gets the **full** schema through `anthropic_compatible_json_schema(...)`. That only rewrites `oneOf`/`anyOf`; it does not shrink the schema, so Claude's structured-output grammar compiler rejects it.
- A grammar error is deterministic, but it is retried like a transient failure, 5 times.

## Same bug, other call site

- `POST /api/v1/ppt/template/layouts/generate` ("generate layout from prompt", `generate_prompted_slide_layout` → `_generate_with_validation_retries` in `templates/v2/generation.py`) sends the full `SlideLayout` schema as `response_format`.
- On this provider it fails **every time** with the same error. Verified 2026-11-30 with curl against the live stack: the API returns `{"detail": "Provider returned error"}`.

## Already solved for a sibling path (reuse it)

These are in `dev` (merged from `feat/template-import-presenter-layouts` on 2026-12-01). The presenter designer hit the same error and was fixed with three helpers in `servers/fastapi/templates/v2/generation.py`:
- `_generate_preview_candidate(..., use_response_schema: bool = True)` (line ~856). When False, it sends no `response_format` and parses the reply as JSON.
- `is_grammar_too_large_error(exc)` (line ~1066) walks `__cause__`/`__context__` looking for "grammar is too large".
- `_parse_unfenced_json_content(content)` (line ~1242) strips a Markdown fence, or takes the first `{` to the last `}`.
- `services/template_presenter/designer.py` uses them: no schema for Anthropic models, and a single retry without the schema on a grammar error for other models.

Live-verified: designer calls succeed on `anthropic/claude-haiku-5.5` in 7–15 s.

**Before starting:** branch from `dev` and reuse these helpers instead of duplicating them.

## Proposed fix

1. **Visual-data pass (main fix).** In `_response_schema_for_model` and `_messages_for_structured_provider`, send Anthropic models through the same compact path as Gemini for `VisualDataReplacementPlanResponse`. Generalise the condition with a small predicate, for example `_uses_compact_visual_data_schema(model)` = gemini or anthropic. Check that the compact plan's decoder works for Claude replies; it already exists for Gemini. If the compact schema still exceeds the grammar limit, send no `response_format` for Anthropic and rely on the prompt plus the existing parse and validate step.
2. **Stop retrying deterministic grammar errors.** In `_generate_structured_with_provider_fallback` (and `_generate_with_validation_retries`), when `is_grammar_too_large_error(exc)` is true, stop retrying that provider and fall through at once. That cuts the 5× tracebacks to one warning line.
3. **`/template/layouts/generate`.** Apply the designer's pattern: on Anthropic models, or after a grammar error, call without `response_format` and parse with `_parse_unfenced_json_content`, keeping the existing validation retries.
4. **Logging.** On a grammar error log one concise WARNING (provider, label, "schema too large for provider"). Don't log a full traceback for every attempt.

## Tests to add

- `_response_schema_for_model(model="anthropic/claude-haiku-5.5", response_name="VisualDataReplacementPlanResponse", ...)` returns the compact schema, and the messages get the encoding prompt.
- A fake client that raises a grammar-too-large error is called **once** per provider for that label, not 5 times.
- `generate_prompted_slide_layout` with an Anthropic model sends no `response_format` and parses fenced JSON.
- Existing suites stay green: `cd servers/fastapi && .venv/bin/python -m pytest tests/unit -q -k "templates_v2 or template_api or certified"`.

## How to verify live

1. Rebuild the stack: `docker compose up -d --build production` (the code is baked into the image; only `templates/` is mounted).
2. Import a deck that has charts or tables, through the Vue UI (Templates → Import) or the API. The API flow is:
   - `POST /api/v1/ppt/template/fonts-upload-and-slides-preview` (multipart `pptx_file`)
   - `POST /api/v1/ppt/template/async` with `{pptx_url: modified_pptx_url, slide_image_urls, fonts, name, icon_type: "bold", presenter_layouts: false}`
   - poll `GET /api/v1/async-tasks/status/{id}`

   The API key is in `~/.config/slideshows/api_key` (use it as `Authorization: Bearer …`; never echo it). `~/Downloads/Contaminazioni AI & LLM.pptx` (16 slides, has diagrams) reproduced the errors.
3. `docker logs presenton-production-1 2>&1 | grep -E "visual data regions|visual-data pass failed"`. Expect `response validated label=slide N visual data regions` and no `preserving source regions`.
4. Open the imported template and confirm the charts and tables are editable elements.
5. Check `/template/layouts/generate` with `curl -X POST …/api/v1/ppt/template/layouts/generate -d '{"template_id": "…", "prompt": "…"}'`; it should return a layout.

## Current state of the repo (2026-12-01)

- The presenter-layouts feature is merged into `dev` (local, not pushed). The running `presenton-production-1` container was built from that code.
- Test data created during live checks: templates and decks named `LIVE …` / `LIVE2`–`LIVE4 …` in the user's account (safe to delete).
- Full-suite failures that exist on `dev` too (unrelated):
  - backend: `test_prod_proxy_config`, `test_hyperframes_real_render`, `test_presentation_video_service::test_animated_pipeline…`, and `test_slide_avatar_endpoints_http` (stale 16:9 expectation after `cfd0bb95`);
  - frontend: 2 `ExportOptions` tests.
