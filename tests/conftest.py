from __future__ import annotations

import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from quickly_ply.agent import Agent
from tests.standins.browser import LocalChromium, PortalSessionStore
from tests.standins.chat import InMemoryChat
from tests.standins.clock import ControllableClock
from tests.standins.files import InMemoryFileStore
from tests.standins.fixture_server import FixtureServer
from tests.standins.links import ShortLinks
from tests.standins.llm import ScriptedLLM

REPO = Path(__file__).parent.parent
SAMPLE_PROFILE = REPO / "profile.sample.json"
ME = 1001
STRANGER = 2002
START = datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)
# The key the stand-in browser encrypts Portal Sessions with.
PORTAL_SESSION_KEY = Fernet.generate_key()


@dataclass
class World:
    """The agent plus every stand-in a test drives it through."""

    agent: Agent
    chat: InMemoryChat
    llm: ScriptedLLM
    clock: ControllableClock
    fixtures: FixtureServer
    links: ShortLinks
    files: InMemoryFileStore


@pytest.fixture
def fixtures() -> Iterator[FixtureServer]:
    server = FixtureServer()
    yield server
    server.close()


@pytest.fixture(scope="session")
def portal_session_folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Where the stand-in browser keeps Portal Sessions. Each test's fixture server has a port of its own, so its
    tenants, and their Portal Sessions, are its own too."""
    return tmp_path_factory.mktemp("portal-sessions")


@pytest.fixture(scope="session")
def browser(portal_session_folder: Path) -> LocalChromium:
    return LocalChromium(PortalSessionStore(portal_session_folder, PORTAL_SESSION_KEY))


@pytest.fixture
def world(tmp_path: Path, fixtures: FixtureServer, browser: LocalChromium) -> Iterator[World]:
    chat, llm, clock, links = InMemoryChat(), ScriptedLLM(), ControllableClock(START), ShortLinks()
    # A copy, since the user can replace their Profile from chat.
    profile_file = tmp_path / "profile.json"
    shutil.copyfile(SAMPLE_PROFILE, profile_file)
    files = InMemoryFileStore()
    agent = Agent(
        profile_file=profile_file,
        data_dir=tmp_path,
        allowed_user_id=ME,
        chat=chat,
        browser=browser,
        links=links,
        llm=llm,
        files=files,
        clock=clock,
    )
    yield World(agent, chat, llm, clock, fixtures, links, files)
    agent.close()
