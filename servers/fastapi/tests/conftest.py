import json
from pathlib import Path
from typing import Any

import pytest


def _block_sentry_init() -> None:
    """Keep tests from sending telemetry to a configured Sentry project.

    ``api.main`` calls ``sentry_sdk.init`` at import time whenever
    ``SENTRY_DSN`` is set, so a developer or CI shell carrying a real DSN
    would otherwise start a live client during collection. This runs when the
    conftest loads, before any test module imports ``api.main``, and replaces
    ``sentry_sdk.init`` with a no-op. Tests that check the init arguments
    patch ``sentry_sdk.init`` themselves.
    """
    try:
        import sentry_sdk
    except ImportError:
        return

    def _blocked_init(*_args: Any, **_kwargs: Any) -> None:
        return None

    sentry_sdk.init = _blocked_init


_block_sentry_init()


class FakeAsyncSession:
    def __init__(self, get_results: dict[Any, Any] | None = None):
        self._get_results = get_results or {}
        self.added: list[Any] = []
        self.added_all: list[Any] = []
        self.deleted: list[Any] = []
        self.commit_count = 0

    async def get(self, _model: Any, key: Any):
        return self._get_results.get(key)

    def add(self, obj: Any) -> None:
        self.added.append(obj)

    def add_all(self, objs: list[Any]) -> None:
        self.added_all.extend(list(objs))

    async def delete(self, obj: Any) -> None:
        self.deleted.append(obj)

    async def commit(self) -> None:
        self.commit_count += 1

    async def rollback(self) -> None:
        return None

    async def refresh(self, _obj: Any) -> None:
        return None

    async def execute(self, *_args: Any, **_kwargs: Any):
        class _EmptyResult:
            def scalars(self):
                return self

            def all(self):
                return []

            def __iter__(self):
                return iter([])

        return _EmptyResult()

    async def scalars(self, *_args: Any, **_kwargs: Any):
        return []


@pytest.fixture
def fake_async_session() -> FakeAsyncSession:
    return FakeAsyncSession()


@pytest.fixture
def snapshots_dir() -> Path:
    return Path(__file__).parent / "regression" / "snapshots"


@pytest.fixture
def load_snapshot(snapshots_dir: Path):
    def _load(name: str) -> dict[str, Any]:
        path = snapshots_dir / name
        return json.loads(path.read_text(encoding="utf-8"))

    return _load
