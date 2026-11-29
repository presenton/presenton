"""Test helpers: a tiny in-process HTTP stub and a runner for deck.main().

    with StubServer({("GET", "/api/v1/ppt/template/all"): (200, {"items": []})}) as stub:
        code, out, err = run_deck(["templates"], base=stub.url)
        assert stub.requests[0]["headers"]["Authorization"] == "Bearer sk-presenton-test.x"

A route value is ``(status, body)`` or a callable ``(request) -> (status, body)``.
``body`` may be JSON-serialisable or ``bytes`` (served as application/octet-stream).
The path match ignores the query string; the full path is kept in ``request["full_path"]``.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from unittest import mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

TEST_KEY = "sk-presenton-test.x"


class RawResponse:
    """A route body sent as-is: control the content type, or claim a longer Content-Length to cut the body short."""

    def __init__(self, body: bytes, content_type: str = "text/html", content_length: int | None = None):
        self.body = body
        self.content_type = content_type
        self.content_length = content_length


class StubServer:
    def __init__(self, routes: dict[tuple[str, str], Any]):
        self.routes = dict(routes)
        self.requests: list[dict] = []
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):  # keep test output quiet
                pass

            def _handle(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                body = None
                if raw and "json" in (self.headers.get("Content-Type") or ""):
                    try:
                        body = json.loads(raw)
                    except ValueError:
                        body = None
                path = self.path.split("?", 1)[0]
                req = {
                    "method": self.command,
                    "path": path,
                    "full_path": self.path,
                    "headers": dict(self.headers),
                    "json": body,
                    "raw": raw,
                }
                stub.requests.append(req)
                route = stub.routes.get((self.command, path))
                if route is None:
                    status, payload = 404, {"detail": f"stub: no route {self.command} {path}"}
                elif callable(route):
                    status, payload = route(req)
                else:
                    status, payload = route
                length = None
                if isinstance(payload, RawResponse):
                    data, ctype, length = payload.body, payload.content_type, payload.content_length
                elif isinstance(payload, bytes):
                    data, ctype = payload, "application/octet-stream"
                else:
                    data, ctype = json.dumps(payload).encode(), "application/json"
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(length if length is not None else len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> "StubServer":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._server.shutdown()
        self._server.server_close()

    def calls(self, method: str, path: str) -> list[dict]:
        return [r for r in self.requests if r["method"] == method and r["path"] == path]


def sequence(*responses: tuple[int, Any]) -> Callable[[dict], tuple[int, Any]]:
    """A route that answers with each response in turn, repeating the last one."""
    state = {"i": 0}

    def route(_req: dict) -> tuple[int, Any]:
        i = min(state["i"], len(responses) - 1)
        state["i"] += 1
        return responses[i]

    return route


def run_deck(argv: list[str], *, base: str = "http://127.0.0.1:9", key: str | None = TEST_KEY,
             cwd: str | None = None) -> tuple[int, str, str]:
    """Run deck.main(argv) with the given env; returns (exit code, stdout, stderr)."""
    import deck  # noqa: WPS433 (imported late so sys.path is set)

    env = {"PRESENTON_BASE_URL": base, "DECK_POLL_INTERVAL": "0.01"}
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.dict(os.environ, env):
        if key is None:
            os.environ.pop("PRESENTON_API_KEY", None)
        else:
            os.environ["PRESENTON_API_KEY"] = key
        prev = os.getcwd()
        if cwd:
            os.chdir(cwd)
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                try:
                    code = deck.main(argv)
                except SystemExit as exc:  # argparse usage errors
                    code = exc.code if isinstance(exc.code, int) else 1
        finally:
            os.chdir(prev)
    return code, out.getvalue(), err.getvalue()
