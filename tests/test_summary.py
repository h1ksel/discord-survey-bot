"""Report: Python counts, verified quotes, anonymous LLM payloads, map-reduce flow."""
import json

import pytest

import interview
import summary
import texts
from llm import LLMRateLimited
from mock_llm import MockLLM
from schemas import QuestionSummary, Quote, Theme

LLM = MockLLM()


async def _answer_all(db, survey, user_id, name, replies):
    session, _ = await interview.begin(db, survey, user_id, name, 900 + user_id, "thread")
    for text in replies:
        session = await db.get_session_by_id(session.id)
        await interview.handle_text(db, LLM, session, text)
    return session


class SpyLLM(MockLLM):
    """Records every payload sent to the model."""

    def __init__(self):
        self.payloads = []

    async def summarize_question(self, payload):
        self.payloads.append(payload)
        return await super().summarize_question(payload)

    async def summarize_overall(self, payload):
        self.payloads.append(payload)
        return await super().summarize_overall(payload)


async def test_report_counts_are_python_and_payload_is_anonymous(db, active_survey):
    await _answer_all(db, active_survey, 777, "Петро Секретний", ["Ходжу щодня", "10 хвилин", "Одна каса працює"])
    s2 = await _answer_all(db, active_survey, 778, "Олена Таємна", ["Двічі на тиждень ходжу", "пропустити"])
    await interview.handle_text(db, LLM, await db.get_session_by_id(s2.id), "стоп")

    spy = SpyLLM()
    report = await summary.build_report(db, spy, active_survey)
    dumped = json.dumps(spy.payloads, ensure_ascii=False)
    for secret in ("Петро", "Олена", "777", "778", "user_id", "username"):
        assert secret not in dumped
    md = report.markdown
    assert "Почали: **2** · Завершили: **1** · Зупинилися: **1**" in md
    assert "Відповіли: **2** (повністю 2, частково 0)" in md       # Q1
    assert "Пропустили: **1**" in md                                 # Q2 skipped by Олена
    assert "Усі відповіді — 2 відп." in md                           # theme count = len(ids)
    assert "Петро" not in md and "Олена" not in md
    assert len(report.short) < 2000 and texts.REPORT_FOOTER in md


async def test_no_answers_no_report(db, active_survey):
    assert await summary.build_report(db, LLM, active_survey) is None


async def test_notes_appear_in_report(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 5, "u", 905, "thread")
    await interview.handle_text(db, LLM, session, "А оплата карткою буде?")
    await interview.handle_text(db, LLM, await db.get_session_by_id(session.id), "Ходжу щодня")
    report = await summary.build_report(db, LLM, active_survey)
    assert "А оплата карткою буде?" in report.markdown


def test_verify_drops_invented_quotes_and_ids():
    s = QuestionSummary(
        question_id=1, key_findings=[], disagreements=[], open_issues=[],
        themes=[Theme(theme="черги", supporting_answer_ids=[1, 2, 2, 99]), Theme(theme="фейк", supporting_answer_ids=[42])],
        quotes=[Quote(answer_id=1, text="стою  хвилин 20"), Quote(answer_id=2, text="жахлива черга"),
                Quote(answer_id=99, text="щось")])
    out = summary.verify(s, {1: "Ну стою хвилин 20 щодня", 2: "черга велика"})
    assert [(t.theme, t.supporting_answer_ids) for t in out.themes] == [("черги", [1, 2])]
    assert [q.text for q in out.quotes] == ["стою  хвилин 20"]  # whitespace-insensitive, verbatim words


async def test_rate_limit_propagates(db, active_survey):
    await _answer_all(db, active_survey, 1, "u", ["Ходжу щодня"])

    class Busy(MockLLM):
        async def summarize_question(self, payload):
            raise LLMRateLimited("429")

    with pytest.raises(LLMRateLimited):
        await summary.build_report(db, Busy(), active_survey)


async def test_failed_map_step_keeps_stats(db, active_survey):
    await _answer_all(db, active_survey, 1, "u", ["Ходжу щодня"])

    class Broken(MockLLM):
        async def summarize_question(self, payload):
            return None

    report = await summary.build_report(db, Broken(), active_survey)
    assert texts.REPORT_AI_FAILED in report.markdown and texts.REPORT_NO_OVERALL in report.markdown
    assert "Відповіли: **1**" in report.markdown
