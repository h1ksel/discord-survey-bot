"""Typed rows from the database.

`brain.py` and the cogs work with these dataclasses, never with raw tuples.
Each class has `from_row()` that maps a sqlite Row (column-name access) to fields.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, fields
from typing import Any, Literal

SurveyStatus = Literal["draft", "active", "closed"]
QType = Literal["open", "number", "scale", "yes_no"]
SessionStatus = Literal["in_progress", "completed", "stopped"]
ChannelType = Literal["dm", "thread"]
AnswerStatus = Literal["unanswered", "partial", "full", "skipped", "clash"]


class _FromRow:
    """Mixin: build a dataclass from a row by matching column names to field names."""

    @classmethod
    def from_row(cls, row: Any):
        return cls(**{f.name: row[f.name] for f in fields(cls)})  # type: ignore[arg-type]


@dataclass
class Survey(_FromRow):
    id: int
    title: str
    raw_material: str
    audience: str | None
    decision_goal: str | None
    is_anonymous: bool
    status: SurveyStatus
    version: int
    created_by: int
    guild_id: int
    admin_channel_id: int | None
    draft_message_id: int | None
    public_channel_id: int | None
    public_message_id: int | None
    created_at: str
    closed_at: str | None
    intro: str | None = None  # respondent-facing topic description

    def __post_init__(self) -> None:
        self.is_anonymous = bool(self.is_anonymous)  # sqlite stores 0/1


@dataclass
class Question(_FromRow):
    id: int
    survey_id: int
    order_index: int
    text: str
    goal: str
    completion_criteria: str
    q_type: QType
    max_followups: int


@dataclass
class NewQuestion:
    """A question before it has an id (e.g. fresh from Gemini)."""
    text: str
    goal: str
    completion_criteria: str
    q_type: QType
    max_followups: int = 2


@dataclass
class Session(_FromRow):
    id: int
    survey_id: int
    user_id: int
    username: str | None
    channel_id: int
    channel_type: ChannelType
    status: SessionStatus
    current_question_id: int | None
    rephrase_count: int
    pending_clash_json: str | None
    created_at: str
    updated_at: str
    undo_json: str | None = None  # snapshot to restore on «Змінити попередню відповідь»
    full_name: str | None = None  # «Ім'я Прізвище», asked only in non-anonymous surveys

    @property
    def display_name(self) -> str | None:
        """Name for organisers: the full name the person typed, else their Discord name."""
        return self.full_name or self.username

    @property
    def pending_clash(self) -> dict | None:
        """Decoded clash: {conflicting_question_id, current_question_id, old_phrase, new_phrase}."""
        return json.loads(self.pending_clash_json) if self.pending_clash_json else None


@dataclass
class Answer(_FromRow):
    id: int
    session_id: int
    question_id: int
    answer_text: str | None
    status: AnswerStatus
    followup_count: int
    clash_count: int
    source: str | None
    updated_at: str
