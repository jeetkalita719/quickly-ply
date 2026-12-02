"""Serves the fixture forms over local HTTP and records everything they receive.

Each browser that visits gets a cookie naming it, so tests can tell which browser loaded or submitted a form.
Short links redirect to a fixture, the way a link shortener does.
"""

from __future__ import annotations

import itertools
import json
import sys
import threading
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent.parent / "fixtures"
_BROWSER_COOKIE = "qp-browser"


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
        self._short_links: dict[str, str] = {}
        received, visitors, submitters, short_links = (self._received, self._visitors, self._submitters,
                                                       self._short_links)
        browser_ids = (f"browser-{n}" for n in itertools.count(1))

        class Handler(BaseHTTPRequestHandler):
            def _browser(self) -> str | None:
                morsel = SimpleCookie(self.headers.get("Cookie", "")).get(_BROWSER_COOKIE)
                return morsel.value if morsel else None

            def do_GET(self) -> None:
                if target := short_links.get(self.path):
                    self.send_response(302)
                    self.send_header("Location", target)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                fixture = self.path.strip("/").split("?")[0]
                page = FIXTURES / f"{fixture}.html"
                if not page.is_file():
                    self.send_error(404)
                    return
                body = page.read_bytes()
                self.send_response(200)
                # Intake fetches a page to learn its Apply URL; only a browser's page loads count as visits.
                if "Chrome" in self.headers.get("User-Agent", ""):
                    browser = self._browser()
                    if browser is None:
                        browser = next(browser_ids)
                        self.send_header("Set-Cookie", f"{_BROWSER_COOKIE}={browser}; Path=/")
                    visitors.setdefault(fixture, []).append(browser)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                # A fixture's Submit posts its answers as JSON to /<fixture>/submit.
                fixture = self.path.strip("/").removesuffix("/submit")
                length = int(self.headers.get("Content-Length", 0))
                received.setdefault(fixture, []).append(json.loads(self.rfile.read(length)))
                submitters.setdefault(fixture, []).append(self._browser() or "unknown")
                self.send_response(204)
                self.end_headers()

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self._httpd = _QuietServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()

    def url(self, fixture: str) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host!s}:{port}/{fixture}"

    def short_link(self, name: str, to: str) -> str:
        """A link that redirects to the fixture path `to`, such as "google-form?utm_source=whatsapp"."""
        self._short_links[f"/s/{name}"] = f"/{to}"
        return self.url(f"s/{name}")

    def submissions(self, fixture: str) -> list[dict[str, Any]]:
        return self._received.get(fixture, [])

    def visitors(self, fixture: str) -> list[str]:
        """The browser behind each page load of the fixture, in order. Requests from anything but Chromium
        (such as Intake resolving a link) aren't counted."""
        return self._visitors.get(fixture, [])

    def submitters(self, fixture: str) -> list[str]:
        """The browser behind each submission the fixture received, in order."""
        return self._submitters.get(fixture, [])

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
