"""Kernel cloud browsers, phone-sized and in kiosk mode so the live view is usable on a phone (ADR-0005)."""

from __future__ import annotations

from kernel import Kernel, omit
from kernel.types import BrowserCreateResponse
from kernel.types.shared_params import BrowserProfile, BrowserViewport

# Phone-sized: at this viewport the live view fills an iPhone screen, and portals serve their mobile layout.
VIEWPORT: BrowserViewport = {"width": 390, "height": 844}
SESSION_TIMEOUT_SECONDS = 15 * 60


class KernelSession:
    def __init__(self, client: Kernel, browser: BrowserCreateResponse) -> None:
        self._client = client
        self._browser = browser

    @property
    def cdp_url(self) -> str:
        return self._browser.cdp_ws_url

    @property
    def live_view_url(self) -> str | None:
        return self._browser.browser_live_view_url

    def close(self) -> None:
        # Deleting the browser is also what saves its state into a Portal Session's profile.
        self._client.browsers.delete_by_id(self._browser.session_id)


class KernelBrowser:
    def __init__(self, client: Kernel) -> None:
        self._client = client

    def start_session(self, portal_session: str | None = None) -> KernelSession:
        """A fresh browser. A Portal Session is a named Kernel profile: the browser starts from it, and
        whatever happens in the browser (a new login, refreshed cookies) is saved back into it on close."""
        profile: BrowserProfile | None = None
        if portal_session is not None:
            if portal_session not in {p.name for p in self._client.profiles.list()}:
                self._client.profiles.create(name=portal_session)
            profile = {"name": portal_session, "save_changes": True}
        browser = self._client.browsers.create(timeout_seconds=SESSION_TIMEOUT_SECONDS, viewport=VIEWPORT,
                                               kiosk_mode=True, profile=omit if profile is None else profile)
        return KernelSession(self._client, browser)
