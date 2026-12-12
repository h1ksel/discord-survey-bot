"""Survey report: statistics in Python + insights from Gemini (map-reduce). No Discord imports.

Map:    one Gemini call per question, on that question's answers only.
Reduce: one Gemini call on the per-question summaries + Python statistics.
Rules:  every number is counted here; themes are counted as len(answer ids);
        quotes are kept only if they are verbatim substrings of the quoted answer;
        the LLM sees answer ids and texts only, never user ids or names.
Names: only for NON-anonymous surveys, added by Python after verification (answer id -> author).
"""
from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field

import answer_values
import texts
from db import Database
from llm import LLM
from models import Answer, Question, Session, Survey
from schemas import OverallSummary, QuestionSummary

log = logging.getLogger(__name__)

MAX_ANSWERS_PER_QUESTION = 300  # keeps one map call well inside the model's context
MAX_ANSWER_CHARS = 1000
MAX_SHORT_EXECUTIVE = 1200      # executive summary part of the Discord message (limit 2000)
TEXT_STATUSES = ("full", "partial", "clash")


# ---------- statistics (pure Python) ----------
@dataclass
class QuestionStats:
    full: int = 0
    partial: int = 0
    skipped: int = 0
    unanswered: int = 0

    @property
    def answered(self) -> int:
        return self.full + self.partial


@dataclass
class SurveyStats:
    started: int = 0
    completed: int = 0
    stopped: int = 0
    in_progress: int = 0
    questions: dict[int, QuestionStats] = field(default_factory=dict)


def compute_stats(sessions: list[Session], questions: list[Question], answers: list[Answer]) -> SurveyStats:
    by_status = Counter(s.status for s in sessions)
    stats = SurveyStats(started=len(sessions), completed=by_status["completed"],
                        stopped=by_status["stopped"], in_progress=by_status["in_progress"],
                        questions={q.id: QuestionStats() for q in questions})
    for a in answers:
        qs = stats.questions.get(a.question_id)
        if qs is None:
            continue
        if a.status in ("full", "clash"):  # clash = answered, but contradicted later
            qs.full += 1
        elif a.status == "partial":
            qs.partial += 1
        elif a.status == "skipped":
            qs.skipped += 1
        else:
            qs.unanswered += 1
    return stats


# ---------- concrete values for number / scale / yes_no questions (pure Python) ----------
def _round(x: float) -> float | int:
    r = round(x, 1)
    return int(r) if r == int(r) else r


def question_facts(question: Question, answers: list[Answer]) -> dict | None:
    """Exact values computed by code; shown in the report and given to the LLM as ground truth."""
    items = [a.answer_text for a in text_answers(question, answers)]
    if not items:
        return None
    if question.q_type == "yes_no":
        return {"kind": "yes_no", "counts": answer_values.yes_no_counts(items)}
    if question.q_type not in ("number", "scale"):
        return None
    nv = answer_values.numeric_values(question.q_type, question.text, items)
    stats = nv.stats()
    bounds = answer_values.scale_bounds(question.text) or ((1, 5) if question.q_type == "scale" else None)
    return {
        "kind": question.q_type,
        "unit": "min" if nv.minutes else "",
        "scale": list(bounds) if question.q_type == "scale" and bounds else None,
        "values": [_round(v) for v in nv.values],
        "stats": {k: _round(v) for k, v in stats.items()} if stats else None,
        "anomalies": [{"answer": a.text, "value": _round(a.value), "reason": a.reason} for a in nv.anomalies],
        "unparsed": nv.unparsed,
    }


# ---------- LLM payloads (anonymous by construction) ----------
def text_answers(question: Question, answers: list[Answer]) -> list[Answer]:
    return [a for a in answers if a.question_id == question.id and a.status in TEXT_STATUSES
            and a.answer_text and a.answer_text.strip()]


def question_payload(survey: Survey, question: Question, answers: list[Answer]) -> dict | None:
    """Only answer ids and texts go to the model: no session, user id or username."""
    items = text_answers(question, answers)[:MAX_ANSWERS_PER_QUESTION]
    if not items:
        return None
    return {
        "survey_title": survey.title,
        "question": {"id": question.id, "text": question.text, "goal": question.goal, "q_type": question.q_type},
        "answers": [{"answer_id": a.id, "text": a.answer_text[:MAX_ANSWER_CHARS]} for a in items],
        "computed_stats": question_facts(question, answers),
    }


