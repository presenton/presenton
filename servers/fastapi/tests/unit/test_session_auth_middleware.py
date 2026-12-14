import asyncio
import json
import uuid

import pytest
from starlette.requests import Request
from starlette.responses import Response

from api import middlewares
from api.middlewares import SessionAuthMiddleware
from api.v1.auth.principal import AuthPrincipal


def test_only_shared_app_data_asset_prefixes_do_not_require_auth():
    middleware = SessionAuthMiddleware(app=None)

    assert middleware._requires_auth("/app_data/images/photo.png") is True
    assert middleware._requires_auth("/app_data/fonts/embedded/font.ttf") is False
    assert (
        middleware._requires_auth("/app_data/pptx-to-html/session/fonts/font.ttf")
        is True
    )
    assert (
        middleware._requires_auth("/app_data/templates/default/thumbnail.png") is False
    )
    assert (
        middleware._requires_auth("/app_data/pptx-to-html/session/images/image.png")
        is True
    )


def test_other_app_data_prefixes_still_require_auth():
    middleware = SessionAuthMiddleware(app=None)

    assert middleware._requires_auth("/app_data/uploads/source.pptx") is True
    assert middleware._requires_auth("/app_data/exports/deck.pdf") is True


def test_presenton_provider_endpoints_require_a_local_session():
    middleware = SessionAuthMiddleware(app=None)

    assert middleware._requires_auth("/api/v1/auth/presenton/status") is True
    assert middleware._requires_auth("/api/v1/auth/presenton/device/start") is True
    assert middleware._requires_auth("/api/v1/auth/presenton/device/poll") is True


def test_auth_disabled_runtime_still_checks_presenton_cloud_proxy(monkeypatch):
    captured = {}

    class SessionContext:
        async def __aenter__(self):
            return "desktop-session"

        async def __aexit__(self, *_args):
            return None

    async def proxy(request, session, user, **kwargs):
        captured.update(request=request, session=session, user=user, kwargs=kwargs)
        return Response("cloud-response")

    async def unexpected_next(_request):
        raise AssertionError("A cloud response must bypass the local route")

    monkeypatch.setattr(middlewares, "is_disable_auth_enabled", lambda: True)
    monkeypatch.setattr(middlewares, "async_session_maker", SessionContext)
    monkeypatch.setattr(
        middlewares,
        "maybe_proxy_presenton_cloud_request",
        proxy,
    )

    request = Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/ppt/presentation/create",
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 1234),
            "server": ("127.0.0.1", 5001),
        }
    )
    response = asyncio.run(
        SessionAuthMiddleware(app=None).dispatch(request, unexpected_next)
    )

    assert response.body == b"cloud-response"
    assert captured["session"] == "desktop-session"
    assert captured["user"] is None
    assert captured["kwargs"] == {"allow_unowned": True}


@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/ppt/template/mcp-upload",
        "/api/v1/ppt/template/init",
        "/api/v1/ppt/template/async",
    ],
)
def test_template_generation_routes_allow_authenticated_normal_users(monkeypatch, path):
    class Session:
        async def scalar(self, _query):
            return 1

    class SessionContext:
        async def __aenter__(self):
            return Session()

        async def __aexit__(self, *_args):
            return None

    user_id = uuid.uuid4()

    async def resolve_principal(_request, _session):
        return (
            AuthPrincipal(
                user_id=user_id,
                username="normal-user",
                is_admin=False,
                method="jwt",
            ),
            object(),
        )

    async def call_next(request):
        assert request.state.auth_principal.user_id == user_id
        assert request.state.auth_principal.is_admin is False
        return Response("template route reached", status_code=200)

    async def no_cloud_proxy(*_args, **_kwargs):
        return None

    monkeypatch.setattr(middlewares, "is_disable_auth_enabled", lambda: False)
    monkeypatch.setattr(middlewares, "async_session_maker", SessionContext)
    monkeypatch.setattr(middlewares, "resolve_request_principal", resolve_principal)
    monkeypatch.setattr(
        middlewares, "maybe_proxy_presenton_cloud_request", no_cloud_proxy
    )
    request = Request(
        {
            "type": "http",
            "method": "POST",
            "scheme": "http",
            "path": path,
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 1234),
            "server": ("127.0.0.1", 5001),
        }
    )

    response = asyncio.run(
        SessionAuthMiddleware(app=None).dispatch(request, call_next)
    )

    assert response.status_code == 200
    assert response.body == b"template route reached"


