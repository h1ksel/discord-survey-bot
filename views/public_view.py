"""Public survey post in the target channel + the persistent "Пройти опитування" button."""
from __future__ import annotations

import discord

import texts
from models import Survey

PUBLIC_COLOR = discord.Color.green()
CLOSED_COLOR = discord.Color.dark_grey()
MINUTES_PER_QUESTION = 1.5  # rough estimate shown to respondents


def build_public_embed(survey: Survey, question_count: int, interview_mode: str = "thread") -> discord.Embed:
    minutes = max(2, round(question_count * MINUTES_PER_QUESTION))
    embed = discord.Embed(
        title=texts.PUBLIC_TITLE.format(title=survey.title)[:256],
        description=texts.PUBLIC_DESCRIPTION.format(
            intro=survey.intro or texts.DEFAULT_INTRO, count=question_count,
            how=texts.PUBLIC_HOW_THREAD if interview_mode == "thread" else texts.PUBLIC_HOW_DM, minutes=minutes,
            anon_line=texts.ANON_LINE_YES if survey.is_anonymous else texts.ANON_LINE_NO),
        color=PUBLIC_COLOR,
    )
    embed.set_footer(text=texts.DRAFT_FOOTER.format(survey_id=survey.id))
    return embed


def build_closed_embed(survey: Survey) -> discord.Embed:
    embed = discord.Embed(title=texts.PUBLIC_CLOSED_TITLE.format(title=survey.title)[:256],
                          description=texts.PUBLIC_CLOSED_DESCRIPTION, color=CLOSED_COLOR)
    embed.set_footer(text=texts.DRAFT_FOOTER.format(survey_id=survey.id))
    return embed


def build_take_view(survey_ids: list[int], labels: list[str] | None = None) -> discord.ui.View:
    """One button per survey (public post has one; /participate may list several)."""
    view = discord.ui.View(timeout=None)
    for i, sid in enumerate(survey_ids):
        view.add_item(TakeSurveyButton(sid, labels[i] if labels else texts.BTN_TAKE))
    return view


class TakeSurveyButton(discord.ui.DynamicItem[discord.ui.Button], template=r"take:(?P<sid>\d+)"):
    def __init__(self, survey_id: int, label: str = texts.BTN_TAKE) -> None:
        self.survey_id = survey_id
        super().__init__(discord.ui.Button(label=label[:80], style=discord.ButtonStyle.success,
                                           custom_id=f"take:{survey_id}"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(int(match["sid"]), item.label or texts.BTN_TAKE)

    async def callback(self, interaction: discord.Interaction) -> None:
        """Respondents click this: no admin check; status is checked in interview.check_entry."""
        from cogs.respondent import start_interview_from_button  # avoid import cycle

        await start_interview_from_button(interaction, self.survey_id)
