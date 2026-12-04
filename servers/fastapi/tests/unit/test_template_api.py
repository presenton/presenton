import asyncio
import base64
import os
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock, patch

import pytest
from fastapi import BackgroundTasks, HTTPException, Request
from pydantic import ValidationError

from api.v1.ppt.endpoints.template import (
    TEMPLATE_ROUTER,
    CreateTemplateLayoutsRequest,
    CreateTemplateRequest,
    GenerateTemplateLayoutRequest,
    GenerateTemplateBlocksRequest,
    InitTemplateRequest,
    McpEncodedUpload,
    McpTemplateUploadRequest,
    PatchTemplateSlideLayoutRequest,
    UpdateTemplateMetadataRequest,
    _build_created_template,
    _create_template_sync,
    _template_task_identity_data,
    _run_create_template_task,
    create_template_slide_layouts,
    create_template,
    delete_template,
    generate_template_layout_from_prompt,
    generate_template_blocks,
    get_template,
    get_template_theme,
    init_template,
    list_templates,
    patch_template_slide_layout,
    retry_create_template,
    update_template_metadata,
    upload_template_assets_for_mcp,
)
from templates.preview import FontsUploadAndSlidesPreviewResponse
from models.sql.async_task import AsyncTaskModel
from models.sql.template_v2 import TemplateV2
from models.theme_data import PresentationThemeData
from services.export_task_service import PptxToJsonDocument
from templates.v2.models.layouts import MergedComponents, RawSlideLayouts, SlideLayouts


RAW_LAYOUTS = {
    "layouts": [
        {
            "id": "slide_1",
            "description": "Full slide layout converted from PPTX slide 1.",
            "elements": [
                {
                    "type": "vector",
                    "points": [
                        {"x": 0, "y": 0},
                        {"x": 1280, "y": 0},
                        {"x": 1280, "y": 720},
                        {"x": 0, "y": 720},
                    ],
                    "closed": True,
                    "fill": {"color": "#FFFFFF"},
                },
                {
                    "type": "image",
                    "position": {"x": 100, "y": 120},
                    "size": {"width": 320, "height": 180},
                    "data": "/app_data/pptx-to-json/session/images/photo.png",
                    "decorative": True,
                    "name": "photo",
                    "is_icon": False,
                }
            ],
        }
    ]
}

TEMPLATE_LAYOUTS = {
    "layouts": [
        {
            "id": "slide_1",
            "description": "Full slide layout converted from PPTX slide 1.",
            "components": [
                {
                    "id": "photo_component",
                    "description": "Reusable image component.",
                    "position": {"x": 100, "y": 120},
                    "elements": [
                        {
                            "type": "image",
                            "position": {"x": 0, "y": 0},
                            "size": {"width": 320, "height": 180},
                            "data": "/app_data/pptx-to-json/session/images/photo.png",
                            "decorative": True,
                            "name": "photo",
                            "is_icon": False,
                        }
                    ],
                }
            ],
        }
    ]
}

GENERATED_LAYOUTS = SlideLayouts.model_validate(TEMPLATE_LAYOUTS)
MERGED_COMPONENTS = MergedComponents.model_validate(
    {
        "components": [
            {
                "id": "photo_component",
                "description": "Reusable image component.",
                "variants": TEMPLATE_LAYOUTS["layouts"][0]["components"],
            }
        ]
    }
)
GENERATED_THEME_DATA = {
    "colors": {
        "primary": "#2563EB",
        "background": "#F8FAFC",
        "card": "#FFFFFF",
        "stroke": "#CBD5E1",
        "background_text": "#111827",
        "primary_text": "#FFFFFF",
        **{f"graph_{index}": f"#{index + 1:06X}" for index in range(10)},
    },
    "fonts": {"textFont": {"name": "Inter", "url": "Inter"}},
}


def _http_request(
    *,
    host: str = "localhost:5001",
    scheme: str = "http",
    forwarded_host: str | None = None,
    forwarded_proto: str | None = None,
    mcp: bool = False,
) -> Request:
    headers = [(b"host", host.encode())]
    if forwarded_host:
        headers.append((b"x-forwarded-host", forwarded_host.encode()))
    if forwarded_proto:
        headers.append((b"x-forwarded-proto", forwarded_proto.encode()))
    if mcp:
        headers.append((b"x-presenton-mcp-request", b"1"))
    return Request(
        {
            "type": "http",
            "method": "GET",
            "scheme": scheme,
            "server": ("127.0.0.1", 8000),
            "path": "/api/v1/ppt/template/all",
            "query_string": b"",
            "headers": headers,
        }
    )


GENERATED_THEME = PresentationThemeData.model_validate(GENERATED_THEME_DATA)


def _normalized_raw_layouts(layouts=RAW_LAYOUTS):
    return RawSlideLayouts.model_validate(layouts).model_dump(
        mode="json", exclude_none=True
    )


def _two_raw_layouts():
    return {
        "layouts": [
            RAW_LAYOUTS["layouts"][0],
            {
                **RAW_LAYOUTS["layouts"][0],
                "id": "slide_2",
                "description": "Full slide layout converted from PPTX slide 2.",
            },
        ]
    }


def _two_template_layouts():
    return {
        "layouts": [
            TEMPLATE_LAYOUTS["layouts"][0],
            {
                **TEMPLATE_LAYOUTS["layouts"][0],
                "id": "slide_2",
                "description": "Full slide layout converted from PPTX slide 2.",
            },
        ]
    }


def _template_layouts_with_icon_types():
    layout = deepcopy(TEMPLATE_LAYOUTS["layouts"][0])
    layout["components"][0]["elements"] = [
        {
            "type": "image",
            "position": {"x": 0, "y": 0},
            "size": {"width": 48, "height": 48},
            "data": "/app_data/icons/one.svg",
            "decorative": False,
            "name": "primary_icon",
            "is_icon": True,
            "icon_type": "bold",
        },
        {
            "type": "image",
            "position": {"x": 64, "y": 0},
            "size": {"width": 48, "height": 48},
            "data": "/app_data/icons/two.svg",
            "decorative": False,
            "name": "secondary_icon",
            "is_icon": True,
            "icon_type": "thin",
        },
        {
            "type": "group",
            "position": {"x": 128, "y": 0},
            "size": {"width": 48, "height": 48},
            "name": "nested_icon_group",
            "children": [
                {
                    "type": "image",
                    "position": {"x": 0, "y": 0},
                    "size": {"width": 48, "height": 48},
                    "data": "/app_data/icons/three.svg",
                    "decorative": False,
                    "name": "nested_icon",
                    "is_icon": True,
                    "icon_type": "thin",
                }
            ],
        },
    ]
    return {"layouts": [layout]}


def _prompt_generated_layout():
    return {
        "id": "title_metrics_dashboard",
        "description": "Title area above a flexible dashboard of editable metrics.",
        "components": [
            {
                "id": "main_content",
                "description": "Primary editable title and metric content region.",
                "position": {"x": 80, "y": 72},
                "elements": [
                    {
                        "type": "text",
                        "decorative": False,
                        "name": "title",
                        "runs": [{"text": "Quarterly performance"}],
                        "max_length": 80,
                        "min_length": 1,
                    }
                ],
            }
        ],
    }


class _RowsResult:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _ListSession:
    def __init__(self, rows=None):
        self.rows = rows

    async def scalar(self, *_args, **_kwargs):
        return 1

    async def execute(self, *_args, **_kwargs):
        now = datetime(2026, 6, 8, tzinfo=timezone.utc)
        rows = self.rows or [
            (
                "00000000-0000-0000-0000-000000000000",
                "Generating Template",
                "Still generating",
                {"layouts": []},
                {},
                False,
                now,
                now,
            ),
            (
                "00000000-0000-0000-0000-000000000001",
                "Quarterly Review",
                "Board deck template",
                TEMPLATE_LAYOUTS,
                {
                    "slide_image_urls": [
                        "/app_data/images/slide-1.png",
                        "/app_data/images/slide-2.png",
                    ]
                },
                False,
                now,
                now,
            ),
        ]
        return _RowsResult(
            rows
        )


class _TemplateTaskSession:
    is_active = True

    def __init__(self, task: AsyncTaskModel):
        self.task = task
        self.added = []
        self.commit_snapshots = []

    async def get(self, _model, key):
        return self.task if key == self.task.id else None

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.commit_snapshots.append(
            {
                "status": self.task.status,
                "message": self.task.message,
                "data": deepcopy(self.task.data),
                "error": deepcopy(self.task.error),
            }
        )

    async def refresh(self, _obj):
        return None


class _TemplateTaskSessionContext:
    def __init__(self, session: _TemplateTaskSession):
        self.session = session

    async def __aenter__(self):
        return self.session

    async def __aexit__(self, *_args):
        return False


def test_template_import_converts_the_copy_with_placeholder_positions(tmp_path):
    from api.v1.ppt.endpoints.template import _convert_template_pptx

    pptx_path = tmp_path / "deck.pptx"
    pptx_path.write_bytes(b"pptx")
    converted_paths = []

    def fake_position(_source, target):
        with open(target, "wb") as handle:
            handle.write(b"positioned")
        return True

    async def fake_convert(path):
        converted_paths.append(path)
        with open(path, "rb") as handle:
            assert handle.read() == b"positioned"
        return PptxToJsonDocument(**RAW_LAYOUTS)

    with patch(
        "api.v1.ppt.endpoints.template.with_placeholder_positions",
        new=fake_position,
    ), patch(
        "api.v1.ppt.endpoints.template.EXPORT_TASK_SERVICE.convert_pptx_to_json",
        new=fake_convert,
    ):
        asyncio.run(_convert_template_pptx(str(pptx_path)))

    assert len(converted_paths) == 1
    assert converted_paths[0] != str(pptx_path)
    # The temporary copy is removed and the original is untouched.
    assert not os.path.exists(converted_paths[0])
    assert pptx_path.read_bytes() == b"pptx"


