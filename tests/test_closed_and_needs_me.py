"""Ticket 08: Closed jobs and Needs Me handoffs."""

from __future__ import annotations

import socket

from quickly_ply.lifecycle import ConfirmedBy, Status
from quickly_ply.ports import Outgoing
from tests.conftest import ME, World
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN


def test_a_job_found_closed_while_filling_is_marked_closed_with_a_notice(world: World) -> None:
    url = world.fixtures.url("closed-job")

    world.chat.user_sends(ME, url)
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.CLOSED
    assert [t.status for t in application.history] == [Status.QUEUED, Status.FILLING, Status.CLOSED]
    assert world.chat.sent[-1].text == f"{url}: this job is no longer accepting applications, so I marked it Closed."
    assert world.chat.sent[-1].buttons == ()
    assert world.llm.requests == []


def test_a_job_that_closes_before_the_submit_is_marked_closed_and_nothing_is_sent(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form"))
    world.agent.run_until_idle()
    world.fixtures.close_form("google-form")

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.CLOSED
    assert [t.status for t in application.history][-2:] == [Status.SUBMITTING, Status.CLOSED]
    assert world.chat.sent[-1].text == (
        "Acme Robotics: Machine Learning Engineer: this job stopped accepting applications before I could send it, "
        "so I marked it Closed. Nothing was sent."
    )
    assert world.fixtures.submissions("google-form") == []


def _hand_over_a_broken_page(world: World) -> Outgoing:
    world.chat.user_sends(ME, world.fixtures.url("broken-page"))
    world.agent.run_until_idle()
    return world.chat.sent[-1]


def test_a_broken_page_is_handed_over_with_the_link_and_the_values_to_copy(world: World) -> None:
    url = world.fixtures.url("broken-page")

    handoff = _hand_over_a_broken_page(world)

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    assert [t.status for t in application.history] == [Status.QUEUED, Status.FILLING, Status.NEEDS_ME]
    # With no form to plan from, the values ready to copy are the Profile's.
    assert handoff.text.startswith(
        f"{url}: I couldn't fill this in, because the page has no form I can fill in.\n"
        f"It's yours to finish: {url}\n"
        "\n"
        "Ready to copy:\n"
        "• First name: Asha\n"
        "• Last name: Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "• Phone: +91 98765 43210\n"
    )
    assert "\n• Notice period: 30 days\n" in handoff.text
    assert {"Asha", "asha.verma.sample@example.com", "+91 98765 43210", "30 days"} <= set(handoff.copyable)
    assert [b.label for b in handoff.buttons] == ["I applied", "Skip"]
    assert world.llm.requests == []


def test_a_page_that_will_not_load_is_handed_over(world: World) -> None:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}/apply"  # Nothing listens there any more, so the connection is refused.

    world.chat.user_sends(ME, url)
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    assert world.chat.sent[-1].text.startswith(
        f"{url}: I couldn't fill this in, because the page wouldn't load.\nIt's yours to finish: {url}\n")


def test_a_widget_that_cannot_be_filled_is_handed_over_with_the_planned_values(world: World) -> None:
    world.llm.script({
        "company": "Globex Corporation",
        "role": "Data Analyst",
        "fields": [
            {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
            {"label": "I am willing to relocate to Bengaluru", "profile_key": "standard_answers.willing_to_relocate",
             "value": "Yes, within India"},
        ],
    })
    url = world.fixtures.url("checkbox-form")

    world.chat.user_sends(ME, url)
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    handoff = world.chat.sent[-1]
    assert handoff.text == (
        "Globex Corporation: Data Analyst: I couldn't fill this in, because 'I am willing to relocate to "
        "Bengaluru' is a checkbox, which I can't fill in yet.\n"
        f"It's yours to finish: {url}\n"
        "\n"
        "Ready to copy:\n"
        "• Full name: Asha Verma\n"
        "• I am willing to relocate to Bengaluru: Yes, within India"
    )
    assert handoff.copyable == ("Asha Verma", "Yes, within India")


def test_i_applied_marks_the_application_submitted_as_confirmed_by_the_user(world: World) -> None:
    handoff = _hand_over_a_broken_page(world)

    world.chat.user_taps(ME, handoff, "I applied")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert application.confirmed_by is ConfirmedBy.USER
    assert world.chat.sent[-1].text == f"Marked {application.apply_url} Submitted ✓"


def test_skip_on_a_handoff_marks_the_application_skipped(world: World) -> None:
    handoff = _hand_over_a_broken_page(world)

    world.chat.user_taps(ME, handoff, "Skip")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SKIPPED
    assert world.chat.sent[-1].text == f"Skipped {application.apply_url}."
