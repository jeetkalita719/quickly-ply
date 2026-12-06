"""Telegram: a real message reaches the user's phone, and the user's reply comes back."""

from __future__ import annotations

import time

import pytest

from quickly_ply.adapters.telegram import TelegramChat
from quickly_ply.ports import Button, ButtonTapped, Outgoing, Update
from tests.smoke.conftest import require

pytestmark = pytest.mark.smoke

# A 1x1 PNG.
PIXEL = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                      "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


def test_a_message_round_trips_through_telegram() -> None:
    env = require("TELEGRAM_BOT_TOKEN", "TELEGRAM_USER_ID")
    chat = TelegramChat(env["TELEGRAM_BOT_TOKEN"], allowed_user_id=int(env["TELEGRAM_USER_ID"]), poll_seconds=5)
    chat.send(Outgoing("quickly-ply smoke test: a photo upload.", photos=(PIXEL,)))
    chat.send(Outgoing("quickly-ply smoke test: tap the button within 2 minutes.",
                       buttons=(Button("Tap me", "smoke:tapped"),)))

    tapped = ButtonTapped(int(env["TELEGRAM_USER_ID"]), "smoke:tapped")
    received: list[Update] = []
    deadline = time.monotonic() + 120
    # Older updates may arrive first; only this test's tap answers it.
    while tapped not in received and time.monotonic() < deadline:
        received += chat.receive()
    assert tapped in received
    chat.send(Outgoing("Smoke test passed ✓"))
