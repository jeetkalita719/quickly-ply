"""Link resolver: a real redirect is followed to where it ends up."""

from __future__ import annotations

import pytest

from quickly_ply.adapters.http_links import HttpLinkResolver

pytestmark = pytest.mark.smoke


def test_a_real_redirect_is_followed() -> None:
    # GitHub sends plain HTTP to HTTPS with a 301.
    assert HttpLinkResolver().resolve("http://github.com/") == "https://github.com/"


def test_a_link_that_cannot_be_followed_comes_back_unchanged() -> None:
    assert HttpLinkResolver().resolve("https://nonexistent.invalid/job") == "https://nonexistent.invalid/job"
