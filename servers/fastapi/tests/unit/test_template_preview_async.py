import asyncio
import os
import uuid
from io import BytesIO
from typing import Any

import pytest
from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from sqlmodel import select

from api.v1.async_tasks.router import API_V1_ASYNC_TASKS_ROUTER
from api.v1.auth.context import reset_current_owner_id, set_current_owner_id
from api.v1.ppt.endpoints import template as template_endpoints
from enums.async_task_status import AsyncTaskStatus
from models.sql.async_task import AsyncTaskModel
from models.sql.user import User
from services import database as _database_events  # noqa: F401
from services.async_tasks import fail_interrupted_async_tasks
from services.database import get_async_session
from templates.preview import FontsUploadAndSlidesPreviewResponse


ASYNC_PREVIEW_PATH = "/api/v1/ppt/template/fonts-upload-and-slides-preview/async"
OWNER_HEADER = "x-test-owner-id"
PPTX_BYTES = b"PK\x03\x04fake-pptx-bytes" + bytes(range(256)) * 64
FONT_BYTES = [b"\x00\x01\x00\x00regular-font", b"OTTOcondensed-font" * 100]
PREVIEW_RESPONSE = FontsUploadAndSlidesPreviewResponse(
    slide_image_urls=[
        "/app_data/images/preview-session/slide-1.png",
        "/app_data/images/preview-session/slide-2.png",
    ],
    pptx_url="/app_data/uploads/deck.pptx",
    modified_pptx_url="/app_data/uploads/deck-modified.pptx",
    fonts={"Brand Sans": "/app_data/fonts/brand-sans.ttf"},
)


