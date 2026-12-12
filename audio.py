"""Voice messages -> text. No Discord imports: the cog passes raw bytes in.

Audio is kept in memory only and sent to Gemini inline, so no temporary files are
ever written to disk (nothing to clean up, nothing left behind after a crash).
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass

from llm import LLM, LLMRateLimited, LLMUnavailable

log = logging.getLogger(__name__)

MAX_AUDIO_BYTES = 15 * 1024 * 1024  # Gemini inline requests are capped at 20 MB in total
MAX_SHOWN_CHARS = 1500              # «Я почув: …» must fit into one Discord message (2000)

_MIME_BY_EXT = {".ogg": "audio/ogg", ".oga": "audio/ogg", ".opus": "audio/ogg", ".mp3": "audio/mpeg",
                ".m4a": "audio/mp4", ".mp4": "audio/mp4", ".wav": "audio/wav", ".webm": "audio/webm",
                ".flac": "audio/flac", ".aac": "audio/aac"}


@dataclass
class VoiceText:
    """Either text (success) or an error code from texts.VOICE_ERRORS."""
    text: str | None = None
    error: str | None = None


def audio_mime(content_type: str | None, filename: str) -> str | None:
    """MIME type to send to Gemini, or None if the attachment is not audio."""
    if content_type and content_type.startswith("audio/"):
        return content_type.split(";")[0].strip()  # "audio/ogg; codecs=opus" -> "audio/ogg"
    return _MIME_BY_EXT.get(os.path.splitext(filename.lower())[1])


def shown(text: str) -> str:
    """Transcript as quoted back to the user, cut to fit a Discord message."""
    return text if len(text) <= MAX_SHOWN_CHARS else text[:MAX_SHOWN_CHARS].rsplit(" ", 1)[0] + "…"


async def transcribe(llm: LLM, data: bytes, mime: str) -> VoiceText:
    """One transcription call with all failure modes mapped to polite error codes."""
    if not data:
        return VoiceText(error="unclear")
    if len(data) > MAX_AUDIO_BYTES:
        return VoiceText(error="too_big")
    try:
        result = await llm.transcribe_audio(data, mime)
    except (LLMRateLimited, LLMUnavailable):
        return VoiceText(error="busy")
    if result is None:
        return VoiceText(error="failed")
    text = " ".join(result.text.split())
    if result.is_empty_or_unintelligible or not text:
        log.info("transcribe: empty or unintelligible audio (%d bytes)", len(data))
        return VoiceText(error="unclear")
    log.info("transcribe: %d bytes -> %d chars", len(data), len(text))
    return VoiceText(text=text)
