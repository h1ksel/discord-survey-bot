"""All user-facing Ukrainian strings live here.

Code never contains Ukrainian literals: it imports constants from this module.
"""

# --- /ping ---
PING_DESCRIPTION = "Перевірити, чи бот на зв'язку"
DEFAULT_INTRO = 'Поділіться думкою — це допоможе ухвалити краще рішення.'
PING_REPLY = "Я на зв'язку ✅ Затримка: {latency_ms} мс"

# --- permissions / generic errors ---
ADMIN_ONLY = 'Ця дія доступна лише організаторам опитувань.'
GUILD_ONLY = "Цю команду можна використати лише на сервері."
ERRORS = {
    "llm_failed": "Не вдалося отримати відповідь ШІ. Спробуйте за хвилину.",
    "llm_unavailable": "ШІ зараз перевантажений. Спробуйте за хвилину — нічого не втрачено.",
    "rate_limited": "Вичерпано ліміт запитів до ШІ. Спробуйте трохи пізніше.",
    "not_draft": "Опитування вже опубліковане або закрите — чернетку змінити не можна.",
    "not_found": "Опитування не знайдено.",
    "no_questions": "У чернетці ще немає питань.",
    "no_channel": "Не вказано канал для публікації.",
    "already_closed": "Опитування вже закрите.",
    "not_active": "Закрити можна лише опубліковане опитування.",
    "post_failed": "Не вдалося опублікувати в {channel}. Перевірте права бота в цьому каналі.",
}

# --- /survey command ---
SURVEY_DESCRIPTION = "Створити нове опитування з опису задачі або списку питань"
SURVEY_PARAM_ANON = "анонімне"
SURVEY_PARAM_ANON_DESC = "Чи буде опитування анонімним"
SURVEY_PARAM_CHANNEL = "канал"
SURVEY_PARAM_CHANNEL_DESC = "Канал, де буде опубліковано опитування"
SURVEY_PARAM_VOICE = "голос"
SURVEY_PARAM_VOICE_DESC = "Необовʼязково: опишіть тему голосовим/аудіо замість тексту"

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
DRAFT_INTRO = "*Опис для респондентів:* {intro}\n\n"
DRAFT_META = 'Анонімне: **{anon}** · Канал: {channel}\nПеревірте питання й оберіть дію.'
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
PUBLIC_DESCRIPTION = '{intro}\n\nПитань: **{count}** · ~**{minutes} хв** · {anon_line}\nВідповідати можна текстом або голосовим.\n\n{how}'
PUBLIC_HOW_THREAD = 'Натисніть кнопку — бот відкриє вам приватну гілку.'
PUBLIC_HOW_DM = 'Натисніть кнопку — бот напише вам в особисті.'
ANON_LINE_YES = '🔒 анонімно'
ANON_LINE_NO = "👤 не анонімно: організатори бачать ваше ім'я"
BTN_TAKE = "Пройти опитування"
PUBLIC_CLOSED_TITLE = "🔒 {title} — опитування закрито"
PUBLIC_CLOSED_DESCRIPTION = 'Дякуємо всім за участь! Відповіді більше не приймаються.'

# --- respondent entry ---
TAKE_CLOSED = 'Це опитування вже закрите.'
TAKE_NOT_ACTIVE = "Це опитування зараз недоступне."

# --- /participate ---
PARTICIPATE_DESCRIPTION = "Показати активні опитування"
PARTICIPATE_NONE = "Зараз немає активних опитувань."
PARTICIPATE_HEADER = 'Активні опитування:'
PARTICIPATE_LINE = "**#{id}** · {title} ({count} пит.)"

# --- /close ---
CLOSE_DESCRIPTION = "Закрити опитування: нові відповіді більше не прийматимуться"
CLOSE_PARAM = "опитування"
CLOSE_PARAM_DESC = "Яке опитування закрити"
CLOSE_DONE = 'Опитування **#{id} «{title}»** закрито. Звіт і експорт доступні.'

# --- edit modal ---
EDIT_MODAL_TITLE = "Що змінити в чернетці?"
EDIT_LABEL = "Ваша вказівка"
EDIT_PLACEHOLDER = "Наприклад: друге питання конкретніше, хочу почути хвилини"

