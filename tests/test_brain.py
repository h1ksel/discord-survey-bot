"""Brain (pure state machine): fast path, single LLM call, Scenario 1 and Scenario 3."""
import pytest

import brain
import texts
from mock_llm import MockLLM
from models import Answer, Question, Session
from schemas import ClashResolution, Contradiction, ExtractedAnswer, ReplyAnalysis

Q = [
    Question(1, 1, 1, "Як часто ви обідаєте в їдальні?", "частота", "Названо частоту", "open", 2),
    Question(2, 1, 2, "Скільки хвилин стоїте в черзі?", "час", "Є число або діапазон хвилин", "number", 2),
    Question(3, 1, 3, "Що заважає найбільше?", "проблема", "Названо конкретну причину", "open", 2),
]


def answers(**state):
    """answers(q1=("full", 0)) -> list of Answer rows; default unanswered."""
    out = []
    for q in Q:
        status, follow = state.get(f"q{q.id}", ("unanswered", 0))
        out.append(Answer(q.id, 1, q.id, None, status, follow, 0, None, ""))
    return out


def session(current):
    return Session(1, 1, 42, "u", 5, "thread", "in_progress", current, 0, None, "", "")


class CountingLLM(MockLLM):
    """MockLLM that counts analyze_reply calls."""

    def __init__(self):
        self.calls = 0

    async def analyze_reply(self, *args, **kwargs):
        self.calls += 1
        return await super().analyze_reply(*args, **kwargs)


def analysis(*extracted):
    return ReplyAnalysis(
        reasoning="test", is_clarification_question=False, clarification_reply=None, rephrased_question=None,
        admin_note=None, extracted_answers=list(extracted),
        contradiction=Contradiction(has_contradiction=False, conflicting_question_id=None, previous_phrase=None,
                                    new_phrase=None, clarification_question=None),
        clash_resolution=ClashResolution(resolved=False, updated_answers=[]))


class FixedLLM(MockLLM):
    def __init__(self, result):
        self.result = result

    async def analyze_reply(self, *a, **kw):
        return self.result


def update_for(result, qid):
    return next(u.changes for u in result.answer_updates if u.question_id == qid)


# ---------- fast path ----------
@pytest.mark.parametrize("text,expected", [
    ("стоп", "stop"), ("Стоп!", "stop"), ("  STOP ", "stop"),
    ("пропустити", "skip"), ("Пропусти.", "skip"), ("skip", "skip"),
    ("стою хвилин 10", None), ("не хочу пропускати обід", None),
])
def test_fast_path_commands(text, expected):
    assert brain.classify_command(text) == expected


async def test_stop_and_skip_never_call_llm():
    llm = CountingLLM()
    r = await brain.process_user_turn(None, Q, session(2), answers(q1=("full", 0)), "стоп", llm)
    assert r.session_updates == {"status": "stopped"}
    r = await brain.process_user_turn(None, Q, session(2), answers(q1=("full", 0)), "пропустити", llm)
    assert update_for(r, 2) == {"status": "skipped"} and r.next_question.id == 3
    assert llm.calls == 0


async def test_exactly_one_llm_call_per_message():
    llm = CountingLLM()
    await brain.process_user_turn(None, Q, session(1), answers(), "Ходжу щодня, стою хвилин 15", llm)
    assert llm.calls == 1


# ---------- complete answers ----------
async def test_complete_answer_saved_and_next_question():
    r = await brain.process_user_turn(None, Q, session(1), answers(), "Ходжу майже щодня", MockLLM())
    assert update_for(r, 1)["status"] == "full" and r.next_question.id == 2


@pytest.mark.parametrize("text", ["Ну типу коротше 10 хвилин", "ееее хвилин 20", "ну 15"])
async def test_filler_words_do_not_make_answer_incomplete(text):
    r = await brain.process_user_turn(None, Q, session(2), answers(q1=("full", 0)), text, MockLLM())
    assert update_for(r, 2)["status"] == "full"
    assert "ну" not in update_for(r, 2)["answer_text"].split()


