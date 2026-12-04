import asyncio
import sys
import os
import uuid
from unittest.mock import patch

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

import services.speaker_note_tts_service as tts_service
from constants.tts_languages import UnsupportedTTSLanguageError
from models.sql.presentation import PresentationModel, PresentationVersion
from models.sql.slide import SlideModel
from models.sql.speaker_note_audio import SpeakerNoteAudioModel
# Imported so the owner_id foreign keys can resolve their column type.
from models.sql.user import User  # noqa: F401
from services.speaker_note_tts_service import (
    SpeakerNoteTTSConfigurationError,
    delete_speaker_note_audios,
    generate_speaker_note_audios,
    get_speaker_note_tts_config,
    list_speaker_note_audios,
    mp3_duration_seconds,
)

# MPEG 1 Layer III, 128 kbps, 44100 Hz, no padding: 417 bytes per frame,
# 1152 samples per frame.
MP3_FRAME = b"\xff\xfb\x90\x00" + b"\x00" * 413


def _mp3(frames: int = 8) -> bytes:
    return MP3_FRAME * frames


def _wav(seconds: float = 1.0, sample_rate: int = 44100) -> bytes:
    """A 16-bit mono WAVE file of the requested length, silent throughout."""
    byte_rate = sample_rate * 2
    data = b"\x00" * int(byte_rate * seconds)
    return (
        b"RIFF"
        + (36 + len(data)).to_bytes(4, "little")
        + b"WAVEfmt "
        + (16).to_bytes(4, "little")
        + (1).to_bytes(2, "little")
        + (1).to_bytes(2, "little")
        + sample_rate.to_bytes(4, "little")
        + byte_rate.to_bytes(4, "little")
        + (2).to_bytes(2, "little")
        + (16).to_bytes(2, "little")
        + b"data"
        + len(data).to_bytes(4, "little")
        + data
    )


def _configure_tts(monkeypatch):
    monkeypatch.setenv("OPENAI_COMPAT_TTS_BASE_URL", "https://tts.example/v1")
    monkeypatch.setenv("OPENAI_COMPAT_TTS_API_KEY", "test-key")
    monkeypatch.setenv(
        "OPENAI_COMPAT_TTS_MODEL", "google/gemini-3.1-flash-tts-preview"
    )
    monkeypatch.delenv("OPENAI_COMPAT_TTS_VOICE", raising=False)
    monkeypatch.delenv("OPENAI_COMPAT_TTS_TRANSPORT", raising=False)
    monkeypatch.delenv("OPENAI_COMPAT_TTS_INSTRUCTION", raising=False)


class _Deck:
    """A two-slide deck on its own SQLite database."""

    def __init__(self, tmp_path, language="English"):
        self.engine = create_async_engine(
            f"sqlite+aiosqlite:///{tmp_path / 'tts.db'}"
        )
        self.session_maker = async_sessionmaker(self.engine, expire_on_commit=False)
        self.presentation_id = uuid.uuid4()
        self.slide_ids = [uuid.uuid4(), uuid.uuid4(), uuid.uuid4()]
        self.language = language

    async def seed(self):
        async with self.engine.begin() as connection:
            await connection.run_sync(PresentationModel.__table__.create)
            await connection.run_sync(SlideModel.__table__.create)
            await connection.run_sync(SpeakerNoteAudioModel.__table__.create)
        async with self.session_maker() as session:
            session.add(
                PresentationModel(
                    id=self.presentation_id,
                    version=PresentationVersion.V2_STANDARD,
                    content="Annual review",
                    n_slides=3,
                    language=self.language,
                    title="Annual Review",
                )
            )
            session.add(
                SlideModel(
                    id=self.slide_ids[0],
                    presentation=self.presentation_id,
                    layout_group="general",
                    layout="title",
                    index=0,
                    content={"title": "Revenue"},
                    speaker_note="Revenue grew thirty four percent this year.",
                )
            )
            session.add(
                SlideModel(
                    id=self.slide_ids[1],
                    presentation=self.presentation_id,
                    layout_group="general",
                    layout="bulleted-list",
                    index=1,
                    content={"title": "Next steps"},
                    speaker_note="We are hiring eight engineers next quarter.",
                )
            )
            session.add(
                SlideModel(
                    id=self.slide_ids[2],
                    presentation=self.presentation_id,
                    layout_group="general",
                    layout="blank",
                    index=2,
                    content={"title": "Thanks"},
                    speaker_note="",
                )
            )
            await session.commit()


