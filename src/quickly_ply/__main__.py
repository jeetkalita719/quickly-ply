"""Runs the agent: `python -m quickly_ply`, configured from environment variables (see `.env.example`)."""

from __future__ import annotations

import logging
import os
import sys
import time

from quickly_ply.adapters.telegram import TelegramError
from quickly_ply.agent import Agent
from quickly_ply.config import Config, ConfigError, load_config
from quickly_ply.ports import Outgoing
from quickly_ply.profile import ProfileError

log = logging.getLogger("quickly_ply")

PROFILE_RETRY_SECONDS = 30
ERROR_PAUSE_SECONDS = 10


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # One line per long poll otherwise.
    try:
        config = load_config(os.environ)
    except ConfigError as e:
        sys.exit(f"quickly-ply can't start: {e}")
    agent = _start_agent(config)
    log.info("Running: %s", config.description)
    try:
        while True:
            try:
                agent.run_until_idle()
            except TelegramError as e:
                # The chat itself is what failed, so there's no one to tell.
                log.warning("Telegram unavailable: %s", e)
                time.sleep(ERROR_PAUSE_SECONDS)
            except Exception as e:
                # One failure must not stop the bot. Ticket 08 turns failures into Needs Me with a handoff.
                log.exception("Work stopped by an error")
                _tell(config, f"Something went wrong, and I've carried on: {type(e).__name__}: {str(e)[:300]}")
                time.sleep(ERROR_PAUSE_SECONDS)
    finally:
        agent.close()  # A browser left open on a CAPTCHA would otherwise outlive the bot.


def _start_agent(config: Config) -> Agent:
    """The agent, once the Profile on the volume is readable. Until then, wait, and tell the user why."""
    told = ""
    while True:
        try:
            return Agent(profile_file=config.profile_file, data_dir=config.data_dir,
                         allowed_user_id=config.allowed_user_id, chat=config.chat, browser=config.browser,
                         links=config.links, llm=config.llm, files=config.files, clock=config.clock)
        except ProfileError as e:
            if str(e) != told:
                log.error("Waiting for a valid Profile: %s", e)
                _tell(config, f"I'm waiting for a valid Profile: {e}")
                told = str(e)
            time.sleep(PROFILE_RETRY_SECONDS)


def _tell(config: Config, text: str) -> None:
    try:
        config.chat.send(Outgoing(text))
    except Exception:
        log.exception("Couldn't send a message to the user")


if __name__ == "__main__":
    main()
