"""Public survey post in the target channel + the persistent "Пройти опитування" button."""
from __future__ import annotations

import discord

import texts
from models import Survey

PUBLIC_COLOR = discord.Color.green()
CLOSED_COLOR = discord.Color.dark_grey()
MINUTES_PER_QUESTION = 1.5  # rough estimate shown to respondents


def build_public_embed(survey: Survey, question_count: int) -> discord.Embed:
    minutes = max(2, round(question_count * MINUTES_PER_QUESTION))
    embed = discord.Embed(
        title=texts.PUBLIC_TITLE.format(title=survey.title)[:256],
        description=texts.PUBLIC_DESCRIPTION.format(
            count=question_count, minutes=minutes,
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
        """Respondents may click this: no admin check. Status is checked in code."""
        survey = await interaction.client.db.get_survey(self.survey_id)  # type: ignore[attr-defined]
        if survey is None or survey.status == "draft":
            msg = texts.TAKE_NOT_ACTIVE
        elif survey.status == "closed":
            msg = texts.TAKE_CLOSED
        else:
            msg = texts.TAKE_COMING_SOON  # step 4: start/resume the interview here
        await interaction.response.send_message(msg, ephemeral=True)
