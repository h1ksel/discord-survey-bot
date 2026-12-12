"""Discord client: intents, cog loading, slash command sync."""
from __future__ import annotations

import logging

import discord
from discord.ext import commands

from config import Config
from db import Database
from llm import LLM, create_llm
from permissions import should_ignore_author
from views.draft_view import ClarifyButton, DraftButton
from views.interview_view import InterviewButton
from views.public_view import TakeSurveyButton

log = logging.getLogger(__name__)

COGS = ["cogs.admin", "cogs.respondent", "cogs.setup"]


def build_intents() -> discord.Intents:
    """Intents must ALSO be enabled in the Developer Portal (see README)."""
    intents = discord.Intents.default()
    intents.message_content = True  # read respondents' text answers
    intents.members = True  # resolve roles for admin checks
    return intents


SAFE_MENTIONS = discord.AllowedMentions(everyone=False, roles=False, users=True, replied_user=False)


class SurveyBot(commands.Bot):
    def __init__(self, config: Config) -> None:
        # No text prefix commands: we only use slash commands.
        # Bot messages quote respondents («Я почув: …», contradiction questions): a typed "@everyone"
        # must never turn into a real mass ping. Only direct user mentions are allowed.
        super().__init__(command_prefix=commands.when_mentioned, intents=build_intents(),
                         allowed_mentions=SAFE_MENTIONS)
        self.config = config
        self.db: Database | None = None  # opened in setup_hook
        self.llm: LLM = create_llm(config)  # Gemini or offline mock
        self.organizer_roles: dict[int, int] = {}  # guild_id -> role from /setup (cached for is_admin)

    async def setup_hook(self) -> None:
        """Runs once before connecting: open DB, load cogs, register slash commands."""
        self.db = await Database.open(self.config.db_path)
        log.info("Database ready: %s", self.config.db_path)
        self.organizer_roles = await self.db.organizer_roles()

        # Persistent buttons: rebuilt from custom_id after every restart.
        self.add_dynamic_items(DraftButton, ClarifyButton, TakeSurveyButton, InterviewButton)

        for cog in COGS:
            await self.load_extension(cog)

        if self.config.dev_guild_id:
            # Guild sync is instant; global sync can take up to an hour.
            guild = discord.Object(id=self.config.dev_guild_id)
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            log.info("Synced %d commands to guild %s", len(synced), self.config.dev_guild_id)
            # Remove old global copies (e.g. from a run without DEV_GUILD_ID): otherwise Discord
            # shows every such command twice on this server.
            self.tree.clear_commands(guild=None)
            await self.tree.sync()
        else:
            synced = await self.tree.sync()
            log.info("Synced %d global commands (may take a while to appear)", len(synced))

    async def close(self) -> None:
        """Called on shutdown (Ctrl+C): close the DB cleanly, then disconnect."""
        if self.db is not None:
            await self.db.close()
        await super().close()

    async def on_ready(self) -> None:
        log.info("Logged in as %s (id=%s)", self.user, self.user.id if self.user else "?")

    async def on_message(self, message: discord.Message) -> None:
        if should_ignore_author(message.author):
            return
        await self.process_commands(message)
