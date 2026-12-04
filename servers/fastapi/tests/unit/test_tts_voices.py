import asyncio
from unittest.mock import patch

import pytest

import services.speaker_note_tts_service as tts_service
from constants.tts_voices import GEMINI_TTS_VOICES, OPENAI_TTS_VOICES, voices_for_model
from models.sql.presentation import PresentationModel
from models.sql.speaker_note_audio import SpeakerNoteAudioModel  # noqa: F401
from models.sql.user import User  # noqa: F401
from services.speaker_note_tts_service import (
    UnknownTTSVoiceError,
    deck_voice,
    get_speaker_note_tts_config,
    list_tts_voices,
    set_deck_voice,
    validate_tts_voice,
    voice_sample_path,
)
from test_speaker_note_tts_service import _Deck, _configure_tts, _mp3, _wav


@pytest.fixture
def gemini_tts(monkeypatch, tmp_path):
    for name in ("VERTEX_COMPAT_TTS_MODEL", "OPENROUTER_TTS_MODEL", "OPENAI_COMPAT_TTS_VOICE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("APP_DATA_DIRECTORY", str(tmp_path / "app_data"))
    _configure_tts(monkeypatch)


def test_voices_follow_the_model():
    assert voices_for_model("google/gemini-3.8-flash-tts") == GEMINI_TTS_VOICES
    assert voices_for_model("whatever", vertex=True) == GEMINI_TTS_VOICES
    assert voices_for_model("gpt-4o-mini-tts") == OPENAI_TTS_VOICES
    assert voices_for_model("openai/tts-1") == OPENAI_TTS_VOICES
    assert voices_for_model("some-local-model") == ()
    assert len({voice.id for voice in GEMINI_TTS_VOICES}) == 30


def test_catalog_and_validation(gemini_tts):
    voices, default = list_tts_voices()
    assert voices == GEMINI_TTS_VOICES
    assert default == get_speaker_note_tts_config().voice
    assert validate_tts_voice(" Puck ") == "Puck"
    with pytest.raises(UnknownTTSVoiceError):
        validate_tts_voice("nova")


def test_deck_voice_round_trip():
    deck = PresentationModel(content="x", n_slides=1, language="Italian")
    deck.narration = {"bubble": {"x": 1}}
    assert deck_voice(deck) is None
    set_deck_voice(deck, "Puck")
    assert deck.narration == {"bubble": {"x": 1}, "voice": "Puck"}
    assert deck_voice(deck) == "Puck"
    set_deck_voice(deck, None)
    assert deck.narration == {"bubble": {"x": 1}}


def test_sample_is_made_once_and_cached(gemini_tts):
    with patch.object(tts_service, "synthesize_speech", return_value=_wav(0.1)) as synth:
        first = asyncio.run(voice_sample_path("Puck"))
        second = asyncio.run(voice_sample_path("Puck"))
        other = asyncio.run(voice_sample_path("Kore"))
    assert first == second
    assert first[1] == "wav"
    assert other[0] != first[0]
    assert synth.call_count == 2
    assert synth.call_args_list[0].kwargs["config"].voice == "Puck"


def test_narration_uses_the_deck_voice_and_rereads_when_it_changes(gemini_tts, tmp_path):
    deck = _Deck(tmp_path, language="Italian")

    async def scenario():
        await deck.seed()
        async with deck.session_maker() as session:
            from models.sql.slide import SlideModel

            presentation = await session.get(PresentationModel, deck.presentation_id)
            slides = [await session.get(SlideModel, i) for i in deck.slide_ids]
            set_deck_voice(presentation, "Puck")
            first = await tts_service.generate_speaker_note_audios(
                presentation=presentation, slides=slides, language="it", sql_session=session
            )
            voices = {audio.voice for audio in first.audios}
            same = await tts_service.generate_speaker_note_audios(
                presentation=presentation, slides=slides, language="it", sql_session=session
            )
            set_deck_voice(presentation, "Kore")
            changed = await tts_service.generate_speaker_note_audios(
                presentation=presentation, slides=slides, language="it", sql_session=session
            )
            return voices, same, changed

    with patch.object(tts_service, "synthesize_speech", return_value=_mp3()):
        voices, same, changed = asyncio.run(scenario())
    assert voices == {"Puck"}
    assert same.generated_slide_indexes == []
    assert changed.generated_slide_indexes == [0, 1]
    assert {audio.voice for audio in changed.audios} == {"Kore"}
