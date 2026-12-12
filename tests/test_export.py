"""CSV + XLSX export: utf-8-sig, Ukrainian headers, anonymity, formula safety."""
import csv
import io

from openpyxl import load_workbook

import export
import interview
import json

import texts
from llm import LLMUnavailable
from mock_llm import MockLLM

LLM = MockLLM()


async def _fill(db, survey):
    named = not survey.is_anonymous  # non-anonymous surveys ask «Ім'я та прізвище» first
    s1, _ = await interview.begin(db, survey, 501, "Петро Секретний", 901, "thread")
    for t in (["Петро Шевченко"] if named else []) + ["Ходжу щодня", "10 хвилин", "=HYPERLINK(\"http://evil\")"]:
        await interview.handle_text(db, LLM, await db.get_session_by_id(s1.id), t)
    s2, _ = await interview.begin(db, survey, 502, "Олена", 902, "thread")
    if named:
        await interview.handle_text(db, LLM, await db.get_session_by_id(s2.id), "Олена Коваленко")
    await interview.handle_button(db, s2, "skip")
    await interview.handle_text(db, LLM, await db.get_session_by_id(s2.id), "стоп")


def _parse(data: bytes) -> list[list[str]]:
    assert data.startswith(b"\xef\xbb\xbf")  # BOM: Excel shows Cyrillic correctly
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))


async def test_anonymous_export_has_no_names_or_ids(db, active_survey):
    await _fill(db, active_survey)
    files = await export.build_export(db, active_survey)
    data = files.csv
    assert files.count == 2
    text = data.decode("utf-8-sig")
    for secret in ("Петро", "Олена", "501", "502", texts.CSV_DISCORD_ID):
        assert secret not in text
    rows = _parse(data)
    assert rows[0][:3] == [texts.CSV_RESPONDENT, texts.CSV_SESSION_STATUS, texts.CSV_STARTED]
    assert rows[0][3] == "Питання 1: Як часто ви ходите в їдальню?"
    assert [r[0] for r in rows[1:]] == ["Респондент #1", "Респондент #2"]
    assert rows[1][1] == "завершено" and rows[2][1] == "зупинено"
    assert rows[1][3] == "ходжу щодня: повна відповідь"
    assert rows[2][3] == "—: пропущено" and rows[2][4] == "—: без відповіді"
    assert len(rows[0]) == 3 + 3                                    # one column per question
    assert all(cell for row in rows for cell in row)                # no empty cells
    assert ";;" not in data.decode("utf-8-sig")


async def test_non_anonymous_export_has_names_and_ids(db, active_survey):
    await db.update_survey(active_survey.id, is_anonymous=0)
    survey = await db.get_survey(active_survey.id)
    await _fill(db, survey)
    rows = _parse((await export.build_export(db, survey)).csv)
    assert rows[0][:3] == [texts.CSV_FULL_NAME, texts.CSV_DISCORD_NAME, texts.CSV_DISCORD_ID]
    assert rows[1][:3] == ["Петро Шевченко", "Петро Секретний", "501"]
    assert rows[2][:3] == ["Олена Коваленко", "Олена", "502"]
    assert rows[1][5] == "ходжу щодня: повна відповідь"            # the name is not an answer


async def test_formulas_are_neutralised(db, active_survey):
    await _fill(db, active_survey)
    rows = _parse((await export.build_export(db, active_survey)).csv)
    cells = [c for r in rows for c in r]
    assert not any(c.startswith("=") for c in cells)
    assert any(c.lower().startswith("'=hyperlink") for c in cells)


async def test_empty_survey_gives_none(db, active_survey):
    assert await export.build_export(db, active_survey) is None


def _book(data: bytes):
    return load_workbook(io.BytesIO(data))


def _all_values(wb) -> list[str]:
    return [str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None]


