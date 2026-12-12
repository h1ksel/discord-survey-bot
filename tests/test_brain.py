"""Brain (pure state machine) — step 4 basics. Step 5 adds the tricky LLM cases here."""
import pytest

import brain
from models import Answer, Question, Session

Q = [Question(i, 1, i, f"Питання {i}?", "g", "c", "open", 2) for i in (1, 2, 3)]


def answers(**statuses):
    return [Answer(i, 1, q.id, None, statuses.get(f"q{q.id}", "unanswered"), 0, 0, None, "") for i, q in
            enumerate(Q, 1)]


def session(current):
    return Session(1, 1, 42, "u", 5, "dm", "in_progress", current, 0, None, "", "")


@pytest.mark.parametrize("text,expected", [
    ("стоп", "stop"), ("Стоп!", "stop"), ("  STOP ", "stop"),
    ("пропустити", "skip"), ("Пропусти.", "skip"), ("skip", "skip"),
    ("стою хвилин 10", None), ("не хочу пропускати обід", None),
])
def test_fast_path_commands(text, expected):
    assert brain.classify_command(text) == expected


def test_start_asks_first_open_question():
    r = brain.start(Q, answers(q1="full"))
    assert r.next_question.id == 2 and r.session_updates["current_question_id"] == 2


async def test_answer_saved_and_next_question():
    r = await brain.process_user_turn(None, Q, session(1), answers(), "Щодня")
    assert r.answer_updates[0].question_id == 1
    assert r.answer_updates[0].changes["status"] == "full"
    assert r.next_question.id == 2


async def test_last_answer_completes_session():
    r = await brain.process_user_turn(None, Q, session(3), answers(q1="full", q2="skipped"), "Черга")
    assert r.finished and r.session_updates["status"] == "completed"


async def test_stop_word_does_not_save_answer():
    r = await brain.process_user_turn(None, Q, session(2), answers(q1="full"), "стоп")
    assert r.answer_updates == [] and r.session_updates == {"status": "stopped"}


async def test_skip_word_marks_skipped():
    r = await brain.process_user_turn(None, Q, session(2), answers(q1="full"), "пропустити")
    assert r.answer_updates[0].changes == {"status": "skipped"} and r.next_question.id == 3
