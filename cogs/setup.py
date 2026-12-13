"""/setup: create the base server layout (role, categories, channels) after a confirmation.

Idempotent: existing items are found by normalised name and reused, never deleted. In our own
existing categories/channels the permission overwrites the bot needs are restored.
What to create lives in server_layout.py; this file only talks to Discord.
"""
from __future__ import annotations

import logging

import discord
from discord import app_commands
from discord.ext import commands

import server_layout as layout
import texts
from views.common import ensure_admin

log = logging.getLogger(__name__)


def _guild_plan(guild: discord.Guild) -> list[layout.PlanItem]:
    return layout.make_plan(
        [r.name for r in guild.roles],
        [c.name for c in guild.categories],
        {layout.norm(c.name): [ch.name for ch in c.text_channels] for c in guild.categories},
    )


def _missing_permissions(guild: discord.Guild) -> list[str]:
    have = guild.me.guild_permissions
    if have.administrator:
        return []
    return sorted(p for p in layout.needed_bot_permissions() if not getattr(have, p))


def _overwrites(spec: layout.Overwrites, guild: discord.Guild, role: discord.Role) -> dict:
    targets = {"everyone": guild.default_role, "organizers": role, "bot": guild.me}
    return {targets[who]: discord.PermissionOverwrite(**rules) for who, rules in spec.items()}


async def _repair(channel, spec: layout.Overwrites, guild: discord.Guild, role: discord.Role, reason: str) -> bool:
    """Bring an existing channel's overwrites back to what the bot needs. True if something changed."""
    targets = {"everyone": guild.default_role, "organizers": role, "bot": guild.me}
    current = {who: {perm: getattr(channel.overwrites_for(targets[who]), perm) for perm in rules}
               for who, rules in spec.items()}
    fixes = layout.overwrite_fixes(current, spec)
    for who, rules in fixes.items():
        overwrite = channel.overwrites_for(targets[who])  # keep what the admin set by hand
        overwrite.update(**rules)
        await channel.set_permissions(targets[who], overwrite=overwrite, reason=reason)
    if fixes:
        log.info("/setup repaired overwrites of %r: %s", channel.name, fixes)
    return bool(fixes)


def welcome_text(bot: commands.Bot, surveys: discord.TextChannel) -> str:
    text = texts.SETUP_WELCOME.format(surveys=surveys.mention)
    return text if bot.config.open_access else text + texts.SETUP_WELCOME_ORGANIZERS


async def _post_welcome(bot: commands.Bot, how: discord.TextChannel, surveys: discord.TextChannel,
                        reason: str) -> bool:
    """Edit the bot's pinned welcome in #як-це-працює, or post and pin it. True if anything changed."""
    text = welcome_text(bot, surveys)
    async for message in how.pins(limit=50):
        if message.author.id == how.guild.me.id:
            if message.content == text:
                return False
            await message.edit(content=text)
            return True
    welcome = await how.send(text)
    await welcome.pin(reason=reason)
    return True


def _find(items, name: str):
    return next((x for x in items if layout.norm(x.name) == layout.norm(name)), None)


