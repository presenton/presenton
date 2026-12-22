"""Webhooks of regular users must not reach the server's own network."""

import asyncio
import socket
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from enums.webhook_event import WebhookEvent
from models.sql.user import User
from models.sql.webhook_subscription import WebhookSubscription
from services import webhook_service
from services.webhook_service import WebhookService

EVENT = WebhookEvent.PRESENTATION_GENERATION_COMPLETED


@pytest.fixture(autouse=True)
def default_environment(monkeypatch):
    monkeypatch.delenv("ALLOW_PRIVATE_WEBHOOKS", raising=False)


@pytest.fixture
def receiver():
    """A service on the server's own network."""
    received = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            received.append((self.path, self.headers.get("Authorization")))
            self.send_response(307 if self.path == "/redirect" else 200)
            if self.path == "/redirect":
                self.send_header("Location", f"http://127.0.0.2:{self.server.server_port}/")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    server.received = received
    yield server
    server.shutdown()
    server.server_close()


def _deliver(monkeypatch, url, owner):
    """Store a webhook for ``owner`` and send one event through the service."""

    async def run():
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        session_maker = async_sessionmaker(engine, expire_on_commit=False)
        async with engine.begin() as connection:
            await connection.run_sync(User.__table__.create)
            await connection.run_sync(WebhookSubscription.__table__.create)

        owner_id = None if owner is None else uuid.uuid4()
        async with session_maker() as session:
            if owner_id is not None:
                session.add(
                    User(
                        id=owner_id,
                        username=owner,
                        hashed_password="unused",
                        is_superuser=owner == "admin",
                    )
                )
                await session.commit()
            session.add(
                WebhookSubscription(
                    owner_id=owner_id, url=url, secret="secret", event=EVENT.value
                )
            )
            await session.commit()

        async def get_session():
            async with session_maker() as session:
                yield session

        monkeypatch.setattr(webhook_service, "get_async_session", get_session)
        try:
            await WebhookService.send_webhook(EVENT, {"id": "1"})
        finally:
            await engine.dispose()

    asyncio.run(run())


def test_regular_user_cannot_reach_internal_address(monkeypatch, receiver):
    _deliver(monkeypatch, f"http://127.0.0.1:{receiver.server_port}/", "member")
    assert receiver.received == []


@pytest.mark.parametrize("owner", ["admin", None])
def test_admin_and_single_user_webhooks_keep_working(monkeypatch, receiver, owner):
    _deliver(monkeypatch, f"http://127.0.0.1:{receiver.server_port}/", owner)
    assert receiver.received == [("/", "Bearer secret")]


def test_opt_out_allows_every_user(monkeypatch, receiver):
    monkeypatch.setenv("ALLOW_PRIVATE_WEBHOOKS", "true")
    _deliver(monkeypatch, f"http://127.0.0.1:{receiver.server_port}/", "member")
    assert receiver.received == [("/", "Bearer secret")]


def test_dns_name_for_internal_address_is_blocked(monkeypatch, receiver):
    real_getaddrinfo = socket.getaddrinfo
    lookups = []

    def fake_getaddrinfo(host, port, *args, **kwargs):
        if host != "rebind.test":
            return real_getaddrinfo(host, port, *args, **kwargs)
        lookups.append(host)
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    _deliver(monkeypatch, f"http://rebind.test:{receiver.server_port}/", "member")
    assert lookups
    assert receiver.received == []


def test_public_address_is_delivered_but_not_its_internal_redirect(
    monkeypatch, receiver
):
    checked = []

    def only_first_address_is_public(address):
        checked.append(address)
        return address == "127.0.0.1"

    monkeypatch.setattr(webhook_service, "_is_public_ip", only_first_address_is_public)
    _deliver(monkeypatch, f"http://127.0.0.1:{receiver.server_port}/redirect", "member")
    assert receiver.received == [("/redirect", "Bearer secret")]
    assert checked == ["127.0.0.1", "127.0.0.2"]


@pytest.mark.parametrize(
    ("address", "expected"),
    [
        ("1.1.1.1", True),
        ("2606:4700:4700::1111", True),
        ("127.0.0.1", False),
        ("10.0.0.1", False),
        ("169.254.169.254", False),
        ("0.0.0.0", False),
        ("224.0.0.1", False),
        ("::1", False),
        ("fe80::1%eth0", False),
        ("::ffff:10.0.0.1", False),
        ("64:ff9b::a9fe:a9fe", False),
        ("::169.254.169.254", False),
    ],
)
def test_public_address_check(address, expected):
    assert webhook_service._is_public_ip(address) is expected
