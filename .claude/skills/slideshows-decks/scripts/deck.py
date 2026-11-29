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
        raise ApiError(f"{method} {path} -> HTTP {exc.code}: {detail}") from None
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
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.fn(args) or 0)
    except ApiError as exc:
        print(f"error: {exc.args[0] if exc.args else exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
