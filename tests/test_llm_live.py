"""Real Gemini calls. Run manually: MOCK_LLM=0 pytest -m live -s"""
import logging
import os

import pytest
from dotenv import load_dotenv

from llm import GeminiLLM

load_dotenv()
pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(os.getenv("MOCK_LLM", "1") != "0" or not os.getenv("GEMINI_API_KEY"),
                       reason="live test: set MOCK_LLM=0 and GEMINI_API_KEY"),
]


async def test_live_generate_survey():
    logging.basicConfig(level=logging.INFO)
    g = GeminiLLM(os.environ["GEMINI_API_KEY"], os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    draft = await g.generate_survey(
        "Студенти скаржаться, що на великій перерві черга в їдальні дуже довга і вони не встигають поїсти.",
        audience="студенти 1-4 курсів",
        decision_goal="чи варто відкрити другу касу або змінити розклад перерв",
    )
    assert draft is not None, "Gemini call failed: see the ERROR log above (model name, key, quota or invalid JSON)"
    assert not draft.needs_clarification
    for i, q in enumerate(draft.questions, 1):
        print(f"{i}. [{q.q_type}] {q.text}\n   goal: {q.goal}\n   criteria: {q.completion_criteria}")
