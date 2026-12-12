"""Respondent side: starting/resuming interviews (private thread or DM) and handling messages.

Discord I/O only; all decisions live in interview.py / brain.py.
"""
from __future__ import annotations

import asyncio
import logging
import sqlite3
from collections import defaultdict

import discord
from discord.ext import commands

import audio
import brain
import interview
import ratelimit
import texts
from brain import TurnResult
from models import Session, Survey
from permissions import should_ignore_author
from views.common import user_is_admin
from views.interview_view import DONE_MESSAGE, build_done_view, build_question_view

log = logging.getLogger(__name__)

# One lock per session: messages of the same person are processed strictly one by one
# (important later when each turn waits for Gemini). One lock per user for the take button.
_session_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
_user_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


# ---------- sending ----------
async def send_turn(channel: discord.abc.Messageable, session: Session, result: TurnResult,
                    progress: interview.Progress) -> None:
    """Send the reply texts, then the next question with Skip/Stop(/Undo) buttons."""
    for i, msg in enumerate(result.messages):
        is_last = i == len(result.messages) - 1
        if is_last and result.finished and result.can_undo:  # «Це все!» + chance to fix the last answer
            await channel.send(msg, view=build_done_view(session.id))
        else:
            await channel.send(msg)
    if result.next_question:
        await channel.send(interview.render_question(result.next_question, progress),
                           view=build_question_view(session.id, result.next_question.id, result.can_undo))


async def _session_channel(bot: commands.Bot, session: Session, user: discord.abc.User):
    """The session's thread/DM, or None if it is gone (thread deleted, no access)."""
    try:
        if session.channel_type == "dm":
            return await user.create_dm()
        channel = bot.get_channel(session.channel_id) or await bot.fetch_channel(session.channel_id)
        if isinstance(channel, discord.Thread) and channel.archived:  # private threads auto-archive
            await channel.edit(archived=False)
        return channel
    except discord.HTTPException as exc:  # NotFound / Forbidden
        log.warning("session #%d: old %s %s unreachable: %s", session.id, session.channel_type,
                    session.channel_id, exc)
        return None


# ---------- take button ----------
async def start_interview_from_button(interaction: discord.Interaction, survey_id: int) -> None:
    bot = interaction.client
    db = bot.db  # type: ignore[attr-defined]
    user = interaction.user
    await interaction.response.defer(ephemeral=True, thinking=True)

    async with _user_locks[user.id]:  # double clicks must not create two sessions
        entry = await interview.check_entry(db, survey_id, user.id, is_admin=user_is_admin(interaction))
        if entry.kind == "not_active":  # should not happen for a published post: log for diagnosis
            log.warning("take #%d by %s: survey is %s in %s", survey_id, user.id,
                        entry.survey.status if entry.survey else "missing", bot.config.db_path)
        if entry.kind in ("not_active", "closed", "completed"):
            msg = {"not_active": texts.TAKE_NOT_ACTIVE, "closed": texts.TAKE_CLOSED,
                   "completed": texts.TAKE_ALREADY_DONE}[entry.kind]
            await interaction.followup.send(msg, ephemeral=True)
            return
        if entry.kind == "busy":
            await interaction.followup.send(texts.TAKE_BUSY.format(title=entry.busy_with.title), ephemeral=True)
            return

        progress = await interview.question_progress(db, survey_id)
        if entry.kind == "resume":
            try:
                channel = await _session_channel(bot, entry.session, user)
                if channel is None:  # old thread deleted: continue in a new one, answers are kept
                    channel, channel_type, _ = await _open_place(bot, entry.survey, user, progress.total)
                    if channel is None:
                        await interaction.followup.send(texts.TAKE_FAILED, ephemeral=True)
                        return
                    await db.update_session(entry.session.id, channel_id=channel.id, channel_type=channel_type)
                    log.info("session #%d moved to %s %s", entry.session.id, channel_type, channel.id)
                result = await interview.resume(db, entry.session)
                await send_turn(channel, entry.session, result, progress)
            except discord.HTTPException as exc:
                log.warning("resume of session #%d failed: %s", entry.session.id, exc)
                await interaction.followup.send(texts.TAKE_FAILED, ephemeral=True)
                return
            await interaction.followup.send(texts.TAKE_RESUMED.format(channel=channel.jump_url
                                            if hasattr(channel, "jump_url") else ""), ephemeral=True)
            return

        await _start_new(interaction, entry.survey, progress)


