import asyncio
import os

import pytest

from templates import fonts_and_slides_preview as preview
from utils import export_permissions

pytestmark = pytest.mark.skipif(os.name == "nt", reason="POSIX mode and group assertions")


def _alternate_group(path) -> int | None:
    current = path.stat().st_gid
    for gid in os.getgroups():
        if gid != current:
            return gid
    return None


def test_persisted_preview_images_are_readable_by_the_asset_proxy_group(tmp_path, monkeypatch):
    app_data = tmp_path / "app_data"
    app_data.mkdir()
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(app_data))

    # Export screenshots are written group-only (0640) by the export runner.
    source = tmp_path / "render" / "slide.png"
    source.parent.mkdir()
    source.write_bytes(b"png")
    source.chmod(0o640)

    reader_gid = _alternate_group(source)
    if reader_gid is None:
        pytest.skip("test user has no second group to verify the group change")
    monkeypatch.setattr(export_permissions, "export_reader_gid", lambda: reader_gid)

    dest = app_data / "uploads" / "users" / "u1" / "template-previews" / "s1" / "slide_1.png"
    persisted = asyncio.run(preview._persist_files_to_session([(str(dest), str(source))]))

    assert persisted == [str(dest)]
    assert dest.read_bytes() == b"png"
    assert dest.stat().st_gid == reader_gid
    assert dest.stat().st_mode & 0o777 == 0o640
    for folder in (dest.parent, dest.parent.parent, app_data / "uploads"):
        assert folder.stat().st_gid == reader_gid
        assert folder.stat().st_mode & 0o050 == 0o050
