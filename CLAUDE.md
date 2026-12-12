# CLAUDE.md — AI Feedback & Survey Discord Bot

## Language rules (critical)
- Replies to the developer (H1KSI): **Russian**.
- Everything the bot shows in Discord: **natural, polite Ukrainian** (commands, embeds, buttons, modals, LLM-generated questions, errors, CSV headers). All UI strings live in `texts.py`.
- Code, identifiers, docstrings, comments: **English**, concise.

## Workflow
- Work strictly one step at a time; never dump the whole implementation. Wait for confirmation before the next step.
- Step order: setup -> admin draft & approval -> basic DM/thread interview -> single-call LLM brain + 4 edge cases -> voice STT -> summary, anonymity, persistence, CSV export.
- Keep code modular and explainable: the developer must be able to explain every part.
- After each step: run `pytest` (MOCK_LLM=1), then `/code-review`.
- After EVERY code change, end the reply with the full restart command (no comments inside commands):
  ```
  pkill -f "main.py"
  cd /Users/Dmytro/Documents/GitHub/discord-survey-bot
  git pull
  source .venv/bin/activate
  python main.py
  ```

## Architecture
- `brain.py`, `summary.py`, `schemas.py`, `db.py`, `llm.py` must NOT import `discord`.
- At most ONE Gemini analysis call per respondent message; `стоп`/`пропустити` handled in Python without LLM.
- All Gemini outputs validated with Pydantic v2; retry once on bad JSON, then fall back to "uncertain".
- Counts in summaries are computed in Python, never by the LLM. Quotes are verified as substrings.
- Every admin command, button and modal checks admin rights in code (`permissions.py`).
- Anonymous surveys: strip user ids/usernames before any LLM call or export.

## Developer environment
- Developer works on **macOS** (zsh, Homebrew). Local clone: `/Users/Dmytro/Documents/GitHub/discord-survey-bot` — use this path in instructions.
- Give mac-specific instructions (`brew install python@3.12 ffmpeg`, `python3`, `cp`).

## Commands
- Install: `pip install -r requirements.txt`
- Run bot: `python main.py`
- Tests (offline): `MOCK_LLM=1 pytest`
- Tests (live Gemini, uses quota): `MOCK_LLM=0 pytest -m live`

## Secrets
- Never commit `.env`, tokens or keys. Only `.env.example` with empty values.
