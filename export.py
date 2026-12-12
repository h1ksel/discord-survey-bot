"""CSV export of all answers. No Discord, no LLM.

One row per respondent, one column per question: «answer: status» («30 хвилин: повна відповідь»,
«—: без відповіді»). No cell is ever empty.
- Encoding utf-8-sig (BOM) so Excel shows Cyrillic correctly; ';' separator, which Excel with a
  Ukrainian/Russian locale expects (Numbers and Google Sheets detect it too).
- Anonymous survey: no names, no Discord ids, just «Респондент #N».
  Otherwise: «Ім'я та прізвище» (asked by the bot), Discord name and Discord ID.
- Cells that start with = + - @ are prefixed with ' so a spreadsheet never runs them as formulas.
"""
from __future__ import annotations

import csv
import io
import logging
from dataclasses import dataclass

import summary
import texts
from db import Database
from llm import LLM, LLMUnavailable
from models import Answer, Question, Session, Survey

log = logging.getLogger(__name__)
DELIMITER = ";"
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


def safe_cell(value: object) -> str:
    """Text as the spreadsheet should show it, never as a formula."""
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(_FORMULA_START) else text


def header(survey: Survey, questions: list[Question]) -> list[str]:
    cols = identity_header(survey)
    cols += [texts.CSV_SESSION_STATUS, texts.CSV_STARTED]
    cols += [texts.CSV_QUESTION.format(n=q.order_index, text=q.text) for q in questions]
    return cols


def identity_header(survey: Survey) -> list[str]:
    """Who-columns: anonymous «Респондент», otherwise full name + Discord name + Discord ID."""
    if survey.is_anonymous:
        return [texts.CSV_RESPONDENT]
    return [texts.CSV_FULL_NAME, texts.CSV_DISCORD_NAME, texts.CSV_DISCORD_ID]


def identity_cells(survey: Survey, s: Session, n: int) -> list[str]:
    if survey.is_anonymous:
        return [texts.CSV_ANON_NAME.format(n=n)]  # nothing that identifies the person
    return [s.full_name or texts.CSV_NO_TEXT, s.username or texts.REPORT_UNKNOWN_NAME, str(s.user_id)]


def answer_cell(a: Answer | None) -> str:
    """«текст: статус»; a dash instead of a missing text, so the cell is never empty."""
    status = a.status if a else "unanswered"
    text = " ".join((a.answer_text or "").split()) if a else ""
    return texts.CSV_ANSWER_CELL.format(text=text or texts.CSV_NO_TEXT,
                                        status=texts.CSV_ANSWER_STATUSES.get(status, status))


def rows(survey: Survey, questions: list[Question], sessions: list[Session],
         answers: list[Answer]) -> list[list[str]]:
    by_session: dict[int, dict[int, Answer]] = {}
    for a in answers:
        by_session.setdefault(a.session_id, {})[a.question_id] = a
    out = []
    for n, s in enumerate(sessions, 1):
        row = identity_cells(survey, s, n)
        row += [texts.CSV_SESSION_STATUSES.get(s.status, s.status), (s.created_at or "")[:10] or texts.CSV_NO_TEXT]
        mine = by_session.get(s.id, {})
        row += [answer_cell(mine.get(q.id)) for q in questions]
        out.append([safe_cell(c) for c in row])
    return out


def to_csv_bytes(header_row: list[str], data: list[list[str]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=DELIMITER, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    writer.writerow([safe_cell(c) for c in header_row])
    writer.writerows(data)
    return buf.getvalue().encode("utf-8-sig")


@dataclass
class ExportFiles:
    csv: bytes    # plain, machine-readable (as the task requires)
    xlsx: bytes   # formatted for people
    count: int    # respondents


async def _digest(llm: LLM | None, survey: Survey, questions, answers, sessions) -> summary.ExportDigest:
    """AI digest for the workbook; if Gemini is down, the export still goes out with numbers only."""
    summaries = None
    if llm is not None:
        try:
            summaries, _ = await summary.summarize_questions(llm, survey, questions, answers)
        except LLMUnavailable as exc:  # LLMRateLimited included
            log.warning("export of survey #%d: AI digest unavailable: %s", survey.id, exc)
    return summary.build_digest(questions, answers, sessions, summaries)


async def build_export(db: Database, survey: Survey, llm: LLM | None = None) -> ExportFiles | None:
    """Both files from one DB read, or None if nobody has started the survey yet.
    With llm, the workbook gets a «Підсумок» sheet (one Gemini call per question with text answers)."""
    from export_xlsx import build_xlsx  # local import: export_xlsx imports safe_cell from here

    sessions = await db.list_sessions(survey.id)
    if not sessions:
        return None
    questions = await db.get_questions(survey.id)
    answers = await db.get_survey_answers(survey.id)
    return ExportFiles(csv=to_csv_bytes(header(survey, questions), rows(survey, questions, sessions, answers)),
                       xlsx=build_xlsx(survey, questions, sessions, answers,
                                       await _digest(llm, survey, questions, answers, sessions)),
                       count=len(sessions))