def overall_payload(survey: Survey, stats: SurveyStats, questions: list[Question],
                    summaries: dict[int, QuestionSummary], facts: dict[int, dict | None]) -> dict:
    return {
        "survey_title": survey.title,
        "decision_goal": survey.decision_goal or "",
        "statistics": {"started": stats.started, "completed": stats.completed, "stopped": stats.stopped},
        "questions": [{
            "text": q.text,
            "answered": stats.questions[q.id].answered,
            "skipped": stats.questions[q.id].skipped,
            "key_findings": s.key_findings,
            "themes": [{"theme": t.theme, "answers": len(t.supporting_answer_ids)} for t in s.themes],
            "computed_stats": facts.get(q.id),
            "disagreements": s.disagreements,
            "open_issues": s.open_issues,
        } for q in questions if (s := summaries.get(q.id))],
    }


# ---------- verification of model output ----------
def _norm(text: str) -> str:
    return " ".join(text.split())


def verify(summary: QuestionSummary, answer_texts: dict[int, str]) -> QuestionSummary:
    """Drop invented answer ids and quotes that are not verbatim substrings of their answer."""
    for theme in summary.themes:
        theme.supporting_answer_ids = sorted({i for i in theme.supporting_answer_ids if i in answer_texts})
    summary.themes = [t for t in summary.themes if t.supporting_answer_ids]
    kept = []
    for quote in summary.quotes:
        source = answer_texts.get(quote.answer_id)
        if source and _norm(quote.text) and _norm(quote.text) in _norm(source):
            kept.append(quote)
        else:
            log.warning("summary: dropped unverified quote %r (answer %s)", quote.text, quote.answer_id)
    summary.quotes = kept
    return summary


# ---------- names (non-anonymous surveys only, never sent to the LLM) ----------
@dataclass
class People:
    by_session: dict[int, str]  # session id -> display name
    by_answer: dict[int, str]   # answer id  -> display name (for quote attribution)
    sessions: list[Session]

    @classmethod
    def build(cls, sessions: list[Session], answers: list[Answer]) -> "People":
        by_session = {s.id: s.display_name or texts.REPORT_UNKNOWN_NAME for s in sessions}
        return cls(by_session, {a.id: by_session.get(a.session_id, texts.REPORT_UNKNOWN_NAME) for a in answers},
                   sessions)


def _person_label(s: Session) -> str:
    """Participants list: «Олена Коваленко (olena_k)»; just the Discord name if no full name was given."""
    if s.full_name and s.username:
        return texts.REPORT_PERSON_NAME.format(full_name=s.full_name, username=s.username)
    return s.display_name or texts.REPORT_UNKNOWN_NAME


# ---------- orchestration ----------
async def summarize_questions(llm: LLM, survey: Survey, questions: list[Question],
                              answers: list[Answer]) -> tuple[dict[int, QuestionSummary], set[int]]:
    """Map step, shared by /summary and /export: one Gemini call per question that has text answers.
    Returns verified summaries and the ids of questions that were attempted.
    LLMUnavailable / LLMRateLimited propagate to the caller."""
    summaries: dict[int, QuestionSummary] = {}
    attempted: set[int] = set()
    for q in questions:
        payload = question_payload(survey, q, answers)
        if payload is None:
            continue
        attempted.add(q.id)
        result = await llm.summarize_question(payload)
        if result is None:
            log.error("summary: map step failed for Q%d", q.order_index)
            continue
        summaries[q.id] = verify(result, {a["answer_id"]: a["text"] for a in payload["answers"]})
    return summaries, attempted


@dataclass
class Report:
    markdown: str  # full report, sent as a .md file
    short: str     # fits into one Discord message


