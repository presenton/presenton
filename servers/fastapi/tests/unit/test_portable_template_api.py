import asyncio
import json
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile

from api.v1.ppt.endpoints import template as endpoints
from models.sql.template_v2 import TemplateV2


class Session:
    def __init__(self, template=None):
        self.template = template
        self.added = None
        self.committed = False

    async def get(self, model, template_id):
        return self.template

    def add(self, template):
        self.added = template

    async def commit(self):
        self.committed = True

    async def rollback(self):
        pass


def test_export_import_creates_a_new_custom_template(tmp_path, monkeypatch):
    image = tmp_path / "image.png"
    image.write_bytes(b"image bytes")
    monkeypatch.setattr(endpoints, "resolve_app_path_to_filesystem", lambda _: str(image))
    monkeypatch.setattr(endpoints, "get_app_data_directory_env", lambda: str(tmp_path))
    monkeypatch.setattr(endpoints, "get_pptx_to_json_directory", lambda: str(tmp_path / "pptx-to-json"))
    monkeypatch.setattr(endpoints, "absolute_fastapi_asset_url", lambda value: value)
    original = TemplateV2(
        id="original", name="My template", is_default=False,
        layouts={"layouts": [{"id": "intro", "description": "Intro", "components": []}]},
        assets={"thumbnail": "/app_data/images/image.png", "template_id": "original"},
    )

    async def run():
        response = await endpoints.export_template_bundle("original", Session(original))
        bundle = json.loads(response.body)
        session = Session()
        new_id = await endpoints.import_template_bundle(
            UploadFile(file=BytesIO(json.dumps(bundle).encode()), filename="template.json"), session,
        )
        assert session.committed
        assert new_id != original.id
        assert session.added.id == new_id
        assert not session.added.is_default
        assert session.added.assets["template_id"] == new_id
        name = next(iter(bundle["files"]))
        assert (tmp_path / "pptx-to-json" / new_id / name).read_bytes() == b"image bytes"
        assert session.added.assets["thumbnail"].endswith(f"/{new_id}/{name}")

    asyncio.run(run())


def test_import_rejects_invalid_file(tmp_path, monkeypatch):
    monkeypatch.setattr(endpoints, "get_app_data_directory_env", lambda: str(tmp_path))
    monkeypatch.setattr(endpoints, "get_pptx_to_json_directory", lambda: str(tmp_path / "pptx-to-json"))
    session = Session()
    with pytest.raises(HTTPException) as exc:
        asyncio.run(endpoints.import_template_bundle(
            UploadFile(file=BytesIO(b"not json"), filename="template.json"), session,
        ))
    assert exc.value.status_code == 400
    assert session.added is None
    assert not (tmp_path / "pptx-to-json").exists()
