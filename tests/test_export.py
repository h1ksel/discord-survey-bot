"""CSV export: utf-8-sig, Ukrainian headers, anonymity, formula safety."""
import csv
import io

import export
import interview
import texts
from mock_llm import MockLLM

LLM = MockLLM()


async def _fill(db, survey):
    s1, _ = await interview.begin(db, survey, 501, "Петро Секретний", 901, "thread")
    for t in ["Ходжу щодня", "10 хвилин", "=HYPERLINK(\"http://evil\")"]:
        await interview.handle_text(db, LLM, await db.get_session_by_id(s1.id), t)
    s2, _ = await interview.begin(db, survey, 502, "Олена", 902, "thread")
    await interview.handle_button(db, s2, "skip")
    await interview.handle_text(db, LLM, await db.get_session_by_id(s2.id), "стоп")


def _parse(data: bytes) -> list[list[str]]:
    assert data.startswith(b"\xef\xbb\xbf")  # BOM: Excel shows Cyrillic correctly
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig")), delimiter=";"))


async def test_anonymous_export_has_no_names_or_ids(db, active_survey):
    await _fill(db, active_survey)
    data, count = await export.build_csv(db, active_survey)
    assert count == 2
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
    rows = _parse((await export.build_csv(db, survey))[0])
    assert rows[0][:2] == [texts.CSV_RESPONDENT, texts.CSV_DISCORD_ID]
    assert rows[1][:2] == ["Петро Секретний", "501"] and rows[2][:2] == ["Олена", "502"]


async def test_formulas_are_neutralised(db, active_survey):
    await _fill(db, active_survey)
    rows = _parse((await export.build_csv(db, active_survey))[0])
    cells = [c for r in rows for c in r]
    assert not any(c.startswith("=") for c in cells)
    assert any(c.lower().startswith("'=hyperlink") for c in cells)


async def test_empty_survey_gives_none(db, active_survey):
    assert await export.build_csv(db, active_survey) is None
