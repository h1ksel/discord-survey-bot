# Шаг 1. Архитектура AI-бота опросов (Discord + Gemini)

> Історичний документ: початковий дизайн (крок 1). Актуальний опис — у [README.md](../README.md).

Документ для согласования. Код реализации ещё не пишется, ниже только структура, схема БД и контракты с Gemini.

---

## 1. Структура проекта

```
survey-bot/
├── README.md                 # укр./двуязычный: команды, интенты, запуск, как «мозг» решает 4 кейса
├── requirements.txt          # discord.py>=2.4, google-genai, pydantic>=2, aiosqlite, python-dotenv, pytest, pytest-asyncio
├── .env.example              # DISCORD_TOKEN=, GEMINI_API_KEY=, GEMINI_MODEL=gemini-3.5-flash-lite, ADMIN_ROLE_ID=, ADMIN_USER_IDS=, MOCK_LLM=0, DB_PATH=survey.db, LOG_LEVEL=INFO
├── .gitignore                # .env, *.db, *.db-wal, *.db-shm, __pycache__/, tmp_audio/, .pytest_cache/
├── main.py                   # точка входа: load config -> init db -> run bot
│
├── config.py                 # env + константы (MAX_FOLLOWUPS=2, MAX_REPHRASES=2, лимиты Discord, MAP_REDUCE_THRESHOLD)
├── db.py                     # aiosqlite: подключение, init_schema(), типизированный CRUD
├── models.py                 # dataclass-ы строк БД (Survey, Question, Session, Answer) — то, с чем работает brain
├── schemas.py                # Pydantic-схемы ответов Gemini (раздел 3)
├── prompts.py                # системные промпты (англ. инструкции, вывод строго на украинском)
├── llm.py                    # GeminiClient: 5 методов + JSON-устойчивость + логирование решений
├── mock_llm.py               # MockLLM с тем же интерфейсом: детерминированные ответы по ключевым словам (0 квоты)
├── brain.py                  # чистая state machine: process_user_turn(...) -> TurnResult (без Discord)
├── texts.py                  # ВСЕ украинские строки UI в одном месте (шаблоны с .format)
├── summary.py                # подсчёт статистики в Python, анонимизация, map-reduce, проверка цитат
├── export.py                 # CSV utf-8-sig
├── audio.py                  # скачивание вложения, ffmpeg-fallback, удаление temp-файлов
├── permissions.py            # is_admin(interaction|member) — единая проверка для команд, кнопок, модалок
│
├── bot.py                    # SurveyBot(commands.Bot): интенты, setup_hook, регистрация persistent views
├── cogs/
│   ├── admin.py              # /ping /survey /summary /export /close /surveys(список черновиков)
│   └── respondent.py         # /participate, on_message (DM + приватные треды), голос -> STT -> brain
├── views/
│   ├── draft_view.py         # Узгодити / Змінити / Переробити (persistent, custom_id=draft:{action}:{survey_id})
│   ├── public_view.py        # Пройти опитування (persistent, custom_id=take:{survey_id})
│   ├── interview_view.py     # Пропустити / Стоп под каждым вопросом (custom_id=iv:{action}:{session_id})
│   └── modals.py             # SurveyMaterialModal, EditDraftModal, ClarifyMaterialModal
│
└── tests/
    ├── conftest.py           # in-memory БД, фикстура опроса «черга в їдальні»
    ├── cases_uk.json         # 20–30 хитрых украинских ответов + ожидаемые действия
    ├── test_brain.py         # 4 кейса, ложные противоречия, слова-паразиты, капы, рестарт
    ├── test_llm_json.py      # снятие ```json, ретрай, fallback "uncertain"
    └── test_summary.py       # анонимизация, проверка цитат, CSV
