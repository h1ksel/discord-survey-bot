"""Draft message: embed rendering + persistent buttons.

Buttons are DynamicItems: their custom_id encodes the survey id
(e.g. "draft:redo:12"), so after a restart discord.py rebuilds them from the
id alone and clicks keep working.
"""
from __future__ import annotations

import logging

import discord

import drafts
import texts
from drafts import DraftOutcome
from models import Question, Survey
from views.common import ensure_admin

log = logging.getLogger(__name__)

EMBED_COLOR = discord.Color.blurple()


# ---------- rendering ----------
def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def build_draft_embed(survey: Survey, questions: list[Question], notes: list[str],
                      notes_are_changes: bool) -> discord.Embed:
    channel = f"<#{survey.public_channel_id}>" if survey.public_channel_id else texts.NO_CHANNEL
    embed = discord.Embed(
        title=_clip(texts.DRAFT_TITLE.format(title=survey.title, version=survey.version), 256),
        description=texts.DRAFT_META.format(anon=texts.YES if survey.is_anonymous else texts.NO,
                                            channel=channel),
        color=EMBED_COLOR,
    )
    for q in questions:
        embed.add_field(
            name=texts.QUESTION_FIELD_NAME.format(n=q.order_index, qtype=texts.QTYPE_LABELS[q.q_type]),
            value=_clip(texts.QUESTION_FIELD_VALUE.format(text=q.text, criteria=q.completion_criteria), 1024),
            inline=False,
        )
    if notes:
        name = (texts.NOTES_FIELD_CHANGES.format(version=survey.version) if notes_are_changes
                else texts.NOTES_FIELD_CLEANUP)
        embed.add_field(name=name, value=_clip("\n".join(f"• {n}" for n in notes), 1024), inline=False)
    embed.set_footer(text=texts.DRAFT_FOOTER.format(survey_id=survey.id))
    return embed


def build_draft_view(survey_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(DraftButton("approve", survey_id))
    view.add_item(DraftButton("edit", survey_id))
    view.add_item(DraftButton("redo", survey_id))
    return view


def build_clarify_view(survey_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(ClarifyButton(survey_id))
    return view


def render_outcome(outcome: DraftOutcome, notes_are_changes: bool = False) -> dict:
    """Turn a DraftOutcome into kwargs for send()/edit(): content, embed, view."""
    if outcome.error:
        return {"content": texts.ERRORS[outcome.error], "embed": None, "view": None}
    if outcome.needs_clarification:
        lines = "\n".join(f"• {q}" for q in outcome.clarification_questions)
        return {"content": f"{texts.CLARIFY_HEADER}\n{lines}", "embed": None,
                "view": build_clarify_view(outcome.survey.id)}
    return {"content": None,
            "embed": build_draft_embed(outcome.survey, outcome.questions, outcome.notes, notes_are_changes),
            "view": build_draft_view(outcome.survey.id)}


# ---------- buttons ----------
_STYLES = {"approve": discord.ButtonStyle.success, "edit": discord.ButtonStyle.primary,
           "redo": discord.ButtonStyle.secondary}
_LABELS = {"approve": texts.BTN_APPROVE, "edit": texts.BTN_EDIT, "redo": texts.BTN_REDO}


class DraftButton(discord.ui.DynamicItem[discord.ui.Button],
                  template=r"draft:(?P<action>approve|edit|redo):(?P<sid>\d+)"):
    def __init__(self, action: str, survey_id: int) -> None:
        self.action = action
        self.survey_id = survey_id
        super().__init__(discord.ui.Button(
            label=_LABELS[action], style=_STYLES[action], custom_id=f"draft:{action}:{survey_id}"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):  # called after restarts too
        return cls(match["action"], int(match["sid"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ensure_admin(interaction):
            return
        bot = interaction.client
        if self.action == "edit":
            await interaction.response.send_modal(EditDraftModal(self.survey_id))
        elif self.action == "redo":
            await interaction.response.defer()  # LLM call may take > 3 s
            outcome = await drafts.regenerate(bot.db, bot.llm, self.survey_id)
            await _show(interaction, outcome)
        else:  # approve: implemented in step 3b
            await interaction.response.send_message(texts.APPROVE_COMING_SOON, ephemeral=True)


class ClarifyButton(discord.ui.DynamicItem[discord.ui.Button], template=r"clarify:(?P<sid>\d+)"):
    def __init__(self, survey_id: int) -> None:
        self.survey_id = survey_id
        super().__init__(discord.ui.Button(
            label=texts.CLARIFY_BUTTON, style=discord.ButtonStyle.primary, custom_id=f"clarify:{survey_id}"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["sid"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        if not await ensure_admin(interaction):
            return
        await interaction.response.send_modal(ClarifyModal(self.survey_id))


# ---------- modals opened from buttons ----------
class EditDraftModal(discord.ui.Modal, title=texts.EDIT_MODAL_TITLE):
    instruction = discord.ui.TextInput(label=texts.EDIT_LABEL, style=discord.TextStyle.paragraph,
                                       placeholder=texts.EDIT_PLACEHOLDER, max_length=1000)

    def __init__(self, survey_id: int) -> None:
        super().__init__()
        self.survey_id = survey_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not await ensure_admin(interaction):
            return
        await interaction.response.defer()
        bot = interaction.client
        outcome = await drafts.apply_edit(bot.db, bot.llm, self.survey_id, self.instruction.value)
        await _show(interaction, outcome, notes_are_changes=True)


class ClarifyModal(discord.ui.Modal, title=texts.CLARIFY_MODAL_TITLE):
    answer = discord.ui.TextInput(label=texts.CLARIFY_LABEL, style=discord.TextStyle.paragraph,
                                  max_length=1500)

    def __init__(self, survey_id: int) -> None:
        super().__init__()
        self.survey_id = survey_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not await ensure_admin(interaction):
            return
        await interaction.response.defer()
        bot = interaction.client
        outcome = await drafts.add_clarification(bot.db, bot.llm, self.survey_id, self.answer.value)
        await _show(interaction, outcome)


async def _show(interaction: discord.Interaction, outcome: DraftOutcome,
                notes_are_changes: bool = False) -> None:
    """Errors go to the admin privately and keep the message (so they can retry);
    a successful result replaces the message in place."""
    if outcome.error:
        await interaction.followup.send(texts.ERRORS[outcome.error], ephemeral=True)
        return
    await interaction.edit_original_response(**render_outcome(outcome, notes_are_changes))
