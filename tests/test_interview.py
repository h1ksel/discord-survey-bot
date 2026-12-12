"""Interview service with a real (in-memory) DB: entry rules, resume, restart, closing."""
import interview
import texts
from mock_llm import MockLLM

LLM = MockLLM()


async def test_new_then_answer_then_complete(db, active_survey):
    entry = await interview.check_entry(db, active_survey.id, 42)
    assert entry.kind == "new"
    session, result = await interview.begin(db, active_survey, 42, "u", 900, "dm")
    assert result.next_question.order_index == 1
    for text in ["Ходжу щодня", "10 хвилин", "Одна каса працює"]:
        session = await db.get_session_by_id(session.id)
        result = await interview.handle_text(db, LLM, session, text)
    assert result.finished
    assert (await interview.check_entry(db, active_survey.id, 42)).kind == "completed"
    logged = await db._fetchall("SELECT role FROM messages_log WHERE session_id = ?", (session.id,))
    assert {r["role"] for r in logged} == {"user", "bot"}


async def test_stop_then_resume_same_question(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "dm")
    await interview.handle_text(db, LLM, session, "Ходжу щодня")
    session = await db.get_session_by_id(session.id)
    await interview.handle_text(db, LLM, session, "стоп")
    session = await db.get_session_by_id(session.id)
    assert session.status == "stopped"

    entry = await interview.check_entry(db, active_survey.id, 42)
    assert entry.kind == "resume"
    result = await interview.resume(db, entry.session)
    assert result.next_question.order_index == 2  # continues, does not restart
    assert (await db.get_session_by_id(session.id)).status == "in_progress"


async def test_state_survives_restart(tmp_path, active_survey, db):
    # simulate restart: everything needed comes from the DB by channel id
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "dm")
    await interview.handle_text(db, LLM, session, "Ходжу щодня")
    restored = await db.get_active_session_in_channel(900)
    assert restored.id == session.id and restored.current_question_id is not None
    q = [q for q in await db.get_questions(active_survey.id) if q.id == restored.current_question_id][0]
    assert q.order_index == 2


async def test_only_one_dm_survey_at_a_time(db, active_survey):
    await interview.begin(db, active_survey, 42, "u", 900, "dm")
    other = await db.create_survey(title="Друге", raw_material="...", created_by=1, guild_id=10)
    await db.update_survey(other.id, status="active")
    entry = await interview.check_entry(db, other.id, 42)
    assert entry.kind == "busy" and entry.busy_with.id == active_survey.id


async def test_closed_survey_blocks_answers(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "dm")
    await db.close_survey(active_survey.id)
    result = await interview.handle_text(db, LLM, session, "Ходжу щодня")
    assert "закрили" in result.messages[0]
    answers = await db.get_answers(session.id)
    assert all(a.status == "unanswered" for a in answers)
    assert (await interview.check_entry(db, active_survey.id, 7)).kind == "closed"


async def test_drafts_are_invisible(db):
    s = await db.create_survey(title="Чернетка", raw_material="...", created_by=1, guild_id=10)
    assert (await interview.check_entry(db, s.id, 42)).kind == "not_active"


async def test_onboarding_mentions_anonymity_and_thread_notice(active_survey):
    text = interview.onboarding_text(active_survey, 3, in_thread=True)
    for must in ("анонімно", "модератори", "голосов", "Питань: **3**", "«пропустити»", "«стоп»", "«назад»"):
        assert must in text  # everything the task requires, in a few short lines
    assert text.count("\n") <= 8


async def test_admin_can_retake_completed_survey(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "admin", 900, "thread")
    await db.update_session(session.id, status="completed")
    assert (await interview.check_entry(db, active_survey.id, 42)).kind == "completed"  # regular user
    entry = await interview.check_entry(db, active_survey.id, 42, is_admin=True)
    assert entry.kind == "new" and await db.get_session_by_id(session.id) is None
    new_session, _ = await interview.begin(db, active_survey, 42, "admin", 901, "thread")
    assert all(a.status == "unanswered" for a in await db.get_answers(new_session.id))


async def test_counter_question_saves_note_not_answer(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "thread")
    result = await interview.handle_text(db, LLM, session, "А оплата карткою буде?")
    assert "організаторам" in " ".join(result.messages)
    answers = await db.get_answers(session.id)
    assert all(a.status == "unanswered" for a in answers)
    notes = await db._fetchall("SELECT note FROM respondent_notes WHERE session_id = ?", (session.id,))
    assert notes[0]["note"] == "А оплата карткою буде?"
    assert (await db.get_session_by_id(session.id)).rephrase_count == 1


