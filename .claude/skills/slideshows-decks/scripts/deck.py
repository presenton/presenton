#!/usr/bin/env python3
"""Slideshows deck client for the slideshows-decks skill (stdlib only).

Auth: export PRESENTON_API_KEY=sk-presenton-...      (Settings -> API keys in the app)
Base: export PRESENTON_BASE_URL=http://localhost:5001 (default; nginx -> API)

Read
    deck.py whoami                         check the key and base URL
    deck.py templates                      templates (id, built-in/user, layout count, name)
    deck.py layouts <template_id>          layout ids + descriptions; [avatar] marks a presenter slot
    deck.py list [--query Q]               your presentations
    deck.py show <id>                      one line per slide: index, layout, first text
    deck.py pull <id> --out F              full presentation JSON (slides with content and ui)
    deck.py task <task_id> [--wait]        async task status; --wait polls until done
    deck.py slots <deck.json> [report.json]  image slots: content path, current URL, rendered box size
    deck.py gate <scorecard.json> <report.json> [--min 4]   exit 0 = pass, 1 = fail (reasons printed)

Create and change (re-pull after every change: patched slides get NEW ids)
    deck.py generate --spec spec.json [--wait] --yes      PAID: backend LLM generates the deck
    deck.py duplicate <id>                 copy a deck; edit the copy, never the original
    deck.py edit <id> patch.json [--allow-new-keys] [--yes]
                                           ONE batched content patch {"slides":[{"index":N,"content":{...}}]};
                                           refuses (exit 2) to touch slides that have narration/avatars
    deck.py slide-edit <id> <index> "<prompt>" --yes      PAID: backend LLM re-picks layout + rewrites
    deck.py clone-slide <id> <index> --after N            copy a slide (keeps theme)
    deck.py drop-slide <id> <index>...                    remove slides (keeps theme)
    deck.py upload <file>                  upload an image; prints the URL to use as image_url
    deck.py images-search "<query>" [--limit N]           stock photo URLs
    deck.py image-generate "<prompt>" --yes               PAID: one AI image

Finish
    deck.py notes <id> [--slides 0,2] [--regenerate]      backend writes speaker notes
    deck.py notes-set <id> notes.json      [{"slide_index":0,"speaker_note":"..."}]
    deck.py tts <id> --language en [--slides ..] --yes [--wait]          PAID: narration audio
    deck.py portrait <id> [--set FILE]     presenter portrait for avatars
    deck.py placeholder <id> <index>       FALLBACK avatar slot (bottom-right; may cover content)
    deck.py avatars <id> [--slides ..] --yes [--wait]     PAID: lip-synced avatar videos
    deck.py video <id> --language en [--avatars] [--subtitles soft] --yes [--wait]   PAID: narrated MP4
    deck.py export <id> --as pptx|pdf [--out F]           export and download
    deck.py download <path> --out F        download an /app_data/... file

Exit codes: 0 ok, 1 error (one line on stderr), 2 refused (needs --yes) or usage error.
Templates only: this client never calls Smart generation endpoints.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
import decklib  # noqa: E402

PPT = "/api/v1/ppt"
P = f"{PPT}/presentation"
T = f"{PPT}/template"
TASK_STATUS = "/api/v1/async-tasks/status"


class ApiError(SystemExit):
    """A one-line, user-facing failure. main() prints it to stderr and returns 1."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class Refused(SystemExit):
    """A guarded action was not confirmed. main() prints the reason and returns 2."""


def _base() -> str:
    return os.environ.get("PRESENTON_BASE_URL", "http://localhost:5001").rstrip("/")


def _key() -> str:
    return os.environ.get("PRESENTON_API_KEY", "")