# --- interview ---
QUESTION_PROMPT = "**Питання {n} з {total}.** {text}"
QUESTION_TOPIC = "-# 📋 Опитування: {title}"
ONBOARDING = '👋 **«{title}»**\n{intro}\n\nПитань: **{count}** · ~**{minutes} хв** · {anon_line}\nВідповідайте текстом або голосовим.\n«пропустити» — далі · «стоп» — пауза · «назад» — змінити відповідь'
ONBOARDING_ANON = '🔒 анонімно: організатори не бачать вашого імені'
ONBOARDING_NOT_ANON = "👤 не анонімно: організатори бачать ваше ім'я та прізвище"
ASK_NAME = "Спершу напишіть **ім'я та прізвище** (наприклад: «Олена Коваленко»)."
NAME_INVALID = "Не схоже на ім'я та прізвище. Напишіть два слова літерами, наприклад: «Олена Коваленко»."
NAME_REQUIRED = 'Без імені та прізвища почати не вийде. Напишіть їх або «стоп», якщо передумали.'
NAME_SAVED = "Дякую, {name}! Починаймо 🙂"
THREAD_NOTICE = '-# 🔒 Гілку бачите лише ви (і модератори сервера).'
THREAD_NAME = "Опитування: {title}"
RESUME = 'Продовжуємо з того ж місця.'
SKIPPED = 'Пропускаю.'
INTERVIEW_DONE = 'Це все! Дякую — ваші відповіді дуже допоможуть 🙏'
INTERVIEW_STOPPED = 'Зупинив, відповіді збережено. Щоб продовжити, натисніть «Пройти опитування».'
SURVEY_CLOSED_MIDWAY = 'Опитування вже закрили, нові відповіді не приймаються. Дякую за участь!'
STALE_BUTTON = 'Кнопка вже неактуальна — відповідайте на останнє питання.'
NOT_YOUR_SESSION = "Ця кнопка належить іншому учаснику."
VOICE_HEARD = "🎙️ Я почув: «{text}»"
VOICE_ERRORS = {
    "unclear": "Не вдалося розібрати голосове. Спробуйте ще раз або напишіть текстом.",
    "too_big": "Голосове задовге. Запишіть коротше або напишіть текстом.",
    "busy": "Я зараз перевантажений. Надішліть голосове ще раз за хвилину.",
    "failed": "Не вдалося обробити голосове. Спробуйте ще раз або напишіть текстом.",
}
ADMIN_VOICE_HEARD = "🎙️ Почув: «{text}»"
ADMIN_VOICE_NOT_AUDIO = 'Це не аудіо. Прикріпіть голосове або файл .ogg, .mp3, .m4a, .wav.'
BTN_SKIP = "Пропустити"
BTN_STOP = "Стоп"
BTN_UNDO = "↩️ Змінити попередню відповідь"
UNDO_DONE = 'Попередню відповідь скасовано — відповідайте заново.'
UNDO_NOTHING = 'Поки немає відповіді, яку можна змінити.'

# --- take button replies ---
TAKE_ALREADY_DONE = 'Ви вже пройшли це опитування. Дякуємо!'
TAKE_BUSY = 'Спершу завершіть «{title}» в особистих або напишіть там «стоп».'
TAKE_SENT_DM = 'Написав вам в особисті 📬'
TAKE_SENT_DM_FALLBACK = 'Не вдалося створити приватну гілку, тож написав вам в особисті 📬'
TAKE_SENT_THREAD = 'Ваша приватна гілка: {thread}'
TAKE_RESUMED = 'Продовжуємо тут: {channel}'
TAKE_FAILED = 'Не вдалося почати: не можу ні написати вам, ні створити гілку. Зверніться до організатора.'

