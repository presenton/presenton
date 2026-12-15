# Failure triage

Match the failing test's `detail` (first error line) in `findings.json`, then confirm in the place named.
All paths are inside the run dir. Pick the first row that matches; when nothing matches, read the
Playwright error in `results.json` and the `container.log` around the failure time.

| Error contains | Classification | Where to look |
|---|---|---|
| `provider_quota_exceeded`, `402`, `insufficient credits` | provider | `container.log` around the task id |
| `429`, `rate limit` | provider | same; re-run that spec once later with `--only` |
| `ECONNREFUSED localhost:5055`, `socket hang up` | environment (container died) | `docker ps -a`, tail of `container.log`, `dmesg` for OOM |
| `no Playwright results.json in the run dir` | environment (Playwright never ran: missing deps or bad config) | the run's console output; `cd qa-assist && npx playwright test --list` |
| `Playwright run error` / `No tests found` | test bug or bad `--only` filter | the `--only` value; `npx playwright test --list` |
| `task failed:` with a Python traceback | product | the traceback in `container.log` |
| `locator.*resolved to 0 elements`, `Timeout .* waiting for getBy` | test bug (selector drift), unless a screenshot shows a broken page | `test-results/*/test-failed-1.png` |
| `marker missing` in document-extraction for OCR fixtures | product (OCR/LiteParse), unless `container.log` shows `tesseract` missing | `container.log` `[DocumentsLoader]` lines |
| `deck never mentions` | product (document context not used); confirm by reading the deck's `slides.json` | `decks/doc-*/slides.json` |
| `Failed to parse document` | product; the parser path is named in the test title | `container.log` `LiteParse` lines |
| `expected 401` / `expected 200` in auth | product (security-relevant; always major) | — |
| k6 `threshold failed` / `p95 … slower than baseline` | product (performance) unless the machine was busy; re-run `--load` once to confirm | `k6.log`, `k6-summary.json` |

## Rules

- If more than half of the paid tests failed with provider errors, the run is **INCONCLUSIVE**, not NO-GO. Say so,
  and name the provider error.
- A failure in the `stack` or `setup-*` projects explains every test that depends on it. Triage that one;
  don't classify the dependants separately.
- Environment and provider issues are not product verdicts: they make the run inconclusive for the
  affected area, and the report says what to re-run.
- Classify a test bug only when you can say what the test should do instead.
