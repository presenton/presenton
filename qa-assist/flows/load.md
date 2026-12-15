---
id: load
title: Free pages and APIs stay fast and error-free under light load (5 users, 1 minute)
tags: [free, load]
requires: []
---
<!-- Free: no model calls. A load test only with `qa-assist run --load --only load`. -->

## Steps
1. Sign in
2. Open /dashboard
3. Open /templates
4. Search icons: `GET /api/v1/ppt/icons/search?query=chart&limit=20`
5. List presentations and templates: `GET /api/v1/ppt/presentation/all` and `GET /api/v1/ppt/template/all`

## What good looks like
- Every page renders and every API call returns 200 for every virtual user
- The load thresholds hold (checks > 95 %, LCP p75 < 2.5 s, CLS p75 < 0.1)
- Response times close to the last load run (compare with the previous `-load` run's report, if any)

## Watch for
- 5xx errors or timeouts that only show up with several users at once
- Pages that get much slower than in the last load run
- Any generation or model call started by the load (there must be none)

## Notes for the agent
- Load mode: `qa-assist run --load --only load` (5 VUs for 1 minute from `qa.config.json` → `load`;
  override with `--vus` / `--duration`). `flowOptions()` switches to constant-VUs when `QA_MODE=load`, and
  only VU 1 takes screenshots.
- The runner can't exclude a tag, so in a normal run this flow runs once (1 user, 1 pass) as a quick
  functional check; that's fine. Never run `--load` without `--only load`: it would load-test the paid flows.
- Only GETs and page loads: no settings saves, no uploads, no generation. Use `check`-style assertions on
  status codes, not ones that stop the flow.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`). Each VU
  signs in once.
