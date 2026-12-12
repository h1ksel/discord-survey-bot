"""Gemini wrapper with JSON resilience and decision logging.

Public surface: generate_survey, edit_survey_draft, analyze_reply, transcribe_audio,
summarize_question, summarize_overall.
No Discord imports here.
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

from pydantic import BaseModel, ValidationError

import prompts
from config import Config
from models import Answer, NewQuestion, Question
from schemas import DraftEdit, OverallSummary, QuestionSummary, ReplyAnalysis, SurveyDraft, Transcript

log = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

MAX_ATTEMPTS = 2  # first try + exactly one retry
_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL | re.IGNORECASE)


class LLMRateLimited(Exception):
    """Gemini returned 429 (free-tier quota). Caller shows a polite 'try later'."""


@dataclass
class EditResult:
    questions: list[NewQuestion]
    change_summary: list[str]


# ---------- pure helpers (unit-tested) ----------
def strip_code_fences(text: str) -> str:
    """Remove accidental ```json ... ``` wrapping around a JSON payload."""
    match = _FENCE_RE.match(text)
    return match.group(1) if match else text.strip()


def parse_json_response(text: str, schema: type[T]) -> T:
    """Strip fences and validate. Raises ValidationError on bad/invalid JSON."""
    return schema.model_validate_json(strip_code_fences(text))


def format_questions(questions: list[Question] | list[NewQuestion]) -> str:
    """Numbered list for prompts."""
    lines = []
    for i, q in enumerate(questions, start=1):
        lines.append(
            f"{i}. text: {q.text}\n   goal: {q.goal}\n"
            f"   completion_criteria: {q.completion_criteria}\n   q_type: {q.q_type}"
        )
    return "\n".join(lines)


def merge_edit(current: list[Question] | list[NewQuestion], edit: DraftEdit) -> EditResult:
    """Apply an edit, enforcing in code that untouched questions stay byte-identical.

    If the model says changed=false, we copy the question from `current`, ignoring
    whatever text the model returned (it may have silently paraphrased it).
    """
    merged: list[NewQuestion] = []
    for eq in edit.questions:
        src = eq.source_order_index
        if not eq.changed and src is not None and 1 <= src <= len(current):
            orig = current[src - 1]
            merged.append(NewQuestion(orig.text, orig.goal, orig.completion_criteria, orig.q_type))
            if eq.text != orig.text:
                log.warning("edit: model paraphrased untouched Q%d, restored original", src)
        else:
            if not eq.changed:
                log.warning("edit: unchanged question has invalid source_order_index=%s, using model text", src)
            merged.append(NewQuestion(eq.text, eq.goal, eq.completion_criteria, eq.q_type))
    return EditResult(merged, edit.change_summary)


def build_analysis_input(questions: list[Question], current_question_id: int, answers: list[Answer],
                         user_message: str, pending_clash: dict | None) -> str:
    """Everything Gemini needs for ONE analysis call, as compact JSON."""
    payload = {
        "questions": [{"id": q.id, "order_index": q.order_index, "text": q.text, "goal": q.goal,
                       "completion_criteria": q.completion_criteria, "q_type": q.q_type} for q in questions],
        "current_question_id": current_question_id,
        "saved_answers": [{"question_id": a.question_id, "status": a.status, "answer_text": a.answer_text}
                          for a in answers if a.status != "unanswered"],
        "pending_clash": pending_clash,
        "message": user_message,
    }
    return json.dumps(payload, ensure_ascii=False)


# ---------- interface shared by Gemini and Mock ----------
class LLM(Protocol):
    async def generate_survey(self, material: str, audience: str | None,
                              decision_goal: str | None) -> SurveyDraft | None: ...

    async def edit_survey_draft(self, current_questions: list[Question] | list[NewQuestion],
                                admin_instruction: str) -> EditResult | None: ...

    async def analyze_reply(self, questions: list[Question], current_question_id: int,
                            answers: list[Answer], user_message: str,
                            pending_clash: dict | None) -> ReplyAnalysis | None: ...

    async def transcribe_audio(self, data: bytes, mime_type: str) -> Transcript | None: ...

    async def summarize_question(self, payload: dict) -> QuestionSummary | None: ...

    async def summarize_overall(self, payload: dict) -> OverallSummary | None: ...


# ---------- real Gemini ----------
class GeminiLLM:
    def __init__(self, api_key: str, model: str) -> None:
        from google import genai  # imported lazily so mock mode needs no SDK setup

        self._client = genai.Client(api_key=api_key)
        self._model = model

    async def _structured(self, purpose: str, schema: type[T], system: str, user_content: Any,
                          temperature: float = 0.4) -> T | None:
        """One structured call with one retry. Returns None if both attempts fail.

        user_content is a string, or a list of parts (text + audio) for transcription.
        """
        from google.genai import errors, types

        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=temperature,
        )
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                resp = await self._client.aio.models.generate_content(
                    model=self._model, contents=user_content, config=config)
            except errors.ClientError as exc:
                if exc.code == 429:
                    log.warning("[%s] rate limited by Gemini: %s", purpose, exc)
                    raise LLMRateLimited(str(exc)) from exc
                log.error("[%s] attempt %d: client error %s", purpose, attempt, exc)
                return None  # 400/403 won't fix themselves on retry
            except errors.APIError as exc:  # 5xx etc.
                log.error("[%s] attempt %d: API error %s", purpose, attempt, exc)
                continue

            raw = resp.text or ""
            try:
                result = parse_json_response(raw, schema)
            except ValidationError as exc:
                log.warning("[%s] attempt %d: invalid JSON (%d errors): %s | raw=%.500s",
                            purpose, attempt, exc.error_count(), exc.errors()[0]["msg"], raw)
                continue

            log.info("[%s] Gemini JSON: %s", purpose,
                     json.dumps(result.model_dump(), ensure_ascii=False)[:2000])
            return result

        log.error("[%s] giving up after %d attempts -> fallback", purpose, MAX_ATTEMPTS)
        return None

    async def generate_survey(self, material: str, audience: str | None = None,
                              decision_goal: str | None = None) -> SurveyDraft | None:
        content = (
            f"ADMIN MATERIAL:\n{material}\n\n"
            f"AUDIENCE (from admin, may be empty): {audience or '-'}\n"
            f"DECISION GOAL (from admin, may be empty): {decision_goal or '-'}"
        )
        draft = await self._structured("generate_survey", SurveyDraft, prompts.GENERATE_SURVEY, content)
        if draft:
            log.info("generate_survey: needs_clarification=%s, %d questions",
                     draft.needs_clarification, len(draft.questions))
        return draft

    async def edit_survey_draft(self, current_questions: list[Question] | list[NewQuestion],
                                admin_instruction: str) -> EditResult | None:
        content = (
            f"CURRENT QUESTIONS:\n{format_questions(current_questions)}\n\n"
            f"ADMIN INSTRUCTION:\n{admin_instruction}"
        )
        edit = await self._structured("edit_survey_draft", DraftEdit, prompts.EDIT_SURVEY_DRAFT,
                                      content, temperature=0.2)
        return merge_edit(current_questions, edit) if edit else None

    async def analyze_reply(self, questions: list[Question], current_question_id: int,
                            answers: list[Answer], user_message: str,
                            pending_clash: dict | None) -> ReplyAnalysis | None:
        """The ONE call per respondent message: covers all 4 tricky cases at once."""
        content = build_analysis_input(questions, current_question_id, answers, user_message, pending_clash)
        analysis = await self._structured("analyze_reply", ReplyAnalysis, prompts.ANALYZE_REPLY, content,
                                          temperature=0.1)
        if analysis:
            log.info("analyze_reply: %s", analysis.reasoning)
        return analysis


    async def transcribe_audio(self, data: bytes, mime_type: str) -> Transcript | None:
        """Speech -> text. Separate from analyze_reply: the text then goes through the normal pipeline."""
        from google.genai import types

        contents = [types.Part.from_bytes(data=data, mime_type=mime_type), "Transcribe this voice message."]
        return await self._structured("transcribe_audio", Transcript, prompts.TRANSCRIBE_AUDIO, contents,
                                      temperature=0.0)

    async def summarize_question(self, payload: dict) -> QuestionSummary | None:
        """Map step. payload is built by summary.py and never contains user ids or names."""
        return await self._structured("summarize_question", QuestionSummary, prompts.SUMMARIZE_QUESTION,
                                      json.dumps(payload, ensure_ascii=False), temperature=0.2)

    async def summarize_overall(self, payload: dict) -> OverallSummary | None:
        """Reduce step: works on per-question summaries + Python statistics."""
        return await self._structured("summarize_overall", OverallSummary, prompts.SUMMARIZE_OVERALL,
                                      json.dumps(payload, ensure_ascii=False), temperature=0.3)


def create_llm(config: Config) -> LLM:
    """MOCK_LLM=1 (default) or a missing key -> offline mock, zero quota."""
    if config.mock_llm or not config.gemini_api_key:
        from mock_llm import MockLLM

        reason = "GEMINI_API_KEY is empty" if not config.mock_llm else "MOCK_LLM=1"
        log.warning("LLM mode: MOCK (%s) - surveys get template questions, no real AI. "
                    "Set MOCK_LLM=0 and GEMINI_API_KEY in .env for Gemini.", reason)
        return MockLLM()
    log.info("LLM mode: Gemini (%s)", config.gemini_model)
    return GeminiLLM(config.gemini_api_key, config.gemini_model)
