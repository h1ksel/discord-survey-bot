"""Helpers shared by all views: the in-code admin check."""
from __future__ import annotations

import discord

import texts
from permissions import is_admin


async def ensure_admin(interaction: discord.Interaction) -> bool:
    """Check admin rights in code (hidden UI is not security). Replies on denial."""
    if is_admin(interaction.user, interaction.client.config):  # type: ignore[attr-defined]
        return True
    await interaction.response.send_message(texts.ADMIN_ONLY, ephemeral=True)
    return False
