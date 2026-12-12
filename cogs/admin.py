"""Admin slash commands: /ping, /survey."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

import texts
from views.common import ensure_admin
from views.modals import SurveyMaterialModal


class AdminCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="ping", description=texts.PING_DESCRIPTION)
    async def ping(self, interaction: discord.Interaction) -> None:
        """Health check, available to everyone."""
        latency_ms = round(self.bot.latency * 1000)
        await interaction.response.send_message(
            texts.PING_REPLY.format(latency_ms=latency_ms), ephemeral=True
        )

    @app_commands.command(name="survey", description=texts.SURVEY_DESCRIPTION)
    @app_commands.guild_only()
    @app_commands.rename(anonymous=texts.SURVEY_PARAM_ANON, channel=texts.SURVEY_PARAM_CHANNEL)
    @app_commands.describe(anonymous=texts.SURVEY_PARAM_ANON_DESC, channel=texts.SURVEY_PARAM_CHANNEL_DESC)
    async def survey(self, interaction: discord.Interaction, anonymous: bool,
                     channel: discord.TextChannel) -> None:
        """Open the material modal. Admin check happens here AND again on submit."""
        if not await ensure_admin(interaction):
            return
        await interaction.response.send_modal(SurveyMaterialModal(anonymous, channel.id))


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCog(bot))