async def test_last_answer_completes_session():
    r = await brain.process_user_turn(None, Q, session(3), answers(q1=("full", 0), q2=("skipped", 0)),
                                      "Працює лише одна каса", MockLLM())
    assert r.finished and r.session_updates["status"] == "completed"


# ---------- Scenario 1: incomplete -> max 2 follow-ups ----------
async def test_incomplete_answer_gets_followup_and_stays():
    r = await brain.process_user_turn(None, Q, session(2), answers(q1=("full", 0)), "довго", MockLLM())
    ch = update_for(r, 2)
    assert ch["status"] == "partial" and ch["followup_count"] == 1
    assert r.next_question is None and "скільки" in r.messages[-1].lower()
    assert "status" not in r.session_updates  # still on the same question


async def test_second_followup_is_allowed():
    r = await brain.process_user_turn(None, Q, session(2), answers(q1=("full", 0), q2=("partial", 1)),
                                      "дуже довго", MockLLM())
    assert update_for(r, 2)["followup_count"] == 2 and r.next_question is None


async def test_after_two_followups_we_move_on():
    r = await brain.process_user_turn(None, Q, session(2), answers(q1=("full", 0), q2=("partial", 2)),
                                      "не пам'ятаю точно, довго", MockLLM())
    ch = update_for(r, 2)
    assert ch["status"] == "partial" and "followup_count" not in ch
    assert texts.PARTIAL_MOVE_ON in r.messages and r.next_question.id == 3


def test_exhausted_partial_is_not_asked_again():
    nxt = brain.next_open_question(Q, answers(q1=("full", 0), q2=("partial", 2)))
    assert nxt.id == 3


def test_partial_with_followups_left_is_still_open():
    nxt = brain.next_open_question(Q, answers(q1=("full", 0), q2=("partial", 1)))
    assert nxt.id == 2


# ---------- Scenario 3: several answers at once ----------
async def test_slot_filling_skips_already_answered_question():
    r = await brain.process_user_turn(None, Q, session(1), answers(), "Ходжу щодня, стою хвилин 15", MockLLM())
    assert update_for(r, 1)["status"] == "full"
    q2 = update_for(r, 2)
    assert q2["status"] == "full" and q2["source"] == "slot_fill" and "15" in q2["answer_text"]
    assert any("питання 2" in m for m in r.messages)  # respondent is told it will be skipped
    assert r.next_question.id == 3


async def test_slot_filling_never_overwrites_finished_answer():
    llm = FixedLLM(analysis(
        ExtractedAnswer(question_id=3, extracted_text="черга", is_complete=True, missing_info_hint=None,
                        followup_question=None),
        ExtractedAnswer(question_id=1, extracted_text="рідко", is_complete=True, missing_info_hint=None,
                        followup_question=None)))
    r = await brain.process_user_turn(None, Q, session(3), answers(q1=("full", 0), q2=("full", 0)), "x", llm)
    assert [u.question_id for u in r.answer_updates] == [3]


async def test_unknown_question_id_is_ignored():
    llm = FixedLLM(analysis(
        ExtractedAnswer(question_id=99, extracted_text="?", is_complete=True, missing_info_hint=None,
                        followup_question=None),
        ExtractedAnswer(question_id=1, extracted_text="щодня", is_complete=True, missing_info_hint=None,
                        followup_question=None)))
    r = await brain.process_user_turn(None, Q, session(1), answers(), "щодня", llm)
    assert [u.question_id for u in r.answer_updates] == [1]


# ---------- resilience ----------
async def test_failed_analysis_changes_nothing():
    r = await brain.process_user_turn(None, Q, session(1), answers(), "щось", FixedLLM(None))
    assert r.answer_updates == [] and r.session_updates == {} and r.messages == [texts.UNCERTAIN]


