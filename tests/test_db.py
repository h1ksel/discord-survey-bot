import sqlite3

import pytest

from db import Database
from models import NewQuestion, Question, Survey

QUESTIONS = [
    NewQuestion("Як часто ви ходите в їдальню?", "частота", "Є частота", "open"),
    NewQuestion("Скільки хвилин стоїте в черзі?", "час очікування", "Є число хвилин", "number"),
]


@pytest.fixture
async def db():
    database = await Database.open(":memory:")
    yield database
    await database.close()


async def make_survey(db: Database) -> Survey:
    survey = await db.create_survey(title="Їдальня", raw_material="...", created_by=1, guild_id=10)
    await db.replace_questions(survey.id, QUESTIONS)
    return survey


async def test_init_is_idempotent(tmp_path):
    path = str(tmp_path / "t.db")
    await (await Database.open(path)).close()  # first start creates tables
    db2 = await Database.open(path)  # second start must not fail
    rows = await db2._fetchall("SELECT name FROM sqlite_master WHERE type='table'")
    names = {r["name"] for r in rows}
    assert {"surveys", "questions", "sessions", "answers", "messages_log",
            "survey_versions", "admin_pending", "respondent_notes"} <= names
    await db2.close()


async def test_returns_dataclasses(db):
    survey = await make_survey(db)
    assert isinstance(survey, Survey) and survey.status == "draft" and survey.is_anonymous is True
    questions = await db.get_questions(survey.id)
    assert all(isinstance(q, Question) for q in questions)
    assert [q.order_index for q in questions] == [1, 2]


async def test_one_session_per_user_per_survey(db):
    survey = await make_survey(db)
    kwargs = dict(survey_id=survey.id, user_id=42, username="u", channel_id=5, channel_type="dm")
    await db.create_session(**kwargs)
    with pytest.raises(sqlite3.IntegrityError):
        await db.create_session(**kwargs)
    # connection is still healthy after the failed insert
    assert len(await db.list_sessions(survey.id)) == 1


async def test_session_starts_with_unanswered_rows(db):
    survey = await make_survey(db)
    s = await db.create_session(survey_id=survey.id, user_id=42, username="u", channel_id=5, channel_type="dm")
    answers = await db.get_answers(s.id)
    assert [a.status for a in answers] == ["unanswered", "unanswered"]


async def test_bad_status_rejected_by_check(db):
    survey = await make_survey(db)
    with pytest.raises(sqlite3.IntegrityError):
        await db.update_survey(survey.id, status="published")


async def test_unknown_column_rejected(db):
    survey = await make_survey(db)
    with pytest.raises(ValueError):
        await db.update_survey(survey.id, created_by=999)


async def test_pending_clash_roundtrip(db):
    survey = await make_survey(db)
    s = await db.create_session(survey_id=survey.id, user_id=42, username="u", channel_id=5, channel_type="dm")
    clash = {"conflicting_question_id": 1, "current_question_id": 2,
             "old_phrase": "ходжу рідко", "new_phrase": "ходжу щодня"}
    await db.update_session(s.id, pending_clash_json=clash)
    assert (await db.get_session_by_id(s.id)).pending_clash == clash


async def test_data_survives_restart(tmp_path):
    path = str(tmp_path / "persist.db")
    db = await Database.open(path)
    survey = await make_survey(db)
    s = await db.create_session(survey_id=survey.id, user_id=42, username="u", channel_id=5, channel_type="dm")
    q1 = (await db.get_questions(survey.id))[0]
    await db.update_answer(s.id, q1.id, answer_text="Щодня", status="full")
    await db.update_session(s.id, current_question_id=q1.id)
    await db.close()  # "bot restart"

    db = await Database.open(path)
    restored = await db.get_session(survey.id, 42)
    assert restored.current_question_id == q1.id
    answers = await db.get_answers(restored.id)
    assert answers[0].answer_text == "Щодня" and answers[0].status == "full"
    assert (await db.get_active_session_in_channel(5)).id == restored.id
    await db.close()


async def test_migration_adds_intro_to_old_db(tmp_path):
    import aiosqlite
    path = str(tmp_path / "old.db")
    async with aiosqlite.connect(path) as conn:  # a DB created before 'intro' existed
        await conn.execute("CREATE TABLE surveys (id INTEGER PRIMARY KEY, title TEXT NOT NULL, "
                           "raw_material TEXT NOT NULL, audience TEXT, decision_goal TEXT, "
                           "is_anonymous INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'draft', "
                           "version INTEGER NOT NULL DEFAULT 1, created_by INTEGER NOT NULL, "
                           "guild_id INTEGER NOT NULL, admin_channel_id INTEGER, draft_message_id INTEGER, "
                           "public_channel_id INTEGER, public_message_id INTEGER, "
                           "created_at TEXT NOT NULL DEFAULT (datetime('now')), closed_at TEXT)")
        await conn.commit()
    db = await Database.open(path)
    s = await db.create_survey(title="t", raw_material="m", created_by=1, guild_id=1)
    await db.update_survey(s.id, intro="Про чергу")
    assert (await db.get_survey(s.id)).intro == "Про чергу"
    await db.close()


async def test_migration_adds_undo_column(tmp_path):
    import aiosqlite
    path = str(tmp_path / "old2.db")
    await (await Database.open(path)).close()
    async with aiosqlite.connect(path) as conn:  # turn it into a DB from before undo existed
        await conn.execute("ALTER TABLE sessions DROP COLUMN undo_json")
        await conn.execute("ALTER TABLE sessions DROP COLUMN full_name")
        await conn.commit()
    db = await Database.open(path)
    cols = {r["name"] for r in await db._fetchall("PRAGMA table_info(sessions)")}
    await db.close()
    assert {"undo_json", "full_name"} <= cols


async def test_guild_settings_upsert(db):
    await db.save_guild_settings(10, organizer_role_id=900, survey_channel_id=1)
    await db.save_guild_settings(10, organizer_role_id=901, reports_channel_id=4)  # second /setup run updates, no duplicate
    assert await db.organizer_roles() == {10: 901}


async def test_guild_settings_partial_update_keeps_other_columns(db):
    assert await db.get_guild_settings(77) == {}
    await db.save_guild_settings(77, organizer_role_id=1, reports_channel_id=5)
    await db.save_guild_settings(77, questions_channel_id=6)
    s = await db.get_guild_settings(77)
    assert (s["organizer_role_id"], s["reports_channel_id"], s["questions_channel_id"]) == (1, 5, 6)
    with pytest.raises(ValueError):
        await db.save_guild_settings(77, bogus=1)
