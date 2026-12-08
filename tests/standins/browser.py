"""The test stand-in for the cloud browser provider is local Chromium, which is also a real adapter for
running the agent on a laptop without Kernel.

Its live view is Chromium's DevTools page for the browser, so a test acts in the live view, as the user would, by
connecting to the browser that link points at.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Page, sync_playwright

from quickly_ply.adapters.local_chromium import LocalChromium, LocalChromiumSession, PortalSessionStore

__all__ = ["LocalChromium", "LocalChromiumSession", "close_browser", "in_live_view", "log_in", "PortalSessionStore",
           "solve_captcha"]


@contextmanager
def in_live_view(live_view_url: str) -> Iterator[Page]:
    """The page the live view shows, for acting in it as the user would."""
    with sync_playwright() as pw:
        yield pw.chromium.connect_over_cdp(_browser_address(live_view_url)).contexts[0].pages[0]


def solve_captcha(live_view_url: str) -> None:
    """Tick the fixture CAPTCHA's "I'm not a robot" box in the live view."""
    with in_live_view(live_view_url) as page:
        page.frame_locator("iframe[title=reCAPTCHA]").get_by_label("I'm not a robot").check()


def log_in(live_view_url: str, password: str = "correct-horse-battery") -> None:
    """Sign in to the fixture portal in the live view, as the user would, and wait to be let in."""
    with in_live_view(live_view_url) as page:
        page.get_by_label("Email Address").fill("asha.verma.sample@example.com")
        page.get_by_label("Password").fill(password)
        with page.expect_navigation():
            page.get_by_role("button", name="Sign In").click()
        page.wait_for_load_state("load")


def close_browser(live_view_url: str) -> None:
    """Shut down the browser the live view shows, as a cloud browser does when its session times out."""
    with sync_playwright() as pw:
        browser = pw.chromium.connect_over_cdp(_browser_address(live_view_url))
        browser.new_browser_cdp_session().send("Browser.close")


def _browser_address(live_view_url: str) -> str:
    # The DevTools page names the page it shows as `ws=<host>:<port>/devtools/page/<id>`.
    [page_socket] = parse_qs(urlsplit(live_view_url).query)["ws"]
    return f"http://{page_socket.split('/')[0]}"