# ---------- Scenario 4 guards ----------
def _clash_analysis(qid, prev):
    a = analysis(ExtractedAnswer(question_id=2, extracted_text="10 хв", is_complete=True,
                                 missing_info_hint=None, followup_question=None))
    a.contradiction = Contradiction(has_contradiction=True, conflicting_question_id=qid, previous_phrase=prev,
                                    new_phrase="майже не ходжу", clarification_question=None)
    return a


async def test_empty_quote_falls_back_to_saved_answer():
    saved = answers(q1=("full", 0))
    saved[0].answer_text = "ходжу щодня"
    r = await brain.process_user_turn(None, Q, session(2), saved, "x", FixedLLM(_clash_analysis(1, "")))
    assert "«ходжу щодня»" in r.messages[-1]


async def test_clash_on_current_question_is_ignored():
    r = await brain.process_user_turn(None, Q, session(2), answers(q1=("full", 0), q2=("partial", 1)), "x",
                                      FixedLLM(_clash_analysis(2, "довго")))
    assert not r.session_updates.get("pending_clash_json")


async def test_rephrase_counter_resets_on_next_question():
    r = await brain.process_user_turn(None, Q, session(1), answers(), "Ходжу щодня", MockLLM())
    assert r.session_updates["rephrase_count"] == 0


def test_question_message_shows_survey_topic():
    q = Question(1, 1, 1, "Як часто ви обідаєте в їдальні?", "g", "c", "open", 2)
    msg = brain.format_question(q, 5, "Черга в їдальні")
    assert "Черга в їдальні" in msg and "Питання 1 з 5" in msg and q.text in msg
    assert brain.format_question(q, 5) == texts.QUESTION_PROMPT.format(n=1, total=5, text=q.text)


async def test_answer_only_to_other_question_reasks_current_without_followup():
    """«хвилин 30» while on Q1 (frequency): Q2 is filled, Q1 is NOT touched and asked again."""
    questions = [Question(1, 1, 1, "Як часто ви ходите в їдальню?", "g", "Названо частоту", "open", 2),
                 Question(2, 1, 2, "Скільки хвилин стоїте в черзі?", "g", "Є число", "number", 2)]
    answers = [Answer(q.id, 1, q.id, None, "unanswered", 0, 0, None, "") for q in questions]
    session = Session(1, 1, 42, "u", 5, "thread", "in_progress", 1, 0, None, "", "")

    class OnlyQ2:
        async def analyze_reply(self, *a, **k):
            return ReplyAnalysis(
                reasoning="only q2", is_clarification_question=False, clarification_reply=None,
                rephrased_question=None, admin_note=None,
                extracted_answers=[ExtractedAnswer(question_id=2, extracted_text="30 хвилин", is_complete=True,
                                                   missing_info_hint=None, followup_question=None)],
                contradiction=Contradiction(has_contradiction=False, conflicting_question_id=None,
                                            previous_phrase=None, new_phrase=None, clarification_question=None),
                clash_resolution=ClashResolution(resolved=False, updated_answers=[]))

    result = await brain.process_user_turn(None, questions, session, answers, "ну хвилин 30 десь", OnlyQ2())
    assert [u.question_id for u in result.answer_updates] == [2]
    assert result.next_question.id == 1
    assert result.messages[-1] == texts.SLOT_ONLY_BACK.format(n=1)


def test_undo_words():
    assert brain.classify_command("Назад!") == "undo"
    assert brain.classify_command("змінити відповідь") == "undo"
    assert brain.classify_command("хочу змінити ціни") is None


async def test_gemini_down_says_service_unavailable_not_rephrase():
    from llm import LLMUnavailable
    questions = [Question(1, 1, 1, "Як часто?", "g", "c", "open", 2)]
    answers = [Answer(1, 1, 1, None, "unanswered", 0, 0, None, "")]
    session = Session(1, 1, 42, "u", 5, "thread", "in_progress", 1, 0, None, "", "")

    class Down:
        async def analyze_reply(self, *a, **k):
            raise LLMUnavailable("503")

    result = await brain.process_user_turn(None, questions, session, answers, "як попало", Down())
    assert result.messages == [texts.LLM_UNAVAILABLE] and not result.answer_updates
