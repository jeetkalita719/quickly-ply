"""Headless Chromium on this machine, phone-sized: the browser provider for running without Kernel, and
the tests' stand-in for it. Its live view is Chromium's own DevTools page for the browser's page, which opens only
on this machine.

Chromium is launched with a remote-debugging port, so the agent reaches it over CDP exactly as it
reaches Kernel.

A Portal Session is kept as a file in a folder: the cookies a browser started from it held when it closed, encrypted
with a key, as Kernel keeps a profile.
"""

from __future__ import annotations

import json
import re
import shutil
import socket
import subprocess
import tempfile
import time
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet
from playwright.sync_api import BrowserContext, sync_playwright


def _chromium_path() -> str:
    with sync_playwright() as pw:
        return pw.chromium.executable_path


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _in_context[T](cdp_url: str, use: Callable[[BrowserContext], T]) -> T:
    """Do `use` on the browser's context, from a thread of its own: Playwright's sync API runs once per thread, and
    the caller may be using it already."""
    def run() -> T:
        with sync_playwright() as pw:
            return use(pw.chromium.connect_over_cdp(cdp_url).contexts[0])

    with ThreadPoolExecutor(max_workers=1) as thread:
        return thread.submit(run).result()


class PortalSessionStore:
    """Portal Sessions on disk, one file each, encrypted with the key so a copy of the folder holds no login."""

    def __init__(self, folder: Path, key: str | bytes) -> None:
        self._folder = folder
        self._fernet = Fernet(key)  # Rejects a key that isn't a Fernet key, before anything is stored with it.

    def load(self, name: str) -> list[Any]:
        """The Portal Session's cookies, none if it is new."""
        file = self._file(name)
        return list(json.loads(self._fernet.decrypt(file.read_bytes()))) if file.is_file() else []

    def save(self, name: str, cookies: list[Any]) -> None:
        self._folder.mkdir(parents=True, exist_ok=True)
        self._file(name).write_bytes(self._fernet.encrypt(json.dumps(cookies).encode()))

    def _file(self, name: str) -> Path:
        assert re.fullmatch(r"[A-Za-z0-9_.-]+", name), f"{name!r} isn't a Portal Session name"
        return self._folder / f"{name}.portal"


class LocalChromiumSession:
    def __init__(self, executable: str, portal_sessions: PortalSessionStore | None = None,
                 portal_session: str | None = None) -> None:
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
        self._portal_sessions = portal_sessions
        self._portal_session = portal_session
        if portal_sessions is not None and portal_session is not None:
            if cookies := portal_sessions.load(portal_session):
                _in_context(self._cdp_url, lambda context: context.add_cookies(cookies))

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
                pass  # Not listening yet.
            if time.monotonic() > deadline:
                raise TimeoutError("Chromium didn't start with a page")
            time.sleep(0.1)

    @property
    def cdp_url(self) -> str:
        return self._cdp_url

    @property
    def live_view_url(self) -> str | None:
        return self._live_view_url

    def close(self) -> None:
        """Close the browser, first saving its cookies into the Portal Session it started from, as Kernel does."""
        if self._portal_sessions is not None and self._portal_session is not None and self._process.poll() is None:
            # A browser that has gone, such as one shut down in the live view, has nothing to save.
            with suppress(Exception):
                cookies = _in_context(self._cdp_url, lambda context: context.cookies())
                self._portal_sessions.save(self._portal_session, list(cookies))
        self._process.terminate()
        self._process.wait(timeout=10)
        shutil.rmtree(self._profile_dir, ignore_errors=True)


class LocalChromium:
    """Local Chromium sessions. Portal Sessions need `portal_sessions`; without one, a browser can't start from one."""

    def __init__(self, portal_sessions: PortalSessionStore | None = None) -> None:
        self._executable = _chromium_path()
        self._portal_sessions = portal_sessions

    def start_session(self, portal_session: str | None = None) -> LocalChromiumSession:
        assert portal_session is None or self._portal_sessions is not None, "Portal Sessions need a store"
        return LocalChromiumSession(self._executable, self._portal_sessions, portal_session)
