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
    "no_questions": "У чернетці ще немає питань — спочатку згенеруйте їх.",
    "no_channel": "Не вказано канал для публікації.",
    "already_closed": "Це опитування вже закрите.",
    "not_active": "Закрити можна лише опубліковане опитування.",
    "post_failed": "Не вдалося опублікувати в канал {channel}. Перевірте, чи має бот право надсилати туди повідомлення.",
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

# --- publishing ---
DRAFT_PUBLISHED_TITLE = "✅ Опубліковано: {title} (v{version})"
PUBLISHED_CONFIRM = "Опитування опубліковано в {channel} ✅"
PUBLIC_TITLE = "📋 {title}"
PUBLIC_DESCRIPTION = (
    "Допоможіть нам ухвалити краще рішення — поділіться своєю думкою.\n\n"
    "• Питань: **{count}**, це приблизно **{minutes} хв**\n"
    "• {anon_line}\n"
    "• Відповідати можна текстом або голосовим повідомленням\n\n"
    "Натисніть кнопку нижче — бот напише вам в особисті повідомлення."
)
ANON_LINE_YES = "Опитування **анонімне**: адміністратори бачать відповіді без ваших імен"
ANON_LINE_NO = "Опитування **не анонімне**: адміністратори бачитимуть ваше ім'я поруч із відповідями"
BTN_TAKE = "Пройти опитування"
PUBLIC_CLOSED_TITLE = "🔒 {title} — опитування закрито"
PUBLIC_CLOSED_DESCRIPTION = "Дякуємо всім, хто взяв участь! Нові відповіді більше не приймаються."

# --- respondent entry (interview itself comes in step 4) ---
TAKE_CLOSED = "На жаль, це опитування вже закрите. Дякуємо за інтерес!"
TAKE_NOT_ACTIVE = "Це опитування зараз недоступне."
TAKE_COMING_SOON = "Інтерв'ю буде доступне зовсім скоро (крок 4)."

# --- /participate ---
PARTICIPATE_DESCRIPTION = "Показати активні опитування"
PARTICIPATE_NONE = "Зараз немає активних опитувань."
PARTICIPATE_HEADER = "Активні опитування — оберіть, яке хочете пройти:"
PARTICIPATE_LINE = "**#{id}** · {title} ({count} пит.)"

# --- /close ---
CLOSE_DESCRIPTION = "Закрити опитування: нові відповіді більше не прийматимуться"
CLOSE_PARAM = "опитування"
CLOSE_PARAM_DESC = "Яке опитування закрити"
CLOSE_DONE = "Опитування **#{id} «{title}»** закрито. Звіт і експорт залишаються доступними."

# --- edit modal ---
EDIT_MODAL_TITLE = "Що змінити в чернетці?"
EDIT_LABEL = "Ваша вказівка"
EDIT_PLACEHOLDER = "Наприклад: друге питання конкретніше, хочу почути хвилини"
