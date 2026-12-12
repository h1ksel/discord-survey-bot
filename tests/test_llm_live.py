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


async def test_live_analyze_reply_incomplete_and_slot_filling():
    from models import Question

    g = GeminiLLM(os.environ["GEMINI_API_KEY"], os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"))
    qs = [
        Question(1, 1, 1, "Як часто ви обідаєте в їдальні?", "частота", "Названо частоту", "open", 2),
        Question(2, 1, 2, "Скільки хвилин ви стоїте в черзі?", "час", "Є число або діапазон хвилин", "number", 2),
        Question(3, 1, 3, "Що заважає найбільше?", "проблема", "Названо конкретну причину", "open", 2),
    ]
    # Scenario 3: fillers + two answers in one message
    a = await g.analyze_reply(qs, 1, [], "Ну типу коротше майже щодня, і стою десь хвилин 15", None)
    print("\nslot filling:", a.model_dump_json(indent=1))
    by_q = {e.question_id: e for e in a.extracted_answers}
    assert by_q[1].is_complete and by_q[2].is_complete

    # Scenario 1: vague answer to a 'number' question
    a = await g.analyze_reply(qs, 2, [], "ну довго, капець", None)
    print("\nincomplete:", a.model_dump_json(indent=1))
    cur = next(e for e in a.extracted_answers if e.question_id == 2)
    assert not cur.is_complete and cur.followup_question
