"""Voice: MIME detection, transcription error mapping, and the voice path through the interview."""
import audio
import interview
import texts
from llm import LLMRateLimited
from mock_llm import MOCK_VOICE_TEXT, MockLLM
from schemas import Transcript

LLM = MockLLM()


class FakeLLM:
    """Returns a fixed transcript, None (bad JSON twice) or raises 429; counts calls."""

    def __init__(self, result=None, rate_limited=False):
        self.result, self.rate_limited, self.calls = result, rate_limited, 0

    async def transcribe_audio(self, data, mime_type):
        self.calls += 1
        if self.rate_limited:
            raise LLMRateLimited("429")
        return self.result


def test_audio_mime():
    assert audio.audio_mime("audio/ogg; codecs=opus", "voice-message.ogg") == "audio/ogg"
    assert audio.audio_mime(None, "Запис.M4A") == "audio/mp4"
    assert audio.audio_mime("image/png", "photo.png") is None
    assert audio.audio_mime(None, "notes.txt") is None


def test_shown_cuts_long_transcript():
    long = "слово " * 1000
    cut = audio.shown(long)
    assert len(cut) <= audio.MAX_SHOWN_CHARS + 1 and cut.endswith("…")
    assert audio.shown("коротко") == "коротко"


async def test_transcribe_success_normalises_spaces():
    llm = FakeLLM(Transcript(text="  ходжу   щодня ", is_empty_or_unintelligible=False))
    assert (await audio.transcribe(llm, b"x", "audio/ogg")).text == "ходжу щодня"


async def test_transcribe_errors():
    unclear = FakeLLM(Transcript(text="", is_empty_or_unintelligible=True))
    assert (await audio.transcribe(unclear, b"x", "audio/ogg")).error == "unclear"
    assert (await audio.transcribe(FakeLLM(None), b"x", "audio/ogg")).error == "failed"
    assert (await audio.transcribe(FakeLLM(rate_limited=True), b"x", "audio/ogg")).error == "busy"
    assert set(texts.VOICE_ERRORS) >= {"unclear", "too_big", "busy", "failed"}


async def test_transcribe_rejects_without_calling_llm():
    llm = FakeLLM(Transcript(text="x", is_empty_or_unintelligible=False))
    assert (await audio.transcribe(llm, b"", "audio/ogg")).error == "unclear"
    big = b"0" * (audio.MAX_AUDIO_BYTES + 1)
    assert (await audio.transcribe(llm, big, "audio/ogg")).error == "too_big"
    assert llm.calls == 0


async def test_mock_transcribe_real_audio_bytes():
    t = await LLM.transcribe_audio(b"\xff\xfe\x00OggS\x81", "audio/ogg")
    assert t.text == MOCK_VOICE_TEXT and not t.is_empty_or_unintelligible


async def test_voice_answer_goes_through_same_pipeline(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "thread")
    result = await interview.handle_voice(db, LLM, session, "Ходжу щодня".encode(), "audio/ogg")
    assert result.messages[0] == texts.VOICE_HEARD.format(text="Ходжу щодня")
    assert result.next_question.order_index == 2
    answers = await db.get_answers(session.id)
    assert answers[0].status == "full" and answers[0].answer_text.lower() == "ходжу щодня"
    logged = await db._fetchall("SELECT via FROM messages_log WHERE session_id = ? AND role = 'user'",
                                (session.id,))
    assert [r["via"] for r in logged] == ["voice"]


async def test_spoken_stop_word_stops(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "thread")
    await interview.handle_voice(db, LLM, session, "стоп".encode(), "audio/ogg")
    assert (await db.get_session_by_id(session.id)).status == "stopped"


async def test_unclear_voice_saves_nothing(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "thread")
    result = await interview.handle_voice(db, LLM, session, b"   ", "audio/ogg")
    assert result.messages == [texts.VOICE_ERRORS["unclear"]] and result.next_question is None
    assert all(a.status == "unanswered" for a in await db.get_answers(session.id))
