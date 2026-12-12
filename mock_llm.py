"""Offline stand-in for GeminiLLM: same methods, deterministic answers, no network.

Used for tests and for clicking through the bot without spending quota.
The rules are intentionally simple and predictable.
"""
from __future__ import annotations

import logging
import re

from llm import EditResult
from models import NewQuestion, Question
from schemas import QuestionDraft, SurveyDraft

log = logging.getLogger(__name__)

MIN_MATERIAL_CHARS = 40

_ORDINALS = {"перш": 1, "друг": 2, "трет": 3, "четверт": 4, "п'ят": 5, "шост": 6, "сьом": 7,
             "втор": 2}  # Ukrainian + Russian stems ("друге", "второй")


class MockLLM:
    async def generate_survey(self, material: str, audience: str | None = None,
                              decision_goal: str | None = None) -> SurveyDraft:
        if len(material.strip()) < MIN_MATERIAL_CHARS and not (audience and decision_goal):
            log.info("[mock] generate_survey: material too short -> clarification")
            return SurveyDraft(
                needs_clarification=True,
                clarification_questions=["Хто відповідатиме на опитування і яке рішення ви хочете ухвалити?"],
                detected_audience=None, detected_decision_goal=None, title=None, intro=None,
                questions=[], cleanup_notes=[],
            )
        log.info("[mock] generate_survey: returning 5 template questions")
        topic = " ".join(material.split())[:80]
        return SurveyDraft(
            needs_clarification=False, clarification_questions=[],
            detected_audience=audience, detected_decision_goal=decision_goal,
            title=f"[MOCK] {topic[:50]}",
            intro=f"Тестовий режим без ШІ (MOCK_LLM=1). Тема від адміністратора: «{topic}…»",
            questions=[
                QuestionDraft(text="Як часто ви з цим стикаєтеся?", goal="частота",
                              completion_criteria="Названо частоту (щодня, раз на тиждень тощо)", q_type="open"),
                QuestionDraft(text="Скільки хвилин це зазвичай займає?", goal="тривалість",
                              completion_criteria="Є число або діапазон хвилин", q_type="number"),
                QuestionDraft(text="Що саме заважає найбільше?", goal="головна проблема",
                              completion_criteria="Названо хоча б одну конкретну причину", q_type="open"),
                QuestionDraft(text="Наскільки це важливо для вас за шкалою від 1 до 5?", goal="важливість",
                              completion_criteria="Є число від 1 до 5", q_type="scale"),
                QuestionDraft(text="Що б ви змінили в першу чергу?", goal="пріоритет змін",
                              completion_criteria="Названо хоча б одну конкретну зміну", q_type="open"),
            ],
            cleanup_notes=[],
        )

    async def edit_survey_draft(self, current_questions: list[Question] | list[NewQuestion],
                                admin_instruction: str) -> EditResult:
        """Find a question number in the instruction and mark only that one as edited."""
        target = _find_target(admin_instruction, len(current_questions))
        merged = [NewQuestion(q.text, q.goal, q.completion_criteria, q.q_type) for q in current_questions]
        if target is None:
            return EditResult(merged, ["Не вдалося зрозуміти, яке питання змінити — нічого не змінено."])
        q = merged[target - 1]
        q.text = f"{q.text.rstrip('?')} (уточнено: {admin_instruction.strip()})?"
        log.info("[mock] edit_survey_draft: edited Q%d", target)
        return EditResult(merged, [f"Питання {target}: змінено за вашою вказівкою."])


def _find_target(instruction: str, n: int) -> int | None:
    text = instruction.lower()
    digit = re.search(r"\b([1-9])\b", text)
    if digit and 1 <= int(digit.group(1)) <= n:
        return int(digit.group(1))
    for stem, idx in _ORDINALS.items():
        if stem in text and idx <= n:
            return idx
    return None