async def _run(tmp_path, monkeypatch, *, language, deck_language="English", **kwargs):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path / "app_data"))
    _configure_tts(monkeypatch)
    deck = _Deck(tmp_path, language=deck_language)
    await deck.seed()
    async with deck.session_maker() as session:
        presentation = await session.get(PresentationModel, deck.presentation_id)
        slides = [
            await session.get(SlideModel, slide_id) for slide_id in deck.slide_ids
        ]
        result = await generate_speaker_note_audios(
            presentation=presentation,
            slides=slides,
            language=language,
            sql_session=session,
            **kwargs,
        )
    return deck, result


def test_missing_configuration_is_reported(monkeypatch):
    monkeypatch.delenv("OPENAI_COMPAT_TTS_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_COMPAT_TTS_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_COMPAT_TTS_MODEL", raising=False)
    with pytest.raises(SpeakerNoteTTSConfigurationError):
        get_speaker_note_tts_config()


def test_configuration_prefers_the_requested_voice(monkeypatch):
    _configure_tts(monkeypatch)
    assert get_speaker_note_tts_config().voice == "alloy"
    monkeypatch.setenv("OPENAI_COMPAT_TTS_VOICE", "Kore")
    assert get_speaker_note_tts_config().voice == "Kore"
    assert get_speaker_note_tts_config("Puck").voice == "Puck"


def test_unsupported_language_is_rejected_before_any_synthesis(tmp_path, monkeypatch):
    with patch.object(tts_service, "synthesize_speech") as synthesize:
        with pytest.raises(UnsupportedTTSLanguageError):
            asyncio.run(_run(tmp_path, monkeypatch, language="Klingon"))
    synthesize.assert_not_called()


def test_notes_are_translated_when_the_deck_speaks_another_language(
    tmp_path, monkeypatch
):
    async def fake_translate(*, notes, target_language, **_kwargs):
        assert target_language == "Italian"
        return {index: f"[it] {note}" for index, note in notes.items()}

    with patch.object(tts_service, "synthesize_speech", return_value=_mp3()) as synth, \
         patch.object(tts_service, "translate_speaker_notes", side_effect=fake_translate):
        deck, result = asyncio.run(
            _run(tmp_path, monkeypatch, language="Italian", deck_language="English")
        )

    assert result.language.code == "it"
    assert result.generated_slide_indexes == [0, 1]
    # The slide with no note is reported, never synthesized.
    assert [entry["slide_index"] for entry in result.skipped] == [2]
    assert synth.call_count == 2
    spoken = {audio.slide_index: audio for audio in result.audios}
    assert spoken[0].text.startswith("[it] ")
    assert spoken[0].translated is True
    assert spoken[0].language == "it"
    assert spoken[0].duration_seconds == pytest.approx(0.209, abs=0.002)
    assert os.path.isfile(spoken[0].path)
    assert spoken[0].url.startswith("/app_data/audio/")


def test_notes_are_not_translated_when_the_deck_already_speaks_the_language(
    tmp_path, monkeypatch
):
    with patch.object(tts_service, "synthesize_speech", return_value=_mp3()), \
         patch.object(tts_service, "translate_speaker_notes") as translate:
        deck, result = asyncio.run(
            _run(tmp_path, monkeypatch, language="it", deck_language="Italiano")
        )

    translate.assert_not_called()
    assert all(audio.translated is False for audio in result.audios)
    assert result.audios[0].text.startswith("Revenue grew")


def test_a_slide_whose_translation_fails_gets_no_audio(tmp_path, monkeypatch):
    async def partial_translate(*, notes, **_kwargs):
        return {min(notes): "[it] solo questa"}

    with patch.object(tts_service, "synthesize_speech", return_value=_mp3()) as synth, \
         patch.object(
             tts_service, "translate_speaker_notes", side_effect=partial_translate
         ):
        _deck, result = asyncio.run(
            _run(tmp_path, monkeypatch, language="Italian", deck_language="English")
        )

    assert synth.call_count == 1
    assert result.generated_slide_indexes == [0]
    reasons = {entry["slide_index"]: entry["reason"] for entry in result.skipped}
    assert "translate" in reasons[1]