async def test_contradiction_flow_end_to_end(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "thread")
    await interview.handle_text(db, LLM, session, "Ходжу щодня")  # Q1
    session = await db.get_session_by_id(session.id)
    r = await interview.handle_text(db, LLM, session, "Та я майже не ходжу, стою хвилин 10")  # Q2
    assert "«Ходжу щодня»".lower() in r.messages[-1].lower()
    session = await db.get_session_by_id(session.id)
    assert session.pending_clash["conflicting_question_id"] == (await db.get_questions(active_survey.id))[0].id
    q1 = (await db.get_answers(session.id))[0]
    assert q1.status == "clash" and q1.clash_count == 1

    # restart in the middle: resume re-asks the clash question
    resumed = await interview.resume(db, session)
    assert "Раніше ви написали" in resumed.messages[-1]

    r = await interview.handle_text(db, LLM, session, "Насправді щодня, просто хворів")
    session = await db.get_session_by_id(session.id)
    answers = await db.get_answers(session.id)
    assert session.pending_clash is None
    assert answers[0].status == "full" and "щодня" in answers[0].answer_text
    assert answers[1].status == "full"  # minutes were kept provisionally
    assert r.next_question.order_index == 3


# ---------- «Змінити попередню відповідь» ----------
async def _fresh(db, session):
    return await db.get_session_by_id(session.id)


async def test_undo_replaces_previous_answer(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "thread")
    result = await interview.handle_text(db, LLM, session, "Ходжу щодня")
    assert result.can_undo and result.next_question.order_index == 2

    result = await interview.handle_text(db, LLM, await _fresh(db, session), "назад")
    assert result.messages == [texts.UNDO_DONE] and result.next_question.order_index == 1
    answers = await db.get_answers(session.id)
    assert answers[0].status == "unanswered" and answers[0].answer_text is None

    await interview.handle_text(db, LLM, await _fresh(db, session), "Двічі на тиждень ходжу")
    answers = await db.get_answers(session.id)
    assert answers[0].answer_text.lower().startswith("двічі") and answers[0].status == "full"
    rows = await db._fetchall("SELECT COUNT(*) AS n FROM answers WHERE session_id = ?", (session.id,))
    assert rows[0]["n"] == 3  # replaced in place, no duplicates


async def test_undo_restores_followup_counter_and_slot_fill(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "thread")
    await interview.handle_text(db, LLM, session, "Ходжу щодня")
    await interview.handle_text(db, LLM, await _fresh(db, session), "довго")  # follow-up 1 on Q2
    assert (await db.get_answers(session.id))[1].followup_count == 1
    await interview.handle_text(db, LLM, await _fresh(db, session), "назад")
    q2 = (await db.get_answers(session.id))[1]
    assert q2.followup_count == 0 and q2.status == "unanswered"
    assert (await _fresh(db, session)).current_question_id == q2.question_id


async def test_undo_only_one_level_and_nothing_at_start(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "thread")
    result = await interview.handle_text(db, LLM, session, "назад")
    assert result.messages == [texts.UNDO_NOTHING] and result.next_question.order_index == 1
    await interview.handle_text(db, LLM, await _fresh(db, session), "Ходжу щодня")
    await interview.handle_button(db, await _fresh(db, session), "undo")
    result = await interview.handle_button(db, await _fresh(db, session), "undo")
    assert result.messages == [texts.UNDO_NOTHING]


async def test_undo_after_finish_reopens_session(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "thread")
    for text in ["Ходжу щодня", "10 хвилин", "Одна каса працює"]:
        result = await interview.handle_text(db, LLM, await _fresh(db, session), text)
    assert result.finished and result.can_undo
    result = await interview.handle_button(db, await _fresh(db, session), "undo")
    s = await _fresh(db, session)
    assert s.status == "in_progress" and result.next_question.order_index == 3
    assert (await db.get_answers(session.id))[2].status == "unanswered"


async def test_undo_skip(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "u", 900, "thread")
    await interview.handle_button(db, session, "skip")
    await interview.handle_text(db, LLM, await _fresh(db, session), "назад")
    assert (await db.get_answers(session.id))[0].status == "unanswered"
    assert (await _fresh(db, session)).current_question_id == (await db.get_answers(session.id))[0].question_id
