"""Environment loading and global constants.

All settings come from `.env` (via python-dotenv). Nothing secret is hardcoded.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Dialogue limits
MAX_FOLLOWUPS = 2
MAX_REPHRASES = 2

INTERVIEW_MODES = frozenset({"thread", "dm"})

LOG_LEVELS = frozenset({"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"})


class ConfigError(Exception):
    """Raised when a required setting is missing or malformed."""


@dataclass(frozen=True)
class Config:
    discord_token: str
    admin_role_id: int | None
    admin_user_ids: frozenset[int]
    dev_guild_id: int | None  # sync slash commands instantly to one server
    gemini_api_key: str | None
    gemini_model: str
    gemini_fallback_model: str | None
    mock_llm: bool
    db_path: str
    log_level: str
    interview_mode: str = "thread"  # where interviews run first: private thread or DM
    open_access: bool = False  # OPEN_ACCESS=1: everyone has organizer rights (testing / demo only)


def _parse_int(name: str, raw: str | None) -> int | None:
    """Return None for empty values, int otherwise; fail loudly on garbage."""
    if raw is None or raw.strip() == "":
        return None
    try:
        return int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got: {raw!r}") from exc


def _parse_id_list(name: str, raw: str | None) -> frozenset[int]:
    """Parse '123, 456' into {123, 456}."""
    if not raw:
        return frozenset()
    ids = set()
    for part in raw.split(","):
        value = _parse_int(name, part)
        if value is not None:
            ids.add(value)
    return frozenset(ids)


def load_config(env: dict[str, str] | None = None) -> Config:
    """Build Config from the given mapping (tests) or from .env + os.environ."""
    if env is None:
        load_dotenv()
        env = dict(os.environ)

    token = (env.get("DISCORD_TOKEN") or "").strip()
    if not token:
        raise ConfigError("DISCORD_TOKEN is missing. Copy .env.example to .env and fill it in.")

    log_level = (env.get("LOG_LEVEL") or "INFO").strip().upper()
    if log_level not in LOG_LEVELS:
        raise ConfigError(f"LOG_LEVEL must be one of {sorted(LOG_LEVELS)}, got: {log_level!r}")

    interview_mode = (env.get("INTERVIEW_MODE") or "thread").strip().lower()
    if interview_mode not in INTERVIEW_MODES:
        raise ConfigError(f"INTERVIEW_MODE must be 'thread' or 'dm', got: {interview_mode!r}")

    return Config(
        discord_token=token,
        admin_role_id=_parse_int("ADMIN_ROLE_ID", env.get("ADMIN_ROLE_ID")),
        admin_user_ids=_parse_id_list("ADMIN_USER_IDS", env.get("ADMIN_USER_IDS")),
        dev_guild_id=_parse_int("DEV_GUILD_ID", env.get("DEV_GUILD_ID")),
        gemini_api_key=(env.get("GEMINI_API_KEY") or "").strip() or None,
        gemini_model=(env.get("GEMINI_MODEL") or "gemini-3.5-flash-lite").strip(),
        # A different model has its own capacity and free-tier quota; "-" disables the fallback.
        gemini_fallback_model=_fallback_model(env.get("GEMINI_FALLBACK_MODEL")),
        mock_llm=(env.get("MOCK_LLM") or "1").strip() == "1",
        db_path=resolve_db_path((env.get("DB_PATH") or "survey.db").strip()),
        log_level=log_level,
        interview_mode=interview_mode,
        open_access=(env.get("OPEN_ACCESS") or "0").strip() == "1",
    )


DEFAULT_FALLBACK_MODEL = "gemini-3.1-flash-lite"


def _fallback_model(raw: str | None) -> str | None:
    value = (raw or DEFAULT_FALLBACK_MODEL).strip()
    return None if value in ("-", "none", "") else value


PROJECT_DIR = Path(__file__).resolve().parent


def resolve_db_path(raw: str) -> str:
    """Relative paths are relative to the project folder, NOT to where the bot was started.

    Otherwise `python3 ~/…/main.py` from another folder silently opens a second, empty database.
    """
    if raw == ":memory:" or Path(raw).is_absolute():
        return raw
    return str(PROJECT_DIR / raw)

