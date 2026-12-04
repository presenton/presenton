"""Voices a deck can be narrated with, per speech provider.

The provider decides the names: Gemini speech models (on Vertex or through
OpenRouter's `google/*` models) ship their own prebuilt voices, OpenAI-style
speech endpoints the `alloy` family. `style` and `gender` are hints for the
voice picker only; nothing is sent to the provider but the name.
"""

from __future__ import annotations

from typing import Literal, NamedTuple

Gender = Literal["female", "male"]


class TTSVoice(NamedTuple):
    id: str
    gender: Gender
    style: str


# Gemini's prebuilt voices, with the one-word character Google gives each.
GEMINI_TTS_VOICES: tuple[TTSVoice, ...] = (
    TTSVoice("Kore", "female", "firm"),
    TTSVoice("Aoede", "female", "breezy"),
    TTSVoice("Leda", "female", "youthful"),
    TTSVoice("Zephyr", "female", "bright"),
    TTSVoice("Autonoe", "female", "bright"),
    TTSVoice("Callirrhoe", "female", "easyGoing"),
    TTSVoice("Despina", "female", "smooth"),
    TTSVoice("Erinome", "female", "clear"),
    TTSVoice("Laomedeia", "female", "upbeat"),
    TTSVoice("Achernar", "female", "soft"),
    TTSVoice("Gacrux", "female", "mature"),
    TTSVoice("Pulcherrima", "female", "forward"),
    TTSVoice("Vindemiatrix", "female", "gentle"),
    TTSVoice("Sulafat", "female", "warm"),
    TTSVoice("Charon", "male", "informative"),
    TTSVoice("Puck", "male", "upbeat"),
    TTSVoice("Fenrir", "male", "excitable"),
    TTSVoice("Orus", "male", "firm"),
    TTSVoice("Enceladus", "male", "breathy"),
    TTSVoice("Iapetus", "male", "clear"),
    TTSVoice("Umbriel", "male", "easyGoing"),
    TTSVoice("Algieba", "male", "smooth"),
    TTSVoice("Algenib", "male", "gravelly"),
    TTSVoice("Rasalgethi", "male", "informative"),
    TTSVoice("Alnilam", "male", "firm"),
    TTSVoice("Schedar", "male", "even"),
    TTSVoice("Achird", "male", "friendly"),
    TTSVoice("Zubenelgenubi", "male", "casual"),
    TTSVoice("Sadachbia", "male", "lively"),
    TTSVoice("Sadaltager", "male", "knowledgeable"),
)

# The voices every OpenAI speech model (tts-1, gpt-4o-mini-tts) accepts.
OPENAI_TTS_VOICES: tuple[TTSVoice, ...] = (
    TTSVoice("alloy", "female", "even"),
    TTSVoice("ash", "male", "clear"),
    TTSVoice("coral", "female", "warm"),
    TTSVoice("echo", "male", "smooth"),
    TTSVoice("fable", "male", "lively"),
    TTSVoice("nova", "female", "bright"),
    TTSVoice("onyx", "male", "mature"),
    TTSVoice("sage", "female", "gentle"),
    TTSVoice("shimmer", "female", "soft"),
)

# What a voice sample says. Italian, the product's home language.
TTS_VOICE_SAMPLE_TEXT = (
    "Ciao! Sono la voce che presenterà le tue slide. "
    "Benvenuto in questa presentazione: iniziamo."
)


def is_gemini_tts_model(model: str) -> bool:
    name = (model or "").strip().lower()
    return "gemini" in name or name.startswith("google/")


def voices_for_model(model: str, *, vertex: bool = False) -> tuple[TTSVoice, ...]:
    """The voice list of a speech model, or () when it is not one we know."""
    if vertex or is_gemini_tts_model(model):
        return GEMINI_TTS_VOICES
    name = (model or "").strip().lower().rsplit("/", 1)[-1]
    if name.startswith("tts-") or ("tts" in name and name.startswith("gpt")):
        return OPENAI_TTS_VOICES
    return ()
