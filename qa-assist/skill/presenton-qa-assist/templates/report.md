# Presenton QA report — {{runId}}

- Commit: {{sha}} ({{branch}}{{dirty ? ", uncommitted changes" : ""}})
- Run type: {{free | standard | full}} · duration {{minutes}} min · judge model {{model}} (rubric v{{rubricVersion}}) · judge cost {{cost or "n/a"}}
- Gate: {{GREEN | RED (n failed)}} · suggested verdict: {{from summary.md}}
- **Verdict: {{GO | GO WITH ISSUES | NO-GO | INCONCLUSIVE}}**, because {{one sentence}}

## Gate (automated tests)

{{passed}}/{{total}} passed, {{failed}} failed, {{skipped}} skipped. {{Skipped areas and why}}

| Failed test | Classification | Evidence | Note |
|---|---|---|---|

## Regressions since last run ({{previousRun or "no previous run"}})

- …

## Fixed since last run

- …

## Deck quality (advisory)

| Deck | Slides | Judge mean (layout/read/visual/content) | Confirmed issues | Rejected judge issues |
|---|---|---|---|---|

Confirmed issues, most severe first. Each one: code, deck/slide, one-line description, image path.
Issues you found that the judge missed are marked `agent`.

## Document ingestion

| Format | Parser | Extraction | Generation mentions source |
|---|---|---|---|

## Performance (k6)

| Endpoint | p95 | Baseline | Δ |
|---|---|---|---|

## Not covered in this run

- …

## Suggested follow-ups

- … (one line each; no issues filed)
