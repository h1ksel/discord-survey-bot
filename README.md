# AI-бот опитувань для Discord

Бот перетворює опис задачі адміна на опитування, проводить інтерв'ю з респондентами в приватній гілці або в особистих повідомленнях (текстом або голосовими — бот відповідає «Я почув: …») і готує звіт. Мозок — Google Gemini.

> Проєкт у розробці. План і критерії готовності: [docs/roadmap.md](docs/roadmap.md).

## Встановлення (macOS)

```bash
brew install python@3.12 ffmpeg
cd discord-survey-bot
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # заповніть значення
python3 main.py
```

## Налаштування бота в Discord Developer Portal

1. **Bot → Privileged Gateway Intents**: увімкніть **Message Content Intent** і **Server Members Intent**. Без них бот не запуститься.
2. **OAuth2 → URL Generator**: scopes `bot` + `applications.commands`; права: Send Messages, Embed Links, Attach Files, Create Private Threads, Send Messages in Threads, Read Message History.
3. Укажіть `DEV_GUILD_ID` у `.env` — тоді слеш-команди з'являться на вашому сервері одразу.

## Де проходить інтерв'ю

`INTERVIEW_MODE=thread` (за замовчуванням): бот створює **приватну гілку** в каналі опитування, куди додано лише респондента. Якщо не вийшло — пише в особисті. `INTERVIEW_MODE=dm`: навпаки, спершу особисті, гілка — запасний варіант. Для гілок боту потрібне право **Create Private Threads**.

## Команди

| Команда | Хто | Що робить |
|---|---|---|
| `/ping` | усі | Перевірка, що бот онлайн |
| `/survey анонімне канал [голос]` | адмін | Створити чернетку опитування: ШІ складає 4–7 питань, далі кнопки **Узгодити / Змінити / Переробити**. Тему можна описати текстом (у вікні) або прикріпити голосове/аудіо в параметр `голос` |
| `/participate` | усі | Список активних опитувань з кнопками «Пройти опитування» |
| `/close опитування` | адмін | Закрити опитування (підказки з активних) |

## Тести

```bash
MOCK_LLM=1 pytest
```