def test_api_keys_cannot_access_browser_admin_routes(monkeypatch):
    class Session:
        async def scalar(self, _query):
            return 1

    class SessionContext:
        async def __aenter__(self):
            return Session()

        async def __aexit__(self, *_args):
            return None

    async def resolve_principal(_request, _session):
        return (
            AuthPrincipal(
                user_id=uuid.uuid4(),
                username="admin",
                is_admin=True,
                method="api_key",
            ),
            object(),
        )

    async def unexpected_next(_request):
        raise AssertionError("API keys must not reach admin configuration routes")

    monkeypatch.setattr(middlewares, "is_disable_auth_enabled", lambda: False)
    monkeypatch.setattr(middlewares, "async_session_maker", SessionContext)
    monkeypatch.setattr(middlewares, "resolve_request_principal", resolve_principal)
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "scheme": "http",
            "path": "/api/v1/admin/provider-settings",
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 1234),
            "server": ("127.0.0.1", 5001),
        }
    )

    response = asyncio.run(
        SessionAuthMiddleware(app=None).dispatch(request, unexpected_next)
    )

    assert response.status_code == 403
    assert json.loads(response.body) == {"detail": "Admin browser session required"}


@pytest.mark.parametrize(("path", "request_method"), [
    ("/api/v1/admin/codex/models", "GET"),
    ("/api/v1/ppt/openai/models/available", "POST"),
    ("/api/v1/ppt/images/test", "POST"),
    ("/api/v1/ppt/openrouter/providers/available", "POST"),
    ("/api/v1/ppt/ollama/models/available", "GET"),
])
@pytest.mark.parametrize(("method", "admin", "status", "disabled"), [
    ("jwt", False, 403, False), ("api_key", False, 403, False),
    ("api_key", True, 403, False), ("jwt", True, 200, False),
    ("jwt", False, 200, True),
])
def test_custom_provider_discovery_requires_admin_browser_session(monkeypatch, path, request_method, method, admin, status, disabled):
    class Session:
        async def scalar(self, _query):
            return 1

    class SessionContext:
        async def __aenter__(self):
            return Session()

        async def __aexit__(self, *_args):
            return None

    async def resolve_principal(_request, _session):
        return AuthPrincipal(user_id=uuid.uuid4(), username="control", is_admin=admin, method=method), None

    async def no_cloud_proxy(*_args, **_kwargs):
        return None

    async def call_next(_request):
        assert status == 200, "Unprivileged discovery reached the network-capable route"
        return Response("provider control")

    monkeypatch.setattr(middlewares, "is_disable_auth_enabled", lambda: disabled)
    monkeypatch.setattr(middlewares, "async_session_maker", SessionContext)
    monkeypatch.setattr(middlewares, "resolve_request_principal", resolve_principal)
    monkeypatch.setattr(middlewares, "maybe_proxy_presenton_cloud_request", no_cloud_proxy)
    request = Request({"type": "http", "method": request_method, "scheme": "http", "path": path,
                       "query_string": b"", "headers": [], "client": ("127.0.0.1", 1234),
                       "server": ("127.0.0.1", 5001)})
    response = asyncio.run(SessionAuthMiddleware(app=None).dispatch(request, call_next))
    assert response.status_code == status


