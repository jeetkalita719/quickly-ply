"""Controllable clock: the test stand-in for the system clock."""

from __future__ import annotations

from datetime import datetime, timedelta


class ControllableClock:
    def __init__(self, start: datetime) -> None:
        assert start.tzinfo is not None, "the clock deals in timezone-aware times"
        self._now = start

    def now(self) -> datetime:
        return self._now

    def advance(self, by: timedelta) -> None:
        self._now += by
