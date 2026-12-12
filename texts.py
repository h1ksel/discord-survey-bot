"""All user-facing Ukrainian strings live here.

Code never contains Ukrainian literals: it imports constants from this module.
"""

# --- /ping ---
PING_DESCRIPTION = "Перевірити, чи бот на зв'язку"
DEFAULT_INTRO = "Допоможіть нам ухвалити краще рішення — поділіться своєю думкою."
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
    "{intro}\n\n"
    "• Питань: **{count}**, це приблизно **{minutes} хв**\n"
    "• {anon_line}\n"
    "• Відповідати можна текстом або голосовим повідомленням\n\n"
    "{how}"
)
PUBLIC_HOW_THREAD = "Натисніть кнопку нижче — бот створить для вас приватну гілку тут, на сервері."
PUBLIC_HOW_DM = "Натисніть кнопку нижче — бот напише вам в особисті повідомлення."
ANON_LINE_YES = "Опитування **анонімне**: адміністратори бачать відповіді без ваших імен"
ANON_LINE_NO = "Опитування **не анонімне**: адміністратори бачитимуть ваше ім'я поруч із відповідями"
BTN_TAKE = "Пройти опитування"
PUBLIC_CLOSED_TITLE = "🔒 {title} — опитування закрито"
PUBLIC_CLOSED_DESCRIPTION = "Дякуємо всім, хто взяв участь! Нові відповіді більше не приймаються."

# --- respondent entry (interview itself comes in step 4) ---
TAKE_CLOSED = "На жаль, це опитування вже закрите. Дякуємо за інтерес!"
TAKE_NOT_ACTIVE = "Це опитування зараз недоступне."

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

# --- interview ---
QUESTION_PROMPT = "**Питання {n} з {total}.** {text}"
QUESTION_TOPIC = "-# 📋 Опитування: {title}"
ONBOARDING = (
    "Вітаю! 👋 Це опитування **«{title}»**.\n{intro}\n\n"
    "• Питань: **{count}**, займе приблизно **{minutes} хв**.\n"
    "• {anon_line}\n"
    "• Відповідати можна **текстом** або **голосовим повідомленням**.\n"
    "• Будь-яке питання можна пропустити — кнопка «Пропустити» або слово «пропустити».\n"
    "• Зупинитися можна будь-коли — кнопка «Стоп» або слово «стоп». Потім можна продовжити з того ж місця.\n"
    "• Передумали або я неправильно почув голосове — кнопка «Змінити попередню відповідь» або слово «назад».\n\n"
    "Починаймо!"
)
ONBOARDING_ANON = "Опитування **анонімне**: відповіді побачать адміністратори опитування, але без вашого імені."
ONBOARDING_NOT_ANON = "Опитування **не анонімне**: адміністратори опитування бачитимуть ваше ім'я поруч із відповідями."
THREAD_NOTICE = ("ℹ️ Це ваша приватна гілка: інші учасники її не бачать. "
                 "Зверніть увагу: модератори сервера технічно можуть бачити приватні гілки.")
THREAD_NAME = "Опитування: {title}"
RESUME = "Продовжимо з того місця, де ви зупинилися 🙂"
SKIPPED = "Добре, пропускаю це питання."
INTERVIEW_DONE = "Це все! 🙏 Дякую, що знайшли час — ваші відповіді дуже допоможуть."
INTERVIEW_STOPPED = ("Зупинив опитування. Ваші відповіді збережено. "
                     "Щоб продовжити, натисніть «Пройти опитування» ще раз.")
SURVEY_CLOSED_MIDWAY = "На жаль, це опитування вже закрили, тож нові відповіді не приймаються. Дякую за участь!"
STALE_BUTTON = "Ця кнопка вже неактуальна — відповідайте, будь ласка, на останнє питання."
NOT_YOUR_SESSION = "Ця кнопка належить іншому учаснику."
VOICE_HEARD = "🎙️ Я почув: «{text}»"
VOICE_ERRORS = {
    "unclear": "Вибачте, не вдалося розібрати голосове 🙏 Спробуйте, будь ласка, ще раз або напишіть текстом.",
    "too_big": "Голосове задовге для мене 😅 Запишіть, будь ласка, коротше (до кількох хвилин) або напишіть текстом.",
    "busy": "Я зараз трохи перевантажений 😅 Надішліть, будь ласка, голосове ще раз за хвилину.",
    "failed": "Не вдалося обробити голосове. Спробуйте, будь ласка, ще раз або напишіть текстом.",
}
ADMIN_VOICE_HEARD = "🎙️ Почув: «{text}»"
ADMIN_VOICE_NOT_AUDIO = "Це не схоже на аудіофайл. Прикріпіть, будь ласка, голосове або аудіо (.ogg, .mp3, .m4a, .wav)."
BTN_SKIP = "Пропустити"
BTN_STOP = "Стоп"
BTN_UNDO = "↩️ Змінити попередню відповідь"
UNDO_DONE = "Гаразд, попередню відповідь скасовано — відповідайте заново 🙂"
UNDO_NOTHING = "Поки що немає відповіді, яку можна змінити."