```

Почему так: `brain.py`, `summary.py`, `schemas.py`, `db.py` не импортируют `discord` вообще. Тесты гоняют их с `MockLLM` или живым Gemini (`MOCK_LLM=0 pytest -m live`).

Как ходит один ход респондента:

```
on_message (cogs/respondent.py)
  ├─ голос? -> audio.py -> llm.transcribe_audio -> «Я почув: …»
  ├─ fast path: «стоп» / «пропустити» -> brain без LLM
  └─ brain.process_user_turn(survey, questions, session, answers, text, llm)
        ├─ 1 вызов llm.analyze_reply  (не больше одного на сообщение)
        ├─ детерминированные правила Python (раздел 4)
        └─ TurnResult{reply_text, answer_updates, session_updates, log_events}
  -> db: применить изменения одной транзакцией -> отправить reply_text + кнопки
```

---

## 2. Схема SQLite

```sql
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE surveys (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    title              TEXT    NOT NULL,
    raw_material       TEXT    NOT NULL,
    audience           TEXT,
    decision_goal      TEXT,
    is_anonymous       INTEGER NOT NULL DEFAULT 1 CHECK (is_anonymous IN (0,1)),
    status             TEXT    NOT NULL DEFAULT 'draft' CHECK (status IN ('draft','active','closed')),
    version            INTEGER NOT NULL DEFAULT 1,
    created_by         INTEGER NOT NULL,          -- Discord user id
    guild_id           INTEGER NOT NULL,
    admin_channel_id   INTEGER,                   -- где живёт черновик (доп. поле)
    draft_message_id   INTEGER,                   -- сообщение с кнопками черновика (доп. поле)
    public_channel_id  INTEGER,
    public_message_id  INTEGER,
    created_at         TEXT    NOT NULL DEFAULT (datetime('now')),
    closed_at          TEXT
);

CREATE TABLE questions (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    survey_id            INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
    order_index          INTEGER NOT NULL,
    text                 TEXT    NOT NULL,
    goal                 TEXT    NOT NULL,
    completion_criteria  TEXT    NOT NULL,
    q_type               TEXT    NOT NULL CHECK (q_type IN ('open','number','scale','yes_no')),
    max_followups        INTEGER NOT NULL DEFAULT 2,
    UNIQUE (survey_id, order_index)
);

-- Доп. таблица: история версий черновика (v1 -> v2 -> …), чтобы показать «что изменилось» и откатиться
CREATE TABLE survey_versions (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    survey_id        INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
    version          INTEGER NOT NULL,
    questions_json   TEXT    NOT NULL,     -- снимок списка вопросов
    change_summary   TEXT,                 -- укр. текст «що змінилось»
    admin_instruction TEXT,                -- что просил админ (для Змінити)
    created_at       TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (survey_id, version)
);

-- Доп. таблица: админ в процессе ввода (ждём голос/текст с материалом, правкой или уточнением).
-- Нужна, чтобы голосовое сообщение админа в канале понять как «ответ на шаг мастера» и пережить рестарт.
CREATE TABLE admin_pending (
    user_id      INTEGER NOT NULL,
    channel_id   INTEGER NOT NULL,
    kind         TEXT    NOT NULL CHECK (kind IN ('material','clarify','edit')),
    survey_id    INTEGER REFERENCES surveys(id) ON DELETE CASCADE,  -- NULL для нового материала
    payload_json TEXT,                     -- is_anonymous, public_channel_id, вопросы уточнения
    expires_at   TEXT    NOT NULL,
    PRIMARY KEY (user_id, channel_id)
);

CREATE TABLE sessions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    survey_id           INTEGER NOT NULL REFERENCES surveys(id) ON DELETE CASCADE,
    user_id             INTEGER NOT NULL,
    username            TEXT,              -- не уходит в LLM/экспорт, если опрос анонимный
    channel_id          INTEGER NOT NULL,
    channel_type        TEXT    NOT NULL CHECK (channel_type IN ('dm','thread')),
    status              TEXT    NOT NULL DEFAULT 'in_progress'
                                CHECK (status IN ('in_progress','completed','stopped')),
    current_question_id INTEGER REFERENCES questions(id),
    rephrase_count      INTEGER NOT NULL DEFAULT 0,
    pending_clash_json  TEXT,              -- {conflicting_question_id, current_question_id, old_phrase, new_phrase}
    created_at          TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at          TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (survey_id, user_id)
);
CREATE INDEX idx_sessions_channel ON sessions(channel_id, status);

