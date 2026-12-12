"""Readable Excel export (/export): colour-coded answers, short headers, per-question counts.

No Discord, no LLM. The CSV (export.py) stays the plain machine-readable file; this is for people.
Sheets:
  «Відповіді» — one row per respondent; columns П1…Пn; the cell shows the answer text and its
                fill colour shows the status (green full, yellow partial, grey skipped, red none).
  «Підсумок»  — opens first: per question how many answered, 1–3 AI findings, main answers with
                counts (Python) and the numbers block (Python). If Gemini is down: numbers only + a note.
  «Питання»   — full question texts with counts per status (computed here) and the colour legend.
Identity columns and anonymity rules are shared with the CSV (export.identity_*).
"""
from __future__ import annotations

import io
from collections import Counter

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import texts
from export import identity_cells, identity_header, safe_cell
from models import Answer, Question, Session, Survey
from summary import ExportDigest

_FILL = {s: PatternFill("solid", fgColor=c) for s, c in {
    "full": "D9EAD3", "partial": "FFF2CC", "clash": "FCE5CD", "skipped": "EEEEEE", "unanswered": "F4CCCC",
}.items()}
_HEADER_FILL = PatternFill("solid", fgColor="2F3B52")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_MUTED = Font(italic=True, color="777777")
_WRAP = Alignment(wrap_text=True, vertical="top")
STATUS_ORDER = ("full", "partial", "clash", "skipped", "unanswered")
MAX_COL_WIDTH = 45


def _header(ws, labels: list[str], freeze: str = "B2") -> None:
    ws.append(labels)
    for cell in ws[ws.max_row]:
        cell.fill, cell.font = _HEADER_FILL, _HEADER_FONT
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = freeze  # names and header stay visible while scrolling


def _fit_columns(ws) -> None:
    for col in ws.columns:
        longest = max((len(str(c.value)) for c in col if c.value is not None), default=0)
        ws.column_dimensions[get_column_letter(col[0].column)].width = min(MAX_COL_WIDTH, max(10, longest + 2))


def _bullets(lines: list[str]) -> str:
    return safe_cell("\n".join(f"• {line}" for line in lines)) if lines else texts.CSV_NO_TEXT


def _summary_sheet(wb, survey: Survey, questions: list[Question], total: int, digest: ExportDigest) -> None:
    """«Підсумок»: per question — how many answered, AI findings, main answers with counts, numbers."""
    ws = wb.active
    ws.title = texts.XLSX_SHEET_SUMMARY
    note = texts.XLSX_SUMMARY_NOTE if digest.ai_available else texts.XLSX_AI_UNAVAILABLE
    ws.append([safe_cell(note.format(title=survey.title))])
    ws["A1"].font = Font(bold=True) if digest.ai_available else Font(bold=True, color="CC0000")
    labels = [texts.XLSX_COL_NUM, texts.XLSX_COL_QUESTION, texts.XLSX_COL_ANSWERED, texts.XLSX_COL_FACTS]
    if digest.ai_available:
        labels[3:3] = [texts.XLSX_COL_FINDINGS, texts.XLSX_COL_THEMES]
    _header(ws, labels, freeze="C3")
    for q in questions:
        d = digest.questions[q.id]
        row = [texts.XLSX_Q_SHORT.format(n=q.order_index), q.text,
               texts.XLSX_ANSWERED.format(n=d.answered, total=total)]
        if digest.ai_available:
            row += [_bullets(d.findings), _bullets(d.themes)]
        ws.append(row + [_bullets(d.facts)])
    for row in ws.iter_rows(min_row=3):
        for cell in row:
            cell.alignment = _WRAP
    widths = {"A": 6, "B": 40, "C": 11, "D": 60, "E": 40, "F": 40} if digest.ai_available else \
        {"A": 6, "B": 50, "C": 11, "D": 60}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width


def build_xlsx(survey: Survey, questions: list[Question], sessions: list[Session], answers: list[Answer],
               digest: ExportDigest | None = None) -> bytes:
    by_session: dict[int, dict[int, Answer]] = {}
    for a in answers:
        by_session.setdefault(a.session_id, {})[a.question_id] = a

    wb = Workbook()
    if digest is not None:  # the short overview opens first
        _summary_sheet(wb, survey, questions, len(sessions), digest)
        ws = wb.create_sheet(texts.XLSX_SHEET_ANSWERS)
    else:
        ws = wb.active
        ws.title = texts.XLSX_SHEET_ANSWERS
    meta = identity_header(survey) + [texts.CSV_SESSION_STATUS, texts.CSV_STARTED]
    _header(ws, meta + [texts.XLSX_Q_SHORT.format(n=q.order_index) for q in questions])

    counts = {q.id: Counter() for q in questions}
    for n, s in enumerate(sessions, 1):
        row = identity_cells(survey, s, n) + [texts.CSV_SESSION_STATUSES.get(s.status, s.status), (s.created_at or "")[:10]]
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
