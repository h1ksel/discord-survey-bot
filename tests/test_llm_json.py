import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

import llm
from llm import GeminiLLM, merge_edit, parse_json_response, strip_code_fences
from mock_llm import MockLLM
from models import NewQuestion
from schemas import DraftEdit, SurveyDraft

GOOD_DRAFT = {
    "needs_clarification": False, "clarification_questions": [],
    "detected_audience": "студенти", "detected_decision_goal": "графік їдальні",
    "title": "Їдальня", "intro": "Хочемо скоротити чергу.", "cleanup_notes": [],
    "questions": [
        {"text": f"Питання {i}?", "goal": "g", "completion_criteria": "c", "q_type": "open"}
        for i in range(1, 6)
    ],
}


# ---------- parsing ----------
def test_strip_json_fence():
    assert strip_code_fences('```json\n{"a": 1}\n```') == '{"a": 1}'
    assert strip_code_fences('```\n{"a": 1}\n```') == '{"a": 1}'
    assert strip_code_fences('  {"a": 1} ') == '{"a": 1}'


def test_fenced_draft_parses():
    raw = "```json\n" + json.dumps(GOOD_DRAFT, ensure_ascii=False) + "\n```"
    assert parse_json_response(raw, SurveyDraft).title == "Їдальня"


def test_too_few_questions_is_invalid():
    bad = {**GOOD_DRAFT, "questions": GOOD_DRAFT["questions"][:2]}
    with pytest.raises(ValidationError):
        parse_json_response(json.dumps(bad), SurveyDraft)


def test_garbage_is_invalid():
    with pytest.raises(ValidationError):
        parse_json_response("Sure! Here is your survey:", SurveyDraft)


# ---------- retry & fallback (fake Gemini client, no network) ----------
class FakeModels:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = 0

    async def generate_content(self, **kwargs):
        self.calls += 1
        return SimpleNamespace(text=self.replies.pop(0))


def fake_gemini(replies) -> tuple[GeminiLLM, FakeModels]:
    g = GeminiLLM.__new__(GeminiLLM)  # skip real client creation
    models = FakeModels(replies)
    g._client = SimpleNamespace(aio=SimpleNamespace(models=models))
    g._model, g._fallback = "fake", None
    return g, models


async def test_retry_once_then_success():
    g, models = fake_gemini(["not json", json.dumps(GOOD_DRAFT)])
    draft = await g.generate_survey("material")
    assert draft is not None and models.calls == 2


async def test_two_failures_fall_back_to_none():
    g, models = fake_gemini(["not json", "{}", "never used"])
    assert await g.generate_survey("material") is None
    assert models.calls == llm.MAX_ATTEMPTS == 2


# ---------- edit preservation ----------
CURRENT = [NewQuestion(f"Оригінал {i}?", "g", "c", "open") for i in range(1, 5)]


def test_merge_edit_restores_untouched_questions():
    edit = DraftEdit(
        questions=[
            {"source_order_index": 1, "changed": False, "text": "ПЕРЕФРАЗОВАНО", "goal": "g",
             "completion_criteria": "c", "q_type": "open"},
            {"source_order_index": 2, "changed": True, "text": "Скільки хвилин?", "goal": "хвилини",
             "completion_criteria": "Є число", "q_type": "number"},
            {"source_order_index": 3, "changed": False, "text": "Оригінал 3?", "goal": "g",
             "completion_criteria": "c", "q_type": "open"},
            {"source_order_index": 4, "changed": False, "text": "Оригінал 4?", "goal": "g",
             "completion_criteria": "c", "q_type": "open"},
        ],
        change_summary=["Питання 2: тепер про хвилини"],
    )
    result = merge_edit(CURRENT, edit)
    assert result.questions[0].text == "Оригінал 1?"  # model's paraphrase ignored
    assert result.questions[1].text == "Скільки хвилин?"
    assert result.questions[1].q_type == "number"


# ---------- mock ----------
async def test_mock_asks_clarification_for_vague_material():
    draft = await MockLLM().generate_survey("черга")
    assert draft.needs_clarification and draft.clarification_questions