CREATE TABLE answers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    question_id     INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    answer_text     TEXT,
    status          TEXT    NOT NULL DEFAULT 'unanswered'
                            CHECK (status IN ('unanswered','partial','full','skipped','clash')),
    followup_count  INTEGER NOT NULL DEFAULT 0,
    clash_count     INTEGER NOT NULL DEFAULT 0,   -- доп.: для точной статистики противоречий в /summary
    source          TEXT,                         -- доп.: 'direct' | 'slot_fill' (ответ «заодно»)
    updated_at      TEXT    NOT NULL DEFAULT (datetime('now')),
    UNIQUE (session_id, question_id)
);

CREATE TABLE messages_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role        TEXT    NOT NULL CHECK (role IN ('user','bot')),
    via         TEXT    NOT NULL CHECK (via IN ('text','voice')),
    content     TEXT    NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
);

-- Доп.: вопросы респондентов, на которые бот не знает ответа (admin_note из Сценария 2).
-- Идут в /summary как «невирішені питання» — так требует раздел 8 ТЗ.
CREATE TABLE respondent_notes (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id   INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    question_id  INTEGER REFERENCES questions(id),
    note         TEXT    NOT NULL,
    created_at   TEXT    NOT NULL DEFAULT (datetime('now'))
);
```

Ключевые моменты:
- При старте сессии сразу создаются строки `answers` со статусом `unanswered` для всех вопросов. Тогда «следующий вопрос» = первый по `order_index` со статусом `unanswered` (или `partial` с `followup_count < max_followups`, если мы к нему вернёмся — см. вопрос 4 ниже).
- Все изменения одного хода пишутся в одной транзакции, поэтому рестарт посреди хода не ломает состояние.
- Черновик редактируется только пока `status='draft'`. После `Узгодити` вопросы заморожены, иначе ответы разъедутся с вопросами.

---

## 3. Pydantic-схемы для Gemini (`schemas.py`)

Ограничение Gemini Structured Output: никаких `dict[str, X]`, произвольных `Union` и значений по умолчанию внутри схемы. Только объекты, списки, `str/int/bool`, `Literal`/enum и `Optional`. Схемы ниже под это подогнаны.

```python
from typing import Literal, Optional
from pydantic import BaseModel, Field

QType = Literal["open", "number", "scale", "yes_no"]

# ---------- generate_survey / regenerate ----------
class QuestionDraft(BaseModel):
    text: str                    # укр. текст вопроса
    goal: str                    # что хотим узнать
    completion_criteria: str     # «Є число або діапазон хвилин»
    q_type: QType

class SurveyDraft(BaseModel):
    needs_clarification: bool                 # материал слишком размытый?
    clarification_questions: list[str]        # укр., если needs_clarification
    detected_audience: Optional[str]
    detected_decision_goal: Optional[str]
    title: Optional[str]
    questions: list[QuestionDraft]            # 4–7, пусто если needs_clarification
    cleanup_notes: list[str]                  # «Прибрав навідне питання …», «Об'єднав дублікати …»

# ---------- edit_survey_draft ----------
class EditedQuestion(BaseModel):
    source_order_index: Optional[int]         # номер исходного вопроса; None = новый вопрос
    changed: bool
    text: str
    goal: str
    completion_criteria: str
    q_type: QType

class DraftEdit(BaseModel):
    questions: list[EditedQuestion]           # полный новый список в нужном порядке
    change_summary: list[str]                 # укр.: «Питання 2: тепер питаю про хвилини»