async def test_xlsx_layout_and_status_colours(db, active_survey):
    await _fill(db, active_survey)
    wb = _book((await export.build_export(db, active_survey)).xlsx)
    assert wb.sheetnames == [texts.XLSX_SHEET_SUMMARY, texts.XLSX_SHEET_ANSWERS, texts.XLSX_SHEET_QUESTIONS]
    ws = wb[texts.XLSX_SHEET_ANSWERS]
    assert [c.value for c in ws[1]][3:] == ["П1", "П2", "П3"]
    assert ws.freeze_panes == "B2"
    assert ws["D2"].value == "ходжу щодня" and ws["D2"].fill.fgColor.rgb.endswith("D9EAD3")
    assert ws["D3"].value == texts.CSV_ANSWER_STATUSES["skipped"] and ws["D3"].font.italic
    assert ws["E3"].fill.fgColor.rgb.endswith("F4CCCC")


async def test_xlsx_questions_sheet_counts(db, active_survey):
    await _fill(db, active_survey)
    qs = _book((await export.build_export(db, active_survey)).xlsx)[texts.XLSX_SHEET_QUESTIONS]
    first = [c.value for c in qs[2]]
    assert first[:2] == ["П1", "Як часто ви ходите в їдальню?"]
    assert first[2] == 1 and first[5] == 1          # full=1, skipped=1
    assert sum(first[2:]) == 2                       # every respondent counted once


async def test_xlsx_anonymous_has_no_names_or_ids(db, active_survey):
    await _fill(db, active_survey)
    values = _all_values(_book((await export.build_export(db, active_survey)).xlsx))
    for secret in ("Петро", "Олена", "501", "502", texts.CSV_DISCORD_ID):
        assert not any(secret in v for v in values)
    assert not any(v.startswith("=") for v in values)
    assert any(v.lower().startswith("'=hyperlink") for v in values)


async def test_xlsx_non_anonymous_has_names(db, active_survey):
    await db.update_survey(active_survey.id, is_anonymous=0)
    survey = await db.get_survey(active_survey.id)
    await _fill(db, survey)
    ws = _book((await export.build_export(db, survey)).xlsx)[texts.XLSX_SHEET_ANSWERS]
    assert [ws["A2"].value, ws["B2"].value, ws["C2"].value] == ["Петро Шевченко", "Петро Секретний", "501"]


class SpyLLM(MockLLM):
    def __init__(self):
        super().__init__()
        self.payloads = []

    async def summarize_question(self, payload):
        self.payloads.append(payload)
        return await super().summarize_question(payload)


class DownLLM(MockLLM):
    async def summarize_question(self, payload):
        raise LLMUnavailable("503 after retries")


async def test_xlsx_summary_sheet_with_ai(db, active_survey):
    await db.update_survey(active_survey.id, is_anonymous=0)
    survey = await db.get_survey(active_survey.id)
    await _fill(db, survey)
    spy = SpyLLM()
    files = await export.build_export(db, survey, spy)
    sent = json.dumps(spy.payloads, ensure_ascii=False)
    for secret in ("Петро", "Олена", "501", "502"):
        assert secret not in sent                                   # names never go to Gemini
    ws = _book(files.xlsx)[texts.XLSX_SHEET_SUMMARY]
    assert "ШІ" in ws["A1"].value and texts.XLSX_AI_UNAVAILABLE[:10] not in ws["A1"].value
    assert [c.value for c in ws[2]] == [texts.XLSX_COL_NUM, texts.XLSX_COL_QUESTION, texts.XLSX_COL_ANSWERED,
                                        texts.XLSX_COL_FINDINGS, texts.XLSX_COL_THEMES, texts.XLSX_COL_FACTS]
    q1 = [c.value for c in ws[3]]
    assert q1[0] == "П1" and q1[2] == "1 з 2"                       # counted by Python
    assert q1[3].startswith("• [MOCK]")
    assert q1[4] == "• Усі відповіді — 1 відп."                      # theme size = verified answer ids
    assert len(spy.payloads) <= 3                                    # at most one call per question


async def test_xlsx_summary_when_ai_is_down_still_exports(db, active_survey):
    await _fill(db, active_survey)
    files = await export.build_export(db, active_survey, DownLLM())
    ws = _book(files.xlsx)[texts.XLSX_SHEET_SUMMARY]
    assert ws["A1"].value == texts.XLSX_AI_UNAVAILABLE.format(title=active_survey.title)
    assert texts.XLSX_COL_FINDINGS not in [c.value for c in ws[2]]
    assert "ШІ" not in files.csv.decode("utf-8-sig")                 # CSV stays clean