# --- brain replies ---
SLOT_FILLED = 'Записав і відповідь на питання {n} («{text}») — його пропущу.'
SLOT_ONLY_BACK = 'А на питання {n} відповіді ще немає — повернімося до нього.'
FOLLOWUP_FALLBACK = 'Не зовсім зрозумів. Ще раз: {question}'
PARTIAL_MOVE_ON = 'Записав як є, йдемо далі.'
UNCERTAIN = 'Не зовсім зрозумів. Можете сказати інакше?'
SLOW_DOWN = 'Ви пишете дуже швидко. Зачекайте кілька секунд і надішліть останню відповідь ще раз.'
LLM_UNAVAILABLE = 'Сервіс перевантажений — справа не у вашій відповіді. Надішліть її ще раз за хвилину.'
LLM_BUSY = 'Я зараз перевантажений. Надішліть відповідь ще раз за хвилину.'
CLARIFY_FALLBACK = 'Точної відповіді не маю — передам запитання організаторам.'
REPHRASE_FALLBACK = "Спробую простіше: {question}"
REPHRASE_LIMIT_SKIPPED = 'Схоже, питання вийшло незрозумілим, вибачте. Передам ваші запитання організаторам, а це питання пропущу.'
CLASH_ASK = 'Раніше ви написали «{old}», а зараз — «{new}». Що з цього вірно або як буває частіше?'
CLASH_THANKS = 'Дякую, виправив.'
CLASH_ACCEPT_LATEST = 'Запишу останній варіант, йдемо далі.'

# --- /summary report ---
SUMMARY_DESCRIPTION = "Підсумок опитування: статистика, головні теми, цитати, рекомендації"
SUMMARY_PARAM = "опитування"
SUMMARY_PARAM_DESC = "Для якого опитування зробити підсумок"
SUMMARY_NO_ANSWERS = 'В опитуванні **«{title}»** ще немає відповідей.'
SUMMARY_NOT_PUBLISHED = "Підсумок доступний лише для опублікованих або закритих опитувань."
SUMMARY_SHORT = '📊 **Підсумок «{title}»**\n{participants}\n\n{executive}\n\nПовний звіт — у файлі 👇'
REPORT_TITLE = "# Підсумок опитування «{title}»"
REPORT_META = "Статус: {status} · Анонімне: {anon} · Питань: {count}"
REPORT_STATUS = {"active": "триває", "closed": "закрите", "draft": "чернетка"}
REPORT_YES, REPORT_NO = "так", "ні"
REPORT_PARTICIPANTS_H = "## Учасники"
REPORT_PARTICIPANTS = "Почали: **{started}** · Завершили: **{completed}** · Зупинилися: **{stopped}** · Ще проходять: **{in_progress}**"
REPORT_MAIN_H = "## Головне"
REPORT_PEOPLE_H = "## Хто проходив опитування (опитування не анонімне)"
REPORT_PERSON = "- {name} — {status}"
REPORT_PERSON_NAME = "{full_name} ({username})"
REPORT_SESSION_STATUS = {"completed": "завершено", "stopped": "зупинено", "in_progress": "проходить зараз"}
REPORT_QUOTE_BY = "> «{text}» — *{name}*"
REPORT_NOTE_BY = "- {note} — *{name}*"
REPORT_UNKNOWN_NAME = "без імені"
REPORT_QUESTION_H = "## Питання {n}. {text}"
REPORT_QUESTION_STATS = ("Відповіли: **{answered}** (повністю {full}, частково {partial}) · "
                         "Пропустили: **{skipped}** · Без відповіді: **{unanswered}**")
REPORT_FINDINGS_H = "**Висновки**"
REPORT_THEMES_H = "**Теми**"
REPORT_THEME = "- {theme} — {n} відп."
REPORT_DISAGREE_H = "**Розбіжності**"
REPORT_QUOTES_H = "**Цитати**"
REPORT_QUOTE = "> «{text}»"
REPORT_OPEN_H = "**Що залишилося незрозумілим**"
REPORT_NO_TEXT = "_Текстових відповідей немає._"
REPORT_NUMBERS_H = "**Цифри (пораховано програмою)**"
REPORT_NUM_VALUES = "- Значення: {values}"
REPORT_NUM_STATS = "- Мін: {min} · Макс: {max} · Середнє: {mean} · Медіана: {median} (відповідей: {n})"
REPORT_SCALE_DIST = "- Розподіл оцінок: {dist}"
REPORT_YES_NO = "- Так: {yes} · Ні: {no} · Частково: {partly} · Інше/неоднозначно: {other}"
REPORT_ANOMALIES = "- ⚠️ Аномалії (не враховано в статистиці): {items}"
REPORT_ANOMALY = "«{answer}» → {value} ({reason})"
ANOMALY_REASONS = {"out_of_scale": "поза шкалою {lo}–{hi}", "negative": "відʼємне число",
                   "too_long": "понад добу — схоже на жарт або помилку"}
