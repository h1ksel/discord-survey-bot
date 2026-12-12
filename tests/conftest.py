"""Shared fixtures: in-memory DB with one active survey (3 questions)."""
import pytest

from db import Database
from models import NewQuestion

QUESTIONS = [
    NewQuestion("Як часто ви ходите в їдальню?", "частота", "Названо частоту", "open"),
    NewQuestion("Скільки хвилин стоїте в черзі?", "час очікування", "Є число або діапазон хвилин", "number"),
    NewQuestion("Що заважає найбільше?", "головна проблема", "Названо конкретну причину", "open"),
]


@pytest.fixture
async def db():
    database = await Database.open(":memory:")
    yield database
    await database.close()


@pytest.fixture
async def active_survey(db):
    survey = await db.create_survey(title="Їдальня", raw_material="...", created_by=1, guild_id=10,
                                    public_channel_id=500)
    await db.replace_questions(survey.id, QUESTIONS)
    await db.update_survey(survey.id, status="active")
    return await db.get_survey(survey.id)
