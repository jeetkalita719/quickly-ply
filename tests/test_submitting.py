"""Ticket 03: approve, replay and confirm."""

from __future__ import annotations

from quickly_ply.lifecycle import ConfirmedBy, Status
from tests.conftest import ME, World
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN

# What the Google-Form-style fixture receives when the Fill Plan in GOOGLE_FORM_PLAN is submitted.
APPROVED_ANSWERS = {
    "full_name": "Asha Verma",
    "email": "asha.verma.sample@example.com",
    "phone": "+91 98765 43210",
    "linkedin": "https://www.linkedin.com/in/asha-verma-sample",
    "notice_period": "30 days",
    "relocate": "Yes",
}


def _review(world: World, query: str = "") -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form") + query)
    world.agent.run_until_idle()


def test_tapping_submit_sends_exactly_the_approved_fill_plan(world: World) -> None:
    _review(world)

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert [t.status for t in application.history][2:4] == [Status.AWAITING_REVIEW, Status.SUBMITTING]
    assert world.fixtures.submissions("google-form") == [APPROVED_ANSWERS]


def test_the_replay_happens_in_a_fresh_browser(world: World) -> None:
    _review(world)

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    # Intake looks at the page first, to tell a form from a listing of roles (ADR-0007).
    [intake_browser, filling_browser, replay_browser] = world.fixtures.visitors("google-form")
    assert replay_browser not in (intake_browser, filling_browser)
    assert world.fixtures.submitters("google-form") == [replay_browser]


def test_a_confirmation_page_marks_the_application_submitted_with_proof(world: World) -> None:
    _review(world)

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert application.confirmed_by is ConfirmedBy.SITE
    message = world.chat.sent[-1]
    assert message.text == "Submitted ✓ Acme Robotics: Machine Learning Engineer"
    assert message.photo is not None and message.photo.startswith(b"\x89PNG\r\n\x1a\n")
    assert message.buttons == ()


def _submit_without_confirmation(world: World) -> None:
    _review(world, "?no-confirmation")
    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()


def test_a_page_without_confirmation_leaves_the_application_unconfirmed(world: World) -> None:
    _submit_without_confirmation(world)

    [application] = world.agent.applications()
    assert application.status is Status.UNCONFIRMED
    assert application.confirmed_by is None
    message = world.chat.sent[-1]
    assert message.text == (
        "Acme Robotics: Machine Learning Engineer: I pressed Submit, but the site showed no confirmation. "
        "Check your email, then tell me what happened."
    )
    assert [b.label for b in message.buttons] == ["It went through", "It didn't"]
    assert world.fixtures.submissions("google-form") == [APPROVED_ANSWERS]


def test_it_went_through_marks_the_application_submitted_by_the_user(world: World) -> None:
    _submit_without_confirmation(world)

    world.chat.user_taps(ME, world.chat.sent[-1], "It went through")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert application.confirmed_by is ConfirmedBy.USER
    assert world.chat.sent[-1].text == "Marked Acme Robotics: Machine Learning Engineer Submitted ✓"


def test_it_didnt_returns_the_application_for_a_fresh_approval(world: World) -> None:
    _submit_without_confirmation(world)
    first_review = world.chat.sent[1]

    world.chat.user_taps(ME, world.chat.sent[-1], "It didn't")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    fresh_review = world.chat.sent[-1]
    assert fresh_review.text == first_review.text
    assert [b.label for b in fresh_review.buttons] == ["Submit", "Skip"]
    assert len(world.fixtures.submissions("google-form")) == 1


def test_an_unconfirmed_application_is_never_submitted_again_without_a_new_approval(world: World) -> None:
    _submit_without_confirmation(world)
    old_review = world.chat.sent[1]

    world.agent.run_until_idle()
    world.chat.user_taps(ME, old_review, "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.UNCONFIRMED
    assert world.chat.sent[-1].text == (
        "Acme Robotics: Machine Learning Engineer is Unconfirmed, so it can't be submitted."
    )
    assert len(world.fixtures.submissions("google-form")) == 1


def test_a_double_tapped_submit_sends_the_application_once(world: World) -> None:
    _review(world)
    review = world.chat.sent[-1]

    world.chat.user_taps(ME, review, "Submit")
    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()

    assert world.fixtures.submissions("google-form") == [APPROVED_ANSWERS]
    assert world.chat.sent[-1].text == (
        "Acme Robotics: Machine Learning Engineer is Submitted, so it can't be submitted."
    )


def test_approving_again_after_it_didnt_submits_again(world: World) -> None:
    _submit_without_confirmation(world)
    world.chat.user_taps(ME, world.chat.sent[-1], "It didn't")
    world.agent.run_until_idle()

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    assert world.fixtures.submissions("google-form") == [APPROVED_ANSWERS, APPROVED_ANSWERS]


def test_a_field_that_does_not_keep_its_value_stops_the_submit_before_anything_is_sent(world: World) -> None:
    # With `?truncate-email`, the fixture's Email field keeps only its first 10 characters.
    _review(world, "?truncate-email")

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    handoff = world.chat.sent[-1]
    assert handoff.text == (
        "Acme Robotics: Machine Learning Engineer: I stopped before sending, because 'Email' holds "
        "'asha.verma' instead of 'asha.verma.sample@example.com'. Nothing was sent.\n"
        f"It's yours to finish: {application.apply_url}\n"
        "\n"
        "Ready to copy:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "• Phone number: +91 98765 43210\n"
        "• LinkedIn profile: https://www.linkedin.com/in/asha-verma-sample\n"
        "• Notice period: 30 days\n"
        "• Are you willing to relocate to Bengaluru?: Yes"
    )
    assert handoff.copyable == ("Asha Verma", "asha.verma.sample@example.com", "+91 98765 43210",
                                "https://www.linkedin.com/in/asha-verma-sample", "30 days", "Yes")
    assert [b.label for b in handoff.buttons] == ["I applied", "Skip"]
    assert world.fixtures.submissions("google-form") == []