# --- take button replies ---
TAKE_ALREADY_DONE = "Ви вже пройшли це опитування. Дякуємо! 🙌"
TAKE_BUSY = ("Спочатку завершіть опитування «{title}» в особистих повідомленнях "
             "або напишіть там «стоп», а потім повертайтеся сюди.")
TAKE_SENT_DM = "Написав вам в особисті повідомлення 📬"
TAKE_SENT_THREAD = "Створив для вас приватну гілку з опитуванням: {thread}"
TAKE_RESUMED = "Продовжуємо там само, де ви зупинилися: {channel}"
TAKE_FAILED = "Не вдалося почати опитування: я не можу написати вам ні в особисті, ні створити гілку. Зверніться до адміністратора."

# --- brain replies ---
SLOT_FILLED = "Записав і відповідь на питання {n} («{text}»), тож його пропущу."
SLOT_ONLY_BACK = "А на питання {n} відповіді поки немає — повернімося до нього 🙂"
FOLLOWUP_FALLBACK = "Не зовсім зрозумів відповідь 🙂 Спробуймо ще раз: {question}"
PARTIAL_MOVE_ON = "Дякую, записав як є. Рухаємося далі."
UNCERTAIN = "Вибачте, я не зовсім зрозумів. Можете, будь ласка, сказати це іншими словами?"
LLM_BUSY = "Я зараз трохи перевантажений 😅 Надішліть, будь ласка, відповідь ще раз за хвилину."
CLARIFY_FALLBACK = "Хороше питання! Точної відповіді в мене немає — передам його адміністратору."
REPHRASE_FALLBACK = "Спробую простіше: {question}"
REPHRASE_LIMIT_SKIPPED = ("Схоже, це питання вийшло незрозумілим — вибачте 🙏 "
                          "Я передам ваші запитання адміністратору, а це питання поки пропущу.")
CLASH_ASK = ("Хочу записати правильно: раніше ви написали «{old}», а зараз — «{new}». "
             "Що з цього вірно або як буває частіше?")
CLASH_THANKS = "Дякую, що уточнили! Виправив."
CLASH_ACCEPT_LATEST = "Добре, запишу останній варіант. Рухаємося далі."

# --- /summary report ---
SUMMARY_DESCRIPTION = "Підсумок опитування: статистика, головні теми, цитати, рекомендації"
SUMMARY_PARAM = "опитування"
SUMMARY_PARAM_DESC = "Для якого опитування зробити підсумок"
SUMMARY_NO_ANSWERS = "У опитуванні **«{title}»** ще немає жодної відповіді — підсумовувати поки нічого."
SUMMARY_NOT_PUBLISHED = "Підсумок доступний лише для опублікованих або закритих опитувань."
SUMMARY_SHORT = ("📊 **Підсумок опитування «{title}»**\n{participants}\n\n{executive}\n\n"
                 "Повний звіт — у файлі нижче 👇")
REPORT_TITLE = "# Підсумок опитування «{title}»"
REPORT_META = "Статус: {status} · Анонімне: {anon} · Питань: {count}"
REPORT_STATUS = {"active": "триває", "closed": "закрите", "draft": "чернетка"}
REPORT_YES, REPORT_NO = "так", "ні"
REPORT_PARTICIPANTS_H = "## Учасники"
REPORT_PARTICIPANTS = "Почали: **{started}** · Завершили: **{completed}** · Зупинилися: **{stopped}** · Ще проходять: **{in_progress}**"
REPORT_MAIN_H = "## Головне"
REPORT_PEOPLE_H = "## Хто проходив опитування (опитування не анонімне)"
REPORT_PERSON = "- {name} — {status}"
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

# --- /export CSV ---
EXPORT_DESCRIPTION = "Вивантажити всі відповіді опитування в CSV (відкривається в Excel / Numbers)"
EXPORT_PARAM = "опитування"
EXPORT_PARAM_DESC = "Яке опитування вивантажити"
EXPORT_NO_DATA = "Опитування **«{title}»** ще ніхто не почав проходити — вивантажувати поки нічого."
EXPORT_READY = "📎 Відповіді опитування **«{title}»** ({count} респ.). {anon_line}"
EXPORT_ANON_LINE = "Опитування анонімне: імена та Discord ID у файл не потрапили."
EXPORT_NOT_ANON_LINE = "Опитування не анонімне: у файлі є імена та Discord ID."
CSV_RESPONDENT = "Респондент"
CSV_DISCORD_ID = "Discord ID"
CSV_SESSION_STATUS = "Стан проходження"
CSV_STARTED = "Дата початку"
CSV_QUESTION = "Питання {n}: {text}"
CSV_QUESTION_STATUS = "Питання {n} — статус"
CSV_ANON_NAME = "Респондент #{n}"
CSV_SESSION_STATUSES = {"completed": "завершено", "stopped": "зупинено", "in_progress": "проходить зараз"}
CSV_ANSWER_STATUSES = {"full": "повна відповідь", "partial": "часткова відповідь", "skipped": "пропущено",
                       "unanswered": "без відповіді", "clash": "суперечність (не уточнено)"}