REPORT_UNPARSED = "- Без числа у відповіді: {n}"
REPORT_UNIT_MIN = " хв"
REPORT_AI_FAILED = "_ШІ не зміг підсумувати це питання — наведено лише статистику._"
REPORT_RECS_H = "## Рекомендації"
REPORT_NOTES_H = "## Запитання респондентів до організаторів"
REPORT_FOOTER = "_Усі числа пораховано програмою, не ШІ. Цитати перевірено дослівно._"
REPORT_NO_OVERALL = "_Загальний підсумок ШІ недоступний — дивіться розділи за питаннями._"

REPORT_DELIVERED = "✅ Готово — звіт надіслано в {channel}."
EXPORT_DELIVERED = "✅ Готово — файл надіслано в {channel}."
REPORT_REQUESTED_BY = "Запит від {user}"
NOTE_FORWARD = "📥 **«{title}»**, питання {n}:\n> {note}\n— {who}"
NOTE_ANON = "анонімний респондент"

# --- /export CSV ---
EXPORT_DESCRIPTION = "Вивантажити відповіді: Excel з підсумком і CSV"
EXPORT_PARAM = "опитування"
EXPORT_PARAM_DESC = "Яке опитування вивантажити"
EXPORT_NO_DATA = 'Опитування **«{title}»** ще ніхто не почав.'
EXPORT_READY = "📎 **«{title}»** — {count} респ. {anon_line}\n`.xlsx` — короткий підсумок і всі відповіді (колір = статус), `.csv` — для обробки."
EXPORT_ANON_LINE = 'Анонімне: без імен і Discord ID.'
EXPORT_NOT_ANON_LINE = 'Не анонімне: з іменами та Discord ID.'
XLSX_SHEET_ANSWERS = "Відповіді"
XLSX_SHEET_QUESTIONS = "Питання"
XLSX_SHEET_SUMMARY = "Підсумок"
XLSX_COL_ANSWERED = "Відповіли"
XLSX_COL_FINDINGS = "Головне (ШІ)"
XLSX_COL_THEMES = "Основні відповіді"
XLSX_COL_FACTS = "Цифри"
XLSX_ANSWERED = "{n} з {total}"
XLSX_SUMMARY_NOTE = "«{title}» · кількості й цифри пораховано програмою, висновки — ШІ з текстів відповідей."
XLSX_AI_UNAVAILABLE = "«{title}» · ШІ-підсумок недоступний — нижче лише цифри, пораховані програмою."
XLSX_Q_SHORT = "П{n}"
XLSX_COL_NUM = "№"
XLSX_COL_QUESTION = "Питання"
CSV_RESPONDENT = "Респондент"
CSV_DISCORD_ID = "Discord ID"
CSV_FULL_NAME = "Ім'я та прізвище"
CSV_DISCORD_NAME = "Discord"
CSV_SESSION_STATUS = "Стан проходження"
CSV_STARTED = "Дата початку"
CSV_QUESTION = "Питання {n}: {text}"
CSV_ANSWER_CELL = "{text}: {status}"
CSV_NO_TEXT = "—"
CSV_ANON_NAME = "Респондент #{n}"
CSV_SESSION_STATUSES = {"completed": "завершено", "stopped": "зупинено", "in_progress": "проходить зараз"}
CSV_ANSWER_STATUSES = {"full": "повна відповідь", "partial": "часткова відповідь", "skipped": "пропущено",
                       "unanswered": "без відповіді", "clash": "суперечність (не уточнено)"}

