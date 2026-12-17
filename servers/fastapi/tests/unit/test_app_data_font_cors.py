"""Public preview font assets need anonymous cross-origin reads."""

import pytest
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.testclient import TestClient

from api.v1.auth.assets import is_public_font_asset_path, mount_app_data_assets


NEXT_ORIGIN = "http://127.0.0.1:40001"


@pytest.fixture
def font_client(tmp_path):
    for relative_path, content in {
        "fonts/Deck.otf": b"font",
        "templates/default/static/Inter.ttf": b"font",
        "templates/default/static/thumbnail.png": b"image",
        "images/Slide.otf": b"font",
    }.items():
        file_path = tmp_path / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(content)

    app = FastAPI()
    mount_app_data_assets(app, str(tmp_path))
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[NEXT_ORIGIN],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize(
    "path",
    [
        "/app_data/fonts/Deck.otf",
        "/app_data/templates/default/static/Inter.ttf",
    ],
)
def test_public_font_assets_allow_opaque_origin_font_requests(font_client, path):
    response = font_client.get(path, headers={"Origin": "null"})

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "*"


@pytest.mark.parametrize(
    "path",
    [
        "/app_data/templates/default/static/thumbnail.png",
        "/app_data/images/Slide.otf",
    ],
)
def test_non_font_or_owner_scoped_assets_do_not_get_wildcard_cors(font_client, path):
    response = font_client.get(path, headers={"Origin": "null"})

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_allowed_origin_keeps_explicit_cors_behavior(font_client):
    response = font_client.get(
        "/app_data/fonts/Deck.otf", headers={"Origin": NEXT_ORIGIN}
    )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == NEXT_ORIGIN


@pytest.mark.parametrize(
    "path,expected",
    [
        ("/app_data/fonts/Deck.otf", True),
        ("/app_data/templates/default/static/Inter.ttf", True),
        ("/app_data/templates/default/static/thumbnail.png", False),
        ("/app_data/images/Slide.otf", False),
        ("/app_data/uploads/Deck.otf", False),
        ("/app_data/fonts/%252e%252e/uploads/Deck.otf", False),
    ],
)
def test_is_public_font_asset_path(path, expected):
    assert is_public_font_asset_path(path) is expected