def test_template_import_falls_back_to_the_original_when_the_copy_fails(tmp_path):
    from api.v1.ppt.endpoints.template import _convert_template_pptx

    pptx_path = tmp_path / "deck.pptx"
    pptx_path.write_bytes(b"pptx")
    converted_paths = []

    def fake_position(_source, target):
        with open(target, "wb") as handle:
            handle.write(b"positioned")
        return True

    async def fake_convert(path):
        converted_paths.append(path)
        if path != str(pptx_path):
            raise RuntimeError("converter failed on the copy")
        return PptxToJsonDocument(**RAW_LAYOUTS)

    with patch(
        "api.v1.ppt.endpoints.template.with_placeholder_positions",
        new=fake_position,
    ), patch(
        "api.v1.ppt.endpoints.template.EXPORT_TASK_SERVICE.convert_pptx_to_json",
        new=fake_convert,
    ):
        asyncio.run(_convert_template_pptx(str(pptx_path)))

    assert converted_paths[-1] == str(pptx_path)
    assert len(converted_paths) == 2


def test_template_import_fits_a_4_3_deck_onto_the_16_9_stage(tmp_path):
    from api.v1.ppt.endpoints.template import _prepare_template_source

    pptx_path = tmp_path / "deck.pptx"
    pptx_path.write_bytes(b"pptx")
    with patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=str(pptx_path),
    ), patch(
        "api.v1.ppt.endpoints.template.EXPORT_TASK_SERVICE.convert_pptx_to_json",
        new=AsyncMock(return_value=PptxToJsonDocument(**RAW_LAYOUTS)),
    ), patch(
        "api.v1.ppt.endpoints.template._preview_dimensions_from_pptx",
        return_value=(1280, 960),
    ):
        _path, raw_layouts, _raw_json, *_rest = asyncio.run(
            _prepare_template_source(
                CreateTemplateRequest(
                    pptx_url="/app_data/uploads/deck.pptx",
                    slide_image_urls=["/app_data/images/slide-1.png"],
                ),
                operation="create",
            )
        )

    elements = raw_layouts.layouts[0].model_dump(mode="json")["elements"]
    image = next(element for element in elements if element["type"] == "image")
    # x0.75 (960 / 1280), centred: 160 px on each side, nothing below 720.
    assert image["position"] == {"x": 235.0, "y": 90.0}
    assert image["size"] == {"width": 240.0, "height": 135.0}
    band = elements[0]
    assert band["type"] == "vector"
    assert band["fill"]["color"] == "#FFFFFF"
    assert {(p["x"], p["y"]) for p in band["points"]} == {
        (0, 0), (1280, 0), (1280, 720), (0, 720)
    }


def test_create_template_converts_generates_and_persists(tmp_path, fake_async_session):
    pptx_path = tmp_path / "quarterly-review.pptx"
    pptx_path.write_bytes(b"pptx")
    with patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=str(pptx_path),
    ), patch(
        "api.v1.ppt.endpoints.template.EXPORT_TASK_SERVICE.convert_pptx_to_json",
        new=AsyncMock(return_value=PptxToJsonDocument(**RAW_LAYOUTS)),
    ) as convert_mock, patch(
        "api.v1.ppt.endpoints.template.generate_template",
        new=Mock(return_value=GENERATED_LAYOUTS),
    ) as generate_mock, patch(
        "api.v1.ppt.endpoints.template.merge_similar_components",
        new=Mock(return_value=MERGED_COMPONENTS),
    ) as merge_mock, patch(
        "api.v1.ppt.endpoints.template.generate_template_theme",
        new=Mock(return_value=GENERATED_THEME),
    ) as theme_mock, patch(
        "api.v1.ppt.endpoints.template.random.randint",
        return_value=4801,
    ) as randint_mock:
        template = asyncio.run(
            _create_template_sync(
                CreateTemplateRequest(
                    pptx_url="/app_data/uploads/quarterly-review.pptx",
                    slide_image_urls=["/app_data/images/slide-1.png"],
                    fonts={"Inter": "Inter"},
                ),
                sql_session=fake_async_session,
            )
        )

    convert_mock.assert_awaited_once_with(str(pptx_path))
    generate_mock.assert_called_once()
    raw_layouts_arg, slide_images_arg, fonts_arg = generate_mock.call_args.args
    assert len(raw_layouts_arg.layouts) == 1
    assert slide_images_arg == ["/app_data/images/slide-1.png"]
    assert fonts_arg == {"Inter": "Inter"}
    randint_mock.assert_called_once_with(1000, 9999)
    merge_mock.assert_called_once()
    merged_layouts_arg = merge_mock.call_args.args[0]
    assert merged_layouts_arg.layouts[0].id == "slide_1_4801"
    theme_mock.assert_called_once()
    theme_layouts_arg, theme_fonts_arg = theme_mock.call_args.args
    assert theme_layouts_arg.layouts[0].id == "slide_1_4801"
    assert theme_fonts_arg == {"Inter": "Inter"}
    assert template.name == "quarterly-review"
    assert template.raw_layouts == _normalized_raw_layouts()
    assert template.components is None
    assert template.merged_components == MERGED_COMPONENTS.model_dump(
        mode="json", exclude_none=True
    )
    assert GENERATED_LAYOUTS.layouts[0].id == "slide_1"
    expected_layouts = {
        "layouts": [
            {
                **TEMPLATE_LAYOUTS["layouts"][0],
                "id": "slide_1_4801",
            }
        ]
    }
    assert template.layouts == expected_layouts
    assert template.theme == GENERATED_THEME_DATA
    assert template.assets == {
        "icon_type": "bold",
        "icon_weight": "bold",
        "fonts": {"Inter": "Inter"},
        "slide_image_urls": ["/app_data/images/slide-1.png"],
        "images": ["/app_data/pptx-to-json/session/images/photo.png"],
    }
    assert fake_async_session.added == [template]
    assert fake_async_session.commit_count == 1


def test_create_template_uses_most_common_generated_icon_type(
    tmp_path,
    fake_async_session,
):
    pptx_path = tmp_path / "icon-style.pptx"
    pptx_path.write_bytes(b"pptx")
    generated_layouts = SlideLayouts.model_validate(_template_layouts_with_icon_types())

    with patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=str(pptx_path),
    ), patch(
        "api.v1.ppt.endpoints.template.EXPORT_TASK_SERVICE.convert_pptx_to_json",
        new=AsyncMock(return_value=PptxToJsonDocument(**RAW_LAYOUTS)),
    ), patch(
        "api.v1.ppt.endpoints.template.generate_template",
        new=Mock(return_value=generated_layouts),
    ), patch(
        "api.v1.ppt.endpoints.template.merge_similar_components",
        new=Mock(return_value=MERGED_COMPONENTS),
    ), patch(
        "api.v1.ppt.endpoints.template.random.randint",
        return_value=4801,
    ):
        template = asyncio.run(
            _create_template_sync(
                CreateTemplateRequest(
                    pptx_url="/app_data/uploads/icon-style.pptx",
                    slide_image_urls=["/app_data/images/slide-1.png"],
                    icon_type="bold",
                ),
                sql_session=fake_async_session,
            )
        )

    assert template.assets["icon_type"] == "thin"
    assert template.assets["icon_weight"] == "thin"
    elements = template.layouts["layouts"][0]["components"][0]["elements"]
    assert elements[1]["icon_type"] == "thin"
    assert elements[2]["children"][0]["icon_type"] == "thin"


def test_create_template_caps_raw_layouts_to_preview_images(tmp_path, fake_async_session):
    pptx_path = tmp_path / "slidesgo.pptx"
    pptx_path.write_bytes(b"pptx")
    raw_layouts = {
        "layouts": [
            RAW_LAYOUTS["layouts"][0],
            {
                **RAW_LAYOUTS["layouts"][0],
                "id": "slide_2",
                "description": "Full slide layout converted from PPTX slide 2.",
            },
        ]
    }
    with patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=str(pptx_path),
    ), patch(
        "api.v1.ppt.endpoints.template.EXPORT_TASK_SERVICE.convert_pptx_to_json",
        new=AsyncMock(return_value=PptxToJsonDocument(**raw_layouts)),
    ), patch(
        "api.v1.ppt.endpoints.template.generate_template",
        new=Mock(return_value=GENERATED_LAYOUTS),
    ) as generate_mock, patch(
        "api.v1.ppt.endpoints.template.merge_similar_components",
        new=Mock(return_value=MERGED_COMPONENTS),
    ), patch(
        "api.v1.ppt.endpoints.template.random.randint",
        return_value=4801,
    ):
        template = asyncio.run(
            _create_template_sync(
                CreateTemplateRequest(
                    pptx_url="/app_data/uploads/slidesgo.pptx",
                    slide_image_urls=["/app_data/images/slide-1.png"],
                ),
                sql_session=fake_async_session,
            )
        )

    raw_layouts_arg = generate_mock.call_args.args[0]
    assert [layout.id for layout in raw_layouts_arg.layouts] == ["slide_1"]
    assert template.raw_layouts == _normalized_raw_layouts()
    assert template.assets["slide_image_urls"] == ["/app_data/images/slide-1.png"]


