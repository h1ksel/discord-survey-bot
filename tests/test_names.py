"""Full name in non-anonymous surveys: validation, interview flow, restart, anonymity."""
import pytest

import interview
import names
import texts
from mock_llm import MockLLM

LLM = MockLLM()


@pytest.mark.parametrize("text, expected", [
    ("Олена Коваленко", "Олена Коваленко"),
    ("  олена   коваленко-шевчук ", "Олена Коваленко-Шевчук"),
    ("Мене звати Дем'ян Бондар.", "Дем'ян Бондар"),
    ("ІВАН ПЕТРЕНКО", "Іван Петренко"),
    ("Ivan Petrenko", "Ivan Petrenko"),
])
def test_valid_names(text, expected):
    assert names.parse_full_name(text) == expected


@pytest.mark.parametrize("text", [
    "", "Олена", "Олена 123", "https://evil.com Олена", "@everyone Олена", "Олена Коваленко 😀",
    "раз два три чотири пʼять", "a" * 40 + " " + "b" * 40,
])
def test_invalid_names(text):
    assert names.parse_full_name(text) is None


async def _non_anon(db, survey):
    await db.update_survey(survey.id, is_anonymous=0)
    return await db.get_survey(survey.id)


async def _fresh(db, session):
    return await db.get_session_by_id(session.id)


async def test_name_asked_before_first_question(db, active_survey):
    survey = await _non_anon(db, active_survey)
    session, result = await interview.begin(db, survey, 7, "olena_k", 907, "thread")
    assert result.messages == [texts.ASK_NAME] and result.next_question is None
    assert session.current_question_id is None

    bad = await interview.handle_text(db, LLM, await _fresh(db, session), "Олена")
    assert bad.messages == [texts.NAME_INVALID] and bad.next_question is None
    skip = await interview.handle_text(db, LLM, await _fresh(db, session), "пропустити")
    assert skip.messages == [texts.NAME_REQUIRED]

    ok = await interview.handle_text(db, LLM, await _fresh(db, session), "олена коваленко")
    assert ok.messages[0] == texts.NAME_SAVED.format(name="Олена Коваленко")
    assert ok.next_question is not None and ok.next_question.order_index == 1
    saved = await _fresh(db, session)
    assert saved.full_name == "Олена Коваленко" and saved.display_name == "Олена Коваленко"
    assert all(a.status == "unanswered" for a in await db.get_answers(session.id))  # name is not an answer


async def test_stop_and_resume_during_name(db, active_survey):
    survey = await _non_anon(db, active_survey)
    session, _ = await interview.begin(db, survey, 8, "u8", 908, "thread")
    stop = await interview.handle_text(db, LLM, await _fresh(db, session), "стоп")
    assert stop.finished and (await _fresh(db, session)).status == "stopped"
    again = await interview.resume(db, await _fresh(db, session))
    assert again.messages == [texts.RESUME, texts.ASK_NAME] and again.next_question is None
    assert (await _fresh(db, session)).status == "in_progress"


async def test_bot_restart_keeps_asking_for_name(db, active_survey):
    """After a restart nothing is in memory: the session state alone says «waiting for the name»."""
    survey = await _non_anon(db, active_survey)
    session, _ = await interview.begin(db, survey, 9, "u9", 909, "thread")
    found = await db.get_active_session_in_channel(909)
    assert found.id == session.id
    result = await interview.handle_text(db, LLM, found, "Тарас Мельник")
    assert result.next_question.order_index == 1


async def test_anonymous_never_asks_or_stores_name(db, active_survey):
    session, result = await interview.begin(db, active_survey, 10, "u10", 910, "thread")
    assert texts.ASK_NAME not in result.messages and result.next_question is not None
    await interview.handle_text(db, LLM, await _fresh(db, session), "Ходжу щодня")
    assert (await _fresh(db, session)).full_name is None


async def test_onboarding_warns_name_is_visible(db, active_survey):
    survey = await _non_anon(db, active_survey)
    assert "ім'я та прізвище" in interview.onboarding_text(survey, 3, in_thread=False)
