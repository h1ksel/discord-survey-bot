"""SQLite persistence (aiosqlite).

One file DB, survives restarts. All functions are async and return dataclasses
from models.py. No Discord imports here.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

import aiosqlite

from models import Answer, NewQuestion, Question, Session, Survey

# `IF NOT EXISTS` makes init idempotent: safe to run on every start.
SCHEMA = """
CREATE TABLE IF NOT EXISTS surveys (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    title              TEXT    NOT NULL,
    raw_material       TEXT    NOT NULL,
    audience           TEXT,
    decision_goal      TEXT,
    intro              TEXT,
    is_anonymous       INTEGER NOT NULL DEFAULT 1 CHECK (is_anonymous IN (0, 1)),
    status             TEXT    NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'active', 'closed')),
    version            INTEGER NOT NULL DEFAULT 1,
    created_by         INTEGER NOT NULL,
    guild_id           INTEGER NOT NULL,
    admin_channel_id   INTEGER,
    draft_message_id   INTEGER,
    public_channel_id  INTEGER,
    public_message_id  INTEGER,
    created_at         TEXT    NOT NULL DEFAULT (datetime('now')),
    closed_at          TEXT
);

CREATE TABLE IF NOT EXISTS questions (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    survey_id            INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
    order_index          INTEGER NOT NULL,
    text                 TEXT    NOT NULL,
    goal                 TEXT    NOT NULL,
    completion_criteria  TEXT    NOT NULL,
    q_type               TEXT    NOT NULL CHECK (q_type IN ('open', 'number', 'scale', 'yes_no')),
    max_followups        INTEGER NOT NULL DEFAULT 2,
    UNIQUE (survey_id, order_index)
);

CREATE TABLE IF NOT EXISTS survey_versions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    survey_id         INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
    version           INTEGER NOT NULL,
    questions_json    TEXT    NOT NULL,
    change_summary    TEXT,
    admin_instruction TEXT,
    created_at        TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (survey_id, version)
);

CREATE TABLE IF NOT EXISTS admin_pending (
    user_id      INTEGER NOT NULL,
    channel_id   INTEGER NOT NULL,
    kind         TEXT    NOT NULL CHECK (kind IN ('material', 'clarify', 'edit')),
    survey_id    INTEGER REFERENCES surveys(id) ON DELETE CASCADE,
    payload_json TEXT,
    expires_at   TEXT    NOT NULL,
    PRIMARY KEY (user_id, channel_id)
);

CREATE TABLE IF NOT EXISTS sessions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    survey_id           INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
    user_id             INTEGER NOT NULL,
    username            TEXT,
    channel_id          INTEGER NOT NULL,
    channel_type        TEXT    NOT NULL CHECK (channel_type IN ('dm', 'thread')),
    status              TEXT    NOT NULL DEFAULT 'in_progress'
                                CHECK (status IN ('in_progress', 'completed', 'stopped')),
    current_question_id INTEGER REFERENCES questions(id),
    rephrase_count      INTEGER NOT NULL DEFAULT 0,
    pending_clash_json  TEXT,
    created_at          TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at          TEXT    NOT NULL DEFAULT (datetime('now')),
    undo_json           TEXT,
    full_name           TEXT,
    UNIQUE (survey_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_sessions_channel ON sessions(channel_id, status);

CREATE TABLE IF NOT EXISTS answers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    question_id     INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    answer_text     TEXT,
    status          TEXT    NOT NULL DEFAULT 'unanswered'
                            CHECK (status IN ('unanswered', 'partial', 'full', 'skipped', 'clash')),
    followup_count  INTEGER NOT NULL DEFAULT 0,
    clash_count     INTEGER NOT NULL DEFAULT 0,
    source          TEXT,
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (session_id, question_id)
);

