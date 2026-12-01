"""Serves the fixture forms over local HTTP and records everything they receive."""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent.parent / "fixtures"


class _QuietServer(ThreadingHTTPServer):
    def handle_error(self, request: Any, client_address: Any) -> None:
        # Closing a browser drops its keep-alive connections; that's expected, not worth a traceback.
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


class FixtureServer:
    def __init__(self) -> None:
        self._received: dict[str, list[dict[str, Any]]] = {}
        received = self._received

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                page = FIXTURES / f"{self.path.strip('/').split('?')[0]}.html"
                if not page.is_file():
                    self.send_error(404)
                    return
                body = page.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                # A fixture's Submit posts its answers as JSON to /<fixture>/submit.
                fixture = self.path.strip("/").removesuffix("/submit")
                length = int(self.headers.get("Content-Length", 0))
                received.setdefault(fixture, []).append(json.loads(self.rfile.read(length)))
                self.send_response(204)
                self.end_headers()

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self._httpd = _QuietServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()

    def url(self, fixture: str) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host!s}:{port}/{fixture}"

    def submissions(self, fixture: str) -> list[dict[str, Any]]:
        return self._received.get(fixture, [])

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
