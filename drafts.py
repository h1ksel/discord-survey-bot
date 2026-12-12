"""Survey lifecycle logic: generate, clarify, regenerate, edit, publish, close.

Discord-free on purpose: cogs/views call these functions and only render the
result. This makes the whole admin flow testable with MockLLM.

Versioning rule: v1 is the first draft that has questions. Every
"Переробити" (regenerate) and "Змінити" (edit) bumps the version by 1 and
stores a snapshot in survey_versions.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field

from db import Database
from llm import LLM, LLMRateLimited, LLMUnavailable
from models import NewQuestion, Question, Survey

log = logging.getLogger(__name__)

# Error codes -> texts.py maps them to Ukrainian messages
ERR_LLM_FAILED = "llm_failed"
ERR_RATE_LIMITED = "rate_limited"
ERR_LLM_UNAVAILABLE = "llm_unavailable"
ERR_NOT_DRAFT = "not_draft"
ERR_NOT_FOUND = "not_found"
ERR_NO_QUESTIONS = "no_questions"
ERR_NO_CHANNEL = "no_channel"
ERR_ALREADY_CLOSED = "already_closed"
ERR_NOT_ACTIVE = "not_active"
ERR_POST_FAILED = "post_failed"

PLACEHOLDER_TITLE = "Чернетка"


@dataclass
class DraftOutcome:
    survey: Survey | None = None
    questions: list[Question] = field(default_factory=list)
    clarification_questions: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # cleanup notes or change summary
    error: str | None = None

    @property
    def needs_clarification(self) -> bool:
        return bool(self.clarification_questions)


async def create_draft(db: Database, llm: LLM, *, material: str, audience: str | None,
                       decision_goal: str | None, is_anonymous: bool, guild_id: int,
                       created_by: int, admin_channel_id: int | None,
                       public_channel_id: int | None) -> DraftOutcome:
    """Create the survey row first (so buttons can reference its id), then generate."""
    survey = await db.create_survey(
        title=PLACEHOLDER_TITLE, raw_material=material, audience=audience,
        decision_goal=decision_goal, is_anonymous=is_anonymous, guild_id=guild_id,
        created_by=created_by, admin_channel_id=admin_channel_id,
        public_channel_id=public_channel_id,
    )
    log.info("draft #%d created by %s", survey.id, created_by)
    return await _generate_into(db, llm, survey)


async def add_clarification(db: Database, llm: LLM, survey_id: int, answer: str) -> DraftOutcome:
    """Append the admin's answer to the material and try generating again."""
    survey = await db.get_survey(survey_id)
    if err := _check_draft(survey):
        return DraftOutcome(survey=survey, error=err)
    material = f"{survey.raw_material}\n\nУточнення адміністратора: {answer.strip()}"
    await db.update_survey(survey_id, raw_material=material)
    return await _generate_into(db, llm, await db.get_survey(survey_id))


async def regenerate(db: Database, llm: LLM, survey_id: int) -> DraftOutcome:
    """'Переробити': brand-new question list from the same material."""
    survey = await db.get_survey(survey_id)
    if err := _check_draft(survey):
        return DraftOutcome(survey=survey, error=err)
    return await _generate_into(db, llm, survey)


async def apply_edit(db: Database, llm: LLM, survey_id: int, instruction: str) -> DraftOutcome:
    """'Змінити': targeted edit; untouched questions are preserved by llm.merge_edit."""
    survey = await db.get_survey(survey_id)
    if err := _check_draft(survey):
        return DraftOutcome(survey=survey, error=err)
    current = await db.get_questions(survey_id)
    try:
        result = await llm.edit_survey_draft(current, instruction)
    except LLMUnavailable as exc:
        return DraftOutcome(survey=survey, questions=current, error=_unavailable_code(exc))
    if result is None:
        return DraftOutcome(survey=survey, questions=current, error=ERR_LLM_FAILED)

    new_version = survey.version + 1
    questions = await db.replace_questions(survey_id, result.questions)
    await db.update_survey(survey_id, version=new_version)
    await db.save_version(survey_id, new_version, questions, "\n".join(result.change_summary), instruction)
    log.info("draft #%d edited -> v%d: %s", survey_id, new_version, result.change_summary)
    return DraftOutcome(survey=await db.get_survey(survey_id), questions=questions,
                        notes=result.change_summary)


