"""Entry point: python3 main.py"""
from __future__ import annotations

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

    from bot import SurveyBot  # imported late so config errors show first

    bot = SurveyBot(config)
    try:
        bot.run(config.discord_token, log_handler=None)
    except Exception as exc:  # e.g. invalid token, missing intents
        logging.getLogger("main").error("Bot stopped: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