def request(method: str, path: str, body: Any = None, *, files: dict | None = None,
            timeout: float = 600, raw: bool = False) -> Any:
    """Call the API with the Bearer key. Returns parsed JSON (or bytes with raw=True)."""
    key = _key()
    if not key:
        raise ApiError("PRESENTON_API_KEY is not set. Create a personal key in the app "
                       "(Settings -> API keys) and `export PRESENTON_API_KEY=sk-presenton-...`.")
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    data = None
    if files:
        data, ctype = decklib.multipart(files)
        headers["Content-Type"] = ctype
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(_base() + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:1500]
        raise ApiError(f"{method} {path} -> HTTP {exc.code}: {detail}", status=exc.code) from None
    except (urllib.error.URLError, ConnectionError, TimeoutError) as exc:
        reason = getattr(exc, "reason", exc)
        raise ApiError(f"cannot reach {_base()}: {reason}. Is the stack up? "
                       "(docker compose up production)") from None
    if raw:
        return payload
    text = payload.decode() or "null"
    try:
        return json.loads(text)
    except ValueError:
        return text


def out(obj: Any) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def _poll_interval(default: float) -> float:
    try:
        return float(os.environ.get("DECK_POLL_INTERVAL", default))
    except ValueError:
        return default


def wait_task(task_id: str, timeout: float = 3600, interval: float = 3) -> dict:
    """Poll an async task until it completes. Raises ApiError on error status or timeout."""
    interval = _poll_interval(interval)
    deadline = time.monotonic() + timeout
    last_message = None
    while True:
        task = request("GET", f"{TASK_STATUS}/{urllib.parse.quote(task_id)}")
        status = str(task.get("status", "")).lower()
        message = task.get("message")
        if message and message != last_message:
            print(f"[{status}] {message}", file=sys.stderr)
            last_message = message
        if status == "completed":
            return task
        if status == "error":
            err = task.get("error") or {}
            detail = err.get("detail") if isinstance(err, dict) else err
            raise ApiError(f"task {task_id} failed: {detail or message or 'unknown error'}")
        if time.monotonic() > deadline:
            raise ApiError(f"task {task_id} still '{status}' after {timeout:.0f}s; "
                           f"check later with `deck.py task {task_id} --wait`")
        time.sleep(interval)


def get_deck(deck_id: str) -> dict:
    return request("GET", f"{P}/{urllib.parse.quote(deck_id)}")


def try_get(path: str) -> Any:
    """GET that treats 404/422 as 'nothing there' (None) instead of an error."""
    try:
        return request("GET", path)
    except ApiError as exc:
        if exc.status in (404, 422):
            return None
        raise


def require_yes(a, what: str) -> None:
    """Paid or destructive operations run only with --yes; without it, say what would happen."""
    if not getattr(a, "yes", False):
        raise Refused(f"paid operation: {what}. Re-run with --yes once the user has approved it "
                      "(the CHECKPOINT covers planned spend).")
    print(f"PAID: {what}", file=sys.stderr)


