"""Interview service: glue between brain (decisions) and db (state). No Discord.

The cog calls these functions and only sends the resulting messages.
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass

import audio
import brain
import names
import texts
from brain import TurnResult
from db import Database
from llm import LLM
from models import Question, Session, Survey

log = logging.getLogger(__name__)

MINUTES_PER_QUESTION = 1.5


@dataclass
class Entry:
    """What should happen when a user clicks 'Пройти опитування'."""
    kind: str  # not_active | closed | completed | busy | resume | new
    survey: Survey | None = None
    session: Session | None = None
    busy_with: Survey | None = None


async def check_entry(db: Database, survey_id: int, user_id: int, is_admin: bool = False) -> Entry:
    """Admins may retake a finished survey any number of times (handy for testing):
    their completed session is deleted and a fresh one starts."""
    survey = await db.get_survey(survey_id)
    if survey is None or survey.status == "draft":
        return Entry("not_active", survey)
    if survey.status == "closed":
        return Entry("closed", survey)
    session = await db.get_session(survey_id, user_id)
    if session and session.status == "completed":
        if not is_admin:
            return Entry("completed", survey, session)
        await db.delete_session(session.id)
        log.info("admin %s retakes survey #%d (old session #%d deleted)", user_id, survey_id, session.id)
        session = None
    other = await db.get_user_active_dm_session(user_id)
    if other and other.survey_id != survey_id:
        return Entry("busy", survey, session, busy_with=await db.get_survey(other.survey_id))
    if session:  # in_progress or stopped -> continue where they left off
        return Entry("resume", survey, session)
    return Entry("new", survey)


def onboarding_text(survey: Survey, question_count: int, in_thread: bool) -> str:
    minutes = max(2, round(question_count * MINUTES_PER_QUESTION))
    text = texts.ONBOARDING.format(
        title=survey.title, intro=survey.intro or texts.DEFAULT_INTRO, count=question_count, minutes=minutes,
        anon_line=texts.ONBOARDING_ANON if survey.is_anonymous else texts.ONBOARDING_NOT_ANON)
    return f"{texts.THREAD_NOTICE}\n\n{text}" if in_thread else text


async def begin(db: Database, survey: Survey, user_id: int, username: str,
                channel_id: int, channel_type: str) -> tuple[Session, TurnResult]:
    """Create the session and pick the first question."""
    session = await db.create_session(survey_id=survey.id, user_id=user_id, username=username,
                                      channel_id=channel_id, channel_type=channel_type)
    if needs_name(survey, session):  # non-anonymous: the name comes before the first question
        result = TurnResult(messages=[texts.ASK_NAME])
        await _log_bot(db, session, result)
        log.info("session #%d started (survey #%d, %s), asking for the name", session.id, survey.id, channel_type)
        return session, result
    questions = await db.get_questions(survey.id)
    result = brain.start(questions, await db.get_answers(session.id))
    await _apply(db, session, result)
    log.info("session #%d started (survey #%d, %s)", session.id, survey.id, channel_type)
    return await db.get_session_by_id(session.id), result  # fresh: current_question_id is set


def needs_name(survey: Survey | None, session: Session) -> bool:
    """Non-anonymous surveys start by asking «Ім'я та прізвище»; anonymous ones never ask or store it."""
    return survey is not None and not survey.is_anonymous and not session.full_name


async def resume(db: Database, session: Session) -> TurnResult:
    """Re-ask the current question (also re-activates a stopped session)."""
    if session.status == "stopped":
        await db.update_session(session.id, status="in_progress")
    if needs_name(await db.get_survey(session.survey_id), session):  # stopped/restarted before the name
        result = TurnResult(messages=[texts.RESUME, texts.ASK_NAME])
        await _log_bot(db, session, result)
        return result
    questions = await db.get_questions(session.survey_id)
    answers = await db.get_answers(session.id)
    current = next((q for q in questions if q.id == session.current_question_id), None)
    if session.pending_clash:  # we were waiting for a clash clarification
        result = TurnResult(messages=[texts.RESUME, brain.clash_question(session.pending_clash)])
        await _log_bot(db, session, result)
        return result
    if current and current.id in {a.question_id for a in answers if a.status not in brain.DONE_STATUSES}:
        result = TurnResult(next_question=current)
    else:
        result = brain.start(questions, answers)
    result.messages.insert(0, texts.RESUME)
    await _apply(db, session, result)
    result.can_undo = session.undo_json is not None
    return result


async def handle_text(db: Database, llm: LLM, session: Session, text: str, via: str = "text") -> TurnResult:
    """One respondent message -> brain -> saved state."""
    survey = await db.get_survey(session.survey_id)
    await db.log_message(session.id, "user", via, text)
    if survey is None or survey.status != "active":
        result = TurnResult(messages=[texts.SURVEY_CLOSED_MIDWAY])
        await _log_bot(db, session, result)
        return result
    if needs_name(survey, session):
        return await _handle_name(db, session, text)
    if brain.classify_command(text) == "undo":  # «назад»: Python only, no LLM
        return await undo(db, session)
    questions = await db.get_questions(session.survey_id)
    answers = await db.get_answers(session.id)
    result = await brain.process_user_turn(survey, questions, session, answers, text, llm)
    await _apply(db, session, result, answers)
    return result


