# Хостинг 24/7 безкоштовно (Google Cloud, e2-micro)

Бот не відкриває жодного порту (лише вихідне з'єднання з Discord і Gemini), але зберігає все в SQLite (`survey.db`).
Тому потрібна звичайна віртуальна машина з постійним диском, а не «засинаючий» PaaS.

| Варіант | 24/7 | SQLite зберігається | Мінуси |
|---|---|---|---|
| **Google Cloud e2-micro (обрано)** | так | так, диск 30 ГБ | потрібна картка для верифікації; лише регіони США |
| Oracle Cloud Always Free | так | так | часто немає вільних ресурсів; «простоюючі» машини Oracle може забрати |
| Render / Koyeb (free) | ні, засинає | ні, диск зникає при перезапуску | бот губить базу й відповідає із затримкою |

Ліміти Always Free: 1 × e2-micro (2 vCPU частково, 1 ГБ RAM) у `us-central1`, `us-west1` або `us-east1`,
30 ГБ **standard** persistent disk, 1 ГБ вихідного трафіку на місяць. Боту цього достатньо.

## 1. Акаунт і проєкт

1. Відкрийте [console.cloud.google.com](https://console.cloud.google.com) і зареєструйтеся (картка потрібна для верифікації, гроші не списуються в межах Free Tier).
2. Створіть проєкт, наприклад `survey-bot`.
3. **Billing → Budgets & alerts → Create budget**: сума 1 $, сповіщення на 50 % і 100 %. Так ви одразу дізнаєтеся, якщо щось вийде за безкоштовні ліміти.

## 2. Віртуальна машина

**Compute Engine → VM instances → Create instance** (якщо просить — увімкніть Compute Engine API):

| Поле | Значення |
|---|---|
| Name | `survey-bot` |
| Region | `us-central1` (Iowa) |
| Machine type | `e2-micro` |
| Boot disk | **Ubuntu 24.04 LTS** (x86/64), тип **Standard persistent disk**, 30 ГБ |
| Firewall | галочки HTTP/HTTPS **не** потрібні |

Важливо: тип диска саме **Standard**, а не Balanced — інакше диск платний.

## 3. Підключення й код

У списку VM натисніть **SSH** — відкриється термінал у браузері. Далі все виконується в ньому.

Якщо репозиторій **публічний**:

```bash
git clone https://github.com/h1ksel/discord-survey-bot.git
cd discord-survey-bot
```

Якщо репозиторій **приватний**, спершу дайте машині ключ лише для читання:

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub
```

Скопіюйте виведений рядок: GitHub → репозиторій → **Settings → Deploy keys → Add deploy key** (без галочки *Allow write access*),
а клонуйте так: `git clone git@github.com:h1ksel/discord-survey-bot.git && cd discord-survey-bot`.

Далі в обох випадках:

```bash
bash deploy/install.sh
```

Перший запуск створить `.env` і зупиниться. Заповніть його тими самими значеннями, що й на Mac (`MOCK_LLM=0`):

```bash
nano .env
```

(Зберегти: `Ctrl+O`, `Enter`, вийти: `Ctrl+X`.) Потім ще раз:

```bash
bash deploy/install.sh
```

Має з'явитися `active (running)`.

## 4. Лише одна копія бота

Два процеси з одним токеном отримують кожен клік і відповідають з різних баз. Перед запуском на сервері зупиніть бота на Mac:

```bash
pkill -f "main.py"
```

Щоб перенести наявні опитування, скопіюйте `survey.db` з Mac на VM (кнопка **Upload file** у вікні SSH),
потім на VM: `sudo systemctl stop survey-bot && mv ~/survey.db ~/discord-survey-bot/ && sudo systemctl start survey-bot`.

## 5. Щоденна робота

| Дія | Команда на VM |
|---|---|
| Оновити код і перезапустити | `bash ~/discord-survey-bot/deploy/update.sh` |
| Живі логи | `journalctl -u survey-bot -f` |
| Статус | `systemctl status survey-bot` |
| Зупинити / запустити | `sudo systemctl stop survey-bot` / `sudo systemctl start survey-bot` |
| Резервна копія бази | `sqlite3 ~/discord-survey-bot/survey.db ".backup /tmp/survey-backup.db"`, потім **Download file** у вікні SSH |

systemd сам піднімає бота після збою (через 10 с) і після перезавантаження VM.
