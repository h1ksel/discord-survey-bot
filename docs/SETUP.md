# Встановлення й запуск (macOS)

## 5 кроків

1. Встановіть Python і ffmpeg: `brew install python@3.12 ffmpeg`
2. Створіть середовище:
   ```bash
   cd /Users/Dmytro/Documents/GitHub/discord-survey-bot
   python3.12 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. Створіть бота в [Discord Developer Portal](https://discord.com/developers/applications) і запросіть на сервер (див. нижче).
4. Заповніть `.env`: `cp .env.example .env`, потім `open -e .env` — `DISCORD_TOKEN`, `GEMINI_API_KEY` ([ключ безкоштовно](https://aistudio.google.com/apikey)), `DEV_GUILD_ID`, `MOCK_LLM=0`.
5. Запустіть `python main.py`, а на сервері виконайте `/setup` і `/survey`.

| Змінна | Що означає |
|---|---|
| `GEMINI_MODEL` | основна модель (`gemini-3.5-flash-lite`) |
| `GEMINI_FALLBACK_MODEL` | запасна модель, якщо основна перевантажена (`gemini-3.1-flash-lite`; `-` вимикає) |
| `MOCK_LLM` | `1` — офлайн без ШІ, `0` — справжній Gemini |
| `INTERVIEW_MODE` | `thread` (приватна гілка) або `dm` (особисті) |
| `ADMIN_USER_IDS`, `ADMIN_ROLE_ID` | хто є адміном, крім ролі з `/setup` і права «Адміністратор» |

Перезапуск після оновлення:

```bash
pkill -f "main.py"
cd /Users/Dmytro/Documents/GitHub/discord-survey-bot
git pull
source .venv/bin/activate
python main.py
```

Друга копія бота не запуститься (lock-файл поруч із базою).


## Discord Developer Portal

1. **Bot → Privileged Gateway Intents**: увімкніть **Message Content Intent** і **Server Members Intent**.
2. **OAuth2 → URL Generator**: scopes `bot` + `applications.commands`; права: Send Messages, Embed Links, Attach Files, Create Private Threads, Send Messages in Threads, Read Message History, а для `/setup` ще **Manage Channels**, **Manage Roles**, **Manage Messages** (закріпити привітання).
3. `DEV_GUILD_ID` у `.env` — слеш-команди з'являться на вашому сервері одразу.

## Зображення для GitHub

`docs/social-preview.png` (1280×640) і заглушки скриншотів у `docs/screenshots/` генерує `python docs/make_images.py`. Щоб замінити заглушку, збережіть справжній скриншот під тим самим ім'ям.