def test_a_second_run_reuses_current_audio_and_regenerate_replaces_it(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path / "app_data"))
    _configure_tts(monkeypatch)
    deck = _Deck(tmp_path, language="Italian")

    async def scenario():
        await deck.seed()
        async with deck.session_maker() as session:
            presentation = await session.get(PresentationModel, deck.presentation_id)
            slides = [
                await session.get(SlideModel, slide_id) for slide_id in deck.slide_ids
            ]
            first = await generate_speaker_note_audios(
                presentation=presentation,
                slides=slides,
                language="it",
                sql_session=session,
            )
            # Rows are re-read into the same session on every run, so the paths
            # of the first run are snapshotted before a later run updates them.
            first_paths = {audio.slide_index: audio.path for audio in first.audios}
            second = await generate_speaker_note_audios(
                presentation=presentation,
                slides=slides,
                language="it",
                sql_session=session,
            )
            third = await generate_speaker_note_audios(
                presentation=presentation,
                slides=slides,
                language="it",
                sql_session=session,
                regenerate=True,
            )
            return first, second, third, first_paths

    with patch.object(tts_service, "synthesize_speech", return_value=_mp3()) as synth:
        first, second, third, first_paths = asyncio.run(scenario())

    assert first.generated_slide_indexes == [0, 1]
    assert second.generated_slide_indexes == []
    assert second.reused_slide_indexes == [0, 1]
    assert third.generated_slide_indexes == [0, 1]
    assert synth.call_count == 4

    # Regeneration replaces the file rather than overwriting it, and the stale
    # one is removed so a cached URL cannot serve old narration.
    third_paths = {audio.slide_index: audio.path for audio in third.audios}
    assert first_paths[0] != third_paths[0]
    assert not os.path.exists(first_paths[0])
    assert os.path.isfile(third_paths[0])
    # One row per slide and language, not one per run.
    assert len(third.audios) == 2


def test_an_edited_note_is_read_again_without_being_asked_to(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path / "app_data"))
    _configure_tts(monkeypatch)
    deck = _Deck(tmp_path, language="Italian")

    async def scenario():
        await deck.seed()
        async with deck.session_maker() as session:
            presentation = await session.get(PresentationModel, deck.presentation_id)
            slides = [
                await session.get(SlideModel, slide_id) for slide_id in deck.slide_ids
            ]
            await generate_speaker_note_audios(
                presentation=presentation,
                slides=slides,
                language="it",
                sql_session=session,
            )
            slides[1].speaker_note = "Assumeremo dodici ingegneri il prossimo trimestre."
            session.add(slides[1])
            await session.commit()
            return await generate_speaker_note_audios(
                presentation=presentation,
                slides=slides,
                language="it",
                sql_session=session,
            )

    with patch.object(tts_service, "synthesize_speech", return_value=_mp3()):
        result = asyncio.run(scenario())

    assert result.generated_slide_indexes == [1]
    assert result.reused_slide_indexes == [0]


def test_readings_are_listed_in_slide_order_and_can_be_deleted(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path / "app_data"))
    _configure_tts(monkeypatch)
    deck = _Deck(tmp_path, language="Italian")

    async def scenario():
        await deck.seed()
        async with deck.session_maker() as session:
            presentation = await session.get(PresentationModel, deck.presentation_id)
            slides = [
                await session.get(SlideModel, slide_id) for slide_id in deck.slide_ids
            ]
            await generate_speaker_note_audios(
                presentation=presentation,
                slides=slides,
                language="it",
                sql_session=session,
                slide_indexes=[1],
            )
            await generate_speaker_note_audios(
                presentation=presentation,
                slides=slides,
                language="it",
                sql_session=session,
                slide_indexes=[0],
            )
            listed = await list_speaker_note_audios(
                session, presentation_id=deck.presentation_id
            )
            paths = [audio.path for audio in listed]
            deleted = await delete_speaker_note_audios(
                session, presentation_id=deck.presentation_id
            )
            remaining = await list_speaker_note_audios(
                session, presentation_id=deck.presentation_id
            )
            return listed, paths, deleted, remaining

    with patch.object(tts_service, "synthesize_speech", return_value=_mp3()):
        listed, paths, deleted, remaining = asyncio.run(scenario())

    assert [audio.slide_index for audio in listed] == [0, 1]
    assert deleted == 2
    assert remaining == []
    assert not any(os.path.exists(path) for path in paths)


