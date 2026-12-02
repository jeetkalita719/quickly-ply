"""Contract smoke tests: one real round-trip with each real adapter, proving it behaves like its stand-in.

They use real accounts and cost a little, so they never run by default. Run them by hand:

    uv run --env-file .env pytest -m smoke -s

A test whose secrets aren't set is skipped. Stop the deployed bot first (`fly scale count 0`): Telegram lets
only one client long-poll a bot at a time.
"""

from __future__ import annotations

import os

import pytest


def require(*names: str) -> dict[str, str]:
    """The named environment variables, or skip the test if any is unset."""
    missing = [name for name in names if not os.environ.get(name)]
    if missing:
        pytest.skip(f"set {', '.join(missing)} to run this smoke test")
    return {name: os.environ[name] for name in names}
