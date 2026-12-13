"""Single source of truth for "who is an admin".

Duck-typed on purpose: works with discord.Member, discord.User and test fakes,
so it can be unit-tested without Discord.
"""
from __future__ import annotations

from typing import Any

from config import Config


def is_admin(user: Any, config: Config, organizer_role_id: int | None = None) -> bool:
    """True if the user has Administrator, an admin role, or is whitelisted.

    organizer_role_id: the «Організатор опитувань» role created by /setup for this guild.
    """
    # 0. Test/demo mode: everyone may create and manage surveys.
    if config.open_access:
        return True

    # 1. Explicit whitelist works everywhere, including DMs.
    if user.id in config.admin_user_ids:
        return True

    # 2. Guild-only checks: a plain User (e.g. in DMs) has no permissions/roles.
    perms = getattr(user, "guild_permissions", None)
    if perms is not None and perms.administrator:
        return True

    role_ids = {role.id for role in getattr(user, "roles", [])}
    if config.admin_role_id is not None and config.admin_role_id in role_ids:
        return True
    if organizer_role_id is not None and organizer_role_id in role_ids:
        return True

    return False


def should_ignore_author(author: Any) -> bool:
    """Ignore all bots, which includes this bot's own messages."""
    return bool(getattr(author, "bot", False))
