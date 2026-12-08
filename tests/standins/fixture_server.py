"""Serves the fixture forms over local HTTP and records everything they receive.

Each browser that visits gets a cookie naming it, so tests can tell which browser loaded or submitted a form.

A fixture can be put behind a portal's login. Each host the server is reached by is a portal tenant of its own, as
`acme.localhost` and `initech.localhost` are, so a login to one is no login to another.
"""

from __future__ import annotations

import itertools
import json
import secrets
import sys
import threading
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

FIXTURES = Path(__file__).parent.parent / "fixtures"
_BROWSER_COOKIE = "qp-browser"
# Names the variant of a fixture a visit gets, for the fixture's script to act on. See `FixtureServer.vary`.
_VARIANT_COOKIE = "qp-variant"
# Holds the browser's login to a tenant. It outlives the browser, as a portal's "keep me signed in" cookie does.
_LOGIN_COOKIE = "qp-portal-login"


class _QuietServer(ThreadingHTTPServer):
    def handle_error(self, request: Any, client_address: Any) -> None:
        # Closing a browser drops its keep-alive connections; that's expected, not worth a traceback.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


class FixtureServer:
    def __init__(self) -> None:
        self._received: dict[str, list[dict[str, Any]]] = {}
        self._visitors: dict[str, list[str]] = {}
        self._submitters: dict[str, list[str]] = {}
        self._final_clicks: dict[str, list[str]] = {}
        self._closed: set[str] = set()
        self._variants: dict[str, list[str]] = {}
        self._behind_login: set[str] = set()
        # The login cookies each tenant accepts, and every password typed into its sign-in page.
        self._logins: dict[str, set[str]] = {}
        self._passwords: list[str] = []
        behind_login, logins, passwords = self._behind_login, self._logins, self._passwords
        received, visitors, submitters, closed = self._received, self._visitors, self._submitters, self._closed
        variants = self._variants
        final_clicks = self._final_clicks
        browser_ids = (f"browser-{n}" for n in itertools.count(1))

        class Handler(BaseHTTPRequestHandler):
            def _browser(self) -> str | None:
                morsel = SimpleCookie(self.headers.get("Cookie", "")).get(_BROWSER_COOKIE)
                return morsel.value if morsel else None

            def _tenant(self) -> str:
                return self.headers.get("Host", "").lower()

            def _logged_in(self) -> bool:
                morsel = SimpleCookie(self.headers.get("Cookie", "")).get(_LOGIN_COOKIE)
                return morsel is not None and morsel.value in logins.get(self._tenant(), set())

            def do_GET(self) -> None:
                fixture = self.path.strip("/").split("?")[0]
                if fixture in closed:
                    # As a Google Form does once its owner stops accepting responses.
                    self.send_response(302)
                    self.send_header("Location", "/closedform")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if fixture in behind_login and not self._logged_in():
                    fixture = "portal-login"  # Shown in place of the page asked for, as a portal does.
                page = FIXTURES / f"{fixture}.html"
                if not page.is_file():
                    self.send_error(404)
                    return
                body = page.read_bytes()
                browser = self._browser()
                self.send_response(200)
                if browser is None:
                    browser = next(browser_ids)
                    self.send_header("Set-Cookie", f"{_BROWSER_COOKIE}={browser}; Path=/")
                if upcoming := variants.get(fixture):
                    variant = upcoming.pop(0) if len(upcoming) > 1 else upcoming[0]
                    self.send_header("Set-Cookie", f"{_VARIANT_COOKIE}={variant}; Path=/{fixture}")
                visitors.setdefault(fixture, []).append(browser)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                # A fixture's Submit posts its answers as JSON to /<fixture>/submit, and a click on a button the
                # agent must never press while filling posts the button's label to /<fixture>/final-click.
                fixture, _, action = self.path.strip("/").rpartition("/")
                length = int(self.headers.get("Content-Length", 0))
                if self.path == "/portal-login":
                    self._sign_in(parse_qs(self.rfile.read(length).decode()))
                    return
                body = json.loads(self.rfile.read(length))
                if action == "final-click":
                    final_clicks.setdefault(fixture, []).append(body)
                else:
                    received.setdefault(fixture, []).append(body)
                    submitters.setdefault(fixture, []).append(self._browser() or "unknown")
                self.send_response(204)
                self.end_headers()

            def _sign_in(self, form: dict[str, list[str]]) -> None:
                """Any email and password sign in, for this tenant only, and go back to the page asked for."""
                passwords.extend(form.get("password", []))
                token = secrets.token_hex(8)
                logins.setdefault(self._tenant(), set()).add(token)
                self.send_response(303)
                self.send_header("Set-Cookie", f"{_LOGIN_COOKIE}={token}; Path=/; Max-Age=86400")
                self.send_header("Location", form.get("next", ["/"])[0])
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self._httpd = _QuietServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()

    def url(self, fixture: str, tenant: str | None = None) -> str:
        """The fixture's address, at `<tenant>.localhost` if a tenant is named. Chromium sends every `.localhost`
        host to this machine, so each tenant is a host of its own on the same server."""
        host, port = self._httpd.server_address[:2]
        name = str(host) if tenant is None else f"{tenant}.localhost"
        return f"http://{name}:{port}/{fixture}"

    def require_login(self, fixture: str) -> None:
        """From now on the fixture shows a portal's sign-in page instead, to a browser not signed in to the tenant."""
        self._behind_login.add(fixture)

    def expire_logins(self) -> None:
        """Every login so far stops working, as a portal's sessions do when they expire."""
        self._logins.clear()

    def passwords(self) -> list[str]:
        """Every password typed into a sign-in page, in order."""
        return list(self._passwords)

    def close_form(self, fixture: str) -> None:
        """From now on the fixture redirects to `/closedform`, the way a closed Google Form does."""
        self._closed.add(fixture)

    def vary(self, fixture: str, *variants: str) -> None:
        """From the next visit on, each visit to the fixture gets the next of `variants`, and the last one keeps
        being used. The fixture's script reads it from the `qp-variant` cookie."""
        self._variants[fixture] = list(variants)

    def submissions(self, fixture: str) -> list[dict[str, Any]]:
        return self._received.get(fixture, [])

    def visitors(self, fixture: str) -> list[str]:
        """The browser behind each page load of the fixture, in order."""
        return self._visitors.get(fixture, [])

    def submitters(self, fixture: str) -> list[str]:
        """The browser behind each submission the fixture received, in order."""
        return self._submitters.get(fixture, [])

    def final_clicks(self, fixture: str) -> list[str]:
        """The label of each button the fixture marks final that was clicked, in order."""
        return self._final_clicks.get(fixture, [])

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