# ---------- internals ----------
def _unavailable_code(exc: LLMUnavailable) -> str:
    return ERR_RATE_LIMITED if isinstance(exc, LLMRateLimited) else ERR_LLM_UNAVAILABLE


def _check_draft(survey: Survey | None) -> str | None:
    if survey is None:
        return ERR_NOT_FOUND
    if survey.status != "draft":
        return ERR_NOT_DRAFT
    return None


async def _generate_into(db: Database, llm: LLM, survey: Survey) -> DraftOutcome:
    """Call generate_survey and store the result, bumping the version if a draft existed."""
    had_questions = bool(await db.get_questions(survey.id))
    try:
        draft = await llm.generate_survey(survey.raw_material, survey.audience, survey.decision_goal)
    except LLMUnavailable as exc:
        return DraftOutcome(survey=survey, error=_unavailable_code(exc))
    if draft is None:
        return DraftOutcome(survey=survey, error=ERR_LLM_FAILED)

    if draft.needs_clarification:
        log.info("draft #%d needs clarification: %s", survey.id, draft.clarification_questions)
        return DraftOutcome(survey=survey, clarification_questions=draft.clarification_questions)

    version = survey.version + 1 if had_questions else survey.version
    new_questions = [NewQuestion(q.text, q.goal, q.completion_criteria, q.q_type) for q in draft.questions]
    questions = await db.replace_questions(survey.id, new_questions)
    await db.update_survey(
        survey.id, title=draft.title or survey.title, intro=draft.intro, version=version,
        audience=survey.audience or draft.detected_audience,
        decision_goal=survey.decision_goal or draft.detected_decision_goal,
    )
    await db.save_version(survey.id, version, questions,
                          "Переробено з нуля" if had_questions else "Перша версія")
    log.info("draft #%d generated v%d with %d questions", survey.id, version, len(questions))
    return DraftOutcome(survey=await db.get_survey(survey.id), questions=questions,
                        notes=draft.cleanup_notes)


# ---------- publishing & closing ----------
async def check_can_publish(db: Database, survey_id: int) -> tuple[Survey | None, str | None]:
    """Validate before posting anything to Discord, so a failed post changes nothing."""
    survey = await db.get_survey(survey_id)
    if err := _check_draft(survey):
        return survey, err
    if not await db.get_questions(survey_id):
        return survey, ERR_NO_QUESTIONS
    if not survey.public_channel_id:
        return survey, ERR_NO_CHANNEL
    return survey, None


async def mark_published(db: Database, survey_id: int, public_message_id: int) -> Survey:
    """Called only after the public message was posted successfully."""
    await db.update_survey(survey_id, status="active", public_message_id=public_message_id)
    log.info("survey #%d published (message %d)", survey_id, public_message_id)
    return await db.get_survey(survey_id)  # type: ignore[return-value]


async def close(db: Database, survey_id: int, guild_id: int) -> tuple[Survey | None, str | None]:
    """Close an active survey of this guild. Drafts can't be closed (nothing to close)."""
    survey = await db.get_survey(survey_id)
    if survey is None or survey.guild_id != guild_id:
        return None, ERR_NOT_FOUND
    if survey.status == "closed":
        return survey, ERR_ALREADY_CLOSED
    if survey.status != "active":
        return survey, ERR_NOT_ACTIVE
    await db.close_survey(survey_id)
    log.info("survey #%d closed", survey_id)
    return await db.get_survey(survey_id), None