CREATE TABLE IF NOT EXISTS messages_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role        TEXT    NOT NULL CHECK (role IN ('user', 'bot')),
    via         TEXT    NOT NULL CHECK (via IN ('text', 'voice')),
    content     TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id            INTEGER PRIMARY KEY,
    organizer_role_id   INTEGER,
    survey_channel_id   INTEGER,
    admin_channel_id    INTEGER,
    results_channel_id  INTEGER,
    reports_channel_id  INTEGER,
    questions_channel_id INTEGER,
    updated_at          TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS respondent_notes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    question_id  INTEGER REFERENCES questions(id),
    note         TEXT    NOT NULL,
    created_at   TEXT    NOT NULL DEFAULT (datetime('now'))
);
"""

# Columns a caller may change via update_* helpers (guards against SQL injection
# through column names, since names can't be passed as ? parameters).
_SURVEY_UPDATABLE = {
    "title", "raw_material", "intro", "audience", "decision_goal", "is_anonymous", "status", "version",
    "admin_channel_id", "draft_message_id", "public_channel_id", "public_message_id", "closed_at",
}
_SESSION_UPDATABLE = {
    "status", "current_question_id", "rephrase_count", "pending_clash_json", "channel_id", "channel_type",
    "undo_json", "full_name",
}
_GUILD_SETTINGS = {"organizer_role_id", "survey_channel_id", "admin_channel_id", "results_channel_id",
                   "reports_channel_id", "questions_channel_id"}
_ANSWER_UPDATABLE = {"answer_text", "status", "followup_count", "clash_count", "source"}


class Database:
    """Thin async wrapper around one aiosqlite connection."""

    def __init__(self, conn: aiosqlite.Connection) -> None:
        self.conn = conn

    # ---------- lifecycle ----------
    @classmethod
    async def open(cls, path: str) -> "Database":
        conn = await aiosqlite.connect(path)
        conn.row_factory = aiosqlite.Row  # access columns by name
        await conn.execute("PRAGMA foreign_keys = ON")
        if path != ":memory:":
            await conn.execute("PRAGMA journal_mode = WAL")  # safer concurrent reads
        await conn.executescript(SCHEMA)
        await cls._migrate(conn)
        await conn.commit()
        return cls(conn)

    @staticmethod
    async def _migrate(conn: aiosqlite.Connection) -> None:
        """Add columns introduced after the first release to existing DB files."""
        async with conn.execute("PRAGMA table_info(surveys)") as cur:
            columns = {row["name"] for row in await cur.fetchall()}
        if "intro" not in columns:
            await conn.execute("ALTER TABLE surveys ADD COLUMN intro TEXT")
        async with conn.execute("PRAGMA table_info(sessions)") as cur:
            columns = {row["name"] for row in await cur.fetchall()}
        if "undo_json" not in columns:
            await conn.execute("ALTER TABLE sessions ADD COLUMN undo_json TEXT")
        if "full_name" not in columns:
            await conn.execute("ALTER TABLE sessions ADD COLUMN full_name TEXT")
        async with conn.execute("PRAGMA table_info(guild_settings)") as cur:
            columns = {row["name"] for row in await cur.fetchall()}
        for col in ("results_channel_id", "reports_channel_id", "questions_channel_id"):
            if col not in columns:
                await conn.execute(f"ALTER TABLE guild_settings ADD COLUMN {col} INTEGER")

    async def close(self) -> None:
        await self.conn.close()

    # ---------- helpers ----------
    async def _fetchone(self, sql: str, params: Iterable[Any] = ()) -> aiosqlite.Row | None:
        async with self.conn.execute(sql, tuple(params)) as cur:
            return await cur.fetchone()

    async def _fetchall(self, sql: str, params: Iterable[Any] = ()) -> list[aiosqlite.Row]:
        async with self.conn.execute(sql, tuple(params)) as cur:
            return list(await cur.fetchall())

    async def _update(self, table: str, allowed: set[str], row_id: int, changes: dict[str, Any],
                      touch: bool) -> None:
        bad = set(changes) - allowed
        if bad:
            raise ValueError(f"Cannot update {table} columns: {sorted(bad)}")
        if not changes:
            return
        sets = [f"{col} = ?" for col in changes]
        if touch:
            sets.append("updated_at = datetime('now')")
        await self.conn.execute(
            f"UPDATE {table} SET {', '.join(sets)} WHERE id = ?", (*changes.values(), row_id)
        )
        await self.conn.commit()

    # ---------- surveys ----------
    async def create_survey(self, *, title: str, raw_material: str, created_by: int, guild_id: int,
                            is_anonymous: bool = True, audience: str | None = None,
                            decision_goal: str | None = None,
                            admin_channel_id: int | None = None,
                            public_channel_id: int | None = None) -> Survey:
        cur = await self.conn.execute(
            """INSERT INTO surveys (title, raw_material, audience, decision_goal, is_anonymous,
                                    created_by, guild_id, admin_channel_id, public_channel_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (title, raw_material, audience, decision_goal, int(is_anonymous),
             created_by, guild_id, admin_channel_id, public_channel_id),
        )
        await self.conn.commit()
        return await self.get_survey(cur.lastrowid)  # type: ignore[return-value]

    async def get_survey(self, survey_id: int) -> Survey | None:
        row = await self._fetchone("SELECT * FROM surveys WHERE id = ?", (survey_id,))
        return Survey.from_row(row) if row else None

    async def list_surveys(self, guild_id: int, status: str | None = None) -> list[Survey]:
        if status:
            rows = await self._fetchall(
                "SELECT * FROM surveys WHERE guild_id = ? AND status = ? ORDER BY id", (guild_id, status))
        else:
            rows = await self._fetchall("SELECT * FROM surveys WHERE guild_id = ? ORDER BY id", (guild_id,))
        return [Survey.from_row(r) for r in rows]

    async def update_survey(self, survey_id: int, **changes: Any) -> None:
        await self._update("surveys", _SURVEY_UPDATABLE, survey_id, changes, touch=False)

    async def close_survey(self, survey_id: int) -> None:
        await self.conn.execute(
            "UPDATE surveys SET status = 'closed', closed_at = datetime('now') WHERE id = ?", (survey_id,))
        await self.conn.commit()

    # ---------- questions ----------
    async def replace_questions(self, survey_id: int, questions: list[NewQuestion]) -> list[Question]:
        """Overwrite a draft's question list (order_index = position, 1..N).

        sqlite opens an implicit transaction on the first write, so DELETE + INSERTs
        are committed together or rolled back together.
        """
        try:
            await self.conn.execute("DELETE FROM questions WHERE survey_id = ?", (survey_id,))
            await self.conn.executemany(
                """INSERT INTO questions (survey_id, order_index, text, goal, completion_criteria,
                                          q_type, max_followups)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [(survey_id, i, q.text, q.goal, q.completion_criteria, q.q_type, q.max_followups)
                 for i, q in enumerate(questions, start=1)],
            )
            await self.conn.commit()
        except Exception:
            await self.conn.rollback()
            raise
        return await self.get_questions(survey_id)

    async def get_questions(self, survey_id: int) -> list[Question]:
        rows = await self._fetchall(
            "SELECT * FROM questions WHERE survey_id = ? ORDER BY order_index", (survey_id,))
        return [Question.from_row(r) for r in rows]

    # ---------- versions ----------
    async def save_version(self, survey_id: int, version: int, questions: list[Question] | list[NewQuestion],
                           change_summary: str | None = None, admin_instruction: str | None = None) -> None:
        snapshot = json.dumps(
            [{"text": q.text, "goal": q.goal, "completion_criteria": q.completion_criteria,
              "q_type": q.q_type} for q in questions],
            ensure_ascii=False,  # keep Ukrainian readable in the DB
        )
        await self.conn.execute(
            """INSERT INTO survey_versions (survey_id, version, questions_json, change_summary,
                                            admin_instruction) VALUES (?, ?, ?, ?, ?)""",
            (survey_id, version, snapshot, change_summary, admin_instruction),
        )
        await self.conn.commit()

    # ---------- sessions ----------
    async def create_session(self, *, survey_id: int, user_id: int, username: str | None,
                             channel_id: int, channel_type: str) -> Session:
        """Create a session and an 'unanswered' answer row per question.

        Raises sqlite3.IntegrityError if (survey_id, user_id) already exists:
        callers should look up with get_session() first.
        """
        try:
            cur = await self.conn.execute(
                """INSERT INTO sessions (survey_id, user_id, username, channel_id, channel_type)
                   VALUES (?, ?, ?, ?, ?)""",
                (survey_id, user_id, username, channel_id, channel_type),
            )
            session_id = cur.lastrowid
            await self.conn.execute(
                """INSERT INTO answers (session_id, question_id)
                   SELECT ?, id FROM questions WHERE survey_id = ?""",
                (session_id, survey_id),
            )
            await self.conn.commit()
        except Exception:
            await self.conn.rollback()  # never leave a half-created session behind
            raise
        return await self.get_session_by_id(session_id)  # type: ignore[arg-type,return-value]

    async def get_session(self, survey_id: int, user_id: int) -> Session | None:
        row = await self._fetchone(
            "SELECT * FROM sessions WHERE survey_id = ? AND user_id = ?", (survey_id, user_id))
        return Session.from_row(row) if row else None

    async def get_session_by_id(self, session_id: int) -> Session | None:
        row = await self._fetchone("SELECT * FROM sessions WHERE id = ?", (session_id,))
        return Session.from_row(row) if row else None

    async def get_active_session_in_channel(self, channel_id: int) -> Session | None:
        """The one in-progress interview in a DM/thread (we allow only one per DM)."""
        row = await self._fetchone(
            "SELECT * FROM sessions WHERE channel_id = ? AND status = 'in_progress' "
            "ORDER BY updated_at DESC LIMIT 1", (channel_id,))
        return Session.from_row(row) if row else None

    async def get_user_active_dm_session(self, user_id: int) -> Session | None:
        """An in-progress DM interview of this user in any survey (one at a time in DM)."""
        row = await self._fetchone(
            "SELECT * FROM sessions WHERE user_id = ? AND status = 'in_progress' AND channel_type = 'dm' "
            "ORDER BY updated_at DESC LIMIT 1", (user_id,))
        return Session.from_row(row) if row else None

    async def delete_session(self, session_id: int) -> None:
        """Remove a session with its answers/log/notes (ON DELETE CASCADE)."""
        await self.conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        await self.conn.commit()

    async def list_sessions(self, survey_id: int) -> list[Session]:
        rows = await self._fetchall("SELECT * FROM sessions WHERE survey_id = ? ORDER BY id", (survey_id,))
        return [Session.from_row(r) for r in rows]

    async def update_session(self, session_id: int, **changes: Any) -> None:
        for col in ("pending_clash_json", "undo_json"):
            if isinstance(changes.get(col), dict):
                changes[col] = json.dumps(changes[col], ensure_ascii=False)
        await self._update("sessions", _SESSION_UPDATABLE, session_id, changes, touch=True)

    # ---------- answers ----------
    async def get_answers(self, session_id: int) -> list[Answer]:
        rows = await self._fetchall(
            """SELECT a.* FROM answers a JOIN questions q ON q.id = a.question_id
               WHERE a.session_id = ? ORDER BY q.order_index""", (session_id,))
        return [Answer.from_row(r) for r in rows]

    async def update_answer(self, session_id: int, question_id: int, **changes: Any) -> None:
        bad = set(changes) - _ANSWER_UPDATABLE
        if bad:
            raise ValueError(f"Cannot update answers columns: {sorted(bad)}")
        if not changes:
            return
        sets = ", ".join(f"{col} = ?" for col in changes)
        await self.conn.execute(
            f"UPDATE answers SET {sets}, updated_at = datetime('now') "
            "WHERE session_id = ? AND question_id = ?",
            (*changes.values(), session_id, question_id),
        )
        await self.conn.commit()

    # ---------- log & notes ----------
    async def log_message(self, session_id: int, role: str, via: str, content: str) -> None:
        await self.conn.execute(
            "INSERT INTO messages_log (session_id, role, via, content) VALUES (?, ?, ?, ?)",
            (session_id, role, via, content))
        await self.conn.commit()

    async def get_survey_answers(self, survey_id: int) -> list[Answer]:
        """All answers of all sessions of one survey (for reports and export)."""
        rows = await self._fetchall(
            """SELECT a.* FROM answers a JOIN sessions s ON s.id = a.session_id
               JOIN questions q ON q.id = a.question_id
               WHERE s.survey_id = ? ORDER BY a.session_id, q.order_index""", (survey_id,))
        return [Answer.from_row(r) for r in rows]

    async def get_notes(self, survey_id: int) -> list[tuple[int, int | None, str]]:
        """(session_id, question_id, note) left by respondents: questions to the organisers."""
        rows = await self._fetchall(
            """SELECT n.session_id, n.question_id, n.note FROM respondent_notes n
               JOIN sessions s ON s.id = n.session_id WHERE s.survey_id = ? ORDER BY n.id""", (survey_id,))
        return [(r["session_id"], r["question_id"], r["note"]) for r in rows]

    # ---------- guild settings (/setup) ----------
    async def save_guild_settings(self, guild_id: int, **values: int | None) -> None:
        """Upsert: organizer_role_id and the channel ids created by /setup."""
        bad = set(values) - _GUILD_SETTINGS
        if bad:
            raise ValueError(f"Unknown guild settings: {sorted(bad)}")
        cols = ["guild_id", *values]
        updates = ", ".join(f"{c} = excluded.{c}" for c in values)
        await self.conn.execute(
            f"""INSERT INTO guild_settings ({', '.join(cols)}) VALUES ({', '.join('?' for _ in cols)})
                ON CONFLICT(guild_id) DO UPDATE SET {updates}, updated_at = datetime('now')""",
            (guild_id, *values.values()))
        await self.conn.commit()

    async def get_guild_settings(self, guild_id: int) -> dict:
        """All /setup settings of a guild ({} if /setup was never run)."""
        row = await self._fetchone("SELECT * FROM guild_settings WHERE guild_id = ?", (guild_id,))
        return dict(row) if row else {}

    async def organizer_roles(self) -> dict[int, int]:
        """guild_id -> organizer role id, for the in-memory admin check."""
        rows = await self._fetchall(
            "SELECT guild_id, organizer_role_id FROM guild_settings WHERE organizer_role_id IS NOT NULL")
        return {r["guild_id"]: r["organizer_role_id"] for r in rows}

    async def add_note(self, session_id: int, question_id: int | None, note: str) -> None:
        await self.conn.execute(
            "INSERT INTO respondent_notes (session_id, question_id, note) VALUES (?, ?, ?)",
            (session_id, question_id, note))
        await self.conn.commit()