async def test_mock_generates_valid_draft():
    draft = await MockLLM().generate_survey("Студенти скаржаться на довгу чергу в їдальні на великій перерві")
    assert not draft.needs_clarification and 4 <= len(draft.questions) <= 7


async def test_mock_edits_only_target():
    result = await MockLLM().edit_survey_draft(CURRENT, "Друге питання конкретніше, хочу почути хвилини")
    assert result.questions[1].text != CURRENT[1].text
    assert [q.text for i, q in enumerate(result.questions) if i != 1] == \
           [q.text for i, q in enumerate(CURRENT) if i != 1]


# ---------- Gemini outages: retries, fallback model, honest failure ----------
class FailingModels:
    """Plays outcomes in order: an Exception is raised, a str is returned as response text."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.models_called = []

    async def generate_content(self, model, **kwargs):
        self.models_called.append(model)
        o = self.outcomes.pop(0)
        if isinstance(o, Exception):
            raise o
        return SimpleNamespace(text=o)


def _gemini_with(outcomes, monkeypatch, fallback="backup"):
    monkeypatch.setattr(llm, "SERVER_RETRY_DELAYS", (0, 0, 0))
    g = GeminiLLM.__new__(GeminiLLM)
    models = FailingModels(outcomes)
    g._client = SimpleNamespace(aio=SimpleNamespace(models=models))
    g._model, g._fallback = "main", fallback
    return g, models


def _err(code):
    from google.genai import errors
    cls = errors.ServerError if code >= 500 else errors.ClientError
    return cls(code, {"error": {"code": code, "message": "x", "status": "X"}})


async def test_503_retried_with_backoff_then_success(monkeypatch):
    g, m = _gemini_with([_err(503), _err(503), json.dumps(GOOD_DRAFT)], monkeypatch)
    assert await g.generate_survey("material") is not None
    assert m.models_called == ["main", "main", "main"]


async def test_503_four_times_switches_to_fallback_model(monkeypatch):
    g, m = _gemini_with([_err(503)] * 4 + [TimeoutError("slow"), json.dumps(GOOD_DRAFT)], monkeypatch)
    assert await g.generate_survey("material") is not None
    assert m.models_called == ["main"] * 4 + ["backup"] * 2


async def test_quota_or_missing_model_goes_straight_to_fallback(monkeypatch):
    g, m = _gemini_with([_err(429), json.dumps(GOOD_DRAFT)], monkeypatch)
    assert await g.generate_survey("material") is not None
    assert m.models_called == ["main", "backup"]
    g, m = _gemini_with([_err(404), json.dumps(GOOD_DRAFT)], monkeypatch)
    assert await g.generate_survey("material") is not None and m.models_called == ["main", "backup"]


async def test_everything_down_raises_unavailable(monkeypatch):
    g, m = _gemini_with([_err(503)] * 8, monkeypatch)
    with pytest.raises(llm.LLMUnavailable):
        await g.generate_survey("material")
    assert len(m.models_called) == 8
    g, _ = _gemini_with([_err(429), _err(429)], monkeypatch)
    with pytest.raises(llm.LLMRateLimited):
        await g.generate_survey("material")


async def test_bad_json_twice_is_none_not_unavailable(monkeypatch):
    g, m = _gemini_with(["not json", "{}"], monkeypatch)
    assert await g.generate_survey("material") is None and m.models_called == ["main", "main"]


async def test_no_fallback_configured(monkeypatch):
    g, m = _gemini_with([_err(503)] * 4, monkeypatch, fallback=None)
    with pytest.raises(llm.LLMUnavailable):
        await g.generate_survey("material")
    assert m.models_called == ["main"] * 4


def test_fallback_model_config():
    from config import DEFAULT_FALLBACK_MODEL, load_config
    assert load_config({"DISCORD_TOKEN": "x"}).gemini_fallback_model == DEFAULT_FALLBACK_MODEL
    assert load_config({"DISCORD_TOKEN": "x", "GEMINI_FALLBACK_MODEL": "-"}).gemini_fallback_model is None