async def _start_new(interaction: discord.Interaction, survey: Survey, progress: interview.Progress) -> None:
    """Open the interview where INTERVIEW_MODE says (thread by default); the other place is the fallback."""
    bot, user = interaction.client, interaction.user
    db = bot.db  # type: ignore[attr-defined]
    channel, channel_type, preferred = await _open_place(bot, survey, user, progress.total)
    if channel is None:
        await interaction.followup.send(texts.TAKE_FAILED, ephemeral=True)
        return

    try:
        session, result = await interview.begin(db, survey, user.id, str(user), channel.id, channel_type)
    except sqlite3.IntegrityError:  # session appeared meanwhile (should not happen with the lock)
        await interaction.followup.send(texts.TAKE_ALREADY_DONE, ephemeral=True)
        return
    await send_turn(channel, session, result, progress)

    if channel_type == "thread":
        reply = texts.TAKE_SENT_THREAD.format(thread=channel.mention)
    else:  # say honestly when DM is only the fallback for a thread that could not be created
        reply = texts.TAKE_SENT_DM_FALLBACK if preferred == "thread" else texts.TAKE_SENT_DM
    await interaction.followup.send(reply, ephemeral=True)


async def _open_place(bot, survey: Survey, user, total: int):
    """(channel, "thread"|"dm", preferred place) where INTERVIEW_MODE says; the other place is the fallback.
    channel is None if neither works."""
    order = ["thread", "dm"] if bot.config.interview_mode == "thread" else ["dm", "thread"]
    for place in order:
        channel = await (_create_private_thread(bot, survey, user, total) if place == "thread"
                         else _open_dm(user, survey, total))
        if channel is not None:
            return channel, place, order[0]
        log.info("could not open %s for %s, trying the next option", place, user.id)
    log.warning("survey #%d: neither a private thread nor a DM works for user %s", survey.id, user.id)
    return None, None, order[0]


async def _survey_parent(bot, survey: Survey):
    """Channel to open private threads in: where the survey was published, else the /setup survey channel."""
    ids = [survey.public_channel_id]
    settings = await bot.db.get_guild_settings(survey.guild_id)
    if settings.get("survey_channel_id") not in ids:
        ids.append(settings.get("survey_channel_id"))
    for channel_id in filter(None, ids):
        try:
            channel = bot.get_channel(channel_id) or await bot.fetch_channel(channel_id)
        except discord.HTTPException as exc:  # the channel was deleted or the bot lost access
            log.warning("survey #%d: channel %s unusable for threads: %s", survey.id, channel_id, exc)
            continue
        perms = channel.permissions_for(channel.guild.me)
        if perms.create_private_threads and perms.send_messages_in_threads:
            return channel
        log.warning("survey #%d: no thread permissions in #%s (run /setup to repair)", survey.id, channel.name)
    return None


async def _open_dm(user, survey: Survey, total: int):
    """Returns the DM channel, or None if the user's DMs are closed."""
    try:
        channel = await user.create_dm()
        await channel.send(interview.onboarding_text(survey, total, in_thread=False))
        return channel
    except discord.HTTPException as exc:  # Forbidden (DMs closed) or any other API error
        log.info("DM to %s failed: %s", user.id, exc)
        return None


async def _create_private_thread(bot, survey: Survey, user, total: int):
    """Returns the new private thread, or None (and no leftover thread) on failure."""
    thread = None
    try:
        parent = await _survey_parent(bot, survey)
        if parent is None:
            return None
        thread = await parent.create_thread(name=texts.THREAD_NAME.format(title=survey.title)[:100],
                                            type=discord.ChannelType.private_thread, invitable=False)
        await thread.add_user(user)
        await thread.send(f"{user.mention}\n" + interview.onboarding_text(survey, total, in_thread=True))
        return thread
    except discord.HTTPException as exc:  # e.g. missing "Create Private Threads" permission
        log.warning("private thread for survey #%d failed (%s %s): %s", survey.id,
                    type(exc).__name__, getattr(exc, "code", ""), exc)
        if thread is not None:  # don't leave an empty orphan thread behind
            try:
                await thread.delete()
            except discord.HTTPException:
                pass
        return None


