"""Ticket 02: paste a link, get a review."""

from __future__ import annotations

from datetime import timedelta

from quickly_ply.lifecycle import Status, Transition
from quickly_ply.ports import Outgoing
from tests.conftest import ME, START, STRANGER, World

# What the scripted LLM answers for the Google-Form-style fixture.
GOOGLE_FORM_PLAN = {
    "company": "Acme Robotics",
    "role": "Machine Learning Engineer",
    "fields": [
        {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
        {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
        {"label": "Phone number", "profile_key": "contact.phone", "value": "+91 98765 43210"},
        {"label": "LinkedIn profile", "profile_key": "contact.linkedin",
         "value": "https://www.linkedin.com/in/asha-verma-sample"},
        {"label": "Notice period", "profile_key": "standard_answers.notice_period", "value": "30 days"},
        {"label": "Are you willing to relocate to Bengaluru?", "profile_key": "standard_answers.willing_to_relocate",
         "value": "Yes"},
    ],
}


def test_pasting_a_link_gets_a_receipt_for_one_new_lead(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)

    world.chat.user_sends(ME, world.fixtures.url("google-form"))
    world.agent.run_until_idle()

    assert world.chat.sent[0].text == "Found 1 Lead: 1 new."


def test_pasting_a_tracked_link_again_creates_no_second_application(world: World) -> None:
    url = world.fixtures.url("google-form")
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, url)
    world.agent.run_until_idle()

    world.chat.user_sends(ME, f"{url}\n{url}")
    world.agent.run_until_idle()

    assert len(world.agent.applications()) == 1
    assert world.chat.sent[-1].text.startswith("Found 2 Leads: 0 new.\n")


def test_the_application_is_filled_and_waits_for_review(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    url = world.fixtures.url("google-form")

    world.chat.user_sends(ME, url)
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.apply_url == url
    assert application.status is Status.AWAITING_REVIEW
    assert [(t.status, t.at) for t in application.history] == [
        (Status.QUEUED, START),
        (Status.FILLING, START),
        (Status.AWAITING_REVIEW, START),
    ]


def test_the_review_shows_the_job_the_filled_form_and_the_profile_values(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    url = world.fixtures.url("google-form")

    world.chat.user_sends(ME, url)
    world.agent.run_until_idle()

    review = world.chat.sent[-1]
    assert review.photo is not None and review.photo.startswith(b"\x89PNG\r\n\x1a\n")
    assert review.text == (
        "Acme Robotics: Machine Learning Engineer\n"
        f"{url}\n"
        "\n"
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "• Phone number: +91 98765 43210\n"
        "• LinkedIn profile: https://www.linkedin.com/in/asha-verma-sample\n"
        "• Notice period: 30 days\n"
        "• Are you willing to relocate to Bengaluru?: Yes"
    )
    assert [b.label for b in review.buttons] == ["Submit", "Skip"]
    assert world.fixtures.submissions("google-form") == []


def test_each_fill_plan_entry_records_label_kind_required_value_and_source(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)

    world.chat.user_sends(ME, world.fixtures.url("google-form"))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.fill_plan is not None
    assert [(e.label, e.kind, e.required, e.value, e.source) for e in application.fill_plan.entries] == [
        ("Full name", "text", True, "Asha Verma", "Profile"),
        ("Email", "text", True, "asha.verma.sample@example.com", "Profile"),
        ("Phone number", "text", True, "+91 98765 43210", "Profile"),
        ("LinkedIn profile", "text", False, "https://www.linkedin.com/in/asha-verma-sample", "Profile"),
        ("Notice period", "select", True, "30 days", "Profile"),
        ("Are you willing to relocate to Bengaluru?", "radio", True, "Yes", "Profile"),
    ]


def test_the_llm_cannot_put_its_own_words_into_the_fill_plan(world: World) -> None:
    world.llm.script({
        "company": "Acme Robotics",
        "role": "Machine Learning Engineer",
        "fields": [
            # Right Profile key, but the LLM's own text: the Profile's value is used instead.
            {"label": "Email", "profile_key": "contact.email", "value": "someone.else@example.net"},
            # An option the form doesn't offer.
            {"label": "Are you willing to relocate to Bengaluru?", "profile_key": "standard_answers.willing_to_relocate",
             "value": "Yes, within India"},
            # A Profile key that doesn't exist.
            {"label": "Phone number", "profile_key": "contact.mobile", "value": "+1 555 0100"},
        ],
    })

    world.chat.user_sends(ME, world.fixtures.url("google-form"))
    world.agent.run_until_idle()

    # Every field the LLM got wrong is asked about instead (ticket 07); the user answers each in turn.
    asked = []
    for answer in ["Asha Verma", "+91 98765 43210", "Leave it blank", "30 days", "No"]:
        question = world.chat.sent[-1]
        asked.append(question.text.splitlines()[1])
        if question.buttons:
            world.chat.user_taps(ME, question, answer)
        else:
            world.chat.user_sends(ME, answer)
        world.agent.run_until_idle()

    assert asked == ["Full name", "Phone number", "LinkedIn profile", "Notice period",
                     "Are you willing to relocate to Bengaluru?"]
    [application] = world.agent.applications()
    assert application.fill_plan is not None
    assert [(e.label, e.value, e.source) for e in application.fill_plan.entries] == [
        ("Full name", "Asha Verma", "Missing Answer"),
        ("Email", "asha.verma.sample@example.com", "Profile"),
        ("Phone number", "+91 98765 43210", "Missing Answer"),
        ("Notice period", "30 days", "Missing Answer"),
        ("Are you willing to relocate to Bengaluru?", "No", "Missing Answer"),
    ]


def _paste_and_review(world: World) -> Outgoing:
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form"))
    world.agent.run_until_idle()
    return world.chat.sent[-1]


def test_tapping_skip_skips_the_application_and_the_chat_confirms_it(world: World) -> None:
    review = _paste_and_review(world)
    world.clock.advance(timedelta(minutes=5))

    world.chat.user_taps(ME, review, "Skip")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SKIPPED
    assert application.history[-1] == Transition(Status.SKIPPED, START + timedelta(minutes=5))
    assert world.chat.sent[-1].text == "Skipped Acme Robotics: Machine Learning Engineer."
    assert world.fixtures.submissions("google-form") == []


def test_a_disallowed_transition_is_rejected_and_not_recorded(world: World) -> None:
    review = _paste_and_review(world)
    world.chat.user_taps(ME, review, "Skip")
    world.agent.run_until_idle()
    [skipped] = world.agent.applications()

    # The old review's Skip button is still in the chat; Skipped → Skipped isn't an allowed move.
    world.chat.user_taps(ME, review, "Skip")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.history == skipped.history
    assert world.chat.sent[-1].text == "Acme Robotics: Machine Learning Engineer is Skipped, so it can't be skipped."


def test_a_paste_from_another_telegram_user_is_ignored(world: World) -> None:
    world.chat.user_sends(STRANGER, world.fixtures.url("google-form"))
    world.agent.run_until_idle()

    assert world.chat.sent == []
    assert world.agent.applications() == []


def test_a_button_tap_from_another_telegram_user_is_ignored(world: World) -> None:
    review = _paste_and_review(world)
    sent_before = list(world.chat.sent)

    world.chat.user_taps(STRANGER, review, "Skip")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    assert world.chat.sent == sent_before
