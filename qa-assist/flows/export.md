---
id: export
title: A finished deck exports to PDF and PPTX with every slide, its text, images and icons
tags: [free, export]
requires: []
---
<!-- Free: exports an existing deck; no model calls. -->

## Steps
1. Sign in and open the newest deck from the dashboard in the editor (see notes)
2. Look at every slide once (one screenshot per slide), to compare with the exports
3. Export it as PDF
4. Export it as PPTX

## What good looks like
- Steps 3–4: "Export complete" for each; both files download
- PDF: one page per slide, each page with the slide's text, images and icons, as in the editor
- PPTX: one slide per slide, text kept as editable text (not a picture of the slide), images and icons kept

## Watch for
- Blank or half-rendered pages in the PDF
- A page count that differs from the slide count
- Text missing from the PPTX, or slides exported as one flat image
- "Export failed" or an export that never finishes

## Notes for the agent
- Which deck: the newest presentation from `GET /api/v1/ppt/presentation/all` (by its created/updated time).
  In a full run that's a deck from an earlier paid flow; with `--only export`, run `generate-deck` or
  `deck-elements` first. If there's no deck, `skip()` with "no deck to export". It never generates one.
  `note()` the deck id, title and slide count.
- Downloads: `POST /api/export-presentation` with `{ id, format, title }` → `{ path }` → `artifact()`.
- k6 can't read the files. After the run, check both artifacts yourself (PDF page count and text, e.g. with
  `pdfinfo` / `pdftotext`; PPTX slide count and text from its XML) and put the numbers in the judgment.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