async def build_report(db: Database, llm: LLM, survey: Survey) -> Report | None:
    """None if nobody answered yet. LLMUnavailable / LLMRateLimited propagate to the caller."""
    questions = await db.get_questions(survey.id)
    sessions = await db.list_sessions(survey.id)
    answers = await db.get_survey_answers(survey.id)
    stats = compute_stats(sessions, questions, answers)
    if not any(qs.answered or qs.skipped for qs in stats.questions.values()):
        return None

    summaries, attempted = await summarize_questions(llm, survey, questions, answers)  # map
    facts = {q.id: question_facts(q, answers) for q in questions}
    overall = await llm.summarize_overall(overall_payload(survey, stats, questions, summaries, facts)) \
        if summaries else None  # reduce
    people = None if survey.is_anonymous else People.build(sessions, answers)
    notes = [(note, people.by_session.get(sid) if people else None)
             for sid, _, note in await db.get_notes(survey.id)]
    log.info("summary for survey #%d: %d sessions, %d/%d questions summarised",
             survey.id, stats.started, len(summaries), len(questions))
    return Report(markdown=render_markdown(survey, stats, questions, summaries, overall, notes, attempted, facts, people),
                  short=render_short(survey, stats, overall))


# ---------- rendering (Ukrainian, texts.py) ----------
def _participants(stats: SurveyStats) -> str:
    return texts.REPORT_PARTICIPANTS.format(started=stats.started, completed=stats.completed,
                                            stopped=stats.stopped, in_progress=stats.in_progress)


def _section(title: str, lines: list[str]) -> list[str]:
    return [title, *lines, ""] if lines else []


def render_markdown(survey: Survey, stats: SurveyStats, questions: list[Question],
                    summaries: dict[int, QuestionSummary], overall: OverallSummary | None,
                    notes: list[tuple[str, str | None]], attempted: set[int], facts: dict[int, dict | None],
                    people: People | None = None) -> str:
    out = [texts.REPORT_TITLE.format(title=survey.title),
           texts.REPORT_META.format(status=texts.REPORT_STATUS.get(survey.status, survey.status),
                                    anon=texts.REPORT_YES if survey.is_anonymous else texts.REPORT_NO,
                                    count=len(questions)), "",
           texts.REPORT_PARTICIPANTS_H, _participants(stats), ""]
    if people:  # non-anonymous: who took part
        out += _section(texts.REPORT_PEOPLE_H, [texts.REPORT_PERSON.format(
            name=_person_label(s), status=texts.REPORT_SESSION_STATUS.get(s.status, s.status))
            for s in people.sessions])
    out += [texts.REPORT_MAIN_H, overall.executive_summary if overall else texts.REPORT_NO_OVERALL, ""]
    for q in questions:
        qs = stats.questions[q.id]
        out += [texts.REPORT_QUESTION_H.format(n=q.order_index, text=q.text),
                texts.REPORT_QUESTION_STATS.format(answered=qs.answered, full=qs.full, partial=qs.partial,
                                                   skipped=qs.skipped, unanswered=qs.unanswered), ""]
        out += _section(texts.REPORT_NUMBERS_H, render_facts(facts.get(q.id)))
        s = summaries.get(q.id)
        if s is None:
            out += [texts.REPORT_AI_FAILED if q.id in attempted else texts.REPORT_NO_TEXT, ""]
            continue
        out += _section(texts.REPORT_FINDINGS_H, [f"- {f}" for f in s.key_findings])
        themes = sorted(s.themes, key=lambda t: -len(t.supporting_answer_ids))
        out += _section(texts.REPORT_THEMES_H, [texts.REPORT_THEME.format(theme=t.theme, n=len(t.supporting_answer_ids))
                                                for t in themes])
        out += _section(texts.REPORT_DISAGREE_H, [f"- {d}" for d in s.disagreements])
        out += _section(texts.REPORT_QUOTES_H, [
            texts.REPORT_QUOTE_BY.format(text=_norm(x.text), name=people.by_answer[x.answer_id])
            if people and x.answer_id in people.by_answer else texts.REPORT_QUOTE.format(text=_norm(x.text))
            for x in s.quotes])
        out += _section(texts.REPORT_OPEN_H, [f"- {i}" for i in s.open_issues])
    if overall:
        out += _section(texts.REPORT_RECS_H, [f"- {r}" for r in overall.recommendations])
    out += _section(texts.REPORT_NOTES_H, [texts.REPORT_NOTE_BY.format(note=n, name=who) if who else f"- {n}"
                                           for n, who in notes])
    out.append(texts.REPORT_FOOTER)
    return "\n".join(out) + "\n"