def test_create_template_persists_when_component_dedup_fails(
    tmp_path,
    fake_async_session,
):
    pptx_path = tmp_path / "dedup-fails.pptx"
    pptx_path.write_bytes(b"pptx")
    with patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=str(pptx_path),
    ), patch(
        "api.v1.ppt.endpoints.template.EXPORT_TASK_SERVICE.convert_pptx_to_json",
        new=AsyncMock(return_value=PptxToJsonDocument(**RAW_LAYOUTS)),
    ), patch(
        "api.v1.ppt.endpoints.template.generate_template",
        new=Mock(return_value=GENERATED_LAYOUTS),
    ), patch(
        "api.v1.ppt.endpoints.template.merge_similar_components",
        new=Mock(side_effect=ValueError("bad clusters")),
    ), patch(
        "api.v1.ppt.endpoints.template.random.randint",
        return_value=4801,
    ):
        template = asyncio.run(
            _create_template_sync(
                CreateTemplateRequest(
                    pptx_url="/app_data/uploads/dedup-fails.pptx",
                    slide_image_urls=["/app_data/images/slide-1.png"],
                ),
                sql_session=fake_async_session,
            )
        )

    assert template.merged_components == {"components": []}
    assert template.layouts["layouts"][0]["id"] == "slide_1_4801"
    assert fake_async_session.commit_count == 1


def test_create_template_requires_slide_images(fake_async_session):
    with pytest.raises(ValidationError) as exc:
        CreateTemplateRequest(
            pptx_url="/app_data/uploads/template.pptx",
            slide_image_urls=[],
        )

    assert exc.value.errors()[0]["type"] == "too_short"


def test_create_template_async_enqueues_task(fake_async_session):
    background_tasks = BackgroundTasks()

    with patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=__file__,
    ):
        task = asyncio.run(
            create_template(
                background_tasks=background_tasks,
                request=CreateTemplateRequest(
                    pptx_url="/app_data/uploads/template.pptx",
                    slide_image_urls=["/app_data/images/slide-1.png"],
                ),
                sql_session=fake_async_session,
            )
        )

    assert task.type == "template.create"
    assert task.status == "pending"
    assert task.message == "Queued for template creation"
    assert task.payload == {
        "pptx_url": "/app_data/uploads/template.pptx",
        "slide_image_urls": ["/app_data/images/slide-1.png"],
        "fonts": {},
        "name": None,
        "description": None,
        "icon_type": "bold",
        "presenter_layouts": True,
        "hidden": False,
    }
    assert task.data == {
        "async_task_id": task.id,
        "template_v2_id": task.data["template_v2_id"],
        "attempt": 1,
        "created_layouts": 0,
        "remaining_layouts": 1,
        "slide_layout_statuses": [{"index": 0, "status": "pending"}],
        "name": "template",
        "thumbnail": "/app_data/images/slide-1.png",
    }
    assert fake_async_session.added == [task]
    assert fake_async_session.commit_count == 1
    assert len(background_tasks.tasks) == 1


