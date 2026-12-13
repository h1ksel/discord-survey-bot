"""Admin slash commands: /ping, /survey, /close, /summary, /export. Plus /participate for everyone."""
from __future__ import annotations

import io
import logging

import discord
from discord import app_commands
from discord.ext import commands

import audio
import drafts
import export
import summary
import texts
from llm import LLMRateLimited, LLMUnavailable
from views.common import ensure_admin
from views.modals import SurveyMaterialModal, send_new_draft
from views.public_view import build_closed_embed, build_take_view

log = logging.getLogger(__name__)

MAX_LISTED = 20  # Discord allows 25 buttons per message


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

    # ---------- /survey ----------
    @app_commands.command(name="survey", description=texts.SURVEY_DESCRIPTION)
    @app_commands.guild_only()
    @app_commands.rename(anonymous=texts.SURVEY_PARAM_ANON, channel=texts.SURVEY_PARAM_CHANNEL,
                         voice=texts.SURVEY_PARAM_VOICE)
    @app_commands.describe(anonymous=texts.SURVEY_PARAM_ANON_DESC, channel=texts.SURVEY_PARAM_CHANNEL_DESC,
                           voice=texts.SURVEY_PARAM_VOICE_DESC)
    async def survey(self, interaction: discord.Interaction, anonymous: bool,
                     channel: discord.TextChannel, voice: discord.Attachment | None = None) -> None:
        """Text material -> modal. Voice material -> transcribe, show «Почув: …», build the draft."""
        if not await ensure_admin(interaction):
            return
        if voice is None:
            await interaction.response.send_modal(SurveyMaterialModal(anonymous, channel.id))
            return
        mime = audio.audio_mime(voice.content_type, voice.filename)
        if mime is None:
            await interaction.response.send_message(texts.ADMIN_VOICE_NOT_AUDIO, ephemeral=True)
            return
        if voice.size > audio.MAX_AUDIO_BYTES:
            await interaction.response.send_message(texts.VOICE_ERRORS["too_big"], ephemeral=True)
            return
        await interaction.response.defer(thinking=True)
        try:
            data = await voice.read()  # in memory only
        except discord.HTTPException:
            await interaction.followup.send(texts.VOICE_ERRORS["failed"])
            return
        heard = await audio.transcribe(self.bot.llm, data, mime)
        if heard.error:
            await interaction.followup.send(texts.VOICE_ERRORS[heard.error])
            return
        await send_new_draft(interaction, heard.text, None, None, anonymous, channel.id,
                             heard=audio.shown(heard.text))

    # ---------- /participate (everyone) ----------
    @app_commands.command(name="participate", description=texts.PARTICIPATE_DESCRIPTION)
    @app_commands.guild_only()
    async def participate(self, interaction: discord.Interaction) -> None:
        """Only 'active' surveys are listed: drafts are invisible to respondents."""
        surveys = (await self.bot.db.list_surveys(interaction.guild_id, status="active"))[:MAX_LISTED]
        if not surveys:
            await interaction.response.send_message(texts.PARTICIPATE_NONE, ephemeral=True)
            return
        lines, labels = [], []
        for s in surveys:
            count = len(await self.bot.db.get_questions(s.id))
            lines.append(texts.PARTICIPATE_LINE.format(id=s.id, title=s.title, count=count))
            labels.append(f"#{s.id} · {s.title}")
        await interaction.response.send_message(
            texts.PARTICIPATE_HEADER + "\n" + "\n".join(lines),
            view=build_take_view([s.id for s in surveys], labels), ephemeral=True)

    # ---------- /close ----------
    @app_commands.command(name="close", description=texts.CLOSE_DESCRIPTION)
    @app_commands.guild_only()
    @app_commands.rename(survey_id=texts.CLOSE_PARAM)
    @app_commands.describe(survey_id=texts.CLOSE_PARAM_DESC)
    async def close(self, interaction: discord.Interaction, survey_id: int) -> None:
        if not await ensure_admin(interaction):
            return
        survey, err = await drafts.close(self.bot.db, survey_id, interaction.guild_id)
        if err:
            await interaction.response.send_message(texts.ERRORS[err], ephemeral=True)
            return
        await interaction.response.send_message(
            texts.CLOSE_DONE.format(id=survey.id, title=survey.title), ephemeral=True)
        await self._mark_public_post_closed(survey)

    @close.autocomplete("survey_id")
    async def _close_autocomplete(self, interaction: discord.Interaction, current: str):
        """Suggest active surveys by id/title as the admin types."""
        surveys = await self.bot.db.list_surveys(interaction.guild_id, status="active")
        return [app_commands.Choice(name=f"#{s.id} · {s.title}"[:100], value=s.id)
                for s in surveys if current.lower() in f"{s.id} {s.title}".lower()][:25]

    # ---------- /summary ----------
    @app_commands.command(name="summary", description=texts.SUMMARY_DESCRIPTION)
    @app_commands.guild_only()
    @app_commands.rename(survey_id=texts.SUMMARY_PARAM)
    @app_commands.describe(survey_id=texts.SUMMARY_PARAM_DESC)
    async def summary_cmd(self, interaction: discord.Interaction, survey_id: int) -> None:
        """Short summary in the message, full report as a .md file (no 2000-char limit)."""
        if not await ensure_admin(interaction):
            return
        survey = await self.bot.db.get_survey(survey_id)
        if survey is None or survey.guild_id != interaction.guild_id:
            await interaction.response.send_message(texts.ERRORS["not_found"], ephemeral=True)
            return
        if survey.status == "draft":
            await interaction.response.send_message(texts.SUMMARY_NOT_PUBLISHED, ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)  # several Gemini calls
        try:
            report = await summary.build_report(self.bot.db, self.bot.llm, survey)
        except LLMUnavailable as exc:  # includes LLMRateLimited
            code = "rate_limited" if isinstance(exc, LLMRateLimited) else "llm_unavailable"
            await interaction.followup.send(texts.ERRORS[code], ephemeral=True)
            return
        if report is None:
            await interaction.followup.send(texts.SUMMARY_NO_ANSWERS.format(title=survey.title), ephemeral=True)
            return
        file = discord.File(io.BytesIO(report.markdown.encode("utf-8")), filename=f"pidsumok_{survey.id}.md")
        await self._deliver(interaction, report.short, [file], texts.REPORT_DELIVERED)

    @summary_cmd.autocomplete("survey_id")
    async def _summary_autocomplete(self, interaction: discord.Interaction, current: str):
        return await self._published_choices(interaction, current)

    # ---------- /export ----------
    @app_commands.command(name="export", description=texts.EXPORT_DESCRIPTION)
    @app_commands.guild_only()
    @app_commands.rename(survey_id=texts.EXPORT_PARAM)
    @app_commands.describe(survey_id=texts.EXPORT_PARAM_DESC)
    async def export_cmd(self, interaction: discord.Interaction, survey_id: int) -> None:
        """CSV file, visible only to the admin who asked."""
        if not await ensure_admin(interaction):
            return
        await interaction.response.defer(ephemeral=True, thinking=True)  # big surveys may take > 3 s
        survey = await self.bot.db.get_survey(survey_id)
        if survey is None or survey.guild_id != interaction.guild_id:
            await interaction.followup.send(texts.ERRORS["not_found"], ephemeral=True)
            return
        files = await export.build_export(self.bot.db, survey, self.bot.llm)
        if files is None:
            await interaction.followup.send(texts.EXPORT_NO_DATA.format(title=survey.title), ephemeral=True)
            return
        anon_line = texts.EXPORT_ANON_LINE if survey.is_anonymous else texts.EXPORT_NOT_ANON_LINE
        await self._deliver(
            interaction, texts.EXPORT_READY.format(title=survey.title, count=files.count, anon_line=anon_line),
            [discord.File(io.BytesIO(files.xlsx), filename=f"opytuvannia_{survey.id}.xlsx"),
             discord.File(io.BytesIO(files.csv), filename=f"opytuvannia_{survey.id}.csv")],
            texts.EXPORT_DELIVERED)

    @export_cmd.autocomplete("survey_id")
    async def _export_autocomplete(self, interaction: discord.Interaction, current: str):
        return await self._published_choices(interaction, current)

    async def _deliver(self, interaction: discord.Interaction, content: str, files: list[discord.File],
                       delivered_text: str) -> None:
        """Results go to #📊-підсумки (from /setup) so every organizer sees them in one place.
        Without that channel, or if posting there fails, the admin gets them privately as before."""
        settings = await self.bot.db.get_guild_settings(interaction.guild_id)
        channel_id = settings.get("reports_channel_id")
        channel = self.bot.get_channel(channel_id) if channel_id else None
        if channel is not None and not channel.permissions_for(interaction.user).view_channel:
            channel = None  # e.g. OPEN_ACCESS: a member who can't see #підсумки gets the files privately
        if channel is not None:
            try:
                await channel.send(f"{content}\n-# {texts.REPORT_REQUESTED_BY.format(user=interaction.user.mention)}",
                                   files=files)
            except discord.HTTPException as exc:
                log.warning("could not post to reports channel %s: %s", channel_id, exc)
                for f in files:
                    f.reset()
            else:  # posted: only a short confirmation here, never a second copy of the report
                await interaction.followup.send(delivered_text.format(channel=channel.mention), ephemeral=True)
                return
        await interaction.followup.send(content, files=files, ephemeral=True)

    async def _published_choices(self, interaction: discord.Interaction, current: str):
        """Published and closed surveys (drafts have no answers)."""
        surveys = [s for s in await self.bot.db.list_surveys(interaction.guild_id) if s.status != "draft"]
        return [app_commands.Choice(name=f"#{s.id} · {s.title}"[:100], value=s.id)
                for s in surveys if current.lower() in f"{s.id} {s.title}".lower()][:25]

    async def _mark_public_post_closed(self, survey) -> None:
        """Best effort: the post may have been deleted or the bot lost access."""
        if not (survey.public_channel_id and survey.public_message_id):
            return
        try:
            channel = self.bot.get_channel(survey.public_channel_id) or \
                await self.bot.fetch_channel(survey.public_channel_id)
            message = await channel.fetch_message(survey.public_message_id)
            await message.edit(embed=build_closed_embed(survey), view=None)
        except discord.HTTPException as exc:
            log.warning("could not update public post of #%d: %s", survey.id, exc)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(AdminCog(bot))
