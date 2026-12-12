"""Dialogue state machine — pure logic, no Discord, no database.

Input: the current state (survey, questions, session, answers) + the user's text.
Output: a TurnResult describing what to save and what to say. The caller
(interview.py) applies it to the DB; the cog sends the messages.

Per message: fast path (стоп/пропустити) without LLM, otherwise exactly ONE
llm.analyze_reply() call. Gemini only *describes* the message; the deterministic
rules below (caps, statuses, what to ask next) are decided here in Python.

Order of checks for one message:
  0. fast path: стоп / пропустити (no LLM)
  1. pending clash -> resolve it (Scenario 4, second half)
  2. counter-question -> rephrase, save nothing (Scenario 2)
  3. slot filling for other questions (Scenario 3)
  4. explicit contradiction with a saved answer -> ask, quoting both phrases (Scenario 4)
  5. current answer complete? else follow-up, max 2 (Scenario 1)
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

import texts
from config import MAX_REPHRASES
from llm import LLM, LLMRateLimited, LLMUnavailable
from models import Answer, Question, Session, Survey
from schemas import ExtractedAnswer

log = logging.getLogger(__name__)

# Fast-path commands handled without any LLM call (normalized, lowercase).
STOP_WORDS = {"стоп", "stop", "зупинись", "зупинити", "досить"}
SKIP_WORDS = {"пропустити", "пропусти", "пропускаю", "skip", "далі"}
UNDO_WORDS = {"назад", "змінити", "змінити відповідь", "перезаписати", "виправити", "скасувати"}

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
    can_undo: bool = False  # show «Змінити попередню відповідь» (set by interview.py, not by the brain)
    admin_notes: list[tuple[int | None, str]] = field(default_factory=list)  # (question_id, note)


# ---------- small pure helpers ----------
def classify_command(text: str) -> str | None:
    """'stop' / 'skip' / 'undo' for the fast path, else None. Ignores case and punctuation."""
    normalized = re.sub(r"[^\w']+", " ", text.lower()).strip()
    if normalized in STOP_WORDS:
        return "stop"
    if normalized in SKIP_WORDS:
        return "skip"
    if normalized in UNDO_WORDS:
        return "undo"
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


def format_question(q: Question, total: int, title: str = "") -> str:
    """Question message; the survey topic is repeated on top so every question is self-contained."""
    body = texts.QUESTION_PROMPT.format(n=q.order_index, total=total, text=q.text)
    return texts.QUESTION_TOPIC.format(title=title) + "\n" + body if title else body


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
    clash = session.pending_clash
    if clash:  # skipping while a clash is open: keep the old answer as it was
        result.answer_updates.append(AnswerUpdate(clash["conflicting_question_id"], {"status": "full"}))
        result.session_updates["pending_clash_json"] = None
    result.messages.append(texts.SKIPPED)
    return _advance(result, questions, answers, {cur.id})


def clash_question(clash: dict) -> str:
    return texts.CLASH_ASK.format(old=clash["old_phrase"], new=clash["new_phrase"])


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
    except LLMUnavailable:  # Gemini is down: say so honestly, don't blame the respondent's wording
        log.warning("session #%d: Gemini unavailable -> nothing saved", session.id)
        return TurnResult(messages=[texts.LLM_UNAVAILABLE])
    if analysis is None:  # invalid JSON twice -> "uncertain": change nothing, ask to rephrase
        log.warning("session #%d: analysis failed -> uncertain", session.id)
        return TurnResult(messages=[texts.UNCERTAIN])

    q_by_id = {q.id: q for q in questions}
    a_by_id = {a.question_id: a for a in answers}

    # ---- Scenario 4 (second half): the user answers our clash question ----
    if session.pending_clash:
        return _resolve_clash(session, analysis, q_by_id, questions, answers)

    # ---- Scenario 2: counter-question / misunderstanding -> save nothing ----
    if analysis.is_clarification_question:
        return _handle_clarification(session, cur, analysis, questions, answers, text)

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

    # ---- Scenario 4: explicit contradiction with a SAVED answer ----
    clash = _validated_clash(analysis, a_by_id, q_by_id, cur)
    if clash:
        old_answer = a_by_id[clash["conflicting_question_id"]]
        result.answer_updates.append(AnswerUpdate(clash["conflicting_question_id"], {
            "status": "clash", "clash_count": old_answer.clash_count + 1}))
        if extracted_cur is not None:  # keep the new info provisionally, without spending a follow-up
            result.answer_updates.append(AnswerUpdate(cur.id, {
                "answer_text": extracted_cur.extracted_text,
                "status": "full" if extracted_cur.is_complete else "partial", "source": "direct"}))
        result.session_updates["pending_clash_json"] = clash
        result.messages.append(clash_question(clash))
        log.info("session #%d: contradiction Q%d «%s» vs «%s»", session.id,
                 q_by_id[clash["conflicting_question_id"]].order_index, clash["old_phrase"], clash["new_phrase"])
        return result  # wait for the respondent's clarification

    # ---- Scenario 1: is the CURRENT question answered completely? ----
    cur_answer = a_by_id.get(cur.id)
    used = cur_answer.followup_count if cur_answer else 0
    if extracted_cur is not None and extracted_cur.is_complete:
        result.answer_updates.append(AnswerUpdate(cur.id, {
            "answer_text": extracted_cur.extracted_text, "status": "full", "source": "direct"}))
        closed.add(cur.id)
        log.info("session #%d: Q%d complete", session.id, cur.order_index)
    elif extracted_cur is None and any(u.changes.get("source") == "slot_fill" for u in result.answer_updates):
        # The message answered only OTHER questions: nothing to save here, no follow-up spent,
        # just say so and show the current question again.
        result.messages.append(texts.SLOT_ONLY_BACK.format(n=cur.order_index))
        result.next_question = cur
        log.info("session #%d: only other questions answered -> re-ask Q%d", session.id, cur.order_index)
        return result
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


# ---------- Scenario 2 & 4 helpers ----------
def _handle_clarification(session: Session, cur: Question, analysis, questions, answers,
                          text: str) -> TurnResult:
    """Answer the counter-question, rephrase, save NOTHING; cap rephrases at MAX_REPHRASES.

    The note for the admin is the respondent's own words (verbatim), never the model's paraphrase.
    """
    result = TurnResult()
    result.admin_notes.append((cur.id, " ".join(text.split())))
    result.messages.append(analysis.clarification_reply or texts.CLARIFY_FALLBACK)
    if session.rephrase_count < MAX_REPHRASES:
        result.messages.append(analysis.rephrased_question or texts.REPHRASE_FALLBACK.format(question=cur.text))
        result.session_updates["rephrase_count"] = session.rephrase_count + 1
        log.info("session #%d: Q%d counter-question -> rephrase %d/%d", session.id, cur.order_index,
                 session.rephrase_count + 1, MAX_REPHRASES)
        return result
    # Limit reached: don't loop forever — skip the question politely.
    log.info("session #%d: Q%d rephrase limit reached -> skipped", session.id, cur.order_index)
    result.answer_updates.append(AnswerUpdate(cur.id, {"status": "skipped"}))
    result.messages.append(texts.REPHRASE_LIMIT_SKIPPED)
    return _advance(result, questions, answers, {cur.id})


def _validated_clash(analysis, a_by_id: dict, q_by_id: dict, cur: Question) -> dict | None:
    """Accept a contradiction only if it points to a real saved answer (anti-false-positive)."""
    c = analysis.contradiction
    if not c.has_contradiction or c.conflicting_question_id not in q_by_id:
        return None
    if c.conflicting_question_id == cur.id:  # refining the current answer is not a clash
        return None
    old = a_by_id.get(c.conflicting_question_id)
    if old is None or old.status not in ("full", "partial") or not old.answer_text:
        log.info("contradiction ignored: Q%s has no saved answer", c.conflicting_question_id)
        return None
    old_phrase = c.previous_phrase or ""
    if not old_phrase.strip() or old_phrase.lower() not in old.answer_text.lower():  # quote must really exist
        old_phrase = old.answer_text
    return {"conflicting_question_id": c.conflicting_question_id, "current_question_id": cur.id,
            "old_phrase": old_phrase.strip(), "new_phrase": (c.new_phrase or "").strip() or "—"}


def _resolve_clash(session: Session, analysis, q_by_id: dict, questions, answers) -> TurnResult:
    """Apply the clarification, clear the clash, continue with the next open question."""
    clash = session.pending_clash
    conflicting, current = clash["conflicting_question_id"], clash["current_question_id"]
    result = TurnResult(session_updates={"pending_clash_json": None})

    res = analysis.clash_resolution
    corrected = {u.question_id: u.corrected_text for u in res.updated_answers if u.question_id in q_by_id}
    if res.resolved and corrected:
        result.messages.append(texts.CLASH_THANKS)
    else:  # unclear -> the latest statement wins; no second round of questions
        latest = clash["new_phrase"]
        corrected = {conflicting: latest} if latest and latest != "—" else {}  # never save a bare dash
        result.messages.append(texts.CLASH_ACCEPT_LATEST)
    for qid, text in corrected.items():
        result.answer_updates.append(AnswerUpdate(qid, {"answer_text": text, "status": "full"}))

    # Nothing may stay in 'clash' status.
    status = {a.question_id: a.status for a in answers}
    for qid in {conflicting, current} - set(corrected):
        if status.get(qid) == "clash":
            result.answer_updates.append(AnswerUpdate(qid, {"status": "full"}))
            status[qid] = "full"
    status.update({qid: "full" for qid in corrected})

    log.info("session #%d: clash resolved=%s, corrected=%s", session.id, res.resolved, list(corrected))
    closed = {qid for qid in (conflicting, current, *corrected) if status.get(qid) == "full"}
    return _advance(result, questions, answers, closed)
