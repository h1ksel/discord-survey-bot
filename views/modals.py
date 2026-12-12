"""Modal opened by /survey: the admin pastes the material here (up to 4000 chars)."""
from __future__ import annotations

import discord

import drafts
import texts
from views.common import ensure_admin
from views.draft_view import render_outcome


class SurveyMaterialModal(discord.ui.Modal, title=texts.MATERIAL_MODAL_TITLE):
    material = discord.ui.TextInput(label=texts.MATERIAL_LABEL, style=discord.TextStyle.paragraph,
                                    placeholder=texts.MATERIAL_PLACEHOLDER, max_length=4000)
    audience = discord.ui.TextInput(label=texts.AUDIENCE_LABEL, required=False, max_length=200)
    decision_goal = discord.ui.TextInput(label=texts.GOAL_LABEL, required=False, max_length=300)

    def __init__(self, is_anonymous: bool, public_channel_id: int | None) -> None:
        super().__init__()
        self.is_anonymous = is_anonymous
        self.public_channel_id = public_channel_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if not await ensure_admin(interaction):  # re-check: modal submits are separate requests
            return
        # Visible "bot is thinking…" while Gemini works; the draft replaces it.
        await interaction.response.defer(thinking=True)
        bot = interaction.client
        outcome = await drafts.create_draft(
            bot.db, bot.llm,
            material=self.material.value,
            audience=self.audience.value.strip() or None,
            decision_goal=self.decision_goal.value.strip() or None,
            is_anonymous=self.is_anonymous,
            guild_id=interaction.guild_id,
            created_by=interaction.user.id,
            admin_channel_id=interaction.channel_id,
            public_channel_id=self.public_channel_id,
        )
        kwargs = {k: v for k, v in render_outcome(outcome).items() if v is not None}
        message = await interaction.followup.send(wait=True, **kwargs)
        if outcome.survey and not outcome.error:
            await bot.db.update_survey(outcome.survey.id, draft_message_id=message.id)