# ---------- Skip / Stop buttons ----------
async def handle_interview_button(interaction: discord.Interaction, action: str,
                                  session_id: int, question_id: int) -> None:
    db = interaction.client.db  # type: ignore[attr-defined]
    async with _session_locks[session_id]:
        session = await db.get_session_by_id(session_id)
        if session is None or session.user_id != interaction.user.id:
            await interaction.response.send_message(texts.NOT_YOUR_SESSION, ephemeral=True)
            return
        live = session.status == "in_progress" and session.current_question_id == question_id
        reopen = action == "undo" and session.status == "completed" and question_id == DONE_MESSAGE
        if not (live or reopen):
            await interaction.response.send_message(texts.STALE_BUTTON, ephemeral=True)
            return
        await interaction.response.edit_message(view=None)  # remove buttons from this question
        result = await interview.handle_button(db, session, action)
        progress = await interview.question_progress(db, session.survey_id)
        await send_turn(interaction.channel, session, result, progress)


# ---------- respondent messages ----------
def _audio_attachment(message: discord.Message) -> tuple[discord.Attachment, str] | None:
    """First audio attachment and its MIME type (Discord voice messages are .ogg attachments)."""
    for att in message.attachments:
        mime = audio.audio_mime(att.content_type, att.filename)
        if mime:
            return att, mime
    return None


class RespondentCog(commands.Cog):
    def __init__(self, bot: commands.Bot) -> None:
        self.bot = bot
        self.limiter = ratelimit.RateLimiter()  # protects the Gemini quota from message spam

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if should_ignore_author(message.author):
            return
        # Interviews live only in DMs and in our private threads.
        if message.guild is not None and not isinstance(message.channel, discord.Thread):
            return
        db = self.bot.db
        session = await db.get_active_session_in_channel(message.channel.id)
        if session is None or session.user_id != message.author.id:
            return  # not an interview channel, or someone else wrote in it

        voice = _audio_attachment(message)
        text = message.content.strip()
        if voice is None and not text:
            return

        async with _session_locks[session.id]:
            session = await db.get_session_by_id(session.id)  # fresh state after waiting for the lock
            if session.status != "in_progress":
                return
            needs_ai = voice is not None or brain.classify_command(text) is None  # commands are free
            if needs_ai:
                wait = self.limiter.wait_time(message.author.id)
                if wait > ratelimit.MAX_WAIT_S:  # real spam: ask to resend, nothing is saved
                    await message.channel.send(texts.SLOW_DOWN)
                    return
                if wait > 0:  # just fast typing: hold the message a little, don't lose it
                    log.info("session #%d: rate limit, waiting %.1fs", session.id, wait)
                    await asyncio.sleep(wait)
                self.limiter.record(message.author.id)
            async with message.channel.typing():  # "бот друкує…" while Gemini thinks
                if voice:
                    result = await self._handle_voice(session, *voice)
                else:
                    result = await interview.handle_text(db, self.bot.llm, session, text)
            progress = await interview.question_progress(db, session.survey_id)
            await send_turn(message.channel, session, result, progress)
        if result.admin_notes:
            await self._forward_notes(session, result.admin_notes)


    async def _forward_notes(self, session: Session, notes: list[tuple[int | None, str]]) -> None:
        """Respondents' questions -> #📥-запитання-респондентів right away (best effort).
        Anonymous surveys: no name. Without the channel the notes are only in /summary."""
        db = self.bot.db
        survey = await db.get_survey(session.survey_id)
        if survey is None:
            return
        channel_id = (await db.get_guild_settings(survey.guild_id)).get("questions_channel_id")
        channel = self.bot.get_channel(channel_id) if channel_id else None
        if channel is None:
            return
        order = {q.id: q.order_index for q in await db.get_questions(survey.id)}
        who = texts.NOTE_ANON if survey.is_anonymous else (session.display_name or texts.REPORT_UNKNOWN_NAME)
        for qid, note in notes:
            try:
                await channel.send(texts.NOTE_FORWARD.format(title=survey.title, n=order.get(qid, "—"),
                                                             note=note, who=who))
            except discord.HTTPException as exc:
                log.warning("could not forward note to %s: %s", channel_id, exc)
                return

    async def _handle_voice(self, session: Session, att: discord.Attachment, mime: str) -> TurnResult:
        if att.size > audio.MAX_AUDIO_BYTES:  # don't even download it
            return TurnResult(messages=[texts.VOICE_ERRORS["too_big"]])
        try:
            data = await att.read()  # kept in memory only, never written to disk
        except discord.HTTPException as exc:
            log.warning("could not download voice of session #%d: %s", session.id, exc)
            return TurnResult(messages=[texts.VOICE_ERRORS["failed"]])
        return await interview.handle_voice(self.bot.db, self.bot.llm, session, data, mime)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(RespondentCog(bot))
