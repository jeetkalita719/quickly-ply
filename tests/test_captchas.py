"""Ticket 18: CAPTCHAs through live view."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Error as PlaywrightError

from quickly_ply.agent import Agent
from quickly_ply.lifecycle import ConfirmedBy, Status
from quickly_ply.ports import Outgoing
from tests.conftest import ME, SAMPLE_PROFILE, World
from tests.standins.browser import LocalChromium, LocalChromiumSession, close_browser, solve_captcha
from tests.standins.files import InMemoryFileStore
from tests.test_submitting import APPROVED_ANSWERS
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN


def _live_view_link(prompt: Outgoing) -> str:
    return prompt.text.splitlines()[-1]


def _meet_the_gate_while_filling(world: World, plan: dict[str, Any] = GOOGLE_FORM_PLAN) -> Outgoing:
    world.llm.script(plan)
    world.chat.user_sends(ME, world.fixtures.url("google-form") + "?captcha-gate")
    world.agent.run_until_idle()
    return world.chat.sent[-1]


def test_a_captcha_while_filling_sends_a_live_view_link_and_waits_in_awaiting_input(world: World) -> None:
    prompt = _meet_the_gate_while_filling(world)

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT
    assert [t.status for t in application.history] == [Status.QUEUED, Status.FILLING, Status.AWAITING_INPUT]
    assert prompt.text.startswith(
        f"{application.apply_url}: a CAPTCHA is in the way. Solve it in the live view and I'll carry on from there:\n")
    assert _live_view_link(prompt).startswith("http://127.0.0.1:")
    assert world.llm.requests == []  # Nothing is planned until the form can be seen.


def test_filling_waits_until_the_captcha_is_solved(world: World) -> None:
    _meet_the_gate_while_filling(world)
    sent = len(world.chat.sent)

    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT
    assert len(world.chat.sent) == sent


def test_solving_the_captcha_in_the_live_view_resumes_filling(world: World) -> None:
    prompt = _meet_the_gate_while_filling(world)

    solve_captcha(_live_view_link(prompt))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    assert [t.status for t in application.history][2:] == [
        Status.AWAITING_INPUT, Status.FILLING, Status.AWAITING_REVIEW]
    review = world.chat.sent[-1]
    assert review.text.startswith(f"Acme Robotics: Machine Learning Engineer\n{application.apply_url}\n")
    assert [b.label for b in review.buttons] == ["Submit", "Edit", "Skip"]
    # Filling carried on in the browser the CAPTCHA was solved in, without opening the page again.
    assert len(world.fixtures.visitors("google-form")) == 2  # Intake's look, then filling.


def _submit_into_a_captcha(world: World) -> Outgoing:
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form") + "?captcha-at-submit")
    world.agent.run_until_idle()
    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()
    return world.chat.sent[-1]


def test_a_captcha_while_submitting_pauses_before_anything_is_sent(world: World) -> None:
    prompt = _submit_into_a_captcha(world)

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT
    assert [t.status for t in application.history][-2:] == [Status.SUBMITTING, Status.AWAITING_INPUT]
    assert prompt.text.startswith(
        "Acme Robotics: Machine Learning Engineer: a CAPTCHA is in the way. Solve it in the live view and I'll "
        "carry on from there:\n")
    assert world.fixtures.submissions("google-form") == []


def test_solving_a_captcha_while_submitting_returns_to_submitting_and_completes_the_submission(
        world: World) -> None:
    prompt = _submit_into_a_captcha(world)

    solve_captcha(_live_view_link(prompt))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert application.confirmed_by is ConfirmedBy.SITE
    assert [t.status for t in application.history][-3:] == [
        Status.AWAITING_INPUT, Status.SUBMITTING, Status.SUBMITTED]
    assert world.chat.sent[-1].text == "Submitted ✓ Acme Robotics: Machine Learning Engineer"
    assert world.fixtures.submissions("google-form") == [APPROVED_ANSWERS]


def test_a_browser_that_closes_before_the_captcha_is_solved_hands_the_application_over(world: World) -> None:
    prompt = _submit_into_a_captcha(world)

    close_browser(_live_view_link(prompt))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    assert [t.status for t in application.history][-3:] == [
        Status.AWAITING_INPUT, Status.SUBMITTING, Status.NEEDS_ME]
    assert world.chat.sent[-1].text.startswith(
        "Acme Robotics: Machine Learning Engineer: I stopped before sending, because the browser closed before the "
        "CAPTCHA was solved. Nothing was sent.\n")
    assert world.fixtures.submissions("google-form") == []


def test_a_captcha_left_unsolved_for_15_minutes_hands_the_application_over(world: World) -> None:
    prompt = _submit_into_a_captcha(world)
    world.clock.advance(timedelta(minutes=14))
    world.agent.run_until_idle()
    assert world.agent.applications()[0].status is Status.AWAITING_INPUT

    world.clock.advance(timedelta(minutes=1))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    assert world.chat.sent[-1].text.startswith(
        "Acme Robotics: Machine Learning Engineer: I stopped before sending, because the CAPTCHA wasn't solved "
        "within 15 minutes. Nothing was sent.\n")
    with pytest.raises(PlaywrightError):  # Its browser is closed.
        solve_captcha(_live_view_link(prompt))


def _answer_into_a_second_captcha(world: World) -> Outgoing:
    """Meet the gate, solve it, answer the one Missing Answer, and meet the gate again filling the answered form."""
    # The Profile answers everything but the phone number, so it is asked once the CAPTCHA is solved.
    prompt = _meet_the_gate_while_filling(world, {**GOOGLE_FORM_PLAN, "fields": [
        {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
        {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
        {"label": "LinkedIn profile", "profile_key": "contact.linkedin",
         "value": "https://www.linkedin.com/in/asha-verma-sample"},
        {"label": "Notice period", "profile_key": "standard_answers.notice_period", "value": "30 days"},
        {"label": "Are you willing to relocate to Bengaluru?", "profile_key": "standard_answers.willing_to_relocate",
         "value": "Yes"},
    ]})
    solve_captcha(_live_view_link(prompt))
    world.agent.run_until_idle()
    assert world.chat.sent[-1].text.splitlines()[1] == "Phone number"

    world.chat.user_sends(ME, "+91 98765 43210")
    world.agent.run_until_idle()  # Filling the answered form opens it afresh, and meets the CAPTCHA again.
    return world.chat.sent[-1]


def test_a_captcha_met_after_the_last_missing_answer_does_not_bring_the_question_back(world: World) -> None:
    second_prompt = _answer_into_a_second_captcha(world)
    application = world.agent.applications()[0]
    world.chat.user_sends(ME, application.apply_url)
    world.agent.run_until_idle()

    # The pasted link is a Batch, not an answer to the question already answered.
    assert world.chat.sent[-1].text == (
        "Found 1 Lead: 0 new.\n• Acme Robotics: Machine Learning Engineer — waiting on you")
    solve_captcha(_live_view_link(second_prompt))
    world.agent.run_until_idle()
    application = world.agent.applications()[0]
    assert application.status is Status.AWAITING_REVIEW
    assert application.fill_plan is not None
    assert {e.label: e.value for e in application.fill_plan.entries}["Phone number"] == "+91 98765 43210"


def _restart(world: World, data_dir: Path, browser: LocalChromium) -> Agent:
    """A new agent on the same data, as after a restart. The old one keeps its browsers until the test ends."""
    return Agent(profile_file=SAMPLE_PROFILE, data_dir=data_dir, allowed_user_id=ME, chat=world.chat,
                 browser=browser, links=world.links, llm=world.llm, files=InMemoryFileStore(), clock=world.clock)


def test_a_captcha_whose_browser_was_lost_in_a_restart_is_met_afresh(
        world: World, tmp_path: Path, browser: LocalChromium) -> None:
    lost_prompt = _submit_into_a_captcha(world)
    restarted = _restart(world, tmp_path, browser)
    try:
        restarted.run_until_idle()

        [application] = restarted.applications()
        assert application.status is Status.AWAITING_INPUT
        assert [t.status for t in application.history][-3:] == [
            Status.AWAITING_INPUT, Status.SUBMITTING, Status.AWAITING_INPUT]
        fresh_prompt = world.chat.sent[-1]
        assert _live_view_link(fresh_prompt) != _live_view_link(lost_prompt)

        solve_captcha(_live_view_link(fresh_prompt))
        restarted.run_until_idle()

        assert restarted.applications()[0].status is Status.SUBMITTED
        assert world.fixtures.submissions("google-form") == [APPROVED_ANSWERS]
    finally:
        restarted.close()


def test_after_a_restart_answers_already_given_are_filled_without_planning_again(
        world: World, tmp_path: Path, browser: LocalChromium) -> None:
    _answer_into_a_second_captcha(world)
    planned = len(world.llm.requests)
    restarted = _restart(world, tmp_path, browser)
    try:
        restarted.run_until_idle()  # Filling starts over, and meets the CAPTCHA once more.
        solve_captcha(_live_view_link(world.chat.sent[-1]))
        restarted.run_until_idle()

        application = restarted.applications()[0]
        assert application.status is Status.AWAITING_REVIEW
        assert len(world.llm.requests) == planned
        assert application.fill_plan is not None
        assert {e.label: e.value for e in application.fill_plan.entries}["Phone number"] == "+91 98765 43210"
    finally:
        restarted.close()


class _WithoutLiveView:
    """A browser provider whose sessions offer no live view."""

    @dataclass
    class Session:
        session: LocalChromiumSession
        live_view_url: str | None = None

        @property
        def cdp_url(self) -> str:
            return self.session.cdp_url

        def close(self) -> None:
            self.session.close()

    def __init__(self, browser: LocalChromium) -> None:
        self._browser = browser

    def start_session(self, portal_session: str | None = None) -> _WithoutLiveView.Session:
        return _WithoutLiveView.Session(self._browser.start_session(portal_session))


def test_a_captcha_in_a_browser_without_a_live_view_is_handed_over(
        world: World, tmp_path: Path, browser: LocalChromium) -> None:
    (data_dir := tmp_path / "no-live-view").mkdir()
    agent = Agent(profile_file=SAMPLE_PROFILE, data_dir=data_dir, allowed_user_id=ME,
                  chat=world.chat, browser=_WithoutLiveView(browser), links=world.links, llm=world.llm,
                  files=InMemoryFileStore(), clock=world.clock)
    world.chat.user_sends(ME, world.fixtures.url("google-form") + "?captcha-gate")

    agent.run_until_idle()

    [application] = agent.applications()
    assert application.status is Status.NEEDS_ME
    assert world.chat.sent[-1].text.startswith(
        f"{application.apply_url}: I couldn't fill this in, because the page shows a CAPTCHA, and this browser has "
        "no live view to solve it in.\n")


def test_a_captcha_caused_by_tapping_submit_is_sent_ahead_of_other_reviews(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form") + "?captcha-at-submit")
    world.agent.run_until_idle()
    review = world.chat.sent[-1]
    sent = len(world.chat.sent)

    # Another Lead arrives in the same moment as the Submit tap, so its review is ready in the same pass.
    world.llm.script({**GOOGLE_FORM_PLAN, "company": "Initech"})
    world.chat.user_sends(ME, world.fixtures.url("google-form"))
    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()

    after = [message.text.splitlines()[0] for message in world.chat.sent[sent:]]
    assert after == [
        "Found 1 Lead: 1 new.",
        "Acme Robotics: Machine Learning Engineer: a CAPTCHA is in the way. Solve it in the live view and I'll "
        "carry on from there:",
        "Initech: Machine Learning Engineer",
    ]
