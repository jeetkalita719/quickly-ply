"""Headless Chromium on this machine, phone-sized: the browser provider for running without Kernel, and
the tests' stand-in for it. Its live view is Chromium's own DevTools page for the browser's page, which opens only
on this machine.

Chromium is launched with a remote-debugging port, so the agent reaches it over CDP exactly as it
reaches Kernel.
"""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright


def _chromium_path() -> str:
    with sync_playwright() as pw:
        return pw.chromium.executable_path


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class LocalChromiumSession:
    def __init__(self, executable: str) -> None:
        self._profile_dir = Path(tempfile.mkdtemp(prefix="qp-chromium-"))
        port = _free_port()
        self._process = subprocess.Popen(
            [executable, "--headless=new", f"--remote-debugging-port={port}",
             f"--user-data-dir={self._profile_dir}", "--no-first-run", "--no-default-browser-check",
             "--window-size=390,844", "about:blank"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        self._cdp_url, page_id = self._wait_for_cdp(port)
        self._live_view_url = (f"http://127.0.0.1:{port}/devtools/inspector.html"
                               f"?ws=127.0.0.1:{port}/devtools/page/{page_id}")

    @staticmethod
    def _wait_for_cdp(port: int) -> tuple[str, str]:
        """The browser's CDP address and the ID of its page, once both are up."""
        deadline = time.monotonic() + 20
        while True:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/version", timeout=1) as r:
                    cdp_url = str(json.load(r)["webSocketDebuggerUrl"])
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/json/list", timeout=1) as r:
                    pages = [str(target["id"]) for target in json.load(r) if target["type"] == "page"]
                if pages:
                    return cdp_url, pages[0]
            except OSError:
                if time.monotonic() > deadline:
                    raise
            if time.monotonic() > deadline:
                raise TimeoutError("Chromium started without a page")
            time.sleep(0.1)

    @property
    def cdp_url(self) -> str:
        return self._cdp_url

    @property
    def live_view_url(self) -> str | None:
        return self._live_view_url

    def close(self) -> None:
        self._process.terminate()
        self._process.wait(timeout=10)
        shutil.rmtree(self._profile_dir, ignore_errors=True)


class LocalChromium:
    def __init__(self) -> None:
        self._executable = _chromium_path()

    def start_session(self, portal_session: str | None = None) -> LocalChromiumSession:
        assert portal_session is None, "Portal Sessions arrive with ticket 19"
        return LocalChromiumSession(self._executable)
