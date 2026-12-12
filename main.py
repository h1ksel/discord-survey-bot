"""Entry point: python3 main.py"""
from __future__ import annotations

import fcntl
import logging
import sys

from config import ConfigError, load_config


def main() -> int:
    try:
        config = load_config()
    except ConfigError as exc:
        # Friendly message instead of a traceback.
        print(f"Config error: {exc}", file=sys.stderr)
        return 1

    logging.basicConfig(
        level=config.log_level,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )

    lock = _single_instance_lock(config.db_path)
    if lock is None:
        print("Бот уже запущений в іншому вікні терміналу. Зупиніть його (Ctrl+C або pkill -f main.py) "
              "і запустіть знову.", file=sys.stderr)
        return 1

    from bot import SurveyBot  # imported late so config errors show first

    bot = SurveyBot(config)
    try:
        bot.run(config.discord_token, log_handler=None)
    except Exception as exc:  # e.g. invalid token, missing intents
        logging.getLogger("main").error("Bot stopped: %s", exc)
        return 1
    return 0


def _single_instance_lock(db_path: str):
    """Exclusive lock next to the database: a second copy of the bot refuses to start.

    Two copies with one token both receive every button click and answer from different states
    (e.g. «опитування недоступне»). The OS releases the lock automatically when the process dies.
    """
    handle = open(f"{db_path}.lock", "w")  # noqa: SIM115 - must stay open while the bot runs
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


if __name__ == "__main__":
    sys.exit(main())
