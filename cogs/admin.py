"""Admin slash commands. Step 0: only /ping."""
from __future__ import annotations

import discord
from discord import app_commands
from discord.ext import commands

import texts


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


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCog(bot))
