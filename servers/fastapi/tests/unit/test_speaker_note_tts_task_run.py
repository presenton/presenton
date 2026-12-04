"""The async narration task reports what the run did: success, a partial run, or a failure."""

import asyncio
import uuid

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import api.v1.ppt.endpoints.presentation as endpoint
from constants.tts_languages import resolve_tts_language
from enums.async_task_status import AsyncTaskStatus
from models.sql.async_task import AsyncTaskModel
from services.speaker_note_tts_service import SpeakerNoteAudioGenerationResult

REASON = "The speech provider could not read this slide: in-flight requests"


def _result(*, generated=(), failed=(), reused=()):
    result = SpeakerNoteAudioGenerationResult(language=resolve_tts_language("en"))
    result.generated_slide_indexes = list(generated)
    result.reused_slide_indexes = list(reused)
    result.failed_slide_indexes = list(failed)
    result.skipped = [{"slide_index": i, "reason": REASON} for i in failed]
    return result


def _run(tmp_path, monkeypatch, result):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'task.db'}")
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(endpoint, "async_session_maker", sessions)

    async def no_deck(_id, _session):
        return object(), []

    async def fake_generate(**_kwargs):
        return result

    monkeypatch.setattr(endpoint, "_presentation_with_slides_for_speaker_notes", no_deck)
    monkeypatch.setattr(endpoint, "generate_speaker_note_audios", fake_generate)
    presentation_id = uuid.uuid4()

    async def scenario():
        async with engine.begin() as connection:
            await connection.run_sync(AsyncTaskModel.__table__.create)
        async with sessions() as session:
            task = AsyncTaskModel(type="speaker_notes_tts", status=AsyncTaskStatus.PENDING)
            session.add(task)
            await session.commit()
            task_id = task.id
        await endpoint.run_generate_speaker_note_audios_task(
            task_id, presentation_id, "en", None, False, None, None
        )
        async with sessions() as session:
            return await session.get(AsyncTaskModel, task_id)

    return asyncio.run(scenario())


def test_a_full_run_completes(tmp_path, monkeypatch):
    task = _run(tmp_path, monkeypatch, _result(generated=[0, 1]))
    assert task.status == AsyncTaskStatus.COMPLETED
    assert task.data["failed_slide_indexes"] == []
    assert (task.data["completed_slides"], task.data["total_slides"]) == (2, 2)


def test_a_partial_run_completes_and_names_the_failed_slides(tmp_path, monkeypatch):
    task = _run(tmp_path, monkeypatch, _result(generated=[1, 3], failed=[0, 2]))
    assert task.status == AsyncTaskStatus.COMPLETED
    assert task.data["failed_slide_indexes"] == [0, 2]
    assert task.data["total_slides"] == 4
    assert task.data["failed"] == 2
    assert task.data["audios"]["failed_slide_indexes"] == [0, 2]
    assert "2 could not be read" in task.message


def test_a_run_where_every_slide_failed_is_an_error_with_the_reason(tmp_path, monkeypatch):
    task = _run(tmp_path, monkeypatch, _result(failed=[0, 1]))
    assert task.status == AsyncTaskStatus.ERROR
    assert REASON in str(task.error)


def test_a_run_with_everything_reused_completes(tmp_path, monkeypatch):
    task = _run(tmp_path, monkeypatch, _result(reused=[0, 1]))
    assert task.status == AsyncTaskStatus.COMPLETED
    assert task.data["failed_slide_indexes"] == []
