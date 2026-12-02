"""The agent starts from a Profile file, which is validated before anything is filled from it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from quickly_ply.agent import Agent
from quickly_ply.profile import ProfileError
from tests.conftest import ME, SAMPLE_PROFILE, START
from tests.standins.browser import LocalChromium
from tests.standins.chat import InMemoryChat
from tests.standins.clock import ControllableClock
from tests.standins.files import InMemoryFileStore
from tests.standins.links import ShortLinks
from tests.standins.llm import ScriptedLLM


def _start_agent(profile_file: Path, data_dir: Path, browser: LocalChromium) -> Agent:
    return Agent(profile_file=profile_file, data_dir=data_dir, allowed_user_id=ME, chat=InMemoryChat(),
                 browser=browser, links=ShortLinks(), llm=ScriptedLLM(), files=InMemoryFileStore(), clock=ControllableClock(START))


def test_an_invalid_profile_file_stops_the_agent_with_every_problem_named(
    tmp_path: Path, browser: LocalChromium
) -> None:
    profile = json.loads(SAMPLE_PROFILE.read_text(encoding="utf-8"))
    profile["contact"]["email"] = "asha.verma at example"
    profile["contact"]["linkdin"] = profile["contact"].pop("linkedin")
    profile["master_resume"]["projects"][1]["id"] = "exp-1"
    profile_file = tmp_path / "profile.json"
    profile_file.write_text(json.dumps(profile), encoding="utf-8")

    with pytest.raises(ProfileError) as error:
        _start_agent(profile_file, tmp_path, browser)

    message = str(error.value)
    assert "contact.email" in message
    assert "contact.linkdin" in message
    assert "repeated: exp-1" in message


def test_a_profile_file_that_is_not_json_stops_the_agent(tmp_path: Path, browser: LocalChromium) -> None:
    profile_file = tmp_path / "profile.json"
    profile_file.write_text('{"contact": {', encoding="utf-8")

    with pytest.raises(ProfileError, match="isn't valid JSON"):
        _start_agent(profile_file, tmp_path, browser)
