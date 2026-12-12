"""Helpers shared by all views: the in-code admin check."""
from __future__ import annotations

import discord

import texts
from permissions import is_admin


def user_is_admin(interaction: discord.Interaction) -> bool:
    bot = interaction.client
    role_id = bot.organizer_roles.get(interaction.guild_id) if interaction.guild_id else None  # type: ignore[attr-defined]
    return is_admin(interaction.user, bot.config, role_id)  # type: ignore[attr-defined]


async def ensure_admin(interaction: discord.Interaction) -> bool:
    """Check admin rights in code (hidden UI is not security). Replies on denial."""
    if user_is_admin(interaction):
        return True
    await interaction.response.send_message(texts.ADMIN_ONLY, ephemeral=True)
    return False
