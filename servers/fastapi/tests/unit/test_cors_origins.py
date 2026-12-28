"""Only configured browser origins may call the API across origins."""

import runpy

import pytest
from fastapi.testclient import TestClient

import api.main as api_main


SETTINGS_PATH = "/api/v1/admin/provider-settings"
OPENAPI_PATH = "/openapi.json"
ALLOWED = "https://app.example.com"
NEXT_ORIGIN = "http://127.0.0.1:40001"


@pytest.fixture
def build_client(monkeypatch, tmp_path):
    for name in ("NEXT_PUBLIC_URL", "CORS_ALLOWED_ORIGINS", "PRESENTON_ELECTRON"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setenv("USER_CONFIG_PATH", str(tmp_path / "userConfig.json"))
    monkeypatch.setenv("DISABLE_AUTH", "true")

    def build(**env):
        for name, value in env.items():
            monkeypatch.setenv(name, value)
        # CORS is configured while the module loads. Run a private copy so the
        # shared ``api.main`` used by other tests keeps its own app.
        app = runpy.run_path(api_main.__file__)["app"]
        return TestClient(app)

    return build


def _preflight(client, origin):
    return client.options(
        SETTINGS_PATH,
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "content-type",
        },
    )


def _assert_blocked(client, origin):
    preflight = _preflight(client, origin)
    assert preflight.status_code == 400
    assert "access-control-allow-origin" not in preflight.headers
    for cookies in ({}, {"Cookie": "presenton_session=token"}):
        response = client.get(OPENAPI_PATH, headers={"Origin": origin, **cookies})
        assert "access-control-allow-origin" not in response.headers


def _assert_allowed(client, origin):
    preflight = _preflight(client, origin)
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == origin
    response = client.get(OPENAPI_PATH, headers={"Origin": origin})
    assert response.headers["access-control-allow-origin"] == origin
    assert response.headers["access-control-allow-credentials"] == "true"


@pytest.mark.parametrize("origin", ["https://evil.example", "null"])
def test_unconfigured_server_rejects_cross_origin_callers(build_client, origin):
    _assert_blocked(build_client(), origin)


def test_same_origin_and_non_browser_requests_need_no_configuration(build_client):
    client = build_client()

    assert client.get(OPENAPI_PATH).status_code == 200
    assert client.get(OPENAPI_PATH, headers={"Origin": "http://testserver"}).status_code == 200


def test_listed_origins_are_allowed_and_others_stay_blocked(build_client):
    client = build_client(
        CORS_ALLOWED_ORIGINS=f" {ALLOWED}/ , http://localhost:3000,, "
    )

    _assert_allowed(client, ALLOWED)
    _assert_allowed(client, "http://localhost:3000")
    _assert_blocked(client, "https://evil.example")
    _assert_blocked(client, "https://app.example.com.evil.example")


def test_desktop_origin_is_kept_alongside_listed_origins(build_client):
    client = build_client(NEXT_PUBLIC_URL=NEXT_ORIGIN, CORS_ALLOWED_ORIGINS=ALLOWED)

    _assert_allowed(client, NEXT_ORIGIN)
    _assert_allowed(client, ALLOWED)
    _assert_blocked(client, "https://evil.example")


@pytest.mark.parametrize("value", ["*", "null", "app.example.com"])
def test_values_that_are_not_exact_origins_are_ignored(build_client, value):
    client = build_client(CORS_ALLOWED_ORIGINS=value)

    _assert_blocked(client, "https://evil.example")
    _assert_blocked(client, "null")


def test_preview_fonts_stay_public_without_configuration(build_client, tmp_path):
    client = build_client()
    (tmp_path / "fonts" / "Deck.otf").write_bytes(b"font")

    response = client.get("/app_data/fonts/Deck.otf", headers={"Origin": "null"})

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
