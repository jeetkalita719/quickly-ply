"""Ticket 10: form changed at submit, so re-review."""

from __future__ import annotations

from typing import Any

from quickly_ply.lifecycle import Status
from quickly_ply.ports import Outgoing
from tests.conftest import ME, World
from tests.standins.browser import solve_captcha
from tests.test_submitting import APPROVED_ANSWERS
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN

# The Fill Plan rebuilt for the Google-Form-style fixture's `changed` variant.
CHANGED_PLAN: dict[str, Any] = {
    "company": "Acme Robotics",
    "role": "Machine Learning Engineer",
    "fields": [
        {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
        {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
        {"label": "Mobile number", "profile_key": "contact.phone", "value": "+91 98765 43210"},
        {"label": "LinkedIn profile", "profile_key": "contact.linkedin",
         "value": "https://www.linkedin.com/in/asha-verma-sample"},
        {"label": "GitHub profile", "profile_key": "contact.github", "value": "https://github.com/asha-verma-sample"},
        {"label": "Notice period", "profile_key": "standard_answers.notice_period", "value": "30 days"},
        {"label": "Are you willing to relocate to Bengaluru?", "profile_key": "standard_answers.willing_to_relocate",
         "value": "Yes"},
    ],
}


def _submit_after_the_form_changes(world: World, *variants: str, rebuilt: dict[str, Any] | None = None) -> None:
    """Get the fixture's review, then tap Submit once the form has changed into `variants`, visit by visit. The
    LLM replies with `rebuilt` when asked to plan the form again."""
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form"))
    world.agent.run_until_idle()
    world.fixtures.vary("google-form", *variants)
    if rebuilt is not None:
        world.llm.script(rebuilt)
    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()


def test_a_form_changed_since_its_review_comes_back_for_a_fresh_review_listing_what_changed(world: World) -> None:
    _submit_after_the_form_changes(world, "changed", rebuilt=CHANGED_PLAN)

    [application] = world.agent.applications()
    assert [t.status for t in application.history][2:] == [
        Status.AWAITING_REVIEW, Status.SUBMITTING, Status.AWAITING_REVIEW]
    assert world.fixtures.submissions("google-form") == []
    review = world.chat.sent[-1]
    assert review.text == (
        "Acme Robotics: Machine Learning Engineer\n"
        f"{application.apply_url}\n"
        "\n"
        "The form changed after you approved it, so I sent nothing and filled it in again:\n"
        "• Relabelled: Phone number → Mobile number\n"
        "• New: GitHub profile\n"
        "• Notice period now offers Immediate, 30 days, 90 days (it offered Immediate, 15 days, 30 days, "
        "60 days or more)\n"
        "\n"
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "• Mobile number: +91 98765 43210\n"
        "• LinkedIn profile: https://www.linkedin.com/in/asha-verma-sample\n"
        "• GitHub profile: https://github.com/asha-verma-sample\n"
        "• Notice period: 30 days\n"
        "• Are you willing to relocate to Bengaluru?: Yes"
    )
    assert [b.label for b in review.buttons] == ["Submit", "Edit", "Skip"]
    assert len(review.photos) == 1


def test_approving_the_fresh_review_submits_the_rebuilt_fill_plan(world: World) -> None:
    _submit_after_the_form_changes(world, "changed", rebuilt=CHANGED_PLAN)

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert world.fixtures.submissions("google-form") == [{
        "full_name": "Asha Verma",
        "email": "asha.verma.sample@example.com",
        "phone": "+91 98765 43210",
        "linkedin": "https://www.linkedin.com/in/asha-verma-sample",
        "github": "https://github.com/asha-verma-sample",
        "notice_period": "30 days",
        "relocate": "Yes",
    }]
    assert world.chat.sent[-1].text == "Submitted ✓ Acme Robotics: Machine Learning Engineer"


def test_options_shown_in_another_order_are_not_a_changed_form(world: World) -> None:
    _submit_after_the_form_changes(world, "shuffled")

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert world.fixtures.submissions("google-form") == [APPROVED_ANSWERS]


def test_a_form_that_breaks_while_being_filled_in_again_is_handed_over(world: World) -> None:
    # The replay finds the form changed, and the visit filling it in again finds it broken.
    _submit_after_the_form_changes(world, "changed", "broken")

    [application] = world.agent.applications()
    assert [t.status for t in application.history][2:] == [
        Status.AWAITING_REVIEW, Status.SUBMITTING, Status.NEEDS_ME]
    assert world.fixtures.submissions("google-form") == []
    handoff = world.chat.sent[-1]
    assert handoff.text.startswith(
        "Acme Robotics: Machine Learning Engineer: The form changed after you approved it, and I couldn't fill it "
        "in again, because the page has no form I can fill in. Nothing was sent.\n"
        f"It's yours to finish: {application.apply_url}\n"
        "\n"
        "Ready to copy:\n"
        "• Full name: Asha Verma\n")
    assert [b.label for b in handoff.buttons] == ["I applied", "Skip"]


def test_a_new_question_on_the_changed_form_is_asked_before_the_fresh_review(world: World) -> None:
    # Nothing in the rebuilt plan answers the new GitHub profile field, so it is a Missing Answer.
    unanswered = {**CHANGED_PLAN, "fields": [f for f in CHANGED_PLAN["fields"] if f["label"] != "GitHub profile"]}
    _submit_after_the_form_changes(world, "changed", rebuilt=unanswered)
    notice, question = world.chat.sent[-2:]
    assert notice.text == (
        "Acme Robotics: Machine Learning Engineer: the form changed after you approved it, so I sent nothing and "
        "am filling it in again.")
    assert question.text.endswith("doesn't answer:\nGitHub profile\n\nReply with your answer.")

    world.chat.user_sends(ME, "https://github.com/asha-verma-sample")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert [t.status for t in application.history][2:] == [
        Status.AWAITING_REVIEW, Status.SUBMITTING, Status.AWAITING_INPUT, Status.SUBMITTING, Status.AWAITING_REVIEW]
    review = world.chat.sent[-1]
    assert "• New: GitHub profile\n" in review.text
    assert review.text.endswith("Your answers:\n• GitHub profile: https://github.com/asha-verma-sample")
    assert world.fixtures.submissions("google-form") == []


def test_a_captcha_met_while_filling_the_changed_form_in_again_carries_on_to_the_fresh_review(world: World) -> None:
    def _live_view_link(prompt: Outgoing) -> str:
        return prompt.text.splitlines()[-1]

    # With `?captcha-gate`, every visit to the form meets a CAPTCHA in front of it.
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form") + "?captcha-gate")
    world.agent.run_until_idle()
    solve_captcha(_live_view_link(world.chat.sent[-1]))
    world.agent.run_until_idle()
    world.fixtures.vary("google-form", "changed")
    world.llm.script(CHANGED_PLAN)
    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()
    solve_captcha(_live_view_link(world.chat.sent[-1]))  # The replay's: it finds the form changed.
    world.agent.run_until_idle()

    solve_captcha(_live_view_link(world.chat.sent[-1]))  # Filling the changed form in again.
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert [t.status for t in application.history][4:] == [
        Status.AWAITING_REVIEW, Status.SUBMITTING, Status.AWAITING_INPUT, Status.SUBMITTING, Status.AWAITING_INPUT,
        Status.SUBMITTING, Status.AWAITING_REVIEW]
    assert world.chat.sent[-1].text.startswith(
        f"Acme Robotics: Machine Learning Engineer\n{application.apply_url}\n\n"
        "The form changed after you approved it, so I sent nothing and filled it in again:\n"
        "• Relabelled: Phone number → Mobile number\n")
    assert world.fixtures.submissions("google-form") == []