def load_json(path: str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ApiError(f"file not found: {path}") from None
    except ValueError as exc:
        raise ApiError(f"{path} is not valid JSON: {exc}") from None


def slide_at(deck: dict, index: int) -> dict:
    for s in deck.get("slides") or []:
        if s.get("index") == index:
            return s
    raise ApiError(f"slide index {index} does not exist (deck has {len(deck.get('slides') or [])} slides)")


def print_slide_ids(deck: dict) -> None:
    for s in sorted(deck.get("slides") or [], key=lambda s: s.get("index", 0)):
        print(f"{s.get('index')} → {s.get('id')}  {s.get('layout', '')}")


# ------------------------------------------------------------------ commands

def cmd_whoami(a) -> int:
    res = request("GET", f"{T}/all?page=1&page_size=1")
    print(f"key OK at {_base()} ({res.get('total')} templates visible)")
    return 0


def cmd_templates(a) -> int:
    res = request("GET", f"{T}/all?page=1&page_size=100")
    for t in res.get("items", []):
        flag = "built-in" if t.get("is_default") else "user"
        print(f"{t.get('id', ''):<40} {flag:<9} {t.get('layout_count', 0):>3} layouts  {t.get('name', '')}")
    print(f"total: {res.get('total')}")
    return 0


def cmd_layouts(a) -> int:
    template = request("GET", f"{T}/{urllib.parse.quote(a.template_id)}")
    rows = decklib.layout_rows(template)
    for layout_id, description, avatar in rows:
        print(f"{layout_id:<36} {'[avatar]' if avatar else '        '} {description}")
    print(f"{len(rows)} layouts")
    return 0


def cmd_list(a) -> int:
    decks = request("GET", f"{P}/all?include_slides=false")
    query = (a.query or "").lower()
    shown = 0
    for d in decks if isinstance(decks, list) else []:
        title = d.get("title") or ""
        if query and query not in title.lower():
            continue
        shown += 1
        print(f"{d.get('id')}  {str(d.get('created_at', ''))[:16]:<16}  {d.get('n_slides', '?'):>3} slides  "
              f"{d.get('source') or 'generated':<9}  {title}")
    print(f"{shown} presentation(s)")
    return 0


def cmd_show(a) -> int:
    for line in decklib.summarise_deck(get_deck(a.id)):
        print(line)
    return 0


def cmd_pull(a) -> int:
    deck = get_deck(a.id)
    dest = Path(a.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(deck, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {dest} ({len(deck.get('slides') or [])} slides)")
    return 0


def cmd_task(a) -> int:
    task = wait_task(a.task_id, timeout=a.timeout) if a.wait else request(
        "GET", f"{TASK_STATUS}/{urllib.parse.quote(a.task_id)}")
    out(task)
    return 0


def cmd_generate(a) -> int:
    try:
        body = decklib.build_generate_body(load_json(a.spec))
    except ValueError as exc:
        raise ApiError(f"invalid spec {a.spec}: {exc}") from None
    require_yes(a, f"generate a {len(body['slides_markdown'])}-slide deck with the backend LLM "
                   f"(template {body['template']}, n_images={body.get('n_images', 'auto')}, "
                   f"n_videos={body.get('n_videos', 'auto')})")
    task = request("POST", f"{P}/generate/async", body)
    print(f"task {task.get('id')} queued", file=sys.stderr)
    if a.wait:
        task = wait_task(str(task.get("id")), timeout=a.timeout)
        data = task.get("data") or {}
        if data.get("presentation_id"):
            print(f"presentation_id: {data['presentation_id']}")
    out(task)
    return 0


def cmd_duplicate(a) -> int:
    copy = request("POST", f"{P}/{urllib.parse.quote(a.id)}/duplicate")
    print(f"duplicate: {copy.get('id')}  (original {a.id} untouched)")
    return 0


def cmd_edit(a) -> int:
    deck = get_deck(a.id)
    patch = load_json(a.patch)
    errors = decklib.check_patch(deck, patch, allow_new_keys=a.allow_new_keys)
    if errors:
        raise ApiError("patch rejected, nothing sent:\n  " + "\n  ".join(errors))
    targeted = {item["index"] for item in patch["slides"]}
    quoted = urllib.parse.quote(a.id)
    media = decklib.media_slide_indexes(try_get(f"{P}/{quoted}/speaker-notes/tts"),
                                        try_get(f"{P}/{quoted}/videos")) & targeted
    if media and not a.yes:
        listed = ", ".join(map(str, sorted(media)))
        raise Refused(f"slide(s) {listed} have narration audio or avatar videos. /presentation/edit recreates "
                      "each patched slide, so that media would be deleted. Re-run with --yes, then regenerate "
                      f"narration/avatars for slide(s) {listed}.")
    res = request("POST", f"{P}/edit", {"presentation_id": a.id, "slides": patch["slides"],
                                        "export_as": a.export_as})
    print(f"edited {len(targeted)} slide(s); export: {res.get('path')}")
    print("slide ids changed for every patched slide; current ids:")
    print_slide_ids(get_deck(a.id))
    return 0


def cmd_slide_edit(a) -> int:
    require_yes(a, f"backend LLM re-lays-out and rewrites slide {a.index} (may fetch new images)")
    deck = get_deck(a.id)
    if deck.get("source") == "pptx":
        raise ApiError("this deck was imported from PowerPoint: the app refuses AI slide edits on it. "
                       "Use deck.py edit (content patches) instead.")
    slide = slide_at(deck, a.index)
    res = request("POST", f"{PPT}/slide/edit", {"id": slide.get("id"), "prompt": a.prompt})
    print(f"slide {a.index}: new id {res.get('id')}  layout {res.get('layout')}  "
          "(direct edits made to this slide before are gone; re-pull before patching)")
    return 0


def _update_slides(deck: dict, slides: list[dict]) -> None:
    request("PATCH", f"{P}/update", decklib.update_body(deck, slides))
    print_slide_ids({"slides": slides})


def cmd_clone_slide(a) -> int:
    deck = get_deck(a.id)
    try:
        slides = decklib.slides_clone(deck, a.index, after=a.after)
    except ValueError as exc:
        raise ApiError(str(exc)) from None
    _update_slides(deck, slides)
    return 0


def cmd_drop_slide(a) -> int:
    deck = get_deck(a.id)
    try:
        slides = decklib.slides_drop(deck, a.indexes)
    except ValueError as exc:
        raise ApiError(str(exc)) from None
    _update_slides(deck, slides)
    return 0


def cmd_upload(a) -> int:
    if not Path(a.file).is_file():
        raise ApiError(f"file not found: {a.file}")
    res = request("POST", f"{PPT}/images/upload", files={"file": a.file})
    print(res.get("file_url") or res.get("path"))
    return 0


def cmd_images_search(a) -> int:
    query = urllib.parse.urlencode({"query": a.query, "limit": a.limit})
    for url in request("GET", f"{PPT}/images/search?{query}") or []:
        print(url)
    return 0


def cmd_slots(a) -> int:
    deck = load_json(a.deck)
    report = load_json(a.report) if a.report else None
    slots = decklib.image_slots(deck, report)
    for s in slots:
        box = f"{s['box']['w']:.0f}x{s['box']['h']:.0f}" if s["box"] else "?"
        print(f"{s['index']:>2}  {'.'.join(map(str, s['path'])):<40} {box:>9}  {s['url']}")
    print(f"{len(slots)} image slot(s)" + ("" if report else " (pass a render report for slot sizes)"))
    return 0


def _indexes(raw: str | None) -> list[int] | None:
    if not raw:
        return None
    try:
        return [int(x) for x in raw.split(",") if x.strip()]
    except ValueError:
        raise ApiError(f"--slides must be comma-separated indexes, got {raw!r}") from None


def _slides_desc(indexes: list[int] | None, default: str) -> str:
    return f"{len(indexes)} slide(s) ({','.join(map(str, indexes))})" if indexes else default


def _task_or_wait(a, task: dict) -> int:
    if a.wait:
        task = wait_task(str(task.get("id")), timeout=a.timeout)
    else:
        print(f"task {task.get('id')} queued; poll with `deck.py task {task.get('id')} --wait`", file=sys.stderr)
    out(task)
    return 0


def cmd_notes(a) -> int:
    body = {"regenerate": a.regenerate, "verbosity": a.verbosity}
    slides = _indexes(a.slides)
    if slides is not None:
        body = {"slide_indexes": slides, **body}
    deck = request("POST", f"{P}/{urllib.parse.quote(a.id)}/speaker-notes", body, timeout=1800)
    for s in sorted(deck.get("slides") or [], key=lambda s: s.get("index", 0)):
        note = " ".join(str(s.get("speaker_note") or "").split())
        print(f"{s.get('index'):>2}  {note[:160]}{'…' if len(note) > 160 else ''}")
    return 0


def cmd_notes_set(a) -> int:
    notes = load_json(a.notes)
    if not isinstance(notes, list) or not notes or not all(
            isinstance(n, dict) and isinstance(n.get("slide_index"), int) and isinstance(n.get("speaker_note"), str)
            for n in notes):
        raise ApiError(f"{a.notes} must be a list of {{\"slide_index\": int, \"speaker_note\": str}}")
    request("PUT", f"{P}/{urllib.parse.quote(a.id)}/speaker-notes", {"notes": notes})
    print(f"updated {len(notes)} speaker note(s)")
    return 0


def cmd_tts(a) -> int:
    slides = _indexes(a.slides)
    require_yes(a, f"text-to-speech narration in {a.language} on "
                   f"{_slides_desc(slides, 'every slide with a speaker note')}")
    body: dict[str, Any] = {"language": a.language, "regenerate": a.regenerate}
    if slides is not None:
        body["slide_indexes"] = slides
    if a.voice:
        body["voice"] = a.voice
    return _task_or_wait(a, request("POST", f"{P}/{urllib.parse.quote(a.id)}/speaker-notes/tts/async", body))


def cmd_portrait(a) -> int:
    path = f"{P}/{urllib.parse.quote(a.id)}/videos/portrait"
    if a.set:
        if not Path(a.set).is_file():
            raise ApiError(f"file not found: {a.set}")
        res = request("PUT", path, files={"file": a.set})
    else:
        res = try_get(path)
        if res is None:
            print("no portrait set for this deck (set one with --set FILE, or in the app's Presenter step)")
            return 0
    print(f"portrait: {res.get('url')} {res.get('width')}x{res.get('height')}")
    return 0


def cmd_placeholder(a) -> int:
    res = request("POST", f"{P}/{urllib.parse.quote(a.id)}/videos/{a.index}/placeholder")
    print(f"slide {a.index}: avatar placeholder at {res.get('placeholder')} "
          "(fallback slot: re-render and check 'covers presenter')")
    return 0


def cmd_avatars(a) -> int:
    slides = _indexes(a.slides)
    require_yes(a, f"lip-synced avatar videos (OpenRouter/HeyGen credits) on "
                   f"{_slides_desc(slides, 'every slide with a placeholder and current narration')}")
    body: dict[str, Any] = {"force": a.force}
    if slides is not None:
        body = {"slide_indices": slides, **body}
    if a.language:
        body["language"] = a.language
    return _task_or_wait(a, request("POST", f"{P}/{urllib.parse.quote(a.id)}/videos/generate", body))


def cmd_video(a) -> int:
    require_yes(a, f"narrated MP4 render in {a.language}" + (" with avatars" if a.avatars else "")
                + " (also narrates slides that have no audio yet)")
    body: dict[str, Any] = {"language": a.language, "avatars": a.avatars, "animate": a.animate}
    if a.subtitles:
        body["subtitles"] = a.subtitles
    return _task_or_wait(a, request("POST", f"{P}/{urllib.parse.quote(a.id)}/video-export/async", body))


def _download(path: str, dest: Path) -> None:
    data = request("GET", path if path.startswith("/") else f"/{path}", raw=True)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    print(f"wrote {dest} ({len(data)} bytes)")


def cmd_export(a) -> int:
    res = request("POST", f"{P}/{urllib.parse.quote(a.id)}/export", {"export_as": a.export_as}, timeout=1800)
    path = str(res.get("path") or "")
    print(f"exported: {path}")
    if path:
        _download(path, Path(a.out) if a.out else Path(Path(path).name))
    return 0


def cmd_download(a) -> int:
    _download(a.path, Path(a.out))
    return 0


def cmd_image_generate(a) -> int:
    require_yes(a, "one AI image from the configured image provider")
    out(request("GET", f"{PPT}/images/generate?{urllib.parse.urlencode({'prompt': a.prompt})}"))
    return 0


def cmd_gate(a) -> int:
    ok, reasons = decklib.gate(load_json(a.scorecard), load_json(a.report), min_score=a.min)
    print("PASS: every slide sourced, all scores >= {0}, 0 measured issues".format(a.min) if ok else "FAIL:")
    for r in reasons:
        print(f"  - {r}")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="deck.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    s = ap.add_subparsers(dest="cmd", required=True)
    s.add_parser("whoami").set_defaults(fn=cmd_whoami)
    s.add_parser("templates").set_defaults(fn=cmd_templates)
    p = s.add_parser("layouts"); p.add_argument("template_id"); p.set_defaults(fn=cmd_layouts)
    p = s.add_parser("list"); p.add_argument("--query"); p.set_defaults(fn=cmd_list)
    p = s.add_parser("show"); p.add_argument("id"); p.set_defaults(fn=cmd_show)
    p = s.add_parser("pull"); p.add_argument("id"); p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_pull)
    p = s.add_parser("task"); p.add_argument("task_id"); p.add_argument("--wait", action="store_true")
    p.add_argument("--timeout", type=float, default=3600); p.set_defaults(fn=cmd_task)

    p = s.add_parser("generate"); p.add_argument("--spec", required=True); p.add_argument("--wait", action="store_true")
    p.add_argument("--timeout", type=float, default=3600); p.add_argument("--yes", action="store_true")
    p.set_defaults(fn=cmd_generate)
    p = s.add_parser("duplicate"); p.add_argument("id"); p.set_defaults(fn=cmd_duplicate)
    p = s.add_parser("edit"); p.add_argument("id"); p.add_argument("patch")
    p.add_argument("--allow-new-keys", action="store_true"); p.add_argument("--yes", action="store_true")
    p.add_argument("--export-as", choices=("pptx", "pdf"), default="pptx"); p.set_defaults(fn=cmd_edit)
    p = s.add_parser("slide-edit"); p.add_argument("id"); p.add_argument("index", type=int); p.add_argument("prompt")
    p.add_argument("--yes", action="store_true"); p.set_defaults(fn=cmd_slide_edit)
    p = s.add_parser("clone-slide"); p.add_argument("id"); p.add_argument("index", type=int)
    p.add_argument("--after", type=int, required=True); p.set_defaults(fn=cmd_clone_slide)
    p = s.add_parser("drop-slide"); p.add_argument("id"); p.add_argument("indexes", type=int, nargs="+")
    p.set_defaults(fn=cmd_drop_slide)
    p = s.add_parser("upload"); p.add_argument("file"); p.set_defaults(fn=cmd_upload)
    p = s.add_parser("images-search"); p.add_argument("query"); p.add_argument("--limit", type=int, default=6)
    p.set_defaults(fn=cmd_images_search)
    p = s.add_parser("slots"); p.add_argument("deck"); p.add_argument("report", nargs="?")
    p.set_defaults(fn=cmd_slots)

    def waitable(p):
        p.add_argument("--yes", action="store_true"); p.add_argument("--wait", action="store_true")
        p.add_argument("--timeout", type=float, default=3600)

    p = s.add_parser("notes"); p.add_argument("id"); p.add_argument("--slides"); p.add_argument("--regenerate",
                                                                                                action="store_true")
    p.add_argument("--verbosity", choices=("low", "medium", "high", "very-high"), default="high")
    p.set_defaults(fn=cmd_notes)
    p = s.add_parser("notes-set"); p.add_argument("id"); p.add_argument("notes"); p.set_defaults(fn=cmd_notes_set)
    p = s.add_parser("tts"); p.add_argument("id"); p.add_argument("--language", required=True)
    p.add_argument("--voice"); p.add_argument("--slides"); p.add_argument("--regenerate", action="store_true")
    waitable(p); p.set_defaults(fn=cmd_tts)
    p = s.add_parser("portrait"); p.add_argument("id"); p.add_argument("--set"); p.set_defaults(fn=cmd_portrait)
    p = s.add_parser("placeholder"); p.add_argument("id"); p.add_argument("index", type=int)
    p.set_defaults(fn=cmd_placeholder)
    p = s.add_parser("avatars"); p.add_argument("id"); p.add_argument("--slides"); p.add_argument("--language")
    p.add_argument("--force", action="store_true"); waitable(p); p.set_defaults(fn=cmd_avatars)
    p = s.add_parser("video"); p.add_argument("id"); p.add_argument("--language", required=True)
    p.add_argument("--avatars", action="store_true"); p.add_argument("--animate", action="store_true")
    p.add_argument("--subtitles", choices=("soft", "burned")); waitable(p); p.set_defaults(fn=cmd_video)
    p = s.add_parser("export"); p.add_argument("id"); p.add_argument("--as", dest="export_as",
                                                                     choices=("pptx", "pdf"), required=True)
    p.add_argument("--out"); p.set_defaults(fn=cmd_export)
    p = s.add_parser("download"); p.add_argument("path"); p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_download)
    p = s.add_parser("image-generate"); p.add_argument("prompt"); p.add_argument("--yes", action="store_true")
    p.set_defaults(fn=cmd_image_generate)
    p = s.add_parser("gate"); p.add_argument("scorecard"); p.add_argument("report")
    p.add_argument("--min", type=int, default=4); p.set_defaults(fn=cmd_gate)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.fn(args) or 0)
    except ApiError as exc:
        print(f"error: {exc.args[0] if exc.args else exc}", file=sys.stderr)
        return 1
    except Refused as exc:
        print(f"refused: {exc.args[0] if exc.args else exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