def _dispatch_with_principal(monkeypatch, *, method, path, principal, call_next):
    class Session:
        async def scalar(self, _query):
            return 1

    class SessionContext:
        async def __aenter__(self):
            return Session()

        async def __aexit__(self, *_args):
            return None

    async def resolve_principal(_request, _session):
        return principal, None

    async def no_cloud_proxy(*_args, **_kwargs):
        return None

    monkeypatch.setattr(middlewares, "is_disable_auth_enabled", lambda: False)
    monkeypatch.setattr(middlewares, "async_session_maker", SessionContext)
    monkeypatch.setattr(middlewares, "resolve_request_principal", resolve_principal)
    monkeypatch.setattr(
        middlewares, "maybe_proxy_presenton_cloud_request", no_cloud_proxy
    )
    request = Request(
        {
            "type": "http",
            "method": method,
            "scheme": "http",
            "path": path,
            "query_string": b"",
            "headers": [],
            "client": ("127.0.0.1", 1234),
            "server": ("127.0.0.1", 5001),
        }
    )
    return asyncio.run(SessionAuthMiddleware(app=None).dispatch(request, call_next))


@pytest.mark.parametrize(
    ("path", "username", "is_admin", "method"),
    [
        ("/api/v1/ppt/fonts/check", "admin", True, "api_key"),
        ("/api/v1/ppt/fonts/check", "normal-user", False, "jwt"),
        ("/api/v1/ppt/fonts/check/", "normal-user", False, "jwt"),
    ],
)
def test_fonts_check_allows_any_authenticated_principal(
    monkeypatch, path, username, is_admin, method
):
    async def call_next(request):
        assert request.state.auth_principal.method == method
        return Response("fonts check reached", status_code=200)

    response = _dispatch_with_principal(
        monkeypatch,
        method="POST",
        path=path,
        principal=AuthPrincipal(
            user_id=uuid.uuid4(),
            username=username,
            is_admin=is_admin,
            method=method,
        ),
        call_next=call_next,
    )

    assert response.status_code == 200
    assert response.body == b"fonts check reached"


@pytest.mark.parametrize(
    ("path", "request_method"),
    [
        ("/api/v1/ppt/fonts/upload", "POST"),
        ("/api/v1/ppt/fonts/upload/", "POST"),
        ("/api/v1/ppt/fonts/delete/x", "DELETE"),
    ],
)
@pytest.mark.parametrize(
    ("username", "is_admin", "method"),
    [
        ("admin-api-key", True, "api_key"),
        ("normal-user", False, "jwt"),
    ],
)
def test_fonts_write_requires_admin_browser_session(
    monkeypatch, path, request_method, username, is_admin, method
):
    async def unexpected_next(_request):
        raise AssertionError("Font mutations must not reach the route")

    response = _dispatch_with_principal(
        monkeypatch,
        method=request_method,
        path=path,
        principal=AuthPrincipal(
            user_id=uuid.uuid4(),
            username=username,
            is_admin=is_admin,
            method=method,
        ),
        call_next=unexpected_next,
    )

    assert response.status_code == 403
    assert json.loads(response.body) == {"detail": "Admin browser session required"}


@pytest.mark.parametrize(
    ("path", "request_method"),
    [
        ("/api/v1/ppt/fonts/upload", "POST"),
        ("/api/v1/ppt/fonts/delete/x", "DELETE"),
    ],
)
def test_fonts_write_allows_admin_browser_session(monkeypatch, path, request_method):
    async def call_next(_request):
        return Response("font mutation reached", status_code=200)

    response = _dispatch_with_principal(
        monkeypatch,
        method=request_method,
        path=path,
        principal=AuthPrincipal(
            user_id=uuid.uuid4(),
            username="admin",
            is_admin=True,
            method="jwt",
        ),
        call_next=call_next,
    )

    assert response.status_code == 200
    assert response.body == b"font mutation reached"


def test_unlisted_fonts_routes_stay_available_to_normal_users(monkeypatch):
    async def call_next(_request):
        return Response("fonts list reached", status_code=200)

    response = _dispatch_with_principal(
        monkeypatch,
        method="GET",
        path="/api/v1/ppt/fonts/list",
        principal=AuthPrincipal(
            user_id=uuid.uuid4(),
            username="normal-user",
            is_admin=False,
            method="jwt",
        ),
        call_next=call_next,
    )

    assert response.status_code == 200
    assert response.body == b"fonts list reached"