# --- /setup server layout ---
SETUP_DESCRIPTION = "Створити базовий макет сервера для опитувань (роль, категорії, канали)"
SETUP_ROLE_NAME = "Організатор опитувань"
SETUP_CAT_PUBLIC = "📋 ОПИТУВАННЯ"
SETUP_CAT_ORGANIZERS = "🔒 ОРГАНІЗАТОРИ"
SETUP_CH_SURVEYS = "📢-опитування"
SETUP_CH_SURVEYS_TOPIC = 'Опитування. Натисніть «Пройти опитування» — бот відкриє приватну гілку.'
SETUP_CH_HOW = "ℹ️-як-це-працює"
SETUP_CH_HOW_TOPIC = 'Як проходити опитування.'
SETUP_CH_RESULTS = "📣-результати"
SETUP_CH_RESULTS_TOPIC = 'Що змінилося за підсумками опитувань.'
SETUP_CH_REPORTS = "📊-підсумки"
SETUP_CH_REPORTS_TOPIC = 'Звіти /summary і файли /export.'
SETUP_CH_QUESTIONS = "📥-запитання-респондентів"
SETUP_CH_QUESTIONS_TOPIC = "Запитання респондентів з інтерв'ю — дослівно."
SETUP_CH_ADMIN = "🛠-створення-опитувань"
SETUP_CH_ADMIN_TOPIC = 'Для організаторів: /survey і чернетки.'
SETUP_WELCOME = (
    "👋 **Тут ми збираємо вашу думку через короткі опитування.**\n"
    "1. У {surveys} натисніть **«Пройти опитування»** (або команда `/participate`).\n"
    "2. Бот відкриє приватну гілку — відповідайте текстом або голосовим.\n"
    "3. «пропустити» — далі, «стоп» — пауза, «назад» — змінити відповідь.\n"
    "Чи анонімне опитування, вказано в його описі.\n\n"
    "**Команди**\n"
    "`/participate` — активні опитування\n"
    "`/survey` — створити опитування з опису або голосового\n"
    "`/summary` — підсумок: цифри, теми, цитати\n"
    "`/export` — відповіді в Excel і CSV\n"
    "`/close` — закрити опитування\n"
    "`/setup` — налаштувати канали сервера\n"
    "`/ping` — перевірити, чи бот на зв'язку"
)
SETUP_WELCOME_ORGANIZERS = "\n-# Створення, підсумки й експорт доступні організаторам."
SETUP_LINE_WELCOME = "📌 оновлено привітання в {name}"
SETUP_PLAN_HEADER = "🧩 **План макету сервера**\n✅ — уже є, буде використано · ➕ — буде створено\n"
SETUP_PLAN_ROLE = "{mark} Роль **{name}** — права організатора в боті"
SETUP_PLAN_CATEGORY = "{mark} Категорія **{name}**"
SETUP_PLAN_CHANNEL = "    {mark} #{name}"
SETUP_PLAN_FOOTER = '\nНічого не видаляється й не дублюється. У наших каналах буде виправлено права, потрібні для роботи бота.'
SETUP_NOTHING_TO_DO = '\n✨ Усе вже є — «Створити» лише оновить налаштування бота.'
BTN_SETUP_CREATE = "Створити"
BTN_SETUP_CANCEL = "Скасувати"
SETUP_CANCELLED = "Скасовано — нічого не змінено."
SETUP_WORKING = "⏳ Створюю…"
SETUP_MISSING_PERMS = 'Бракує прав: **{perms}**. Нічого не створено.\nДодайте їх ролі бота: Налаштування сервера → Ролі.'
SETUP_FAILED = 'Не вдалося створити «{name}» ({error}). Запустіть /setup ще раз — створене буде використано.'
SETUP_DONE = '✅ **Готово!**\n{lines}\nДалі: видайте роль **{role}** організаторам і створюйте опитування в {admin} командою /survey.'
SETUP_LINE_CREATED = "➕ створено: {name}"
SETUP_LINE_EXISTS = "✅ уже було: {name}"
SETUP_LINE_FIXED = "🔧 виправлено права: {name}"
SETUP_PIN_FAILED = '⚠️ Не вдалося закріпити привітання (потрібне право «Manage Messages») — закріпіть вручну.'
SETUP_CRASHED = 'Щось пішло не так. Запустіть /setup ще раз — створене буде використано.'
SETUP_GUILD_ONLY = "Цю команду можна використати лише на сервері."
