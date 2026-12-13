"""Base server layout for /setup: what to create and with which permissions. No Discord imports.

The cog turns these specs into real roles/channels and, for existing ones, restores
the permission overwrites the bot needs (overwrite_fixes). Permission overwrites are plain dicts
(permission name -> allow/deny) so they can be inspected and tested without Discord.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import texts

# Who: "everyone" (@everyone), "organizers" (role from /setup), "bot" (this bot).
Overwrites = dict[str, dict[str, bool]]

_PUBLIC_POSTS: Overwrites = {
    # Members read posts and click buttons, answer in their private threads, but don't chat here.
    "everyone": {"view_channel": True, "read_message_history": True, "send_messages": False,
                 "create_public_threads": False, "create_private_threads": False,
                 "send_messages_in_threads": True},
    "organizers": {"send_messages": True},
    "bot": {"view_channel": True, "send_messages": True, "embed_links": True, "read_message_history": True,
            "create_private_threads": True, "send_messages_in_threads": True},
}
_READ_ONLY: Overwrites = {
    "everyone": {"view_channel": True, "read_message_history": True, "send_messages": False},
    "organizers": {"send_messages": True},
    "bot": {"view_channel": True, "send_messages": True, "embed_links": True,
            "read_message_history": True},  # to find and edit its pinned welcome
}
_ORGANIZERS_ONLY: Overwrites = {
    "everyone": {"view_channel": False},
    "organizers": {"view_channel": True, "send_messages": True, "read_message_history": True,
                   "attach_files": True},
    "bot": {"view_channel": True, "send_messages": True, "embed_links": True, "attach_files": True,
            "read_message_history": True},
}


@dataclass(frozen=True)
class ChannelSpec:
    key: str          # stable id used in code: "surveys" | "how" | "admin"
    name: str
    topic: str
    overwrites: Overwrites


@dataclass(frozen=True)
class CategorySpec:
    key: str
    name: str
    overwrites: Overwrites
    channels: tuple[ChannelSpec, ...]


LAYOUT: tuple[CategorySpec, ...] = (
    CategorySpec("public", texts.SETUP_CAT_PUBLIC, {}, (
        ChannelSpec("surveys", texts.SETUP_CH_SURVEYS, texts.SETUP_CH_SURVEYS_TOPIC, _PUBLIC_POSTS),
        ChannelSpec("how", texts.SETUP_CH_HOW, texts.SETUP_CH_HOW_TOPIC, _READ_ONLY),
        ChannelSpec("results", texts.SETUP_CH_RESULTS, texts.SETUP_CH_RESULTS_TOPIC, _READ_ONLY),
    )),
    CategorySpec("organizers", texts.SETUP_CAT_ORGANIZERS, _ORGANIZERS_ONLY, (
        ChannelSpec("admin", texts.SETUP_CH_ADMIN, texts.SETUP_CH_ADMIN_TOPIC, _ORGANIZERS_ONLY),
        ChannelSpec("reports", texts.SETUP_CH_REPORTS, texts.SETUP_CH_REPORTS_TOPIC, _ORGANIZERS_ONLY),
        ChannelSpec("questions", texts.SETUP_CH_QUESTIONS, texts.SETUP_CH_QUESTIONS_TOPIC, _ORGANIZERS_ONLY),
    )),
)

ALWAYS_NEEDED = {"manage_channels", "manage_roles"}


def needed_bot_permissions() -> set[str]:
    """Discord lets a bot set an overwrite only for permissions it has itself."""
    perms = set(ALWAYS_NEEDED)
    for cat in LAYOUT:
        for spec in (cat, *cat.channels):
            for rules in spec.overwrites.values():
                perms |= set(rules)
    return perms


def overwrite_fixes(current: dict[str, dict[str, bool | None]], spec: Overwrites) -> Overwrites:
    """Rules of `spec` that an existing channel does not have yet: who -> {permission: value}.

    `current` is what the channel has now (None = not set). Other targets and permissions the
    admin set by hand are left alone; /setup only restores what the bot itself needs to work.
    """
    fixes: Overwrites = {}
    for who, rules in spec.items():
        have = current.get(who, {})
        wrong = {perm: value for perm, value in rules.items() if have.get(perm) is not value}
        if wrong:
            fixes[who] = wrong
    return fixes


def norm(name: str) -> str:
    """Compare names ignoring emoji, case and spaces/dashes: «📢-опитування» == «опитування»."""
    letters = re.sub(r"[^\w\s'-]", "", name.casefold())
    return re.sub(r"[\s-]+", "-", letters).strip("-")


@dataclass
class PlanItem:
    kind: str             # role | category | channel
    name: str
    exists: bool
    key: str = ""
    category_key: str = ""


def make_plan(role_names: list[str], category_names: list[str],
              channels_by_category: dict[str, list[str]]) -> list[PlanItem]:
    """What exists (matched by normalised name) and what will be created.

    channels_by_category: normalised category name -> names of its text channels. Channels are
    looked up ONLY inside our categories, so the user's other channels are never reused or changed.
    """
    roles = {norm(n) for n in role_names}
    cats = {norm(n) for n in category_names}
    items = [PlanItem("role", texts.SETUP_ROLE_NAME, norm(texts.SETUP_ROLE_NAME) in roles)]
    for cat in LAYOUT:
        cat_norm = norm(cat.name)
        items.append(PlanItem("category", cat.name, cat_norm in cats, cat.key))
        inside = {norm(n) for n in channels_by_category.get(cat_norm, [])}
        for ch in cat.channels:
            items.append(PlanItem("channel", ch.name, norm(ch.name) in inside, ch.key, cat.key))
    return items


def render_plan(items: list[PlanItem]) -> str:
    lines = [texts.SETUP_PLAN_HEADER]
    templates = {"role": texts.SETUP_PLAN_ROLE, "category": texts.SETUP_PLAN_CATEGORY,
                 "channel": texts.SETUP_PLAN_CHANNEL}
    for it in items:
        lines.append(templates[it.kind].format(mark="✅" if it.exists else "➕", name=it.name))
    if all(it.exists for it in items):
        lines.append(texts.SETUP_NOTHING_TO_DO)
    lines.append(texts.SETUP_PLAN_FOOTER)
    return "\n".join(lines)
