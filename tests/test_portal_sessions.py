"""Ticket 19: Portal Sessions."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from urllib.parse import urlsplit

from cryptography.fernet import Fernet

from quickly_ply.lifecycle import Status
from quickly_ply.ports import Outgoing
from tests.conftest import ME, PORTAL_SESSION_KEY, World
from tests.standins.browser import log_in
from tests.test_submitting import APPROVED_ANSWERS
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN


def _live_view_link(prompt: Outgoing) -> str:
    return prompt.text.splitlines()[-1]


def _meet_the_login_wall(world: World, tenant: str = "acme") -> Outgoing:
    world.fixtures.require_login("google-form")
    world.chat.user_sends(ME, world.fixtures.url("google-form", tenant))
    world.agent.run_until_idle()
    return world.chat.sent[-1]


def _tenant(world: World, tenant: str = "acme") -> str:
    return urlsplit(world.fixtures.url("google-form", tenant)).netloc


def _log_in_and_review(world: World, tenant: str = "acme") -> None:
    prompt = _meet_the_login_wall(world, tenant)
    world.llm.script(GOOGLE_FORM_PLAN)
    log_in(_live_view_link(prompt))
    world.agent.run_until_idle()
    assert world.agent.applications()[-1].status is Status.AWAITING_REVIEW


def test_a_login_wall_sends_a_live_view_login_prompt_and_waits_in_awaiting_input(world: World) -> None:
    prompt = _meet_the_login_wall(world)

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT
    assert [t.status for t in application.history] == [Status.QUEUED, Status.FILLING, Status.AWAITING_INPUT]
    assert prompt.text.startswith(
        f"{application.apply_url}: {_tenant(world)} asks you to log in. Log in in the live view, or sign up there if "
        "you have no account yet, and I'll carry on from there. I never see your password:\n")
    assert _live_view_link(prompt).startswith("http://127.0.0.1:")
    assert world.llm.requests == []  # Nothing is planned from a sign-in page.
    assert world.agent.portal_sessions() == []


def test_logging_in_through_the_live_view_carries_on_filling_and_saves_a_portal_session(world: World) -> None:
    prompt = _meet_the_login_wall(world)
    world.llm.script(GOOGLE_FORM_PLAN)

    log_in(_live_view_link(prompt))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    assert [t.status for t in application.history][2:] == [
        Status.AWAITING_INPUT, Status.FILLING, Status.AWAITING_REVIEW]
    assert world.chat.sent[-1].text.startswith(f"Acme Robotics: Machine Learning Engineer\n{application.apply_url}\n")
    [portal_session] = world.agent.portal_sessions()
    assert portal_session.tenant == _tenant(world)
    assert portal_session.created == portal_session.last_used == world.clock.now()


def test_a_second_application_on_the_same_tenant_starts_logged_in(world: World) -> None:
    _log_in_and_review(world)
    sent = len(world.chat.sent)
    world.clock.advance(timedelta(hours=1))
    world.llm.script({**GOOGLE_FORM_PLAN, "company": "Initech"})

    world.chat.user_sends(ME, world.fixtures.url("google-form", "acme") + "?second")
    world.agent.run_until_idle()

    second = world.agent.applications()[1]
    assert [t.status for t in second.history] == [Status.QUEUED, Status.FILLING, Status.AWAITING_REVIEW]
    assert all("log in" not in m.text for m in world.chat.sent[sent:])
    [portal_session] = world.agent.portal_sessions()
    assert portal_session.last_used == world.clock.now() > portal_session.created


def test_another_application_on_the_tenant_waits_while_its_login_is_open_then_starts_logged_in(
        world: World) -> None:
    prompt = _meet_the_login_wall(world)
    world.chat.user_sends(ME, world.fixtures.url("google-form", "acme") + "?second")
    world.agent.run_until_idle()

    # A second browser writing to the same Portal Session could corrupt it, so it isn't started.
    assert [a.status for a in world.agent.applications()] == [Status.AWAITING_INPUT, Status.QUEUED]
    assert sum("log in" in m.text for m in world.chat.sent) == 1

    world.llm.script(GOOGLE_FORM_PLAN, {**GOOGLE_FORM_PLAN, "company": "Initech"})
    log_in(_live_view_link(prompt))
    world.agent.run_until_idle()

    assert [a.status for a in world.agent.applications()] == [Status.AWAITING_REVIEW, Status.AWAITING_REVIEW]
    assert sum("log in" in m.text for m in world.chat.sent) == 1


def test_two_tenants_of_the_same_portal_get_separate_portal_sessions(world: World) -> None:
    _log_in_and_review(world, "acme")
    world.chat.user_taps(ME, world.chat.sent[-1], "Skip")
    world.agent.run_until_idle()

    # A login to Acme's tenant is no login to Initech's.
    prompt = _meet_the_login_wall(world, "initech")
    assert prompt.text.startswith(f"{world.fixtures.url('google-form', 'initech')}: {_tenant(world, 'initech')} "
                                  "asks you to log in.")
    world.llm.script(GOOGLE_FORM_PLAN)
    log_in(_live_view_link(prompt))
    world.agent.run_until_idle()

    assert world.agent.applications()[1].status is Status.AWAITING_REVIEW
    assert [s.tenant for s in world.agent.portal_sessions()] == [_tenant(world, "acme"), _tenant(world, "initech")]


def test_an_expired_portal_session_sends_a_fresh_login_prompt_and_waits_in_awaiting_input(world: World) -> None:
    _log_in_and_review(world)
    world.fixtures.expire_logins()

    world.chat.user_sends(ME, world.fixtures.url("google-form", "acme") + "?second")
    world.agent.run_until_idle()

    second = world.agent.applications()[1]
    assert second.status is Status.AWAITING_INPUT
    prompt = world.chat.sent[-1]
    assert prompt.text.startswith(
        f"{second.apply_url}: your login to {_tenant(world)} has expired. Log in again in the live view and I'll carry "
        "on from there. I never see your password:\n")

    world.llm.script({**GOOGLE_FORM_PLAN, "company": "Initech"})
    log_in(_live_view_link(prompt))
    world.agent.run_until_idle()
    assert world.agent.applications()[1].status is Status.AWAITING_REVIEW


def test_a_portal_session_that_expires_before_submitting_waits_for_a_login_then_submits(world: World) -> None:
    _log_in_and_review(world)
    world.fixtures.expire_logins()

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT
    assert [t.status for t in application.history][-2:] == [Status.SUBMITTING, Status.AWAITING_INPUT]
    assert f"your login to {_tenant(world)} has expired." in world.chat.sent[-1].text
    assert world.fixtures.submissions("google-form") == []

    log_in(_live_view_link(world.chat.sent[-1]))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert [t.status for t in application.history][-3:] == [
        Status.AWAITING_INPUT, Status.SUBMITTING, Status.SUBMITTED]
    assert world.fixtures.submissions("google-form") == [APPROVED_ANSWERS]


def test_portal_sessions_are_stored_encrypted_and_no_password_is_stored(
        world: World, portal_session_folder: Path, tmp_path: Path) -> None:
    _log_in_and_review(world)
    [password] = world.fixtures.passwords()

    port = urlsplit(world.fixtures.url("google-form")).port
    stored = (portal_session_folder / f"qp-acme-localhost-{port}.portal").read_bytes()
    assert b"qp-portal-login" not in stored
    saved = Fernet(PORTAL_SESSION_KEY).decrypt(stored)
    assert b"qp-portal-login" in saved  # It does hold the login, only encrypted.

    # The password was typed in the live view only: it is nowhere the agent keeps anything.
    assert password.encode() not in saved
    kept = [f for f in tmp_path.rglob("*") if f.is_file()]
    assert kept and all(password.encode() not in f.read_bytes() for f in kept)
    assert all(password not in m.text for m in world.chat.sent)
    assert all(password not in r.data for r in world.llm.requests)


def test_a_form_asking_for_a_password_goes_to_the_live_view_login_and_never_reaches_the_llm(world: World) -> None:
    world.chat.user_sends(ME, world.fixtures.url("password-form"))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT
    assert f"{application.apply_url}: {urlsplit(application.apply_url).netloc} asks you to log in." in (
        world.chat.sent[-1].text)
    # Never typed in, never asked for in chat, where it would be kept as a Saved Answer the LLM reads.
    assert world.llm.requests == []
    assert all("hunter2" not in m.text for m in world.chat.sent)
