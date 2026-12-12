"""Skip / Stop / Undo buttons under each question.

custom_id = "iv:{action}:{session_id}:{question_id}". The question id lets us
ignore clicks on buttons under an OLD question (they would otherwise skip the
current one by mistake). question_id 0 = the «done» message (undo only).
"""
from __future__ import annotations

import discord

import texts


DONE_MESSAGE = 0  # question_id used for the undo button under «Це все!»

_LABELS = {"skip": texts.BTN_SKIP, "stop": texts.BTN_STOP, "undo": texts.BTN_UNDO}
_STYLES = {"skip": discord.ButtonStyle.secondary, "stop": discord.ButtonStyle.danger,
           "undo": discord.ButtonStyle.secondary}


def build_question_view(session_id: int, question_id: int, can_undo: bool = False) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(InterviewButton("skip", session_id, question_id))
    view.add_item(InterviewButton("stop", session_id, question_id))
    if can_undo:
        view.add_item(InterviewButton("undo", session_id, question_id))
    return view


def build_done_view(session_id: int) -> discord.ui.View:
    view = discord.ui.View(timeout=None)
    view.add_item(InterviewButton("undo", session_id, DONE_MESSAGE))
    return view


class InterviewButton(discord.ui.DynamicItem[discord.ui.Button],
                      template=r"iv:(?P<action>skip|stop|undo):(?P<sid>\d+):(?P<qid>\d+)"):
    def __init__(self, action: str, session_id: int, question_id: int) -> None:
        self.action, self.session_id, self.question_id = action, session_id, question_id
        super().__init__(discord.ui.Button(
            label=_LABELS[action], style=_STYLES[action],
            custom_id=f"iv:{action}:{session_id}:{question_id}"))

    @classmethod
    async def from_custom_id(cls, interaction, item, match):
        return cls(match["action"], int(match["sid"]), int(match["qid"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        from cogs.respondent import handle_interview_button  # avoid import cycle

        await handle_interview_button(interaction, self.action, self.session_id, self.question_id)
