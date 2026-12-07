"""Ticket 14: a resume link to the Tailored Resume in the file store, and a nightly backup of the tracker."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from datetime import timedelta
from pathlib import Path

from quickly_ply.agent import Agent
from quickly_ply.lifecycle import Status
from tests.conftest import ME, World
from tests.standins.browser import LocalChromium
from tests.test_tailored_resume import SELECTION, UPLOAD_FORM_PLAN


def _review(world: World, query: str = "") -> None:
    world.llm.script(UPLOAD_FORM_PLAN, SELECTION)
    world.chat.user_sends(ME, world.fixtures.url("resume-link-form") + query)
    world.agent.run_until_idle()


def test_a_resume_link_field_gets_a_share_link_to_the_tailored_resume(world: World) -> None:
    _review(world)
    review = world.chat.sent[-1]
    assert review.document is not None

    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()

    [submission] = world.fixtures.submissions("resume-link-form")
    assert submission["full_name"] == "Asha Verma"
    assert world.files.open_shared(submission["resume_link"]) == review.document.content


def test_the_review_shows_the_share_link_is_open_to_anyone_who_has_it(world: World) -> None:
    _review(world)

    review = world.chat.sent[-1]
    assert review.document is not None
    [link] = [line.split(": ", 1)[1].removesuffix(", open to anyone with the link")
              for line in review.text.splitlines() if line.startswith("• Resume (Google Drive link): ")]
    assert world.files.open_shared(link) == review.document.content
    assert (f"Tailored Resume, attached:\n• Resume (Google Drive link): {link}, open to anyone with the link\n"
            'Moved up: Nimbus Analytics "Wrote evaluation harnesses in pytest…"') in review.text


def test_a_handoff_offers_the_share_link_to_copy(world: World) -> None:
    _review(world, "?reject-link")
    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    handoff = world.chat.sent[-1]
    assert handoff.document is not None
    *_, link = handoff.copyable
    assert world.files.open_shared(link) == handoff.document.content


def _tracked_urls(backup: bytes, tmp_path: Path) -> list[str]:
    """The Apply URLs a tracker database backup holds, read back the way it would be restored."""
    restored = tmp_path / "restored.sqlite3"
    restored.write_bytes(backup)
    with closing(sqlite3.connect(restored)) as db:
        return [url for (url,) in db.execute("SELECT apply_url FROM applications ORDER BY id")]


def test_each_night_a_backup_of_the_tracker_lands_in_the_file_store(world: World, tmp_path: Path) -> None:
    url = world.fixtures.url("closed-job")
    world.chat.user_sends(ME, url)
    world.agent.run_until_idle()  # 15:00 IST on Dec 1.
    world.clock.advance(timedelta(hours=11))  # 02:00 IST on Dec 2.
    world.agent.run_until_idle()
    assert world.files.stored() == []

    world.clock.advance(timedelta(hours=2))  # 04:00 IST: past the nightly time.
    world.agent.run_until_idle()
    world.agent.run_until_idle()

    [(name, backup)] = world.files.stored()
    assert name == "tracker-2026-12-02.sqlite3"
    assert _tracked_urls(backup, tmp_path) == [url]

    world.clock.advance(timedelta(days=1))
    world.agent.run_until_idle()
    assert [name for name, _ in world.files.stored()] == ["tracker-2026-12-02.sqlite3", "tracker-2026-12-03.sqlite3"]


def test_a_night_missed_while_the_agent_was_down_is_backed_up_when_it_starts(
    world: World, tmp_path: Path, browser: LocalChromium
) -> None:
    world.clock.advance(timedelta(hours=13))  # 04:00 IST on Dec 2.
    world.agent.run_until_idle()
    world.agent.close()  # Down from just after the Dec 2 backup until 05:00 IST on Dec 4.
    world.clock.advance(timedelta(days=2, hours=1))

    restarted = Agent(profile_file=tmp_path / "profile.json", data_dir=tmp_path, allowed_user_id=ME,
                      chat=world.chat, browser=browser, links=world.links, llm=world.llm, files=world.files,
                      clock=world.clock)
    restarted.run_until_idle()
    restarted.run_until_idle()

    assert [name for name, _ in world.files.stored()] == ["tracker-2026-12-02.sqlite3", "tracker-2026-12-04.sqlite3"]


def test_a_backup_that_fails_is_reported_once_and_tried_again_hourly(world: World) -> None:
    world.files.unavailable = True
    world.clock.advance(timedelta(hours=13))  # 04:00 IST on Dec 2.
    world.agent.run_until_idle()
    world.agent.run_until_idle()
    world.clock.advance(timedelta(hours=1))
    world.agent.run_until_idle()

    [notice] = world.chat.sent
    assert notice.text == ("Last night's backup of your tracker didn't go through (ConnectionError: the file store "
                           "is unreachable). I'll keep trying every hour.")
    assert world.files.stored() == []

    world.files.unavailable = False
    world.clock.advance(timedelta(minutes=59))
    world.agent.run_until_idle()
    assert world.files.stored() == []
    world.clock.advance(timedelta(minutes=1))
    world.agent.run_until_idle()
    assert [name for name, _ in world.files.stored()] == ["tracker-2026-12-02.sqlite3"]
    assert world.chat.sent == [notice]