def test_create_template_async_rejects_external_attachment_id(fake_async_session):
    with patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=None,
    ), pytest.raises(HTTPException) as exc:
        asyncio.run(
            create_template(
                background_tasks=BackgroundTasks(),
                request=CreateTemplateRequest(
                    pptx_url="614d750d-82d9-4c89-b757-dd5d9f371ead",
                    slide_image_urls=["/app_data/images/slide-1.png"],
                ),
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 400
    assert "attachment ID cannot be used directly" in exc.value.detail
    assert fake_async_session.added == []
    assert fake_async_session.commit_count == 0


def test_retry_create_template_reuses_failed_task(fake_async_session):
    original_task = AsyncTaskModel(
        id="task-template-create-failed",
        type="template.create",
        status="error",
        message="Template creation failed",
        error={"status_code": 500, "detail": "Template creation failed"},
        payload={
            "pptx_url": "/app_data/uploads/template.pptx",
            "slide_image_urls": ["/app_data/images/slide-1.png"],
            "fonts": {},
            "name": "Retry me",
            "description": None,
            "icon_type": "bold",
        },
        data={
            "async_task_id": "task-template-create-failed",
            "template_v2_id": "template-v2-retry-id",
            "attempt": 1,
            "created_layouts": 0,
            "remaining_layouts": 1,
        },
    )
    fake_async_session._get_results[original_task.id] = original_task
    background_tasks = BackgroundTasks()

    retried_task = asyncio.run(
        retry_create_template(
            background_tasks=background_tasks,
            task_id=original_task.id,
            sql_session=fake_async_session,
        )
    )

    assert retried_task is original_task
    assert retried_task.id == "task-template-create-failed"
    assert retried_task.status == "pending"
    assert retried_task.message == "Queued for template creation retry"
    assert retried_task.error is None
    assert retried_task.data["async_task_id"] == original_task.id
    assert retried_task.data["template_v2_id"] == "template-v2-retry-id"
    assert retried_task.data["attempt"] == 2
    assert retried_task.payload == original_task.payload
    assert fake_async_session.added == [original_task]
    assert fake_async_session.commit_count == 1
    assert len(background_tasks.tasks) == 1


def test_retry_create_template_rejects_non_failed_task(fake_async_session):
    task = AsyncTaskModel(
        id="task-template-create-pending",
        type="template.create",
        status="pending",
        payload={},
        data={
            "async_task_id": "task-template-create-pending",
            "template_v2_id": "template-v2-id",
            "attempt": 1,
        },
    )
    fake_async_session._get_results[task.id] = task

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            retry_create_template(
                background_tasks=BackgroundTasks(),
                task_id=task.id,
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 409
    assert exc.value.detail == "Only failed template creation tasks can be retried"
    assert fake_async_session.commit_count == 0


def test_mcp_template_upload_combines_pptx_and_fonts():
    expected = FontsUploadAndSlidesPreviewResponse(
        slide_image_urls=["/app_data/images/slide-1.png"],
        pptx_url="/app_data/uploads/template.pptx",
        modified_pptx_url="/app_data/uploads/template-modified.pptx",
        fonts={"Brand Sans": "/app_data/fonts/brand.woff2"},
    )
    request = McpTemplateUploadRequest(
        pptx=McpEncodedUpload(
            filename="template.pptx",
            content_base64=base64.b64encode(b"pptx-bytes").decode(),
        ),
        fonts=[
            McpEncodedUpload(
                filename="brand.woff2",
                original_font_name="Brand Sans",
                content_base64=base64.b64encode(b"font-bytes").decode(),
            )
        ],
    )

    with patch(
        "api.v1.ppt.endpoints.template.upload_fonts_and_slides_preview_handler",
        new=AsyncMock(return_value=expected),
    ) as handler:
        response = asyncio.run(upload_template_assets_for_mcp(request))

    assert response.model_dump() == {
        "pptx_url": expected.modified_pptx_url,
        "slide_image_urls": expected.slide_image_urls,
        "fonts": expected.fonts,
    }
    assert handler.await_args.kwargs["pptx_file"].filename == "template.pptx"
    assert handler.await_args.kwargs["font_files"][0].filename == "brand.woff2"
    assert handler.await_args.kwargs["original_font_names"] == ["Brand Sans"]


def test_mcp_template_upload_rejects_combined_binary_size(monkeypatch):
    monkeypatch.setattr(
        "api.v1.ppt.endpoints.template.MCP_TEMPLATE_UPLOAD_MAX_TOTAL_BYTES",
        4,
    )
    request = McpTemplateUploadRequest(
        pptx=McpEncodedUpload(
            filename="template.pptx",
            content_base64=base64.b64encode(b"123").decode(),
        ),
        fonts=[
            McpEncodedUpload(
                filename="brand.woff2",
                content_base64=base64.b64encode(b"45").decode(),
            )
        ],
    )

    with patch(
        "api.v1.ppt.endpoints.template.upload_fonts_and_slides_preview_handler",
        new=AsyncMock(),
    ) as handler, pytest.raises(HTTPException) as exc:
        asyncio.run(upload_template_assets_for_mcp(request))

    assert exc.value.status_code == 413
    assert "Combined template upload" in exc.value.detail
    handler.assert_not_awaited()


def test_create_template_async_task_updates_slide_status_before_batch_completes(
    tmp_path,
):
    pptx_path = tmp_path / "template.pptx"
    pptx_path.write_bytes(b"pptx")
    task = AsyncTaskModel(
        id="task-template-create",
        type="template.create",
        status="pending",
        payload={
            "pptx_url": "/app_data/uploads/template.pptx",
            "slide_image_urls": [
                "/app_data/images/slide-1.png",
                "/app_data/images/slide-2.png",
            ],
            "fonts": {},
            "name": None,
            "description": None,
            "icon_type": "bold",
        },
        data={
            "async_task_id": "task-template-create",
            "template_v2_id": "template-v2-generated-id",
            "attempt": 1,
        },
    )
    session = _TemplateTaskSession(task)
    generated_layouts = _two_template_layouts()["layouts"]
    generation_max_tokens = []

    def fake_generate_slide_layout(
        _raw_layout, index, _slide_image_url, _fonts, *, max_tokens=None
    ):
        generation_max_tokens.append(max_tokens)
        return generated_layouts[index]

    with patch(
        "api.v1.ppt.endpoints.template.async_session_maker",
        new=lambda: _TemplateTaskSessionContext(session),
    ), patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=str(pptx_path),
    ), patch(
        "api.v1.ppt.endpoints.template.EXPORT_TASK_SERVICE.convert_pptx_to_json",
        new=AsyncMock(return_value=PptxToJsonDocument(**_two_raw_layouts())),
    ), patch(
        "api.v1.ppt.endpoints.template.generate_slide_layout",
        new=Mock(side_effect=fake_generate_slide_layout),
    ), patch(
        "api.v1.ppt.endpoints.template.merge_similar_components",
        new=Mock(return_value=MERGED_COMPONENTS),
    ), patch(
        "api.v1.ppt.endpoints.template.random.randint",
        side_effect=[4801, 4802],
    ):
        asyncio.run(_run_create_template_task(task.id))

    in_progress_slide_snapshot = next(
        snapshot
        for snapshot in session.commit_snapshots
        if snapshot["status"] == "pending"
        and snapshot["data"]
        and snapshot["data"]["created_layouts"] == 1
    )
    slide_statuses = in_progress_slide_snapshot["data"]["slide_layout_statuses"]
    assert in_progress_slide_snapshot["message"] == "Generating slide layouts"
    assert in_progress_slide_snapshot["data"]["remaining_layouts"] == 1
    assert sum(status["status"] == "completed" for status in slide_statuses) == 1
    assert sum(status["status"] == "pending" for status in slide_statuses) == 1

    assert task.status == "completed"
    assert task.message == "Template creation completed"
    assert generation_max_tokens == [16000, 16000]
    assert task.data["slide_layout_statuses"] == [
        {"index": 0, "status": "completed"},
        {"index": 1, "status": "completed"},
    ]
    persisted_template = next(obj for obj in session.added if isinstance(obj, TemplateV2))
    assert persisted_template.id == "template-v2-generated-id"
    assert persisted_template.layouts["layouts"][0]["id"] == "slide_1_4801"
    assert persisted_template.layouts["layouts"][1]["id"] == "slide_2_4802"


def test_template_request_ids_accept_non_uuid_strings():
    layouts_request = CreateTemplateLayoutsRequest.model_validate(
        {"id": "general-template", "indices": [0]}
    )
    blocks_request = GenerateTemplateBlocksRequest.model_validate(
        {"template_id": "sales-template"}
    )

    assert layouts_request.template_id == "general-template"
    assert blocks_request.template_id == "sales-template"


def test_init_template_persists_assets_without_layouts(tmp_path, fake_async_session):
    pptx_path = tmp_path / "quarterly-review.pptx"
    pptx_path.write_bytes(b"pptx")
    with patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=str(pptx_path),
    ), patch(
        "api.v1.ppt.endpoints.template.EXPORT_TASK_SERVICE.convert_pptx_to_json",
        new=AsyncMock(return_value=PptxToJsonDocument(**RAW_LAYOUTS)),
    ) as convert_mock:
        template_id = asyncio.run(
            init_template(
                InitTemplateRequest(
                    pptx_url="/app_data/uploads/quarterly-review.pptx",
                    slide_image_urls=["/app_data/images/slide-1.png"],
                    fonts={"Inter": "https://example.com/inter.css"},
                    name="Quarterly Review",
                    description="Board deck template",
                ),
                sql_session=fake_async_session,
            )
        )

    assert isinstance(template_id, str)
    convert_mock.assert_awaited_once_with(str(pptx_path))
    template = fake_async_session.added[0]
    assert template.name == "Quarterly Review"
    assert template.description == "Board deck template"
    assert template.raw_layouts == _normalized_raw_layouts()
    assert template.layouts is None
    assert template.assets == {
        "pptx_url": "/app_data/uploads/quarterly-review.pptx",
        "icon_type": "bold",
        "icon_weight": "bold",
        "fonts": {"Inter": "https://example.com/inter.css"},
        "slide_image_urls": ["/app_data/images/slide-1.png"],
        "images": ["/app_data/pptx-to-json/session/images/photo.png"],
        "layout_indexes": [],
    }
    assert fake_async_session.commit_count == 1


def test_list_templates_returns_paginated_summary():
    response = asyncio.run(
        list_templates(
            request=_http_request(
                host="127.0.0.1:8000",
                forwarded_host="slides.example.com",
                forwarded_proto="https",
            ),
            page=1,
            page_size=20,
            sql_session=_ListSession(),
        )
    )

    assert response.total == 1
    assert response.page == 1
    assert response.page_size == 20
    assert len(response.items) == 1
    assert response.items[0].id == "00000000-0000-0000-0000-000000000001"
    assert response.items[0].name == "Quarterly Review"
    assert response.items[0].description == "Board deck template"
    assert response.items[0].layout_count == 1
    assert response.items[0].thumbnail == "/app_data/images/slide-1.png"
    assert response.items[0].preview_url == (
        "https://slides.example.com/template-preview?"
        "templateV2Id=00000000-0000-0000-0000-000000000001"
    )
    assert response.items[0].is_default is False


def test_list_templates_uses_configured_public_url_for_mcp(monkeypatch):
    monkeypatch.setenv("PRESENTON_PUBLIC_URL", "https://public.example.com")

    response = asyncio.run(
        list_templates(
            request=_http_request(
                forwarded_host="presenton-internal:80",
                forwarded_proto="http",
                mcp=True,
            ),
            page=1,
            page_size=20,
            sql_session=_ListSession(),
        )
    )

    assert response.items[0].preview_url == (
        "https://public.example.com/template-preview?"
        "templateV2Id=00000000-0000-0000-0000-000000000001"
    )


def test_list_templates_filters_by_default_flag():
    now = datetime(2026, 6, 8, tzinfo=timezone.utc)
    rows = [
        (
            "default-template",
            "Dynamic",
            "Built-in template",
            TEMPLATE_LAYOUTS,
            {},
            True,
            now,
            now,
        ),
        (
            "custom-template",
            "Quarterly Review",
            "Board deck template",
            TEMPLATE_LAYOUTS,
            {},
            False,
            now,
            now,
        ),
    ]

    default_response = asyncio.run(
        list_templates(
            request=_http_request(),
            page=1,
            page_size=20,
            default=True,
            sql_session=_ListSession(rows=rows),
        )
    )
    custom_response = asyncio.run(
        list_templates(
            request=_http_request(),
            page=1,
            page_size=20,
            default=False,
            sql_session=_ListSession(rows=rows),
        )
    )

    assert [item.id for item in default_response.items] == ["default-template"]
    assert default_response.total == 1
    assert default_response.items[0].is_default is True
    assert [item.id for item in custom_response.items] == ["custom-template"]
    assert custom_response.total == 1
    assert custom_response.items[0].is_default is False


def test_get_template_returns_layouts_components_and_fonts(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        id=template_id,
        name="Customer Brand",
        description="User-generated customer template",
        layouts=TEMPLATE_LAYOUTS,
        merged_components={"components": [{"id": "hero"}]},
        theme=GENERATED_THEME_DATA,
        assets={
            "thumbnail": "/app_data/images/customer-template.png",
            "fonts": {"Inter": "https://example.com/inter.css"},
        },
        is_default=False,
    )
    fake_async_session._get_results[template_id] = template

    response = asyncio.run(
        get_template(
            request=_http_request(),
            template_id=template_id,
            sql_session=fake_async_session,
        )
    )

    assert response.id == template_id
    assert response.name == "Customer Brand"
    assert response.is_default is False
    assert response.layouts == TEMPLATE_LAYOUTS
    assert response.merged_components == {"components": [{"id": "hero"}]}
    assert response.theme is not None
    assert response.theme.model_dump(mode="json") == GENERATED_THEME_DATA
    assert response.fonts == {"Inter": "https://example.com/inter.css"}
    assert not hasattr(response, "raw_layouts")
    assert not hasattr(response, "components")
    assert not hasattr(response, "assets")
    assert not hasattr(response, "layout_schema")


def test_get_template_theme_returns_stored_theme_without_rewriting(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        id=template_id,
        name="Customer Brand",
        layouts=TEMPLATE_LAYOUTS,
        theme=GENERATED_THEME_DATA,
    )
    fake_async_session._get_results[template_id] = template

    response = asyncio.run(
        get_template_theme(template_id, sql_session=fake_async_session)
    )

    assert response.template_id == template_id
    assert response.theme is not None
    assert response.theme.model_dump(mode="json") == GENERATED_THEME_DATA
    assert fake_async_session.added == []
    assert fake_async_session.commit_count == 0


def test_get_template_theme_route_is_registered_before_template_detail_get():
    route_paths = [
        route.path
        for route in TEMPLATE_ROUTER.routes
        if "GET" in getattr(route, "methods", set())
    ]

    assert "/template/{template_id}/theme" in route_paths
    assert route_paths.index("/template/{template_id}/theme") < route_paths.index(
        "/template/{template_id}"
    )


def test_get_template_theme_derives_and_persists_missing_theme(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        id=template_id,
        name="Customer Brand",
        layouts=TEMPLATE_LAYOUTS,
        theme=None,
    )
    fake_async_session._get_results[template_id] = template

    with patch(
        "api.v1.ppt.endpoints.template._derive_template_theme",
        return_value=GENERATED_THEME,
    ) as derive_theme:
        response = asyncio.run(
            get_template_theme(template_id, sql_session=fake_async_session)
        )

    derive_theme.assert_called_once_with(template)
    assert response.theme is not None
    assert response.theme.model_dump(mode="json") == GENERATED_THEME_DATA
    assert template.theme == GENERATED_THEME_DATA
    assert fake_async_session.added == [template]
    assert fake_async_session.commit_count == 1


def test_get_template_theme_returns_404_for_missing_template(fake_async_session):
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            get_template_theme("missing-template", sql_session=fake_async_session)
        )

    assert exc.value.status_code == 404
    assert exc.value.detail == "Template not found"