def test_a_deck_can_hold_a_reading_per_language(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path / "app_data"))
    _configure_tts(monkeypatch)
    deck = _Deck(tmp_path, language="Italian")

    async def fake_translate(*, notes, **_kwargs):
        return {index: f"[en] {note}" for index, note in notes.items()}

    async def scenario():
        await deck.seed()
        async with deck.session_maker() as session:
            presentation = await session.get(PresentationModel, deck.presentation_id)
            slides = [
                await session.get(SlideModel, slide_id) for slide_id in deck.slide_ids
            ]
            await generate_speaker_note_audios(
                presentation=presentation,
                slides=slides,
                language="it",
                sql_session=session,
            )
            await generate_speaker_note_audios(
                presentation=presentation,
                slides=slides,
                language="en",
                sql_session=session,
            )
            everything = await list_speaker_note_audios(
                session, presentation_id=deck.presentation_id
            )
            italian = await list_speaker_note_audios(
                session, presentation_id=deck.presentation_id, language="Italian"
            )
            return everything, italian

    with patch.object(tts_service, "synthesize_speech", return_value=_mp3()), \
         patch.object(
             tts_service, "translate_speaker_notes", side_effect=fake_translate
         ):
        everything, italian = asyncio.run(scenario())

    assert len(everything) == 4
    assert {audio.language for audio in everything} == {"it", "en"}
    assert [audio.slide_index for audio in italian] == [0, 1]


@pytest.mark.parametrize("frames", [1, 8, 40])
def test_mp3_duration_is_summed_frame_by_frame(frames):
    assert mp3_duration_seconds(_mp3(frames)) == pytest.approx(
        frames * 1152 / 44100, abs=0.001
    )


def test_mp3_duration_skips_an_id3_tag():
    tag_body = b"\x00" * 32
    tagged = b"ID3\x03\x00\x00" + bytes([0, 0, 0, 32]) + tag_body + _mp3(4)
    assert mp3_duration_seconds(tagged) == pytest.approx(4 * 1152 / 44100, abs=0.001)


@pytest.mark.parametrize("audio", [b"", b"not audio at all", b"\xff\xff\xff\xff"])
def test_mp3_duration_gives_up_rather_than_guessing(audio):
    assert mp3_duration_seconds(audio) is None


def test_audio_is_stored_under_the_format_the_provider_actually_sent(
    tmp_path, monkeypatch
):
    """A provider that answers WAV must not leave a file named .mp3.

    Reading notes through chat completions can return a container other than
    the one the request asked for, and the stored name has to match the bytes
    for a player -- or ffmpeg building the deck's video -- to read them.
    """
    wav = _wav(seconds=0.5)
    with patch.object(tts_service, "synthesize_speech", return_value=wav), \
         patch.object(tts_service, "translate_speaker_notes") as translate:
        _deck, result = asyncio.run(
            _run(tmp_path, monkeypatch, language="it", deck_language="Italiano")
        )

    translate.assert_not_called()
    first = result.audios[0]
    assert first.format == "wav"
    assert first.path.endswith(".wav")
    assert first.duration_seconds == pytest.approx(0.5, abs=0.001)


# --- Retries -----------------------------------------------------------------

import httpx
from openai import APIStatusError


def _status_error(status: int, message: str) -> APIStatusError:
    request = httpx.Request("POST", "https://tts.example/v1/audio/speech")
    response = httpx.Response(status, request=request, json={"error": {"message": message}})
    return APIStatusError(message, response=response, body={"error": {"message": message}})


IN_FLIGHT = (
    "This request would exceed your available credits given your current "
    "in-flight requests. Retry after in-flight requests settle, or add credits."
)


@pytest.fixture
def no_backoff(monkeypatch):
    monkeypatch.setattr(tts_service, "SPEAKER_NOTE_TTS_RETRY_BASE_DELAY", 0.0)
    monkeypatch.setattr(tts_service, "SPEAKER_NOTE_TTS_RETRY_MAX_DELAY", 0.0)


def test_a_provider_limiting_requests_in_flight_still_narrates_every_slide(
    tmp_path, monkeypatch, no_backoff
):
    """Concurrent calls are turned away (OpenRouter's in-flight 402); one at a time they succeed."""
    in_flight = 0

    async def limited(text, *, config):
        nonlocal in_flight
        in_flight += 1
        try:
            await asyncio.sleep(0.01)
            if in_flight > 1:
                raise _status_error(402, IN_FLIGHT)
            return _mp3()
        finally:
            in_flight -= 1

    with patch.object(tts_service, "synthesize_speech", side_effect=limited):
        deck, result = asyncio.run(
            _run(tmp_path, monkeypatch, language="en", deck_language="English")
        )

    assert result.generated_slide_indexes == [0, 1]
    assert result.failed_slide_indexes == []
    assert [entry["slide_index"] for entry in result.skipped] == [2]
    assert sorted(audio.slide_index for audio in result.audios) == [0, 1]


