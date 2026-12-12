"""Pydantic v2 schemas for every Gemini JSON response.

The same classes are (1) passed to Gemini as `response_schema` and
(2) used to validate what comes back. Gemini schema limits: no dict fields,
no default values, only objects / lists / str / int / bool / Literal / Optional.
Python-side validators (below) are NOT sent to Gemini; they run on our side and
turn a bad answer into a validation error -> one retry.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, model_validator

QType = Literal["open", "number", "scale", "yes_no"]

MIN_QUESTIONS = 4
MAX_QUESTIONS = 7


# ---------- generate_survey ----------
class QuestionDraft(BaseModel):
    text: str  # Ukrainian question
    goal: str  # what we want to learn
    completion_criteria: str  # e.g. "Є число або діапазон хвилин"
    q_type: QType


class SurveyDraft(BaseModel):
    needs_clarification: bool
    clarification_questions: list[str]
    detected_audience: Optional[str]
    detected_decision_goal: Optional[str]
    title: Optional[str]
    intro: Optional[str]  # 1-2 sentences for respondents: what the survey is about and why
    questions: list[QuestionDraft]
    cleanup_notes: list[str]  # what was fixed in the admin's own list

    @model_validator(mode="after")
    def _check_consistency(self) -> "SurveyDraft":
        if self.needs_clarification:
            if not self.clarification_questions:
                raise ValueError("needs_clarification=true but no clarification_questions")
        else:
            if not (MIN_QUESTIONS <= len(self.questions) <= MAX_QUESTIONS):
                raise ValueError(f"expected {MIN_QUESTIONS}-{MAX_QUESTIONS} questions, got {len(self.questions)}")
            if not self.title:
                raise ValueError("title is required when questions are generated")
            if not self.intro:
                raise ValueError("intro is required when questions are generated")
        return self


# ---------- edit_survey_draft ----------
class EditedQuestion(BaseModel):
    source_order_index: Optional[int]  # 1-based index in the current draft; null = new question
    changed: bool
    text: str
    goal: str
    completion_criteria: str
    q_type: QType


class DraftEdit(BaseModel):
    questions: list[EditedQuestion]  # full new list, in the new order
    change_summary: list[str]  # Ukrainian, e.g. "Питання 2: тепер питаю про хвилини"

    @model_validator(mode="after")
    def _check(self) -> "DraftEdit":
        if not self.questions:
            raise ValueError("edited draft has no questions")
        if not self.change_summary:
            raise ValueError("change_summary must explain what changed")
        return self


# ---------- analyze_reply (step 5) ----------
class ExtractedAnswer(BaseModel):
    question_id: int
    extracted_text: str
    is_complete: bool
    missing_info_hint: Optional[str]
    followup_question: Optional[str]


class Contradiction(BaseModel):
    has_contradiction: bool
    conflicting_question_id: Optional[int]
    previous_phrase: Optional[str]
    new_phrase: Optional[str]
    clarification_question: Optional[str]


class CorrectedAnswer(BaseModel):
    question_id: int
    corrected_text: str


class ClashResolution(BaseModel):
    resolved: bool
    updated_answers: list[CorrectedAnswer]


class ReplyAnalysis(BaseModel):
    reasoning: str  # short English explanation, console log only
    is_clarification_question: bool
    clarification_reply: Optional[str]
    rephrased_question: Optional[str]
    admin_note: Optional[str]
    extracted_answers: list[ExtractedAnswer]
    contradiction: Contradiction
    clash_resolution: ClashResolution


# ---------- transcribe_audio (step 6) ----------
class Transcript(BaseModel):
    text: str
    is_empty_or_unintelligible: bool


# ---------- summarize_survey (step 7) ----------
class Theme(BaseModel):
    theme: str
    supporting_answer_ids: list[int]  # Python counts len(); the model never outputs numbers


class Quote(BaseModel):
    answer_id: int
    text: str  # verified as a verbatim substring in Python


class QuestionSummary(BaseModel):
    question_id: int
    key_findings: list[str]
    themes: list[Theme]
    disagreements: list[str]
    quotes: list[Quote]
    open_issues: list[str]


class OverallSummary(BaseModel):
    """Reduce step: built from the per-question summaries, not from raw answers."""
    executive_summary: str
    recommendations: list[str]