def render_facts(f: dict | None) -> list[str]:
    """Lines of the «Цифри» block. Every number here comes from question_facts()."""
    if not f:
        return []
    if f["kind"] == "yes_no":
        return [texts.REPORT_YES_NO.format(**f["counts"])]
    unit = texts.REPORT_UNIT_MIN if f["unit"] == "min" else ""
    lines = []
    if f["values"]:
        lines.append(texts.REPORT_NUM_VALUES.format(values=", ".join(f"{v}{unit}" for v in f["values"])))
    if f["stats"] and f["stats"]["n"] > 1:
        st = f["stats"]
        lines.append(texts.REPORT_NUM_STATS.format(min=f"{st['min']}{unit}", max=f"{st['max']}{unit}",
                                                   mean=f"{st['mean']}{unit}", median=f"{st['median']}{unit}",
                                                   n=st["n"]))
    if f["kind"] == "scale" and f["scale"]:
        lo, hi = f["scale"]
        if hi - lo <= 10:
            dist = " · ".join(f"{k}: {sum(1 for v in f['values'] if v == k)}" for k in range(lo, hi + 1))
            lines.append(texts.REPORT_SCALE_DIST.format(dist=dist))
    if f["anomalies"]:
        lo, hi = f["scale"] or (None, None)
        items = "; ".join(texts.REPORT_ANOMALY.format(
            answer=a["answer"], value=f"{a['value']}{unit}",
            reason=texts.ANOMALY_REASONS[a["reason"]].format(lo=lo, hi=hi)) for a in f["anomalies"])
        lines.append(texts.REPORT_ANOMALIES.format(items=items))
    if f["unparsed"]:
        lines.append(texts.REPORT_UNPARSED.format(n=f["unparsed"]))
    return lines


def render_short(survey: Survey, stats: SurveyStats, overall: OverallSummary | None) -> str:
    executive = overall.executive_summary if overall else texts.REPORT_NO_OVERALL
    if len(executive) > MAX_SHORT_EXECUTIVE:
        executive = executive[:MAX_SHORT_EXECUTIVE].rsplit(" ", 1)[0] + "…"
    return texts.SUMMARY_SHORT.format(title=survey.title, participants=_participants(stats), executive=executive)


# ---------- short digest for the /export workbook ----------
MAX_DIGEST_FINDINGS = 3
MAX_DIGEST_THEMES = 4


@dataclass
class QuestionDigest:
    answered: int
    findings: list[str]  # AI, at most 3 (empty if the AI was unavailable)
    themes: list[str]    # «тема — N відп.», N counted by Python from verified answer ids
    facts: list[str]     # «Цифри» computed by Python


@dataclass
class ExportDigest:
    ai_available: bool
    questions: dict[int, QuestionDigest]


def build_digest(questions: list[Question], answers: list[Answer], sessions: list[Session],
                 summaries: dict[int, QuestionSummary] | None) -> ExportDigest:
    """summaries=None means the AI was unavailable: the digest then holds only Python numbers."""
    stats = compute_stats(sessions, questions, answers)
    out = {}
    for q in questions:
        s = (summaries or {}).get(q.id)
        themes = sorted(s.themes, key=lambda t: -len(t.supporting_answer_ids)) if s else []
        out[q.id] = QuestionDigest(
            answered=stats.questions[q.id].answered,
            findings=s.key_findings[:MAX_DIGEST_FINDINGS] if s else [],
            themes=[texts.REPORT_THEME.format(theme=t.theme, n=len(t.supporting_answer_ids)).removeprefix("- ")
                    for t in themes[:MAX_DIGEST_THEMES]],
            facts=[line.removeprefix("- ") for line in render_facts(question_facts(q, answers))])
    return ExportDigest(ai_available=summaries is not None, questions=out)