def test_a_transient_failure_is_retried_with_backoff(tmp_path, monkeypatch, no_backoff):
    calls = {"n": 0}

    async def flaky(text, *, config):
        calls["n"] += 1
        if calls["n"] <= 3:
            raise _status_error(503, "upstream overloaded")
        return _mp3()

    with patch.object(tts_service, "synthesize_speech", side_effect=flaky):
        _deck, result = asyncio.run(
            _run(tmp_path, monkeypatch, language="en", concurrency=1)
        )

    assert result.generated_slide_indexes == [0, 1]
    assert result.failed_slide_indexes == []


def test_an_exhausted_balance_fails_fast_and_is_reported(tmp_path, monkeypatch, no_backoff):
    synth_calls = {"n": 0}

    async def broke(text, *, config):
        synth_calls["n"] += 1
        raise _status_error(402, "Insufficient credits. Add more credits to continue.")

    with patch.object(tts_service, "synthesize_speech", side_effect=broke):
        _deck, result = asyncio.run(_run(tmp_path, monkeypatch, language="en"))

    # One call per slide: a plain 402 is not worth asking again.
    assert synth_calls["n"] == 2
    assert result.generated_slide_indexes == []
    assert result.failed_slide_indexes == [0, 1]
    reasons = {entry["slide_index"]: entry["reason"] for entry in result.skipped}
    assert "Insufficient credits" in reasons[0]


def test_a_slide_that_keeps_failing_gives_up_after_the_attempt_limit(
    tmp_path, monkeypatch, no_backoff
):
    monkeypatch.setattr(tts_service, "SPEAKER_NOTE_TTS_MAX_ATTEMPTS", 3)
    calls: dict[str, int] = {}

    async def second_always_fails(text, *, config):
        calls[text] = calls.get(text, 0) + 1
        if text.startswith("We are hiring"):
            raise _status_error(429, "Too many requests")
        return _mp3()

    with patch.object(tts_service, "synthesize_speech", side_effect=second_always_fails):
        _deck, result = asyncio.run(_run(tmp_path, monkeypatch, language="en"))

    assert result.generated_slide_indexes == [0]
    assert result.failed_slide_indexes == [1]
    # One concurrent try, then the full retry budget one at a time.
    assert calls["We are hiring eight engineers next quarter."] == 1 + 3


def test_each_slide_is_committed_as_soon_as_it_is_read(tmp_path, monkeypatch, no_backoff):
    """Progress and a reload see finished slides while the rest are still being read."""
    seen_in_db: list[int] = []
    deck_ref = {}

    first_stored = {}

    async def slow(text, *, config):
        if text.startswith("We are hiring"):
            # Once the first slide is reported done, it is already in the database,
            # while this one is still being read.
            first_stored.setdefault("event", asyncio.Event())
            await asyncio.wait_for(first_stored["event"].wait(), timeout=5)
            async with deck_ref["deck"].session_maker() as other:
                rows = await list_speaker_note_audios(
                    other, presentation_id=deck_ref["deck"].presentation_id, language="en"
                )
                seen_in_db.extend(audio.slide_index for audio in rows)
        return _mp3()

    original_deck = _Deck

    class _Spy(original_deck):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            deck_ref["deck"] = self

    monkeypatch.setattr(sys.modules[__name__], "_Deck", _Spy)
    progress: list[tuple[int, int]] = []

    async def on_progress(done, total):
        progress.append((done, total))
        first_stored.setdefault("event", asyncio.Event()).set()

    with patch.object(tts_service, "synthesize_speech", side_effect=slow):
        asyncio.run(
            _run(tmp_path, monkeypatch, language="en", concurrency=2, on_progress=on_progress)
        )

    assert seen_in_db == [0]
    assert progress == [(1, 2), (2, 2)]


def test_classification_of_provider_errors():
    classify = tts_service._is_transient_synthesis_error
    assert classify(_status_error(402, IN_FLIGHT))
    assert classify(_status_error(429, "slow down"))
    assert classify(_status_error(500, "boom"))
    assert not classify(_status_error(402, "Insufficient credits"))
    assert not classify(_status_error(401, "bad key"))
    assert not classify(_status_error(400, "invalid voice"))
    assert not classify(tts_service.SpeakerNoteTTSTransportError("both refused"))
    assert classify(RuntimeError("Speech provider returned no audio for a speaker note"))
    assert not classify(ValueError("nope"))
