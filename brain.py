"""Dialogue state machine — pure logic, no Discord, no database.

Input: the current state (survey, questions, session, answers) + the user's text.
Output: a TurnResult describing what to save and what to say. The caller
(interview.py) applies it to the DB; the cog sends the messages.

Step 4 version: every text answer is saved as 'full'. Step 5 adds the single
LLM call and the 4 tricky cases on top of this same structure.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import texts
from models import Answer, Question, Session, Survey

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


def next_open_question(questions: list[Question], answers: list[Answer],
                       exclude: set[int] = frozenset()) -> Question | None:
    """First question (by order) that is not answered or skipped yet."""
    status = {a.question_id: a.status for a in answers}
    for q in sorted(questions, key=lambda q: q.order_index):
        if q.id not in exclude and status.get(q.id, "unanswered") not in DONE_STATUSES:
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
                            answers: list[Answer], text: str) -> TurnResult:
    """Handle one respondent message (already transcribed if it was voice)."""
    command = classify_command(text)
    if command == "stop":
        return process_stop()
    if command == "skip":
        return process_skip(questions, session, answers)

    cur = _current(questions, session)
    if cur is None:  # defensive: state lost -> just continue from the first open question
        return start(questions, answers)

    result = TurnResult()
    result.answer_updates.append(AnswerUpdate(cur.id, {"answer_text": text.strip(), "status": "full",
                                                       "source": "direct"}))
    return _advance(result, questions, answers, {cur.id})
