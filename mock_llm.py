"""Offline stand-in for GeminiLLM: same methods, deterministic answers, no network.

Used for tests and for clicking through the bot without spending quota.
The rules are intentionally simple and predictable.
"""
from __future__ import annotations

import logging
import re

from llm import EditResult
from models import Answer, NewQuestion, Question
from schemas import (ClashResolution, Contradiction, CorrectedAnswer, ExtractedAnswer, QuestionDraft,
                     OverallSummary, QuestionSummary, Quote, ReplyAnalysis, SurveyDraft, Theme, Transcript)

log = logging.getLogger(__name__)

MIN_MATERIAL_CHARS = 40
MOCK_VOICE_TEXT = "Не знаю, важко сказати"  # neutral answer that fits any question

_ORDINALS = {"перш": 1, "друг": 2, "трет": 3, "четверт": 4, "п'ят": 5, "шост": 6, "сьом": 7,
             "втор": 2}  # Ukrainian + Russian stems ("друге", "второй")


class MockLLM:
    async def summarize_question(self, payload: dict) -> QuestionSummary:
        """One theme with every answer; the first 4 words of the first answer as a quote."""
        answers = payload["answers"]
        first = answers[0]
        return QuestionSummary(
            question_id=payload["question"]["id"],
            key_findings=["[MOCK] Тестовий підсумок без ШІ."],
            themes=[Theme(theme="Усі відповіді", supporting_answer_ids=[a["answer_id"] for a in answers])],
            disagreements=[],
            quotes=[Quote(answer_id=first["answer_id"], text=" ".join(first["text"].split()[:4]))],
            open_issues=[],
        )

    async def summarize_overall(self, payload: dict) -> OverallSummary:
        return OverallSummary(executive_summary="[MOCK] Загальний підсумок без ШІ (MOCK_LLM=1).",
                              recommendations=["[MOCK] Увімкніть Gemini, щоб отримати справжні рекомендації."])

    async def transcribe_audio(self, data: bytes, mime_type: str) -> Transcript:
        """Tests pass UTF-8 text as fake audio; real audio in mock mode becomes a neutral phrase."""
        try:
            text = data.decode("utf-8").strip()
        except UnicodeDecodeError:
            text = MOCK_VOICE_TEXT
        log.info("[mock] transcribe_audio: %d bytes -> %r", len(data), text)
        return Transcript(text=text, is_empty_or_unintelligible=not text)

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
        subject = short_subject(material)
        return SurveyDraft(
            needs_clarification=False, clarification_questions=[],
            detected_audience=audience, detected_decision_goal=decision_goal,
            title=f"[MOCK] {topic[:50]}",
            intro=f"Тестовий режим без ШІ (MOCK_LLM=1). Тема від адміністратора: «{topic}…»",
            questions=[
                QuestionDraft(text=f"Як часто ви стикаєтеся з темою «{subject}»?", goal="частота",
                              completion_criteria="Названо частоту (щодня, раз на тиждень тощо)", q_type="open"),
                QuestionDraft(text=f"Скільки хвилин у вас зазвичай забирає «{subject}»?", goal="тривалість",
                              completion_criteria="Є число або діапазон хвилин", q_type="number"),
                QuestionDraft(text=f"Що саме найбільше заважає вам у темі «{subject}»?", goal="головна проблема",
                              completion_criteria="Названо хоча б одну конкретну причину", q_type="open"),
                QuestionDraft(text=f"Наскільки тема «{subject}» важлива для вас за шкалою від 1 до 5?",
                              goal="важливість", completion_criteria="Є число від 1 до 5", q_type="scale"),
                QuestionDraft(text=f"Що б ви змінили в першу чергу щодо «{subject}»?", goal="пріоритет змін",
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


    async def analyze_reply(self, questions: list[Question], current_question_id: int,
                            answers: list[Answer], user_message: str,
                            pending_clash: dict | None) -> ReplyAnalysis:
        """Keyword heuristics that imitate Gemini well enough for offline tests.

        - filler words are removed before judging completeness;
        - 'number' questions are complete only with a digit;
        - 'open' questions are complete with >= 2 meaningful words (or an explicit "не знаю");
        - "N хв" inside an answer to another question also fills the first 'number' question (slot filling).
        """
        current = next(q for q in questions if q.id == current_question_id)
        clean = strip_fillers(user_message)
        no_clash = Contradiction(has_contradiction=False, conflicting_question_id=None, previous_phrase=None,
                                 new_phrase=None, clarification_question=None)
        no_resolution = ClashResolution(resolved=False, updated_answers=[])

        def build(extracted, *, clar=False, contradiction=no_clash, resolution=no_resolution, why="mock"):
            log.info("[mock] analyze_reply: %s", why)
            return ReplyAnalysis(
                reasoning=why, is_clarification_question=clar,
                clarification_reply="Гарне питання! Я передам його організаторам опитування." if clar else None,
                rephrased_question=(f"Простіше кажучи: {current.text} Наприклад: «раз на тиждень» або «10 хвилин»."
                                    if clar else None),
                admin_note=user_message.strip() if clar else None,
                extracted_answers=extracted, contradiction=contradiction, clash_resolution=resolution)

        # Scenario 4b: answer to our clash question -> take it as the corrected version
        if pending_clash:
            fix = CorrectedAnswer(question_id=pending_clash["conflicting_question_id"], corrected_text=clean)
            return build([], resolution=ClashResolution(resolved=bool(clean), updated_answers=[fix] if clean else []),
                         why="clash clarification")

        # Scenario 2: a question back to us
        if user_message.strip().endswith("?") or clean.startswith(CLARIFY_STARTS):
            return build([], clar=True, why="counter-question")

        extracted = [_judge(current, clean)]

        # Scenario 3: minutes mentioned while answering another question
        minutes = re.search(r"\d+\s*хв\w*|хв\w*\s*\d+", clean)  # "15 хвилин" or "хвилин 15"
        if minutes and current.q_type != "number":
            done = {a.question_id for a in answers if a.status in ("full", "skipped")}
            target = next((q for q in questions if q.q_type == "number" and q.id not in done), None)
            if target:
                extracted.append(ExtractedAnswer(question_id=target.id, extracted_text=minutes.group(0),
                                                 is_complete=True, missing_info_hint=None, followup_question=None))

        # Scenario 4: explicit opposites only ("щодня" vs "майже не ходжу"), never "рідко" vs "щочетверга"
        for a in answers:
            if a.status not in ("full", "partial") or not a.answer_text:
                continue
            old = a.answer_text.lower()
            for often, seldom in CONFLICTS:
                hit_old = next((w for w in often | seldom if w in old), None)
                if not hit_old:
                    continue
                opposite = seldom if hit_old in often else often
                hit_new = next((w for w in opposite if w in clean), None)
                if hit_new:
                    c = Contradiction(has_contradiction=True, conflicting_question_id=a.question_id,
                                      previous_phrase=a.answer_text, new_phrase=user_message.strip(),
                                      clarification_question=None)
                    return build(extracted, contradiction=c, why=f"contradiction {hit_old!r} vs {hit_new!r}")

        return build(extracted, why=str([(e.question_id, e.is_complete) for e in extracted]))


CLARIFY_STARTS = ("а що", "що мається", "що означає", "не зрозумів", "не зрозуміла", "а як", "а коли")
CONFLICTS = [({"щодня", "кожен день", "постійно", "завжди"}, {"рідко", "майже не", "ніколи", "жодного разу"})]

FILLERS = ["коротше", "чесно кажучи", "як би", "типу", "ну", "ееее", "еее", "ее", "ммм", "якось"]
NUMBER_WORDS = ("п'ять", "десять", "п'ятнадцять", "двадцять", "тридцять", "сорок", "півгодини", "годину")
DONT_KNOW = ("не знаю", "важко сказати", "немає думки")


def strip_fillers(text: str) -> str:
    out = " " + text.lower() + " "
    for f in FILLERS:
        out = re.sub(rf"(?<![\w']){re.escape(f)}(?![\w'])", " ", out)
    return re.sub(r"[\s,]+", " ", out).strip(" ,.")


def _judge(q: Question, clean: str) -> ExtractedAnswer:
    if any(d in clean for d in DONT_KNOW):
        complete = True
    elif q.q_type in ("number", "scale"):
        complete = bool(re.search(r"\d", clean)) or any(w in clean for w in NUMBER_WORDS)
    elif q.q_type == "yes_no":
        complete = bool(re.search(r"\b(так|ні|ага|ніт|yes|no)\b", clean))
    else:
        complete = len(re.findall(r"[\w']{2,}", clean)) >= 2
    hint = None if complete else "no concrete value"
    follow = None
    if not complete:
        follow = ("Зрозумів. А якщо приблизно числом — скільки саме?" if q.q_type in ("number", "scale")
                  else "Можете, будь ласка, трохи детальніше?")
    return ExtractedAnswer(question_id=q.id, extracted_text=clean, is_complete=complete,
                           missing_info_hint=hint, followup_question=follow)


def _find_target(instruction: str, n: int) -> int | None:
    text = instruction.lower()
    digit = re.search(r"\b([1-9])\b", text)
    if digit and 1 <= int(digit.group(1)) <= n:
        return int(digit.group(1))
    for stem, idx in _ORDINALS.items():
        if stem in text and idx <= n:
            return idx
    return None


def short_subject(material: str, limit: int = 40) -> str:
    """First sentence of the admin material, cut at a word boundary: the topic named in mock questions."""
    first = re.split(r"[.!?\n]", " ".join(material.split()), maxsplit=1)[0].strip()
    if len(first) <= limit:
        return first
    return first[:limit].rsplit(" ", 1)[0] + "…"