def test_create_template_slide_layouts_returns_generated_layout(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        name="Custom",
        raw_layouts=RAW_LAYOUTS,
        layouts=TEMPLATE_LAYOUTS,
        assets={
            "fonts": {"Inter": "https://example.com/inter.css"},
            "slide_image_urls": ["/app_data/images/slide-1.png"],
        },
    )
    fake_async_session._get_results[template_id] = template
    request = CreateTemplateLayoutsRequest.model_validate(
        {"id": str(template_id), "indices": [0]}
    )

    with patch(
        "api.v1.ppt.endpoints.template.generate_slide_layout",
        new=Mock(return_value=GENERATED_LAYOUTS.layouts[0]),
    ) as generate_mock, patch(
        "api.v1.ppt.endpoints.template.random.randint",
        return_value=4801,
    ):
        response = asyncio.run(
            create_template_slide_layouts(
                request,
                sql_session=fake_async_session,
            )
        )

    generate_mock.assert_called_once()
    source_layout, slide_index, slide_image_url, fonts = generate_mock.call_args.args
    assert source_layout.id == "slide_1"
    assert slide_index == 0
    assert slide_image_url == "/app_data/images/slide-1.png"
    assert fonts == {"Inter": "https://example.com/inter.css"}
    assert generate_mock.call_args.kwargs == {"max_tokens": 16000}
    assert response.layouts[0].index == 0
    response_layout = response.layouts[0].layout.model_dump(
        mode="json", exclude_none=True
    )
    assert response_layout == {
        **TEMPLATE_LAYOUTS["layouts"][0],
        "id": "slide_1_4801",
    }


