"""Interview service with a real (in-memory) DB: entry rules, resume, restart, closing."""
import interview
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
    assert "анонімне" in text and "модератори" in text and "голосов" in text


async def test_admin_can_retake_completed_survey(db, active_survey):
    session, _ = await interview.begin(db, active_survey, 42, "admin", 900, "thread")
    await db.update_session(session.id, status="completed")
    assert (await interview.check_entry(db, active_survey.id, 42)).kind == "completed"  # regular user
    entry = await interview.check_entry(db, active_survey.id, 42, is_admin=True)
    assert entry.kind == "new" and await db.get_session_by_id(session.id) is None
    new_session, _ = await interview.begin(db, active_survey, 42, "admin", 901, "thread")
    assert all(a.status == "unanswered" for a in await db.get_answers(new_session.id))