async def handle_voice(db: Database, llm: LLM, session: Session, data: bytes, mime: str) -> TurnResult:
    """Voice message -> transcript -> «Я почув: …» -> exactly the same pipeline as text."""
    voice = await audio.transcribe(llm, data, mime)
    if voice.error:
        result = TurnResult(messages=[texts.VOICE_ERRORS[voice.error]])
        await db.log_message(session.id, "user", "voice", f"[voice: {voice.error}]")
        await _log_bot(db, session, result)
        return result
    result = await handle_text(db, llm, session, voice.text, via="voice")
    result.messages.insert(0, texts.VOICE_HEARD.format(text=audio.shown(voice.text)))
    return result


async def handle_button(db: Database, session: Session, action: str) -> TurnResult:
    """Skip/Stop buttons: same fast path as the words, no LLM."""
    survey = await db.get_survey(session.survey_id)
    if survey is None or survey.status != "active":
        return TurnResult(messages=[texts.SURVEY_CLOSED_MIDWAY])
    await db.log_message(session.id, "user", "text", f"[{action}]")
    if action == "undo":
        return await undo(db, session)
    answers = await db.get_answers(session.id)
    if action == "stop":
        result = brain.process_stop()
    else:
        questions = await db.get_questions(session.survey_id)
        result = brain.process_skip(questions, session, answers)
    await _apply(db, session, result, answers)
    return result


async def undo(db: Database, session: Session) -> TurnResult:
    """«Змінити попередню відповідь»: restore the state saved before the last answer, ask again.

    Restores the touched answers (text, status, follow-up and clash counters) and the session
    position, so the new reply simply replaces the old one: no duplicates, no extra follow-ups.
    One level deep: the snapshot is cleared after use.
    """
    questions = await db.get_questions(session.survey_id)
    snap = json.loads(session.undo_json) if session.undo_json else None
    if not snap:
        current = next((q for q in questions if q.id == session.current_question_id), None)
        result = TurnResult(messages=[texts.UNDO_NOTHING], next_question=current)
        await _log_bot(db, session, result)
        return result
    for saved in snap["answers"]:
        qid = saved.pop("question_id")
        await db.update_answer(session.id, qid, **saved)
    await db.update_session(session.id, **snap["session"], undo_json=None)
    restored = snap["session"]
    current = next((q for q in questions if q.id == restored["current_question_id"]), None)
    result = TurnResult(messages=[texts.UNDO_DONE], next_question=current)
    if restored["pending_clash_json"]:  # we were in the middle of a clash question
        result.messages.append(brain.clash_question(json.loads(restored["pending_clash_json"])))
        result.next_question = None
    log.info("session #%d: undo -> back to Q%s", session.id, restored["current_question_id"])
    await _log_bot(db, session, result)
    return result


@dataclass(frozen=True)
class Progress:
    """What every question message shows: survey title and question count."""
    title: str
    total: int


async def question_progress(db: Database, survey_id: int) -> Progress:
    survey = await db.get_survey(survey_id)
    return Progress(title=survey.title if survey else "", total=len(await db.get_questions(survey_id)))


# ---------- internals ----------
async def _handle_name(db: Database, session: Session, text: str) -> TurnResult:
    """Reply to «Ім'я та прізвище». Python only: the name is never sent to the LLM."""
    command = brain.classify_command(text)
    if command == "stop":
        result = brain.process_stop()
    elif command is not None:  # «пропустити» / «назад»: the name cannot be skipped
        result = TurnResult(messages=[texts.NAME_REQUIRED])
    elif (name := names.parse_full_name(text)) is None:
        result = TurnResult(messages=[texts.NAME_INVALID])
    else:
        questions = await db.get_questions(session.survey_id)
        result = brain.start(questions, await db.get_answers(session.id))
        result.messages.insert(0, texts.NAME_SAVED.format(name=name))
        result.session_updates["full_name"] = name
        log.info("session #%d: name received", session.id)  # the name itself is not logged
    await _apply(db, session, result)
    return result


def _undo_snapshot(session: Session, answers: list, result: TurnResult) -> dict | None:
    """State before this turn, for the answers it changes. None if the turn changes no answers."""
    touched = {u.question_id for u in result.answer_updates}
    if not touched:
        return None
    return {
        "session": {"status": session.status, "current_question_id": session.current_question_id,
                    "rephrase_count": session.rephrase_count, "pending_clash_json": session.pending_clash_json},
        "answers": [{"question_id": a.question_id, "answer_text": a.answer_text, "status": a.status,
                     "followup_count": a.followup_count, "clash_count": a.clash_count, "source": a.source}
                    for a in answers if a.question_id in touched],
    }


async def _apply(db: Database, session: Session, result: TurnResult, answers_before: list | None = None) -> None:
    """Save the turn. With answers_before, also remember how to undo it."""
    if answers_before is not None:
        snapshot = _undo_snapshot(session, answers_before, result)
        if snapshot:
            result.session_updates["undo_json"] = snapshot
        result.can_undo = snapshot is not None or session.undo_json is not None
    for qid, note in result.admin_notes:
        await db.add_note(session.id, qid, note)
    for upd in result.answer_updates:
        await db.update_answer(session.id, upd.question_id, **upd.changes)
    if result.session_updates:
        await db.update_session(session.id, **result.session_updates)
    await _log_bot(db, session, result)


async def _log_bot(db: Database, session: Session, result: TurnResult) -> None:
    for msg in result.messages:
        await db.log_message(session.id, "bot", "text", msg)
    if result.next_question:
        await db.log_message(session.id, "bot", "text", result.next_question.text)


def render_question(q: Question, progress: Progress) -> str:
    return brain.format_question(q, progress.total, progress.title)