def test_create_template_slide_layouts_rejects_invalid_index(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    fake_async_session._get_results[template_id] = TemplateV2(
        name="Custom",
        raw_layouts=RAW_LAYOUTS,
        layouts=TEMPLATE_LAYOUTS,
        assets={"slide_image_urls": ["/app_data/images/slide-1.png"]},
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            create_template_slide_layouts(
                CreateTemplateLayoutsRequest(
                    template_id=template_id,
                    indices=[1],
                ),
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 400
    assert exc.value.detail == "Invalid slide index"


def test_create_template_slide_layouts_requires_slide_image(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    fake_async_session._get_results[template_id] = TemplateV2(
        name="Custom",
        raw_layouts=RAW_LAYOUTS,
        layouts=TEMPLATE_LAYOUTS,
        assets={"slide_image_urls": []},
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            create_template_slide_layouts(
                CreateTemplateLayoutsRequest(
                    template_id=template_id,
                    indices=[0],
                ),
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 400
    assert (
        exc.value.detail == "Slide image URL is unavailable for requested slide index"
    )


def test_create_template_slide_layouts_preserves_image_url_indexes(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    raw_layouts = {
        "layouts": [
            RAW_LAYOUTS["layouts"][0],
            {
                **RAW_LAYOUTS["layouts"][0],
                "id": "slide_2",
                "description": "Full slide layout converted from PPTX slide 2.",
            },
        ]
    }
    fake_async_session._get_results[template_id] = TemplateV2(
        name="Custom",
        raw_layouts=raw_layouts,
        layouts=TEMPLATE_LAYOUTS,
        assets={"slide_image_urls": ["", "/app_data/images/slide-2.png"]},
    )

    with patch(
        "api.v1.ppt.endpoints.template.generate_slide_layout",
        new=Mock(return_value=GENERATED_LAYOUTS.layouts[0]),
    ) as generate_mock:
        asyncio.run(
            create_template_slide_layouts(
                CreateTemplateLayoutsRequest(
                    template_id=template_id,
                    indices=[1],
                ),
                sql_session=fake_async_session,
            )
        )

    source_layout, slide_index, slide_image_url, _fonts = generate_mock.call_args.args
    assert source_layout.id == "slide_2"
    assert slide_index == 1
    assert slide_image_url == "/app_data/images/slide-2.png"
    assert generate_mock.call_args.kwargs == {"max_tokens": 16000}


def test_create_template_slide_layouts_returns_404_for_missing_template(
    fake_async_session,
):
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            create_template_slide_layouts(
                CreateTemplateLayoutsRequest(
                    template_id=str(uuid.uuid4()),
                    indices=[0],
                ),
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 404
    assert exc.value.detail == "Template not found"


def test_generate_template_blocks_clusters_and_persists(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        name="Custom",
        layouts=TEMPLATE_LAYOUTS,
        raw_layouts=RAW_LAYOUTS,
    )
    fake_async_session._get_results[template_id] = template

    with patch(
        "api.v1.ppt.endpoints.template.merge_similar_components",
        new=Mock(return_value=MERGED_COMPONENTS),
    ) as merge_mock:
        response = asyncio.run(
            generate_template_blocks(
                GenerateTemplateBlocksRequest.model_validate(
                    {"id": str(template_id)}
                ),
                sql_session=fake_async_session,
            )
        )

    merge_mock.assert_called_once()
    layouts_arg = merge_mock.call_args.args[0]
    assert layouts_arg.layouts[0].id == "slide_1"
    assert response == template
    assert template.merged_components == MERGED_COMPONENTS.model_dump(
        mode="json", exclude_none=True
    )
    assert fake_async_session.commit_count == 1


def test_generate_template_blocks_requires_layouts(fake_async_session):
    template_id = str(uuid.uuid4())
    fake_async_session._get_results[template_id] = TemplateV2(
        name="Custom",
        layouts=None,
        raw_layouts=RAW_LAYOUTS,
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            generate_template_blocks(
                GenerateTemplateBlocksRequest(template_id=template_id),
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 400
    assert exc.value.detail == "Template layouts are unavailable"
    assert fake_async_session.commit_count == 0


def test_generate_template_layout_request_normalizes_values():
    request = GenerateTemplateLayoutRequest(
        template_id="  template-one  ",
        prompt="  Create a title and metrics dashboard.  ",
    )

    assert request.template_id == "template-one"
    assert request.prompt == "Create a title and metrics dashboard."


def test_generate_template_layout_from_prompt_returns_draft(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        id=template_id,
        name="Custom",
        description="A clean editorial template.",
        layouts=TEMPLATE_LAYOUTS,
        merged_components=MERGED_COMPONENTS.model_dump(
            mode="json", exclude_none=True
        ),
        assets={"fonts": {"Inter": "/app_data/fonts/inter.woff2"}},
    )
    fake_async_session._get_results[template_id] = template
    generated_layout = SlideLayouts.model_validate(
        {"layouts": [_prompt_generated_layout()]}
    ).layouts[0]

    with patch(
        "api.v1.ppt.endpoints.template.generate_prompted_slide_layout",
        new=Mock(return_value=generated_layout),
    ) as generate_mock:
        response = asyncio.run(
            generate_template_layout_from_prompt(
                request=GenerateTemplateLayoutRequest(
                    template_id=template_id,
                    prompt="Create a metrics dashboard.",
                ),
                sql_session=fake_async_session,
            )
        )

    assert response.layout == generated_layout
    assert response.response == (
        "Created the title metrics dashboard template layout."
    )
    generate_mock.assert_called_once()
    (
        prompt_arg,
        layouts_arg,
        merged_components_arg,
        name_arg,
        description_arg,
        fonts_arg,
    ) = generate_mock.call_args.args
    assert prompt_arg == "Create a metrics dashboard."
    assert layouts_arg == GENERATED_LAYOUTS
    assert merged_components_arg == MERGED_COMPONENTS
    assert name_arg == "Custom"
    assert description_arg == "A clean editorial template."
    assert fonts_arg == {"Inter": "/app_data/fonts/inter.woff2"}
    assert fake_async_session.commit_count == 0


def test_generate_template_layout_from_prompt_requires_layouts(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    fake_async_session._get_results[template_id] = TemplateV2(
        id=template_id,
        name="Custom",
        layouts=None,
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            generate_template_layout_from_prompt(
                request=GenerateTemplateLayoutRequest(
                    template_id=template_id,
                    prompt="Create a metrics dashboard.",
                ),
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 400
    assert exc.value.detail == "Template layouts are unavailable"
    assert fake_async_session.commit_count == 0


def test_patch_template_slide_layout_updates_stored_layouts(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        name="Custom",
        layouts=_two_template_layouts(),
        raw_layouts=RAW_LAYOUTS,
    )
    fake_async_session._get_results[template_id] = template
    patched_layout = {
        **TEMPLATE_LAYOUTS["layouts"][0],
        "id": "slide_2_updated",
        "description": "Updated full slide layout converted from PPTX slide 2.",
    }

    response = asyncio.run(
        patch_template_slide_layout(
            template_id,
            PatchTemplateSlideLayoutRequest(
                index=1,
                layout=patched_layout,
            ),
            sql_session=fake_async_session,
        )
    )

    assert response == template
    assert template.layouts["layouts"][0]["id"] == "slide_1"
    assert template.layouts["layouts"][1] == patched_layout
    assert template.assets == {"layout_indexes": [0, 1]}
    assert fake_async_session.commit_count == 1


def test_patch_template_slide_layout_updates_icon_type_from_layouts(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        name="Custom",
        layouts=TEMPLATE_LAYOUTS,
        raw_layouts=RAW_LAYOUTS,
        assets={"icon_type": "bold", "icon_weight": "bold"},
    )
    fake_async_session._get_results[template_id] = template
    patched_layout = _template_layouts_with_icon_types()["layouts"][0]

    response = asyncio.run(
        patch_template_slide_layout(
            template_id,
            PatchTemplateSlideLayoutRequest(
                index=0,
                layout=patched_layout,
            ),
            sql_session=fake_async_session,
        )
    )

    assert response == template
    assert template.assets == {
        "icon_type": "thin",
        "icon_weight": "thin",
        "layout_indexes": [0],
    }
    assert fake_async_session.commit_count == 1


def test_patch_template_slide_layout_merges_out_of_order_init_saves(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    raw_layouts = {
        "layouts": [
            RAW_LAYOUTS["layouts"][0],
            {
                **RAW_LAYOUTS["layouts"][0],
                "id": "slide_2",
                "description": "Full slide layout converted from PPTX slide 2.",
            },
        ]
    }
    template = TemplateV2(
        name="Custom",
        raw_layouts=raw_layouts,
        layouts=None,
        assets={"layout_indexes": []},
    )
    fake_async_session._get_results[template_id] = template
    second_layout = {
        **TEMPLATE_LAYOUTS["layouts"][0],
        "id": "slide_2",
        "description": "Full slide layout converted from PPTX slide 2.",
    }

    asyncio.run(
        patch_template_slide_layout(
            template_id,
            PatchTemplateSlideLayoutRequest(
                layouts=[{"index": 1, "layout": second_layout}],
            ),
            sql_session=fake_async_session,
        )
    )
    asyncio.run(
        patch_template_slide_layout(
            template_id,
            PatchTemplateSlideLayoutRequest(
                layouts=[{"index": 0, "layout": TEMPLATE_LAYOUTS["layouts"][0]}],
            ),
            sql_session=fake_async_session,
        )
    )

    assert template.assets == {"layout_indexes": [0, 1]}
    assert template.layouts["layouts"][0]["id"] == "slide_1"
    assert template.layouts["layouts"][1]["id"] == "slide_2"
    assert fake_async_session.commit_count == 2


def test_patch_template_slide_layout_rejects_invalid_index(fake_async_session):
    template_id = str(uuid.uuid4())
    fake_async_session._get_results[template_id] = TemplateV2(
        name="Custom",
        layouts=TEMPLATE_LAYOUTS,
        raw_layouts=RAW_LAYOUTS,
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            patch_template_slide_layout(
                template_id,
                PatchTemplateSlideLayoutRequest(
                    index=1,
                    layout=TEMPLATE_LAYOUTS["layouts"][0],
                ),
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 400
    assert exc.value.detail == "Invalid slide index"
    assert fake_async_session.commit_count == 0


def test_patch_template_slide_layout_rejects_duplicate_layout_ids(
    fake_async_session,
):
    template_id = str(uuid.uuid4())
    fake_async_session._get_results[template_id] = TemplateV2(
        name="Custom",
        layouts=_two_template_layouts(),
        raw_layouts=RAW_LAYOUTS,
    )
    duplicate_layout = {
        **TEMPLATE_LAYOUTS["layouts"][0],
        "id": "slide_1",
        "description": "Duplicate ID full slide layout converted from PPTX slide 2.",
    }

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            patch_template_slide_layout(
                template_id,
                PatchTemplateSlideLayoutRequest(
                    index=1,
                    layout=duplicate_layout,
                ),
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 400
    assert exc.value.detail == "Patched template layouts are invalid"
    assert fake_async_session.commit_count == 0


def test_get_template_returns_template(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(id=template_id, name="Custom", layouts=RAW_LAYOUTS)
    fake_async_session._get_results[template_id] = template

    response = asyncio.run(
        get_template(
            request=_http_request(),
            template_id=template_id,
            sql_session=fake_async_session,
        )
    )

    assert response.id == template.id
    assert response.name == template.name
    assert response.layouts == template.layouts
    assert response.fonts == {}


def test_update_template_metadata_updates_name_and_description(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(name="Custom", description=None, layouts=RAW_LAYOUTS)
    fake_async_session._get_results[template_id] = template

    response = asyncio.run(
        update_template_metadata(
            template_id,
            UpdateTemplateMetadataRequest(
                name="  Sales Template  ",
                description="  Quarterly report deck  ",
            ),
            sql_session=fake_async_session,
        )
    )

    assert response == template
    assert template.name == "Sales Template"
    assert template.description == "Quarterly report deck"
    assert fake_async_session.added == [template]
    assert fake_async_session.commit_count == 1


def test_update_template_metadata_updates_icon_type(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        name="Custom",
        layouts=RAW_LAYOUTS,
        assets={"fonts": {}, "icon_type": "bold", "icon_weight": "bold"},
    )
    fake_async_session._get_results[template_id] = template

    response = asyncio.run(
        update_template_metadata(
            template_id,
            UpdateTemplateMetadataRequest(icon_type="thin"),
            sql_session=fake_async_session,
        )
    )

    assert response == template
    assert template.assets["icon_type"] == "thin"
    assert template.assets["icon_weight"] == "thin"
    assert fake_async_session.added == [template]
    assert fake_async_session.commit_count == 1


def test_update_template_metadata_rejects_blank_name(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(name="Custom", layouts=RAW_LAYOUTS)
    fake_async_session._get_results[template_id] = template

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            update_template_metadata(
                template_id,
                UpdateTemplateMetadataRequest(name="   "),
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 400
    assert exc.value.detail == "Template name is required"
    assert template.name == "Custom"
    assert fake_async_session.commit_count == 0


def test_update_template_replaces_full_layout_collection(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        id=template_id,
        name="Custom",
        layouts=_two_template_layouts(),
        raw_layouts=_two_raw_layouts(),
        assets={"layout_indexes": [0, 1], "thumbnail": "old.png"},
    )
    fake_async_session._get_results[template_id] = template
    replacement_layout = deepcopy(TEMPLATE_LAYOUTS["layouts"][0])
    replacement_layout["id"] = "replacement-layout"

    response = asyncio.run(
        update_template_metadata(
            template_id,
            UpdateTemplateMetadataRequest(
                id=template_id,
                name="  Updated Template  ",
                layouts={"layouts": [replacement_layout]},
            ),
            sql_session=fake_async_session,
        )
    )

    assert response == template
    assert template.name == "Updated Template"
    assert template.layouts == {"layouts": [replacement_layout]}
    assert template.assets == {
        "layout_indexes": [0],
        "thumbnail": "old.png",
    }
    assert fake_async_session.added == [template]
    assert fake_async_session.commit_count == 1


def test_update_template_preserves_text_font_and_spacing_changes(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        id=template_id,
        name="Custom",
        layouts=TEMPLATE_LAYOUTS,
    )
    fake_async_session._get_results[template_id] = template
    replacement_layout = deepcopy(TEMPLATE_LAYOUTS["layouts"][0])
    replacement_layout["components"][0]["elements"] = [
        {
            "type": "text",
            "position": {"x": 0, "y": 0},
            "size": {"width": 480, "height": 100},
            "font": {
                "family": "Montserrat",
                "size": 42,
                "color": "#112233",
                "bold": True,
                "italic": True,
                "underline": True,
                "line_height": 1.35,
                "letter_spacing": 2.5,
            },
            "runs": [
                {
                    "text": "Styled heading",
                    "font": {
                        "family": "Montserrat",
                        "size": 42,
                        "underline": True,
                        "line_height": 1.35,
                        "letter_spacing": 2.5,
                    },
                }
            ],
            "decorative": False,
            "name": "heading",
            "min_length": 4,
            "max_length": 30,
        }
    ]

    asyncio.run(
        update_template_metadata(
            template_id,
            UpdateTemplateMetadataRequest(
                id=template_id,
                layouts={"layouts": [replacement_layout]},
            ),
            sql_session=fake_async_session,
        )
    )

    saved_text = template.layouts["layouts"][0]["components"][0]["elements"][0]
    replacement_text = replacement_layout["components"][0]["elements"][0]
    assert saved_text["font"] == replacement_text["font"]
    assert saved_text["runs"][0]["font"] == replacement_text["runs"][0]["font"]


def test_update_template_updates_response_assets_and_components(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(
        id=template_id,
        name="Custom",
        layouts=TEMPLATE_LAYOUTS,
        assets={"thumbnail": "old.png", "fonts": {"Old": "old.woff2"}},
    )
    fake_async_session._get_results[template_id] = template

    asyncio.run(
        update_template_metadata(
            template_id,
            UpdateTemplateMetadataRequest(
                id=template_id,
                thumbnail="new.png",
                fonts={"Inter": "inter.woff2"},
                merged_components=MERGED_COMPONENTS.model_dump(
                    mode="json", exclude_none=True
                ),
                theme=GENERATED_THEME,
            ),
            sql_session=fake_async_session,
        )
    )

    assert template.assets == {
        "thumbnail": "new.png",
        "fonts": {"Inter": "inter.woff2"},
    }
    assert template.merged_components == MERGED_COMPONENTS.model_dump(
        mode="json", exclude_none=True
    )
    assert template.theme == GENERATED_THEME_DATA
    assert fake_async_session.commit_count == 1


def test_update_template_rejects_path_body_id_mismatch(fake_async_session):
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            update_template_metadata(
                "template-one",
                UpdateTemplateMetadataRequest(id="template-two"),
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 400
    assert exc.value.detail == "Template ID in path does not match request body ID"
    assert fake_async_session.commit_count == 0


def test_update_template_id_only_does_not_write(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(id=template_id, name="Custom", layouts=TEMPLATE_LAYOUTS)
    fake_async_session._get_results[template_id] = template

    response = asyncio.run(
        update_template_metadata(
            template_id,
            UpdateTemplateMetadataRequest(id=template_id),
            sql_session=fake_async_session,
        )
    )

    assert response == template
    assert fake_async_session.added == []
    assert fake_async_session.commit_count == 0


def test_delete_template_deletes_template(fake_async_session):
    template_id = str(uuid.uuid4())
    template = TemplateV2(name="Custom", layouts=RAW_LAYOUTS)
    fake_async_session._get_results[template_id] = template

    response = asyncio.run(
        delete_template(template_id, sql_session=fake_async_session)
    )

    assert response.status_code == 204
    assert fake_async_session.deleted == [template]
    assert fake_async_session.commit_count == 1


def test_get_template_returns_404_for_missing_template(fake_async_session):
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            get_template(
                request=_http_request(),
                template_id="missing-template",
                sql_session=fake_async_session,
            )
        )

    assert exc.value.status_code == 404
    assert exc.value.detail == "Template not found"


# --- presenter layouts during template import ------------------------------

from services.template_presenter.models import (  # noqa: E402
    PresenterLayoutState,
    PresenterPhaseResult,
)
from templates.v2.models.layouts import SlideLayout  # noqa: E402


@pytest.fixture(autouse=True)
def _skip_presenter_phase(monkeypatch):
    """No test in this file may reach the real presenter agents."""
    monkeypatch.setattr(
        "api.v1.ppt.endpoints.template.run_presenter_phase",
        AsyncMock(return_value=PresenterPhaseResult(status="skipped", total=0)),
        raising=False,
    )


def _presenter_layout(layout_id: str) -> SlideLayout:
    return SlideLayout.model_validate(
        {
            **TEMPLATE_LAYOUTS["layouts"][0],
            "id": layout_id,
            "description": "Content slide with a presenter avatar video.",
        }
    )


def _presenter_task(**payload_overrides) -> AsyncTaskModel:
    return AsyncTaskModel(
        id="task-template-presenter",
        type="template.create",
        status="pending",
        payload={
            "pptx_url": "/app_data/uploads/template.pptx",
            "slide_image_urls": [
                "/app_data/images/slide-1.png",
                "/app_data/images/slide-2.png",
            ],
            "fonts": {},
            "name": None,
            "description": None,
            "icon_type": "bold",
            **payload_overrides,
        },
        data={
            "async_task_id": "task-template-presenter",
            "template_v2_id": "template-v2-presenter",
            "attempt": 1,
        },
    )


def _run_import(
    tmp_path, task: AsyncTaskModel, phase, session_class=None
) -> _TemplateTaskSession:
    """Run the template.create task with mocked generation and `phase` as the presenter phase."""
    pptx_path = tmp_path / "template.pptx"
    pptx_path.write_bytes(b"pptx")
    session = (session_class or _TemplateTaskSession)(task)
    generated_layouts = _two_template_layouts()["layouts"]

    def fake_generate_slide_layout(
        _raw_layout, index, _slide_image_url, _fonts, *, max_tokens=None
    ):
        return generated_layouts[index]

    with patch(
        "api.v1.ppt.endpoints.template.async_session_maker",
        new=lambda: _TemplateTaskSessionContext(session),
    ), patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=str(pptx_path),
    ), patch(
        "api.v1.ppt.endpoints.template.EXPORT_TASK_SERVICE.convert_pptx_to_json",
        new=AsyncMock(return_value=PptxToJsonDocument(**_two_raw_layouts())),
    ), patch(
        "api.v1.ppt.endpoints.template.generate_slide_layout",
        new=Mock(side_effect=fake_generate_slide_layout),
    ), patch(
        "api.v1.ppt.endpoints.template.merge_similar_components",
        new=Mock(return_value=MERGED_COMPONENTS),
    ), patch(
        "api.v1.ppt.endpoints.template.generate_template_theme",
        new=Mock(return_value=GENERATED_THEME),
    ), patch(
        "api.v1.ppt.endpoints.template.random.randint",
        side_effect=[4801, 4802],
    ), patch(
        "api.v1.ppt.endpoints.template.run_presenter_phase",
        new=phase,
    ):
        asyncio.run(_run_create_template_task(task.id))
    return session


def _persisted_templates(session: _TemplateTaskSession) -> list[TemplateV2]:
    return [obj for obj in session.added if isinstance(obj, TemplateV2)]


def _kept_two_result() -> PresenterPhaseResult:
    return PresenterPhaseResult(
        status="done",
        total=3,
        kept_layouts=[
            _presenter_layout("content_presenter_01"),
            _presenter_layout("title_presenter_02"),
        ],
        layouts=[
            PresenterLayoutState(status="kept", preview_url="/app_data/images/p1.png"),
            PresenterLayoutState(status="dropped"),
            PresenterLayoutState(status="kept", preview_url="/app_data/images/p2.png"),
        ],
    )


def test_create_task_appends_presenter_layouts(tmp_path):
    task = _presenter_task()
    phase = AsyncMock(return_value=_kept_two_result())

    session = _run_import(tmp_path, task, phase)

    kwargs = phase.await_args.kwargs
    assert kwargs["enabled"] is True
    assert [layout.id for layout in kwargs["layouts"].layouts] == [
        "slide_1_4801",
        "slide_2_4802",
    ]
    assert kwargs["slide_image_urls"] == task.payload["slide_image_urls"]
    assert kwargs["merged_components"] == MERGED_COMPONENTS
    assert kwargs["theme"] == GENERATED_THEME.model_dump(mode="json", exclude_none=True)
    assert kwargs["fonts"] == {}

    [template] = _persisted_templates(session)
    layout_ids = [layout["id"] for layout in template.layouts["layouts"]]
    assert layout_ids == [
        "slide_1_4801",
        "slide_2_4802",
        "content_presenter_01",
        "title_presenter_02",
    ]
    assert template.assets["layout_indexes"] == [0, 1, 2, 3]
    assert template.assets["presenter_layout_ids"] == [
        "content_presenter_01",
        "title_presenter_02",
    ]
    assert template.assets["presenter_previews"] == [
        "/app_data/images/p1.png",
        "/app_data/images/p2.png",
    ]
    assert task.status == "completed"
    assert task.data["presenter"] == {
        "status": "done",
        "total": 3,
        "kept": 2,
        "layouts": [
            {"status": "kept", "preview_url": "/app_data/images/p1.png"},
            {"status": "dropped", "preview_url": None},
            {"status": "kept", "preview_url": "/app_data/images/p2.png"},
        ],
    }
    assert task.data["created_layouts"] == 2
    assert task.data["remaining_layouts"] == 0
    assert len(task.data["slide_layout_statuses"]) == 2


def test_create_task_reports_presenter_progress_without_layouts(tmp_path):
    task = _presenter_task()

    async def phase(**kwargs):
        await kwargs["on_progress"](
            PresenterPhaseResult(
                status="running",
                total=3,
                kept_layouts=[_presenter_layout("content_presenter_01")],
                layouts=[
                    PresenterLayoutState(status="kept", preview_url="/app_data/images/p1.png"),
                    PresenterLayoutState(status="pending"),
                    PresenterLayoutState(status="pending"),
                ],
            )
        )
        return _kept_two_result()

    session = _run_import(tmp_path, task, phase)

    presenter_snapshots = [
        snapshot["data"]["presenter"]
        for snapshot in session.commit_snapshots
        if snapshot["data"] and "presenter" in snapshot["data"]
    ]
    assert presenter_snapshots[0] == {
        "status": "pending",
        "total": 0,
        "kept": 0,
        "layouts": [],
    }
    running = next(p for p in presenter_snapshots if p["status"] == "running")
    assert running == {
        "status": "running",
        "total": 3,
        "kept": 1,
        "layouts": [
            {"status": "kept", "preview_url": "/app_data/images/p1.png"},
            {"status": "pending", "preview_url": None},
            {"status": "pending", "preview_url": None},
        ],
    }
    designing = [
        snapshot
        for snapshot in session.commit_snapshots
        if snapshot["message"] == "Designing presenter slides"
    ]
    assert designing


def test_create_task_completes_when_phase_fails(tmp_path):
    task = _presenter_task()
    phase = AsyncMock(return_value=PresenterPhaseResult(status="failed", total=0))

    session = _run_import(tmp_path, task, phase)

    [template] = _persisted_templates(session)
    assert len(template.layouts["layouts"]) == 2
    assert template.assets["layout_indexes"] == [0, 1]
    assert template.assets["presenter_layout_ids"] == []
    assert template.assets["presenter_previews"] == []
    assert task.status == "completed"
    assert task.data["presenter"]["status"] == "failed"
    assert task.data["presenter"]["kept"] == 0


def test_create_task_completes_when_presenter_layouts_cannot_be_applied(tmp_path):
    task = _presenter_task()
    broken = _kept_two_result()
    # A kept layout reusing a generated id cannot be appended (duplicate layout ids).
    broken.kept_layouts[0] = _presenter_layout("slide_1_4801")
    phase = AsyncMock(return_value=broken)

    session = _run_import(tmp_path, task, phase)

    [template] = _persisted_templates(session)
    assert [layout["id"] for layout in template.layouts["layouts"]] == [
        "slide_1_4801",
        "slide_2_4802",
    ]
    assert template.assets["presenter_layout_ids"] == []
    assert template.assets["presenter_previews"] == []
    assert task.status == "completed"
    assert task.data["presenter"]["status"] == "failed"
    assert task.data["presenter"]["kept"] == 0


def test_presenter_flag_false_skips_phase(tmp_path):
    task = _presenter_task(presenter_layouts=False)
    phase = AsyncMock(return_value=PresenterPhaseResult(status="skipped", total=0))

    session = _run_import(tmp_path, task, phase)

    assert phase.await_args.kwargs["enabled"] is False
    assert task.status == "completed"
    assert task.data["presenter"] == {
        "status": "skipped",
        "total": 0,
        "kept": 0,
        "layouts": [],
    }
    assert not any(
        snapshot["message"] == "Designing presenter slides"
        for snapshot in session.commit_snapshots
    )


def test_create_template_request_enables_presenter_layouts_by_default():
    request = CreateTemplateRequest(
        pptx_url="/app_data/uploads/template.pptx",
        slide_image_urls=["/app_data/images/slide-1.png"],
    )

    assert request.presenter_layouts is True


def test_template_not_persisted_before_phase_finishes(tmp_path):
    task = _presenter_task()
    seen = {}
    session_ref = {}

    async def phase(**_kwargs):
        session = session_ref["session"]
        seen["templates"] = _persisted_templates(session)
        return _kept_two_result()

    original_init = _TemplateTaskSession.__init__

    def capture_init(self, task):
        original_init(self, task)
        session_ref["session"] = self

    with patch.object(_TemplateTaskSession, "__init__", capture_init):
        session = _run_import(tmp_path, task, phase)

    assert seen["templates"] == []
    assert len(_persisted_templates(session)) == 1


def test_patch_after_import_keeps_presenter_layouts(tmp_path, fake_async_session):
    task = _presenter_task()
    session = _run_import(tmp_path, task, AsyncMock(return_value=_kept_two_result()))
    [template] = _persisted_templates(session)
    template_id = template.id
    fake_async_session._get_results[template_id] = template
    patched_layout = {
        **TEMPLATE_LAYOUTS["layouts"][0],
        "id": "slide_1_edited",
    }

    asyncio.run(
        patch_template_slide_layout(
            template_id,
            PatchTemplateSlideLayoutRequest(index=0, layout=patched_layout),
            sql_session=fake_async_session,
        )
    )

    assert [layout["id"] for layout in template.layouts["layouts"]] == [
        "slide_1_edited",
        "slide_2_4802",
        "content_presenter_01",
        "title_presenter_02",
    ]
    assert template.assets["layout_indexes"] == [0, 1, 2, 3]
    assert template.assets["presenter_layout_ids"] == [
        "content_presenter_01",
        "title_presenter_02",
    ]

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            create_template_slide_layouts(
                CreateTemplateLayoutsRequest(template_id=template_id, indices=[2]),
                sql_session=fake_async_session,
            )
        )
    assert exc.value.status_code == 400
    assert exc.value.detail == "Invalid slide index"


def test_progress_updates_preserve_presenter():
    from api.v1.ppt.endpoints.template import _commit_template_task_progress

    presenter = {"status": "running", "total": 3, "kept": 1, "layouts": []}
    task = _presenter_task()
    task.data = {**task.data, "presenter": presenter}
    session = _TemplateTaskSession(task)

    asyncio.run(
        _commit_template_task_progress(
            task,
            session,
            completed_layout_indices={0},
            total_layouts=2,
            name="Deck",
            thumbnail=None,
        )
    )

    assert task.data["presenter"] == presenter
    assert task.data["created_layouts"] == 1
    assert task.data["template_v2_id"] == "template-v2-presenter"


def test_failed_presenter_progress_commit_still_saves_template(tmp_path):
    task = _presenter_task()
    calls = {"rollback": 0, "refreshed": []}

    class FlakySession(_TemplateTaskSession):
        async def commit(self):
            data = self.task.data or {}
            if (data.get("presenter") or {}).get("status") == "running":
                raise RuntimeError("database is locked")
            await super().commit()

        async def rollback(self):
            calls["rollback"] += 1

        async def refresh(self, obj):
            calls["refreshed"].append(obj)

    async def phase(**kwargs):
        try:
            await kwargs["on_progress"](PresenterPhaseResult(status="running", total=3))
        except RuntimeError:
            pass  # the real pipeline logs and swallows progress errors
        return _kept_two_result()

    session = _run_import(tmp_path, task, phase, session_class=FlakySession)

    assert calls["rollback"] == 1
    assert calls["refreshed"][0] is task
    [template] = _persisted_templates(session)
    assert len(template.layouts["layouts"]) == 4
    assert task.status == "completed"
    assert task.data["presenter"]["status"] == "done"


def test_failed_initial_presenter_commit_still_saves_template(tmp_path):
    task = _presenter_task()
    calls = {"rollback": 0, "refreshed": []}

    class FlakySession(_TemplateTaskSession):
        async def commit(self):
            presenter = (self.task.data or {}).get("presenter") or {}
            if (
                self.task.message == "Designing presenter slides"
                and presenter.get("status") == "pending"
            ):
                raise RuntimeError("database is locked")
            await super().commit()

        async def rollback(self):
            calls["rollback"] += 1

        async def refresh(self, obj):
            calls["refreshed"].append(obj)

    phase = AsyncMock(return_value=_kept_two_result())

    session = _run_import(tmp_path, task, phase, session_class=FlakySession)

    assert calls["rollback"] == 1
    assert calls["refreshed"][0] is task
    phase.assert_awaited_once()
    [template] = _persisted_templates(session)
    assert len(template.layouts["layouts"]) == 4
    assert task.status == "completed"
    assert task.data["presenter"]["status"] == "done"


def test_failed_transaction_after_presenter_phase_is_recovered_before_saving(tmp_path):
    # e.g. a progress commit cut off by the phase budget left the transaction failed
    task = _presenter_task()
    calls = {"rollback": 0, "refreshed": []}

    class BrokenTransactionSession(_TemplateTaskSession):
        is_active = True

        async def rollback(self):
            calls["rollback"] += 1
            self.is_active = True

        async def refresh(self, obj):
            calls["refreshed"].append(obj)

    async def phase(**_kwargs):
        session_ref["session"].is_active = False
        return _kept_two_result()

    session_ref = {}
    original_init = BrokenTransactionSession.__init__

    def capture_init(self, task):
        original_init(self, task)
        session_ref["session"] = self

    with patch.object(BrokenTransactionSession, "__init__", capture_init):
        session = _run_import(tmp_path, task, phase, session_class=BrokenTransactionSession)

    assert calls["rollback"] == 1
    assert calls["refreshed"][0] is task
    [template] = _persisted_templates(session)
    assert len(template.layouts["layouts"]) == 4
    assert task.status == "completed"
    assert task.data["presenter"]["status"] == "done"


def test_hidden_template_task_is_marked_and_stays_marked_on_retry(fake_async_session):
    with patch(
        "api.v1.ppt.endpoints.template.resolve_app_path_to_filesystem",
        return_value=__file__,
    ):
        task = asyncio.run(
            create_template(
                background_tasks=BackgroundTasks(),
                request=CreateTemplateRequest(
                    pptx_url="/app_data/uploads/template.pptx",
                    slide_image_urls=["/app_data/images/slide-1.png"],
                    hidden=True,
                ),
                sql_session=fake_async_session,
            )
        )
    assert task.data["hidden"] is True
    assert _template_task_identity_data(task)["hidden"] is True

    task.status = "error"
    fake_async_session._get_results[task.id] = task
    retried = asyncio.run(
        retry_create_template(
            background_tasks=BackgroundTasks(),
            task_id=task.id,
            sql_session=fake_async_session,
        )
    )
    assert retried.data["hidden"] is True


def test_build_created_template_stores_the_hidden_flag():
    def build(hidden):
        return _build_created_template(
            CreateTemplateRequest(
                pptx_url="/app_data/uploads/template.pptx",
                slide_image_urls=["/app_data/images/slide-1.png"],
                hidden=hidden,
            ),
            pptx_path=__file__,
            raw_layouts_json=RAW_LAYOUTS,
            available_fonts={},
            generated_layouts=SlideLayouts.model_validate(TEMPLATE_LAYOUTS),
            merged_components=MergedComponents(components=[]),
            generated_theme=None,
        )

    assert build(True).assets["hidden"] is True
    assert "hidden" not in build(False).assets


def test_list_templates_leaves_hidden_ones_out():
    now = datetime(2026, 6, 8, tzinfo=timezone.utc)
    rows = [
        ("shown", "A", None, TEMPLATE_LAYOUTS, {}, False, now, now),
        ("tucked", "B", None, TEMPLATE_LAYOUTS, {"hidden": True}, False, now, now),
    ]
    response = asyncio.run(
        list_templates(
            request=_http_request(), page=1, page_size=20, sql_session=_ListSession(rows=rows)
        )
    )
    assert [item.id for item in response.items] == ["shown"]
    assert response.total == 1


def test_patching_hidden_false_unhides_and_get_reports_it(fake_async_session):
    template = TemplateV2(
        id="tucked", name="Mine", layouts=TEMPLATE_LAYOUTS, assets={"hidden": True}, is_default=False
    )
    fake_async_session._get_results["tucked"] = template

    def read():
        return asyncio.run(
            get_template(request=_http_request(), template_id="tucked", sql_session=fake_async_session)
        )

    assert read().hidden is True
    asyncio.run(
        update_template_metadata(
            template_id="tucked",
            request=UpdateTemplateMetadataRequest(hidden=False),
            sql_session=fake_async_session,
        )
    )
    assert "hidden" not in template.assets
    assert read().hidden is False