class _OwnerContextMiddleware:
    """Stand-in for the auth middleware: owner id comes from a test header."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        owner_id = None
        if scope["type"] == "http":
            for name, value in scope["headers"]:
                if name.decode().lower() == OWNER_HEADER:
                    owner_id = uuid.UUID(value.decode())
        token = set_current_owner_id(owner_id)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_current_owner_id(token)


@pytest.fixture
def env(tmp_path, monkeypatch):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{tmp_path / 'tasks.db'}", poolclass=NullPool
    )
    session_maker = async_sessionmaker(engine, expire_on_commit=False)
    first_id, second_id = uuid.uuid4(), uuid.uuid4()

    async def setup():
        async with engine.begin() as connection:
            await connection.run_sync(User.__table__.create)
            await connection.run_sync(AsyncTaskModel.__table__.create)
        async with session_maker() as session:
            for owner_id, username in ((first_id, "first"), (second_id, "second")):
                session.add(
                    User(
                        id=owner_id,
                        username=username,
                        hashed_password="unused",
                        is_active=True,
                        is_superuser=False,
                        is_verified=True,
                    )
                )
            await session.commit()

    asyncio.run(setup())

    staging_root = tmp_path / "temp"
    monkeypatch.setattr(template_endpoints, "async_session_maker", session_maker)
    monkeypatch.setattr(
        template_endpoints, "get_temp_directory_env", lambda: str(staging_root)
    )

    async def override_session():
        async with session_maker() as session:
            yield session

    app = FastAPI()
    app.include_router(template_endpoints.TEMPLATE_ROUTER, prefix="/api/v1/ppt")
    app.include_router(API_V1_ASYNC_TASKS_ROUTER)
    app.dependency_overrides[get_async_session] = override_session
    app.add_middleware(_OwnerContextMiddleware)

    class Env:
        pass

    result = Env()
    result.app = app
    result.engine = engine
    result.session_maker = session_maker
    result.first_id = first_id
    result.second_id = second_id
    result.staging_root = staging_root
    yield result
    asyncio.run(engine.dispose())


def _all_tasks(env) -> list[AsyncTaskModel]:
    async def run():
        async with env.session_maker() as session:
            return list((await session.scalars(select(AsyncTaskModel))).all())

    return asyncio.run(run())


def _staged_dirs(env) -> list[str]:
    root = template_endpoints._template_preview_upload_root()
    return os.listdir(root) if os.path.isdir(root) else []


def _multipart_files(*, with_fonts: bool = True) -> list[tuple[str, tuple]]:
    files = [
        (
            "pptx_file",
            (
                "Quarterly Deck.pptx",
                PPTX_BYTES,
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            ),
        )
    ]
    if with_fonts:
        files += [
            ("font_files", ("BrandSans.ttf", FONT_BYTES[0], "font/ttf")),
            ("font_files", ("BrandSans-Cond.otf", FONT_BYTES[1], "font/otf")),
        ]
    return files


FORM_DATA = {
    "original_font_names": ["Calibri", "Arial Narrow"],
    "google_font_original_names": ["Georgia"],
    "google_font_replacement_names": ["Merriweather"],
    "google_font_urls": ["https://fonts.googleapis.com/css2?family=Merriweather"],
}


def _recording_handler(calls: list[dict[str, Any]], result: Any = PREVIEW_RESPONSE):
    async def handler(**kwargs):
        pptx_file: UploadFile = kwargs["pptx_file"]
        font_files: list[UploadFile] = kwargs.get("font_files") or []
        calls.append(
            {
                "pptx": (pptx_file.filename, await pptx_file.read(), pptx_file.size),
                "fonts": [
                    (font.filename, await font.read(), font.size) for font in font_files
                ],
                **{
                    key: value
                    for key, value in kwargs.items()
                    if key not in {"pptx_file", "font_files"}
                },
            }
        )
        if isinstance(result, BaseException):
            raise result
        return result

    return handler


def test_async_preview_returns_202_and_pending_task(env, monkeypatch):
    queued: list[tuple[tuple, dict]] = []

    async def capture(*args, **kwargs):
        queued.append((args, kwargs))

    monkeypatch.setattr(template_endpoints, "_run_template_preview_task", capture)

    with TestClient(env.app) as client:
        response = client.post(
            ASYNC_PREVIEW_PATH,
            files=_multipart_files(),
            data=FORM_DATA,
            headers={OWNER_HEADER: str(env.first_id)},
        )

    assert response.status_code == 202
    body = response.json()
    assert body["type"] == "template.preview"
    assert body["status"] == "pending"
    assert body["message"] == "Queued"
    assert body["data"] is None and body["error"] is None

    [task] = _all_tasks(env)
    assert task.id == body["id"]
    assert task.type == template_endpoints.ASYNC_TASK_TYPE_TEMPLATE_PREVIEW
    assert task.status == AsyncTaskStatus.PENDING
    assert task.owner_id == env.first_id

    [(args, kwargs)] = queued
    assert args == (task.id, env.first_id)
    assert kwargs["pptx_filename"] == "Quarterly Deck.pptx"
    assert kwargs["font_filenames"] == ["BrandSans.ttf", "BrandSans-Cond.otf"]
    upload_dir = kwargs["upload_dir"]
    with open(os.path.join(upload_dir, "presentation.pptx"), "rb") as staged:
        assert staged.read() == PPTX_BYTES
    for index, content in enumerate(FONT_BYTES):
        with open(os.path.join(upload_dir, f"font-{index}"), "rb") as staged:
            assert staged.read() == content


def test_background_run_completes_with_handler_response(env, monkeypatch):
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        template_endpoints,
        "upload_fonts_and_slides_preview_handler",
        _recording_handler(calls),
    )

    with TestClient(env.app) as client:
        created = client.post(
            ASYNC_PREVIEW_PATH,
            files=_multipart_files(),
            data=FORM_DATA,
            headers={OWNER_HEADER: str(env.first_id)},
        )
        assert created.status_code == 202
        task_id = created.json()["id"]

        status = client.get(
            f"/api/v1/async-tasks/status/{task_id}",
            headers={OWNER_HEADER: str(env.first_id)},
        )
        # MCP callers get absolute link fields; preview URLs must stay relative.
        mcp_status = client.get(
            f"/api/v1/async-tasks/status/{task_id}",
            headers={
                OWNER_HEADER: str(env.first_id),
                "x-presenton-mcp-request": "1",
            },
        )

    assert status.status_code == 200
    body = status.json()
    assert body["status"] == "completed"
    assert body["message"] == "Completed"
    assert body["error"] is None
    assert body["data"] == PREVIEW_RESPONSE.model_dump(mode="json")
    assert mcp_status.json()["data"] == PREVIEW_RESPONSE.model_dump(mode="json")

    [call] = calls
    assert call["pptx"] == ("Quarterly Deck.pptx", PPTX_BYTES, len(PPTX_BYTES))
    assert call["fonts"] == [
        ("BrandSans.ttf", FONT_BYTES[0], len(FONT_BYTES[0])),
        ("BrandSans-Cond.otf", FONT_BYTES[1], len(FONT_BYTES[1])),
    ]
    assert call["original_font_names"] == ["Calibri", "Arial Narrow"]
    assert call["google_font_original_names"] == ["Georgia"]
    assert call["google_font_replacement_names"] == ["Merriweather"]
    assert call["google_font_names"] is None
    assert call["google_font_urls"] == FORM_DATA["google_font_urls"]
    assert _staged_dirs(env) == []


def test_uploads_reach_handler_after_request_uploads_are_closed(env, monkeypatch):
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        template_endpoints,
        "upload_fonts_and_slides_preview_handler",
        _recording_handler(calls),
    )

    async def run():
        pptx_upload = UploadFile(
            file=BytesIO(PPTX_BYTES), filename="deck.pptx", size=len(PPTX_BYTES)
        )
        font_upload = UploadFile(
            file=BytesIO(FONT_BYTES[0]), filename="Brand.ttf", size=len(FONT_BYTES[0])
        )
        background_tasks = BackgroundTasks()
        token = set_current_owner_id(env.first_id)
        try:
            async with env.session_maker() as session:
                task = await template_endpoints.upload_template_fonts_and_slides_preview_async(
                    background_tasks=background_tasks,
                    pptx_file=pptx_upload,
                    font_files=[font_upload],
                    original_font_names=["Calibri"],
                    google_font_original_names=None,
                    google_font_replacement_names=None,
                    google_font_names=None,
                    google_font_urls=None,
                    sql_session=session,
                )
        finally:
            reset_current_owner_id(token)

        # The request is over: Starlette closes its uploads before the job runs.
        await pptx_upload.close()
        await font_upload.close()
        assert calls == []
        await background_tasks()
        return task.id

    task_id = asyncio.run(run())

    [call] = calls
    assert call["pptx"] == ("deck.pptx", PPTX_BYTES, len(PPTX_BYTES))
    assert call["fonts"] == [("Brand.ttf", FONT_BYTES[0], len(FONT_BYTES[0]))]
    [task] = _all_tasks(env)
    assert task.id == task_id
    assert task.status == AsyncTaskStatus.COMPLETED
    assert task.owner_id == env.first_id
    assert _staged_dirs(env) == []


@pytest.mark.parametrize(
    ("error", "expected_error"),
    [
        (
            HTTPException(status_code=400, detail="Uploaded file is not a valid PPTX"),
            {"status_code": 400, "detail": "Uploaded file is not a valid PPTX"},
        ),
        (
            RuntimeError("chromium crashed at /secret/path"),
            {"status_code": 500, "detail": "Slide preview failed"},
        ),
    ],
)
def test_handler_failure_sets_error(env, monkeypatch, error, expected_error):
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        template_endpoints,
        "upload_fonts_and_slides_preview_handler",
        _recording_handler(calls, result=error),
    )

    with TestClient(env.app) as client:
        created = client.post(
            ASYNC_PREVIEW_PATH,
            files=_multipart_files(with_fonts=False),
            headers={OWNER_HEADER: str(env.first_id)},
        )
        assert created.status_code == 202
        status = client.get(
            f"/api/v1/async-tasks/status/{created.json()['id']}",
            headers={OWNER_HEADER: str(env.first_id)},
        )

    body = status.json()
    assert body["status"] == "error"
    assert body["message"] == "Slide preview failed"
    assert body["error"] == expected_error
    assert body["data"] is None
    assert len(calls) == 1
    assert _staged_dirs(env) == []


def test_preview_task_status_is_owner_isolated(env, monkeypatch):
    monkeypatch.setattr(
        template_endpoints,
        "upload_fonts_and_slides_preview_handler",
        _recording_handler([]),
    )

    with TestClient(env.app) as client:
        created = client.post(
            ASYNC_PREVIEW_PATH,
            files=_multipart_files(with_fonts=False),
            headers={OWNER_HEADER: str(env.first_id)},
        )
        task_id = created.json()["id"]
        own = client.get(
            f"/api/v1/async-tasks/status/{task_id}",
            headers={OWNER_HEADER: str(env.first_id)},
        )
        foreign = client.get(
            f"/api/v1/async-tasks/status/{task_id}",
            headers={OWNER_HEADER: str(env.second_id)},
        )
        foreign_list = client.get(
            "/api/v1/async-tasks",
            params={"type": "template.preview"},
            headers={OWNER_HEADER: str(env.second_id)},
        )

    assert own.status_code == 200
    assert own.json()["status"] == "completed"
    assert foreign.status_code == 404
    assert foreign_list.status_code == 200
    assert foreign_list.json() == []


@pytest.mark.parametrize(
    ("files", "data", "status_code", "detail"),
    [
        (
            [("pptx_file", ("deck.key", PPTX_BYTES, "application/octet-stream"))],
            {},
            400,
            "Invalid file type. Expected PPTX file",
        ),
        (
            [("pptx_file", ("deck.pptx", b"", "application/octet-stream"))],
            {},
            400,
            "The PPTX file is empty",
        ),
        (
            _multipart_files(),
            {"original_font_names": ["Calibri"]},
            400,
            "Number of font files must match number of original font names",
        ),
        (
            _multipart_files(with_fonts=False),
            {"google_font_replacement_names": ["Merriweather"]},
            400,
            "Both Google font replacement names and URLs must be provided together",
        ),
        (
            [
                ("pptx_file", ("deck.pptx", PPTX_BYTES, "application/octet-stream")),
                ("font_files", ("Huge.ttf", b"0" * (10 * 1024 * 1024 + 1), "font/ttf")),
            ],
            {"original_font_names": ["Calibri"]},
            413,
            "Font file exceeded max upload size of 10 MB",
        ),
    ],
)
def test_invalid_uploads_fail_synchronously(
    env, monkeypatch, files, data, status_code, detail
):
    async def unexpected_handler(**_kwargs):
        raise AssertionError("handler must not run for rejected uploads")

    monkeypatch.setattr(
        template_endpoints,
        "upload_fonts_and_slides_preview_handler",
        unexpected_handler,
    )

    with TestClient(env.app) as client:
        response = client.post(
            ASYNC_PREVIEW_PATH,
            files=files,
            data=data,
            headers={OWNER_HEADER: str(env.first_id)},
        )

    assert response.status_code == status_code
    assert response.json()["detail"] == detail
    assert _all_tasks(env) == []
    assert _staged_dirs(env) == []


def test_oversized_pptx_is_rejected_synchronously(env, monkeypatch):
    monkeypatch.setattr(template_endpoints, "TEMPLATE_PREVIEW_MAX_PPTX_BYTES", 1024)

    with TestClient(env.app) as client:
        response = client.post(
            ASYNC_PREVIEW_PATH,
            files=[("pptx_file", ("deck.pptx", b"x" * 1025, "application/octet-stream"))],
            headers={OWNER_HEADER: str(env.first_id)},
        )

    assert response.status_code == 413
    assert _all_tasks(env) == []


def test_interrupted_preview_task_is_failed_on_restart(env):
    async def run():
        async with env.session_maker() as session:
            session.add(
                AsyncTaskModel(
                    owner_id=env.first_id,
                    type=template_endpoints.ASYNC_TASK_TYPE_TEMPLATE_PREVIEW,
                    status=AsyncTaskStatus.PENDING,
                    message="Rendering slide previews",
                )
            )
            await session.commit()
        async with env.session_maker() as session:
            return await fail_interrupted_async_tasks(session)

    assert asyncio.run(run()) == 1
    [task] = _all_tasks(env)
    assert task.status == AsyncTaskStatus.ERROR
    assert task.error["status_code"] == 503
