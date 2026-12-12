"""Dialogue state machine — pure logic, no Discord, no database.

Input: the current state (survey, questions, session, answers) + the user's text.
Output: a TurnResult describing what to save and what to say. The caller
(interview.py) applies it to the DB; the cog sends the messages.

Per message: fast path (стоп/пропустити) without LLM, otherwise exactly ONE
llm.analyze_reply() call. Gemini only *describes* the message; the deterministic
rules below (caps, statuses, what to ask next) are decided here in Python.

Implemented: Scenario 1 (incomplete answer -> follow-ups, max 2) and
Scenario 3 (several answers at once -> slot filling). Scenarios 2 and 4 come in step 5b.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

import texts
from llm import LLM, LLMRateLimited
from models import Answer, Question, Session, Survey
from schemas import ExtractedAnswer

log = logging.getLogger(__name__)

# Fast-path commands handled without any LLM call (normalized, lowercase).
STOP_WORDS = {"стоп", "stop", "зупинись", "зупинити", "досить"}
SKIP_WORDS = {"пропустити", "пропусти", "пропускаю", "skip", "далі"}

DONE_STATUSES = {"full", "skipped"}


@dataclass
class AnswerUpdate:
    question_id: int
    changes: dict  # columns of `answers` to set, e.g. {"answer_text": "...", "status": "full"}


@dataclass
class TurnResult:
    messages: list[str] = field(default_factory=list)  # Ukrainian texts to send, in order
    answer_updates: list[AnswerUpdate] = field(default_factory=list)
    session_updates: dict = field(default_factory=dict)
    next_question: Question | None = None  # question to ask now (with Skip/Stop buttons)
    finished: bool = False


# ---------- small pure helpers ----------
def classify_command(text: str) -> str | None:
    """'stop' / 'skip' for the fast path, else None. Ignores case and punctuation."""
    normalized = re.sub(r"[^\w']+", " ", text.lower()).strip()
    if normalized in STOP_WORDS:
        return "stop"
    if normalized in SKIP_WORDS:
        return "skip"
    return None


def is_done(q: Question, a: Answer | None) -> bool:
    """Answered, skipped, or partial with all follow-ups used (we stop interrogating)."""
    if a is None:
        return False
    return a.status in DONE_STATUSES or (a.status == "partial" and a.followup_count >= q.max_followups)


def next_open_question(questions: list[Question], answers: list[Answer],
                       exclude: set[int] = frozenset()) -> Question | None:
    """First question (by order) that still needs an answer."""
    by_q = {a.question_id: a for a in answers}
    for q in sorted(questions, key=lambda q: q.order_index):
        if q.id not in exclude and not is_done(q, by_q.get(q.id)):
            return q
    return None


def format_question(q: Question, total: int) -> str:
    return texts.QUESTION_PROMPT.format(n=q.order_index, total=total, text=q.text)


def _current(questions: list[Question], session: Session) -> Question | None:
    return next((q for q in questions if q.id == session.current_question_id), None)


def _advance(result: TurnResult, questions: list[Question], answers: list[Answer],
             just_closed: set[int]) -> TurnResult:
    """Move to the next open question or finish the session."""
    nxt = next_open_question(questions, answers, exclude=just_closed)
    if nxt is None:
        result.session_updates.update(status="completed", current_question_id=None, rephrase_count=0)
        result.messages.append(texts.INTERVIEW_DONE)
        result.finished = True
    else:
        result.session_updates.update(current_question_id=nxt.id, rephrase_count=0)
        result.next_question = nxt
    return result


# ---------- public API ----------
def start(questions: list[Question], answers: list[Answer]) -> TurnResult:
    """First question of a new or resumed session."""
    return _advance(TurnResult(), questions, answers, set())


def process_skip(questions: list[Question], session: Session, answers: list[Answer]) -> TurnResult:
    result = TurnResult()
    cur = _current(questions, session)
    if cur is None:
        return _advance(result, questions, answers, set())
    result.answer_updates.append(AnswerUpdate(cur.id, {"status": "skipped"}))
    result.messages.append(texts.SKIPPED)
    return _advance(result, questions, answers, {cur.id})


def process_stop() -> TurnResult:
    return TurnResult(messages=[texts.INTERVIEW_STOPPED], session_updates={"status": "stopped"}, finished=True)


async def process_user_turn(survey: Survey, questions: list[Question], session: Session,
                            answers: list[Answer], text: str, llm: LLM) -> TurnResult:
    """Handle one respondent message (already transcribed if it was voice)."""
    command = classify_command(text)
    if command == "stop":
        return process_stop()
    if command == "skip":
        return process_skip(questions, session, answers)

    cur = _current(questions, session)
    if cur is None:  # defensive: state lost -> continue from the first open question
        return start(questions, answers)

    # ---- the ONE LLM call for this message ----
    try:
        analysis = await llm.analyze_reply(questions, cur.id, answers, text, session.pending_clash)
    except LLMRateLimited:
        return TurnResult(messages=[texts.LLM_BUSY])
    if analysis is None:  # invalid JSON twice -> "uncertain": change nothing, ask to rephrase
        log.warning("session #%d: analysis failed -> uncertain", session.id)
        return TurnResult(messages=[texts.UNCERTAIN])

    q_by_id = {q.id: q for q in questions}
    a_by_id = {a.question_id: a for a in answers}
    result = TurnResult()
    closed: set[int] = set()  # questions completed by this message

    # ---- Scenario 3: slot filling for OTHER questions mentioned in passing ----
    extracted_cur: ExtractedAnswer | None = None
    for ex in analysis.extracted_answers:
        if ex.question_id not in q_by_id:
            log.warning("session #%d: model returned unknown question_id=%s, ignored", session.id, ex.question_id)
            continue
        if ex.question_id == cur.id:
            extracted_cur = ex
            continue
        other = a_by_id.get(ex.question_id)
        if other and other.status in DONE_STATUSES:
            continue  # never overwrite a finished answer silently (contradictions: step 5b)
        status = "full" if ex.is_complete else "partial"
        result.answer_updates.append(AnswerUpdate(ex.question_id, {
            "answer_text": ex.extracted_text, "status": status, "source": "slot_fill"}))
        if ex.is_complete:
            closed.add(ex.question_id)
            q = q_by_id[ex.question_id]
            result.messages.append(texts.SLOT_FILLED.format(n=q.order_index, text=q.text))
        log.info("session #%d: slot-filled Q%d (%s)", session.id, q_by_id[ex.question_id].order_index, status)

    # ---- Scenario 1: is the CURRENT question answered completely? ----
    cur_answer = a_by_id.get(cur.id)
    used = cur_answer.followup_count if cur_answer else 0
    if extracted_cur is not None and extracted_cur.is_complete:
        result.answer_updates.append(AnswerUpdate(cur.id, {
            "answer_text": extracted_cur.extracted_text, "status": "full", "source": "direct"}))
        closed.add(cur.id)
        log.info("session #%d: Q%d complete", session.id, cur.order_index)
    else:
        answer_text = extracted_cur.extracted_text if extracted_cur else text.strip()
        hint = extracted_cur.missing_info_hint if extracted_cur else "no answer to the current question"
        if used < cur.max_followups:
            result.answer_updates.append(AnswerUpdate(cur.id, {
                "answer_text": answer_text, "status": "partial", "followup_count": used + 1, "source": "direct"}))
            followup = (extracted_cur.followup_question if extracted_cur and extracted_cur.followup_question
                        else texts.FOLLOWUP_FALLBACK.format(question=cur.text))
            result.messages.append(followup)
            log.info("session #%d: Q%d incomplete (%s) -> follow-up %d/%d",
                     session.id, cur.order_index, hint, used + 1, cur.max_followups)
            # Stay on the same question; the follow-up text itself is the prompt.
            return result
        result.answer_updates.append(AnswerUpdate(cur.id, {
            "answer_text": answer_text, "status": "partial", "source": "direct"}))
        result.messages.append(texts.PARTIAL_MOVE_ON)
        closed.add(cur.id)
        log.info("session #%d: Q%d still incomplete after %d follow-ups -> move on",
                 session.id, cur.order_index, used)

    return _advance(result, questions, answers, closed)
