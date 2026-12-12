"""Skip / Stop buttons under each question.

custom_id = "iv:{action}:{session_id}:{question_id}". The question id lets us
ignore clicks on buttons under an OLD question (they would otherwise skip the
current one by mistake).
"""
from __future__ import annotations

import discord

import texts


def build_question_view(session_id: int, question_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(InterviewButton("skip", session_id, question_id))
    view.add_item(InterviewButton("stop", session_id, question_id))
    return view


class InterviewButton(discord.ui.DynamicItem[discord.ui.Button],
                      template=r"iv:(?P<action>skip|stop):(?P<sid>\d+):(?P<qid>\d+)"):
    def __init__(self, action: str, session_id: int, question_id: int) -> None:
        self.action, self.session_id, self.question_id = action, session_id, question_id
        super().__init__(discord.ui.Button(
            label=texts.BTN_SKIP if action == "skip" else texts.BTN_STOP,
            style=discord.ButtonStyle.secondary if action == "skip" else discord.ButtonStyle.danger,
            custom_id=f"iv:{action}:{session_id}:{question_id}"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["action"], int(match["sid"]), int(match["qid"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        from cogs.respondent import handle_interview_button  # avoid import cycle

        await handle_interview_button(interaction, self.action, self.session_id, self.question_id)
