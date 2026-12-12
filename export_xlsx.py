"""Readable Excel export (/export): colour-coded answers, short headers, per-question counts.

No Discord, no LLM. The CSV (export.py) stays the plain machine-readable file; this is for people.
Sheets:
  «Відповіді» — one row per respondent; columns П1…Пn; the cell shows the answer text and its
                fill colour shows the status (green full, yellow partial, grey skipped, red none).
  «Питання»   — full question texts with counts per status (computed here) and the colour legend.
Anonymous surveys: «Респондент #N», no Discord ID — same rules as the CSV.
"""
from __future__ import annotations

import io
from collections import Counter

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import texts
from export import safe_cell
from models import Answer, Question, Session, Survey

_FILL = {s: PatternFill("solid", fgColor=c) for s, c in {
    "full": "D9EAD3", "partial": "FFF2CC", "clash": "FCE5CD", "skipped": "EEEEEE", "unanswered": "F4CCCC",
}.items()}
_HEADER_FILL = PatternFill("solid", fgColor="2F3B52")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_MUTED = Font(italic=True, color="777777")
_WRAP = Alignment(wrap_text=True, vertical="top")
STATUS_ORDER = ("full", "partial", "clash", "skipped", "unanswered")
MAX_COL_WIDTH = 45


def _header(ws, labels: list[str]) -> None:
    ws.append(labels)
    for cell in ws[1]:
        cell.fill, cell.font = _HEADER_FILL, _HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = "B2"  # names and header stay visible while scrolling


def _fit_columns(ws) -> None:
    for col in ws.columns:
        longest = max((len(str(c.value)) for c in col if c.value is not None), default=0)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(MAX_COL_WIDTH, max(10, longest + 2))


def build_xlsx(survey: Survey, questions: list[Question], sessions: list[Session], answers: list[Answer]) -> bytes:
    by_session: dict[int, dict[int, Answer]] = {}
    for a in answers:
        by_session.setdefault(a.session_id, {})[a.question_id] = a

    wb = Workbook()
    ws = wb.active
    ws.title = texts.XLSX_SHEET_ANSWERS
    meta = [texts.CSV_RESPONDENT] + ([] if survey.is_anonymous else [texts.CSV_DISCORD_ID]) + \
        [texts.CSV_SESSION_STATUS, texts.CSV_STARTED]
    _header(ws, meta + [texts.XLSX_Q_SHORT.format(n=q.order_index) for q in questions])

    counts = {q.id: Counter() for q in questions}
    for n, s in enumerate(sessions, 1):
        who = [texts.CSV_ANON_NAME.format(n=n)] if survey.is_anonymous else \
            [s.username or texts.REPORT_UNKNOWN_NAME, str(s.user_id)]
        row = who + [texts.CSV_SESSION_STATUSES.get(s.status, s.status), (s.created_at or "")[:10]]
        ws.append([safe_cell(v) for v in row])
        r = ws.max_row
        for i, q in enumerate(questions, len(meta) + 1):
            a = by_session.get(s.id, {}).get(q.id)
            status = a.status if a else "unanswered"
            counts[q.id][status] += 1
            text = " ".join((a.answer_text or "").split()) if a else ""
            cell = ws.cell(row=r, column=i, value=safe_cell(text or texts.CSV_ANSWER_STATUSES.get(status, status)))
            cell.alignment = _WRAP
            if status in _FILL:
                cell.fill = _FILL[status]
            if not text:
                cell.font = _MUTED  # no answer text: the status itself, greyed out
    ws.auto_filter.ref = ws.dimensions
    _fit_columns(ws)

    qs = wb.create_sheet(texts.XLSX_SHEET_QUESTIONS)
    _header(qs, [texts.XLSX_COL_NUM, texts.XLSX_COL_QUESTION] +
            [texts.CSV_ANSWER_STATUSES[s] for s in STATUS_ORDER])
    for q in questions:
        qs.append([texts.XLSX_Q_SHORT.format(n=q.order_index), q.text] + [counts[q.id][s] for s in STATUS_ORDER])
    for i, status in enumerate(STATUS_ORDER, 3):  # colour the count headers like the answer cells
        qs.cell(row=1, column=i).fill = _FILL[status]
        qs.cell(row=1, column=i).font = Font(bold=True)
    for row in qs.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = _WRAP
    _fit_columns(qs)
    qs.column_dimensions["B"].width = 60

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