# ---------- analyze_reply (ОДИН вызов на сообщение) ----------
class ExtractedAnswer(BaseModel):
    question_id: int
    extracted_text: str                       # суть без слов-паразитов
    is_complete: bool                         # по completion_criteria
    missing_info_hint: Optional[str]          # чего не хватает (для лога)
    followup_question: Optional[str]          # готовый укр. уточняющий вопрос с вариантами

class Contradiction(BaseModel):
    has_contradiction: bool
    conflicting_question_id: Optional[int]
    previous_phrase: Optional[str]            # дословно из сохранённого ответа
    new_phrase: Optional[str]                 # дословно из нового сообщения
    clarification_question: Optional[str]    # укр., без обвинений

class CorrectedAnswer(BaseModel):
    question_id: int
    corrected_text: str

class ClashResolution(BaseModel):
    resolved: bool
    updated_answers: list[CorrectedAnswer]

class ReplyAnalysis(BaseModel):
    reasoning: str                            # кратко, англ. — только для консольного лога
    is_clarification_question: bool
    clarification_reply: Optional[str]       # укр. ответ на встречный вопрос («ще не вирішили…»)
    rephrased_question: Optional[str]         # укр., проще и с примером, goal тот же
    admin_note: Optional[str]                 # что передать админу
    extracted_answers: list[ExtractedAnswer]
    contradiction: Contradiction
    clash_resolution: ClashResolution

# ---------- transcribe_audio ----------
class Transcript(BaseModel):
    text: str
    is_empty_or_unintelligible: bool

# ---------- summarize_survey (map -> reduce) ----------
class Theme(BaseModel):
    theme: str
    supporting_answer_ids: list[int]          # Python сам считает len() -> число не выдумывается

class Quote(BaseModel):
    answer_id: int
    text: str                                 # Python проверяет, что это подстрока ответа, иначе выкидывает

class QuestionSummary(BaseModel):
    question_id: int
    key_findings: list[str]
    themes: list[Theme]
    disagreements: list[str]
    quotes: list[Quote]
    open_issues: list[str]                    # непонятки, вопросы респондентов

class SurveySummary(BaseModel):
    executive_summary: str
    question_summaries: list[QuestionSummary]
    recommendations: list[str]
```

Два решения против галлюцинаций, которые добавил сверх ТЗ:
1. **Темы ссылаются на `answer_id`, а не на число.** Счётчик «7 з 12 згадали чергу» считает Python.
2. **Цитаты проверяются в коде.** Если цитаты нет дословно в ответе, она отбрасывается и это пишется в лог.

Плюс в `edit_survey_draft`: если у вопроса `changed=false`, Python берёт текст **из БД**, а не из ответа модели. Так «не трогать остальные вопросы» гарантируется кодом, а не промптом.

---

## 4. Детерминированные правила в `brain.py` (порядок проверки)

1. Fast path без LLM: `стоп` / `пропустити` / кнопки.
2. Вызов `analyze_reply`. При невалидном JSON — 1 ретрай, потом fallback: «не зовсім зрозумів, можеш сказати інакше?», ничего не сохраняем.
3. Если был `pending_clash` -> применяем `clash_resolution`, благодарим, чистим clash, идём дальше.
4. Если `is_clarification_question` -> ничего не сохраняем, `rephrase_count += 1` (кап 2), `admin_note` -> `respondent_notes`.
5. Сохраняем все `extracted_answers` (слот-филлинг), сообщаем, какие вопросы закрыты «заодно».
6. Если `contradiction.has_contradiction` -> ответ провизорно, `status='clash'`, `pending_clash_json`, вопрос с двумя цитатами.
7. Текущий ответ неполный -> follow-up, пока `followup_count < max_followups`, иначе оставляем `partial` и идём дальше.
8. Следующий вопрос или завершение.

---

## 5. Вопросы на подтверждение

См. сообщение в треде.
