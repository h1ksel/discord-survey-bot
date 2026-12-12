<p align="center">
  <img src="docs/social-preview.png" alt="AI-бот опитувань для Discord" width="760">
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/discord.py-2.7-5865F2?logo=discord&logoColor=white" alt="discord.py 2.7">
  <img src="https://img.shields.io/badge/Google%20Gemini-structured%20JSON-8E75B2?logo=googlegemini&logoColor=white" alt="Gemini">
  <img src="https://img.shields.io/badge/tests-199%20passed-3BA55C" alt="tests">
  <img src="https://img.shields.io/badge/UI-українською-FFD500" alt="UI українською">
  <img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT">
</p>

> **EN:** AI survey bot for Discord: Gemini drafts questions, interviews members by text or voice, and returns a verified report and Excel. UI in Ukrainian.  

# AI-бот опитувань для Discord

Інтерв'ю замість анкет: бот складає питання, розмовляє з кожним учасником і віддає звіт та Excel.

## Що вміє

- Складає опитування з опису задачі (текст або голос)
- Проводить інтерв'ю в приватній гілці, розуміє голосові
- Уточнює, ловить суперечності, відповідає на зустрічні запитання
- Звіт без вигадок: числа рахує Python, цитати перевірені
- Excel з підсумком ШІ і CSV
- Анонімність: імена ніколи не йдуть у ШІ

## Як це працює

```mermaid
flowchart LR
    A["Адмін<br/>/survey + опис"] --> B["Gemini<br/>чернетка питань"]
    B --> C{"Узгодити?"}
    C -- "Змінити / Переробити" --> B
    C -- "Узгодити" --> D["Пост із кнопкою<br/>«Пройти опитування»"]
    D --> E["Інтерв'ю<br/>приватна гілка, текст або голос"]
    E --> F["SQLite<br/>відповіді й статуси"]
    F --> G["/summary<br/>звіт .md"]
    F --> H["/export<br/>.xlsx + .csv"]
```

<details>
<summary><b>Скриншоти</b> — пост, інтерв'ю, голосове, уточнення, звіт, Excel</summary>

<table>
  <tr><td width="34%"><b>Пост опитування</b><br><sub>кнопка «Пройти опитування»</sub></td><td><img src="docs/screenshots/01-survey-post.png" alt="Пост опитування"></td></tr>
  <tr><td width="34%"><b>Інтерв'ю</b><br><sub>приватна гілка, питання по одному</sub></td><td><img src="docs/screenshots/02-interview-thread.png" alt="Інтерв'ю"></td></tr>
  <tr><td width="34%"><b>Голосове</b><br><sub>«Я почув: …»</sub></td><td><img src="docs/screenshots/03-voice.png" alt="Голосове"></td></tr>
  <tr><td width="34%"><b>Уточнення</b><br><sub>неповна відповідь → варіанти</sub></td><td><img src="docs/screenshots/04-followup.png" alt="Уточнення"></td></tr>
  <tr><td width="34%"><b>/summary</b><br><sub>звіт з цифрами й цитатами</sub></td><td><img src="docs/screenshots/05-summary.png" alt="/summary"></td></tr>
  <tr><td width="34%"><b>/export</b><br><sub>аркуш Excel «Підсумок»</sub></td><td><img src="docs/screenshots/06-excel-summary.png" alt="/export"></td></tr>
</table>
</details>

## Складні випадки

Один виклик ШІ на повідомлення, рішення ухвалює Python.

| Ситуація | Що робить бот |
|---|---|
| Неповна відповідь («довго») | Уточнює з варіантами: «5, 10, 20 хв чи більше?» |
| Кілька відповідей одразу | Зараховує всі й пропускає вже відповідені питання |
| Суперечність («щодня» → «майже не ходжу») | Цитує обидві фрази й питає, що вірно |
| Зустрічне запитання | Відповідає, перефразовує питання, передає запитання організаторам |

## Команди

| Команда | Хто | Що робить |
|---|---|---|
| `/setup` | адмін | Роль, канали й права сервера |
| `/survey` | адмін | Нове опитування з тексту або голосового |
| `/participate` | усі | Активні опитування |
| `/summary` | адмін | Звіт `.md` у `#підсумки` |
| `/export` | адмін | `.xlsx` + `.csv` у `#підсумки` |
| `/close` | адмін | Закрити опитування |

Встановлення: [docs/SETUP.md](docs/SETUP.md) · Хостинг 24/7: [docs/DEPLOY.md](docs/DEPLOY.md) · Деталі й архітектура: [docs/DETAILS.md](docs/DETAILS.md)

<sub>Розроблено за допомогою Claude (Anthropic).</sub>
