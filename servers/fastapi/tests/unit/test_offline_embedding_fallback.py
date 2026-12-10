"""Generation keeps working when embedding models cannot be loaded.

Simulates a host with no network and no cached fastembed weights: the icon
vectorstore and the Mem0 embedder raise the same ``ValueError`` fastembed
raises after its download retries fail. No test touches the network.
"""

import asyncio
import uuid
from unittest.mock import Mock

import pytest

import services.icon_finder_service as icon_finder
import services.mem0_oss_memory as mem0_oss
from models.sql.slide import SlideModel
from services.icon_finder_service import IconFinderService
from services.mem0_presentation_memory_service import Mem0PresentationMemoryService
from utils import process_slides

MODEL_UNAVAILABLE = ValueError(
    "Could not load model sentence-transformers/all-MiniLM-L6-v2 from any source."
)


def _write_icon_model_snapshot(cache_dir, repo="models--qdrant--all-MiniLM-L6-v2-onnx"):
    snapshot = cache_dir / repo / "snapshots" / "abc123"
    snapshot.mkdir(parents=True)
    (snapshot / "model.onnx").write_bytes(b"onnx")
    return cache_dir


@pytest.fixture
def isolated_paths(tmp_path, monkeypatch):
    app_data = tmp_path / "app_data"
    cwd = tmp_path / "cwd"
    app_data.mkdir()
    cwd.mkdir()
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(app_data))
    monkeypatch.delenv("PRESENTON_FASTEMBED_ICON_CACHE_DIR", raising=False)
    monkeypatch.delattr(icon_finder.sys, "_MEIPASS", raising=False)
    monkeypatch.chdir(cwd)
    return tmp_path


def test_icon_cache_uses_model_shipped_in_packaged_build(isolated_paths, monkeypatch):
    bundled = _write_icon_model_snapshot(isolated_paths / "_internal" / "fastembed_cache")
    monkeypatch.setattr(
        icon_finder.sys, "_MEIPASS", str(isolated_paths / "_internal"), raising=False
    )

    assert icon_finder._icon_fastembed_cache_directory() == str(bundled)


def test_icon_cache_uses_model_next_to_server(isolated_paths):
    bundled = _write_icon_model_snapshot(
        isolated_paths / "cwd" / "fastembed_cache",
        repo="models--Qdrant--all-MiniLM-L6-v2-onnx",
    )

    assert icon_finder._icon_fastembed_cache_directory() == str(bundled)


def test_icon_cache_falls_back_to_writable_dir_without_shipped_model(isolated_paths):
    # An empty shipped cache (no snapshot) must not be selected.
    (isolated_paths / "cwd" / "fastembed_cache" / "models--qdrant--all-MiniLM-L6-v2-onnx").mkdir(
        parents=True
    )

    assert icon_finder._icon_fastembed_cache_directory() == str(
        isolated_paths / "app_data" / "fastembed_cache"
    )


def test_icon_cache_env_override_wins(isolated_paths, monkeypatch):
    _write_icon_model_snapshot(isolated_paths / "cwd" / "fastembed_cache")
    override = isolated_paths / "baked"
    monkeypatch.setenv("PRESENTON_FASTEMBED_ICON_CACHE_DIR", str(override))

    assert icon_finder._icon_fastembed_cache_directory() == str(override)


def test_icon_search_returns_empty_once_when_model_unavailable(isolated_paths, monkeypatch):
    load = Mock(side_effect=MODEL_UNAVAILABLE)
    monkeypatch.setattr(icon_finder.os.path, "isfile", lambda path: True)
    monkeypatch.setattr(icon_finder, "FastembedVectorstore", Mock(load=load))
    service = IconFinderService()

    first = asyncio.run(service.search_icons("growth chart"))
    second = asyncio.run(service.search_icons("team"))

    assert first == []
    assert second == []
    # The failed load is not retried on every slide.
    load.assert_called_once()


def test_slide_gets_placeholder_icon_when_icon_search_is_unavailable(monkeypatch):
    service = IconFinderService()
    service._initialization_failed = True
    monkeypatch.setattr(process_slides, "ICON_FINDER_SERVICE", service)
    slide = SlideModel(
        presentation=uuid.uuid4(),
        layout_group="general",
        layout="layout-1",
        index=0,
        content={"icon": {"__icon_query__": "growth", "__icon_url__": ""}},
        properties=None,
    )

    assets = asyncio.run(
        process_slides.process_slide_and_fetch_assets(
            image_generation_service=Mock(), slide=slide
        )
    )

    assert assets == []
    assert slide.content["icon"]["__icon_url__"].endswith("/static/icons/placeholder.svg")


@pytest.fixture
def fresh_mem0(tmp_path, monkeypatch):
    monkeypatch.setenv("MEM0_ENABLED", "true")
    monkeypatch.setenv("MEM0_REQUIRE_SPACY_MODEL", "false")
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path))
    monkeypatch.setattr(mem0_oss, "_shared_client", None)
    monkeypatch.setattr(mem0_oss, "_init_attempted", False)


def test_mem0_disables_itself_when_embedder_cannot_load(fresh_mem0, monkeypatch):
    memory_from_config = Mock(side_effect=MODEL_UNAVAILABLE)
    monkeypatch.setattr(mem0_oss, "memory_from_config", memory_from_config)
    service = Mem0PresentationMemoryService()
    presentation_id = uuid.uuid4()

    async def generation_calls():
        await service.store_generation_context(
            presentation_id,
            system_prompt="system",
            user_prompt="user",
            extracted_document_text=None,
            source_content="source",
            instructions=None,
        )
        await service.store_generated_outlines(presentation_id, [{"title": "Intro"}])
        return await service.retrieve_context(presentation_id, "intro")

    assert asyncio.run(generation_calls()) == ""
    assert mem0_oss.get_shared_mem0_client() is None
    # One failed initialization; later calls do not retry the download.
    memory_from_config.assert_called_once()
