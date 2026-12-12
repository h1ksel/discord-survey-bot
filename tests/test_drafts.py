"""Admin draft flow end-to-end with MockLLM (no Discord, no network)."""
import pytest

import drafts
from db import Database
from mock_llm import MockLLM

LONG = "Студенти скаржаться на довгу чергу в їдальні на великій перерві і не встигають поїсти."


@pytest.fixture
async def db():
    database = await Database.open(":memory:")
    yield database
    await database.close()


async def new_draft(db, material=LONG):
    return await drafts.create_draft(
        db, MockLLM(), material=material, audience=None, decision_goal=None, is_anonymous=True,
        guild_id=1, created_by=99, admin_channel_id=2, public_channel_id=3)


async def test_vague_material_asks_clarification_first(db):
    out = await new_draft(db, "черга")
    assert out.needs_clarification and not out.questions
    assert await db.get_questions(out.survey.id) == []


async def test_clarification_then_v1(db):
    out = await new_draft(db, "черга")
    out = await drafts.add_clarification(db, MockLLM(), out.survey.id,
                                         "Відповідають студенти, хочемо вирішити, чи відкривати другу касу")
    assert len(out.questions) == 5 and out.survey.version == 1
    assert "Уточнення адміністратора" in out.survey.raw_material


async def test_redo_bumps_version(db):
    out = await new_draft(db)
    assert out.survey.version == 1 and out.survey.title != drafts.PLACEHOLDER_TITLE
    out = await drafts.regenerate(db, MockLLM(), out.survey.id)
    assert out.survey.version == 2


async def test_edit_changes_only_target_and_bumps_version(db):
    out = await new_draft(db)
    before = [q.text for q in out.questions]
    out = await drafts.apply_edit(db, MockLLM(), out.survey.id, "Друге питання конкретніше, хочу почути хвилини")
    after = [q.text for q in out.questions]
    assert out.survey.version == 2
    assert after[1] != before[1]
    assert after[:1] + after[2:] == before[:1] + before[2:]
    assert out.notes  # admin is told what changed
    versions = await db._fetchall("SELECT version, admin_instruction FROM survey_versions WHERE survey_id = ?",
                                  (out.survey.id,))
    assert [v["version"] for v in versions] == [1, 2]


async def test_cannot_edit_published_survey(db):
    out = await new_draft(db)
    await db.update_survey(out.survey.id, status="active")
    res = await drafts.apply_edit(db, MockLLM(), out.survey.id, "друге питання")
    assert res.error == drafts.ERR_NOT_DRAFT


class FailingLLM(MockLLM):
    async def generate_survey(self, *a, **kw):
        return None


async def test_llm_failure_is_reported_not_raised(db):
    out = await drafts.create_draft(db, FailingLLM(), material=LONG, audience=None, decision_goal=None,
                                    is_anonymous=False, guild_id=1, created_by=1,
                                    admin_channel_id=None, public_channel_id=None)
    assert out.error == drafts.ERR_LLM_FAILED


# ---------- publish & close ----------
async def test_publish_requires_questions_and_channel(db):
    out = await new_draft(db, "черга")  # clarification only, no questions yet
    _, err = await drafts.check_can_publish(db, out.survey.id)
    assert err == drafts.ERR_NO_QUESTIONS


async def test_publish_then_close(db):
    out = await new_draft(db)
    survey, err = await drafts.check_can_publish(db, out.survey.id)
    assert err is None
    survey = await drafts.mark_published(db, survey.id, public_message_id=555)
    assert survey.status == "active" and survey.public_message_id == 555
    # published survey can't be edited or published again
    _, err = await drafts.check_can_publish(db, survey.id)
    assert err == drafts.ERR_NOT_DRAFT

    closed, err = await drafts.close(db, survey.id, guild_id=1)
    assert err is None and closed.status == "closed" and closed.closed_at
    _, err = await drafts.close(db, survey.id, guild_id=1)
    assert err == drafts.ERR_ALREADY_CLOSED


async def test_cannot_close_draft_or_other_guild(db):
    out = await new_draft(db)
    _, err = await drafts.close(db, out.survey.id, guild_id=1)
    assert err == drafts.ERR_NOT_ACTIVE
    _, err = await drafts.close(db, out.survey.id, guild_id=999)
    assert err == drafts.ERR_NOT_FOUND


async def test_mock_questions_name_the_topic():
    from mock_llm import MockLLM
    draft = await MockLLM().generate_survey("Черга в їдальні на великій перерві. Студенти скаржаться.")
    for q in draft.questions:
        assert "Черга в їдальні на великій перерві" in q.text
        assert "з цим" not in q.text


async def test_gemini_down_gives_honest_error_and_keeps_draft(db):
    import drafts
    from llm import LLMUnavailable
    from mock_llm import MockLLM

    class Down(MockLLM):
        async def generate_survey(self, *a, **k):
            raise LLMUnavailable("503")

    out = await drafts.create_draft(db, Down(), material="Черга в їдальні на великій перерві, учні не встигають.",
                                    audience=None, decision_goal=None, is_anonymous=True, guild_id=1,
                                    created_by=1, admin_channel_id=2, public_channel_id=3)
    assert out.error == "llm_unavailable" and out.survey is not None
