"""28 tricky Ukrainian replies (tests/cases_uk.json) through the real brain.

Offline:  pytest tests/test_cases.py                (MockLLM, zero quota)
Live:     MOCK_LLM=0 pytest -m live tests/test_cases.py -s   (Gemini, ~26 calls, ~2.5 min: throttled to the free-tier 15 req/min)
"""
import asyncio
import json
import os
import time
from pathlib import Path

import pytest
from dotenv import load_dotenv

import brain
import texts
from mock_llm import MockLLM
from models import Answer, Question, Session

DATA = json.loads((Path(__file__).parent / "cases_uk.json").read_text(encoding="utf-8"))
QUESTIONS = [Question(q["id"], 1, q["id"], q["text"], q["goal"], q["criteria"], q["q_type"], 2)
             for q in DATA["questions"]]
CASES = DATA["cases"]


def build_state(case):
    answers = []
    for q in QUESTIONS:
        saved = case.get("saved", {}).get(str(q.id))
        status, text, follow = (saved + [0])[:3] if saved else ("unanswered", None, 0)
        answers.append(Answer(q.id, 1, q.id, text, status, follow, 0, None, ""))
    clash = json.dumps(case["pending_clash"], ensure_ascii=False) if case.get("pending_clash") else None
    session = Session(1, 1, 42, "u", 5, "thread", "in_progress", case["current"],
                      case.get("rephrase_count", 0), clash, "", "")
    return session, answers


def classify(result, case) -> str:
    """Turn a TurnResult into one of the expected action labels."""
    cur = case["current"]
    upd = {u.question_id: u.changes for u in result.answer_updates}
    su = result.session_updates
    if su.get("status") == "stopped":
        return "stop"
    if case.get("pending_clash") and "pending_clash_json" in su and su["pending_clash_json"] is None:
        return "clash_resolved"
    if su.get("pending_clash_json"):
        return "contradiction"
    if texts.REPHRASE_LIMIT_SKIPPED in result.messages:
        return "rephrase_limit"
    if "rephrase_count" in su and su["rephrase_count"] > case.get("rephrase_count", 0):
        return "clarification"
    if upd.get(cur, {}).get("status") == "skipped":
        return "skip"
    if "followup_count" in upd.get(cur, {}):
        return "followup"
    if texts.PARTIAL_MOVE_ON in result.messages:
        return "move_on"
    if upd.get(cur, {}).get("status") == "full":
        return "complete"
    return f"unknown: {result}"


async def run_case(case, llm):
    session, answers = build_state(case)
    result = await brain.process_user_turn(None, QUESTIONS, session, answers, case["message"], llm)
    assert classify(result, case) == case["expect"], f"{case['id']}: {result}"
    if case["expect"] == "clarification":  # Scenario 2: nothing saved as an answer
        assert result.answer_updates == []
    for qid in case.get("slots", []):
        slot = next(u.changes for u in result.answer_updates if u.question_id == qid)
        assert slot["status"] == "full" and slot["source"] == "slot_fill"
    if case.get("no_clash"):
        assert not result.session_updates.get("pending_clash_json")
    if case["expect"] == "contradiction":  # both full phrases are quoted to the respondent
        clash = result.session_updates["pending_clash_json"]
        assert clash["old_phrase"] in result.messages[-1] and clash["new_phrase"] in result.messages[-1]
    return result


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
async def test_case_mock(case):
    await run_case(case, MockLLM())


load_dotenv()

LIVE_GAP_S = 4.5      # free tier: 15 requests/min -> keep calls >= 4 s apart
RATE_RETRY_WAIT_S = 30


class ThrottledLLM:
    """Test-only wrapper: spaces out live calls and retries once on 429."""

    _last_call = 0.0

    def __init__(self, inner):
        self.inner = inner

    async def analyze_reply(self, *args, **kwargs):
        from llm import LLMRateLimited

        wait = ThrottledLLM._last_call + LIVE_GAP_S - time.monotonic()
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            return await self.inner.analyze_reply(*args, **kwargs)
        except LLMRateLimited:
            await asyncio.sleep(RATE_RETRY_WAIT_S)
            return await self.inner.analyze_reply(*args, **kwargs)
        finally:
            ThrottledLLM._last_call = time.monotonic()


@pytest.mark.live
@pytest.mark.skipif(os.getenv("MOCK_LLM", "1") != "0" or not os.getenv("GEMINI_API_KEY"),
                    reason="live test: set MOCK_LLM=0 and GEMINI_API_KEY")
@pytest.mark.parametrize("case", [c for c in CASES if not c["id"].startswith("fast_")],
                         ids=[c["id"] for c in CASES if not c["id"].startswith("fast_")])
async def test_case_live(case):
    from llm import GeminiLLM

    llm = ThrottledLLM(GeminiLLM(os.environ["GEMINI_API_KEY"],
                                 os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")))
    result = await run_case(case, llm)
    print(f"\n[{case['id']}] {case['message']!r} -> {result.messages}")
