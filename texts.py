"""All user-facing Ukrainian strings live here.

Code never contains Ukrainian literals: it imports constants from this module.
"""

# --- /ping ---
PING_DESCRIPTION = "Перевірити, чи бот на зв'язку"
PING_REPLY = "Я на зв'язку ✅ Затримка: {latency_ms} мс"

# --- permissions / generic errors ---
ADMIN_ONLY = "Вибачте, ця дія доступна лише адміністраторам опитувань."
GUILD_ONLY = "Цю команду можна використати лише на сервері."
ERRORS = {
    "llm_failed": "Не вдалося згенерувати відповідь ШІ. Спробуйте, будь ласка, ще раз за хвилину.",
    "rate_limited": "Зараз вичерпано ліміт запитів до ШІ. Спробуйте, будь ласка, трохи пізніше.",
    "not_draft": "Це опитування вже опубліковане або закрите, чернетку змінити не можна.",
    "not_found": "Опитування не знайдено.",
}

# --- /survey command ---
SURVEY_DESCRIPTION = "Створити нове опитування з опису задачі або списку питань"
SURVEY_PARAM_ANON = "анонімне"
SURVEY_PARAM_ANON_DESC = "Чи буде опитування анонімним"
SURVEY_PARAM_CHANNEL = "канал"
SURVEY_PARAM_CHANNEL_DESC = "Канал, де буде опубліковано опитування"

# --- material modal (titles/labels max 45 chars) ---
MATERIAL_MODAL_TITLE = "Нове опитування"
MATERIAL_LABEL = "Опис задачі або список питань"
MATERIAL_PLACEHOLDER = "Наприклад: студенти скаржаться на довгу чергу в їдальні…"
AUDIENCE_LABEL = "Хто відповідатиме (необов'язково)"
GOAL_LABEL = "Яке рішення хочемо ухвалити (необов'язково)"

# --- clarification ---
CLARIFY_HEADER = "Щоб скласти хороші питання, мені бракує деталей:"
CLARIFY_BUTTON = "Відповісти"
CLARIFY_MODAL_TITLE = "Уточнення до опитування"
CLARIFY_LABEL = "Ваша відповідь"

# --- draft embed ---
DRAFT_TITLE = "📝 Чернетка: {title} (v{version})"
DRAFT_META = "Анонімне: **{anon}** · Канал публікації: {channel}\nПеревірте питання та оберіть дію нижче."
YES = "так"
NO = "ні"
NO_CHANNEL = "не вказано"
QUESTION_FIELD_NAME = "Питання {n} · {qtype}"
QUESTION_FIELD_VALUE = "{text}\n*Повна відповідь, якщо:* {criteria}"
QTYPE_LABELS = {"open": "відкрите", "number": "число", "scale": "шкала", "yes_no": "так/ні"}
NOTES_FIELD_CLEANUP = "Що я виправив у ваших питаннях"
NOTES_FIELD_CHANGES = "Що змінилося у v{version}"
DRAFT_FOOTER = "Опитування #{survey_id}"

# --- draft buttons ---
BTN_APPROVE = "Узгодити"
BTN_EDIT = "Змінити"
BTN_REDO = "Переробити"
APPROVE_COMING_SOON = "Публікацію додамо в наступній частині кроку 3."

# --- edit modal ---
EDIT_MODAL_TITLE = "Що змінити в чернетці?"
EDIT_LABEL = "Ваша вказівка"
EDIT_PLACEHOLDER = "Наприклад: друге питання конкретніше, хочу почути хвилини"