class SetupConfirmView(discord.ui.View):
    """Ephemeral «Створити / Скасувати». Only the admin who ran /setup can press it."""

    def __init__(self, author_id: int) -> None:
        super().__init__(timeout=300)
        self.author_id = author_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.author_id:
            await interaction.response.send_message(texts.ADMIN_ONLY, ephemeral=True)
            return False
        return await ensure_admin(interaction)

    @discord.ui.button(label=texts.BTN_SETUP_CREATE, style=discord.ButtonStyle.success)
    async def create(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.edit_message(content=texts.SETUP_WORKING, view=None)
        try:
            report = await apply_layout(interaction.client, interaction.guild)
        except Exception:  # never leave the admin looking at «Створюю…» forever
            log.exception("/setup crashed in guild %s", interaction.guild_id)
            report = texts.SETUP_CRASHED
        await interaction.edit_original_response(content=report)
        self.stop()

    @discord.ui.button(label=texts.BTN_SETUP_CANCEL, style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.edit_message(content=texts.SETUP_CANCELLED, view=None)
        self.stop()


async def apply_layout(bot: commands.Bot, guild: discord.Guild) -> str:
    """Create what is missing; return a Ukrainian report."""
    if missing := _missing_permissions(guild):  # permissions could have changed since the plan
        return texts.SETUP_MISSING_PERMS.format(perms=", ".join(missing))
    lines = []
    reason = "/setup: survey bot layout"
    current = texts.SETUP_ROLE_NAME
    try:
        role = _find(guild.roles, texts.SETUP_ROLE_NAME)
        if role is None:
            role = await guild.create_role(name=texts.SETUP_ROLE_NAME, mentionable=False, reason=reason)
            lines.append(texts.SETUP_LINE_CREATED.format(name=role.name))
        else:
            lines.append(texts.SETUP_LINE_EXISTS.format(name=role.name))

        channels: dict[str, discord.TextChannel] = {}
        for cat_spec in layout.LAYOUT:
            current = cat_spec.name
            category = _find(guild.categories, cat_spec.name)
            if category is None:
                category = await guild.create_category(
                    cat_spec.name, overwrites=_overwrites(cat_spec.overwrites, guild, role), reason=reason)
                lines.append(texts.SETUP_LINE_CREATED.format(name=category.name))
            else:
                fixed = await _repair(category, cat_spec.overwrites, guild, role, reason)
                lines.append((texts.SETUP_LINE_FIXED if fixed else texts.SETUP_LINE_EXISTS).format(name=category.name))
            for ch_spec in cat_spec.channels:
                current = ch_spec.name
                channel = _find(category.text_channels, ch_spec.name)  # only inside OUR category
                if channel is None:
                    channel = await category.create_text_channel(
                        ch_spec.name, topic=ch_spec.topic,
                        overwrites=_overwrites(ch_spec.overwrites, guild, role), reason=reason)
                    lines.append(texts.SETUP_LINE_CREATED.format(name=f"#{channel.name}"))
                else:
                    fixed = await _repair(channel, ch_spec.overwrites, guild, role, reason)
                    lines.append((texts.SETUP_LINE_FIXED if fixed else texts.SETUP_LINE_EXISTS)
                                 .format(name=f"#{channel.name}"))
                channels[ch_spec.key] = channel
    except discord.HTTPException as exc:  # Forbidden is a subclass
        log.warning("/setup failed at %r in guild %s: %s", current, guild.id, exc)
        return texts.SETUP_FAILED.format(name=current, error=exc.text or exc.status)

    try:  # one pinned welcome: edited in place on every /setup, so the text never goes stale
        if await _post_welcome(bot, channels["how"], channels["surveys"], reason):
            lines.append(texts.SETUP_LINE_WELCOME.format(name=f"#{channels['how'].name}"))
    except discord.HTTPException:
        lines.append(texts.SETUP_PIN_FAILED)

    await bot.db.save_guild_settings(
        guild.id, organizer_role_id=role.id, survey_channel_id=channels["surveys"].id,
        admin_channel_id=channels["admin"].id, results_channel_id=channels["results"].id,
        reports_channel_id=channels["reports"].id, questions_channel_id=channels["questions"].id)
    bot.organizer_roles[guild.id] = role.id  # admin check works immediately, no restart
    log.info("/setup done in guild %s (role %s)", guild.id, role.id)
    return texts.SETUP_DONE.format(lines="\n".join(lines), role=role.name,
                                   admin=channels["admin"].mention, surveys=channels["surveys"].mention)


class SetupCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot

    @app_commands.command(name="setup", description=texts.SETUP_DESCRIPTION)
    @app_commands.guild_only()
    async def setup_cmd(self, interaction: discord.Interaction) -> None:
        if not await ensure_admin(interaction):
            return
        if interaction.guild is None:
            await interaction.response.send_message(texts.SETUP_GUILD_ONLY, ephemeral=True)
            return
        if missing := _missing_permissions(interaction.guild):
            await interaction.response.send_message(
                texts.SETUP_MISSING_PERMS.format(perms=", ".join(missing)), ephemeral=True)
            return
        plan = _guild_plan(interaction.guild)
        await interaction.response.send_message(layout.render_plan(plan), view=SetupConfirmView(interaction.user.id),
                                                ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(SetupCog(bot))
