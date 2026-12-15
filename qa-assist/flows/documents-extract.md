---
id: documents-extract
title: Every supported document format comes through as text with its marker; bad files get clear errors
tags: [free, documents]
requires: []
---
<!-- Free: upload + text extraction (local LiteParse/Tesseract OCR); no model calls. -->

## Steps
1. Sign in and open /upload; attach all nine good fixtures from `fixtures/docs/` (see the table in
   `fixtures/README.md`) and check they're listed
2. For each good fixture on its own: upload it and extract its text (see notes)
3. Upload and extract several files at once: halvorsen.txt, marrowfield.docx, kelpie-text.pdf, vantor.png
4. Upload and extract `docs/legacy.doc`
5. Upload and extract `docs/corrupt.pdf`
6. On /upload, attach `docs/legacy.doc` and click generate

## What good looks like
- Step 1: all nine files are listed with their names, nothing rejected
- Step 2: each file's text contains its marker (letters and digits only, case-insensitive), and its fact
  number: txt, csv, docx, xlsx, pptx, text PDF, scanned PDF, png, jpg
- Step 3: one text per file, each with its own marker, matched to the right file name
- Step 4: rejected with a clear message that `.doc` isn't supported and to save it as .docx (HTTP 400), not a 500
- Step 5: a clear error that names `corrupt.pdf` and says it couldn't be read, not a bare 500
- Step 6: the same clear `.doc` message as a toast; the page stays on /upload

## Watch for
- The corrupt PDF returning a generic 500 that drops the file name (found earlier)
- OCR garbling the markers in the scanned PDF, png or jpg (note what came out)
- Empty text for a format, or text from the wrong file in the multi-file step
- Extraction that takes more than a minute or two for a small file

## Notes for the agent
- Where extraction is visible: not in the UI. /upload uploads and extracts, then goes straight to
  /outline (a model call); /documents-preview still exists but nothing navigates to it. So steps 2–5 use
  the same API calls the /upload page makes, with the browser's session:
  1. `POST /api/v1/ppt/files/upload`, multipart, field `files` (one per file) → list of server paths;
  2. `POST /api/v1/ppt/files/decompose` with `{ "file_paths": [...], "language": "English" }` →
     `[{ name, file_path }]` (`.txt` comes back as is);
  3. `POST /api/read-file` with `{ "filePath": file_path }` → `{ content }`.
- `api.post` sends JSON only. For the multipart upload use k6 `http.post` with `http.file(...)` and the
  cookies from `api.headers()`. Read every file at the top level (`open(path, "b")` or `fixture()`); k6 only
  reads files in its init stage, so declare all of them up front.
- `/files/upload` accepts `.doc`; the rejection comes from `/files/decompose`
  (`office_document_service.py`). One bad file fails the whole decompose call, so test `legacy.doc` and
  `corrupt.pdf` in their own calls. Record the status code and `detail` of each with `note()`.
- Step 6 is free only because decompose fails first. If it ever succeeds, the page goes to /outline and
  starts a model call: fail the step as soon as the URL leaves /upload.
- OCR (scanned PDF, png, jpg) is slow: give those calls a few minutes.
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
