"""Kernel: a phone-sized session with a live-view URL, and a Portal Session saved by one browser and reused by
the next."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable

import pytest
from kernel import Kernel
from playwright.sync_api import Page, sync_playwright

from quickly_ply.adapters.kernel import KernelBrowser
from tests.smoke.conftest import require

pytestmark = pytest.mark.smoke

SITE = "https://example.com/"


def _in_page[T](cdp_url: str, use: Callable[[Page], T]) -> T:
    with sync_playwright() as pw:
        context = pw.chromium.connect_over_cdp(cdp_url).contexts[0]
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(SITE)
        return use(page)


def test_kernel_sessions_are_phone_sized_with_a_live_view_and_reuse_a_saved_portal_session() -> None:
    env = require("KERNEL_API_KEY")
    client = Kernel(api_key=env["KERNEL_API_KEY"])
    browser = KernelBrowser(client)
    portal = f"qp-smoke-{uuid.uuid4().hex[:8]}"
    marker = uuid.uuid4().hex
    try:
        first = browser.start_session(portal_session=portal)
        try:
            assert first.live_view_url and first.live_view_url.startswith("https://")
            width = _in_page(first.cdp_url, lambda page: page.evaluate("window.innerWidth"))
            assert width == 390
            # A cookie that outlives the session, like a portal's login cookie.
            _in_page(first.cdp_url, lambda page: page.context.add_cookies([
                {"name": "qp_smoke", "value": marker, "url": SITE, "expires": time.time() + 3600}]))
        finally:
            first.close()

        found = ""
        for _ in range(6):  # The profile is saved as the first browser is deleted; give it a moment.
            second = browser.start_session(portal_session=portal)
            try:
                cookies = _in_page(second.cdp_url, lambda page: page.context.cookies(SITE))
            finally:
                second.close()
            found = next((c["value"] for c in cookies if c["name"] == "qp_smoke"), "")
            if found:
                break
            time.sleep(5)
        assert found == marker
    finally:
        client.profiles.delete(portal)
