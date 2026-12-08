"""Ticket 15: edit a review by replying in plain words."""

from __future__ import annotations

import base64
from typing import Any

from quickly_ply.lifecycle import Status
from tests.conftest import ME, World
from tests.test_email_apply import EMAIL_BODY, EMAIL_PLAN, POST
from tests.test_submitting import APPROVED_ANSWERS
from tests.test_tailored_resume import SELECTION, UPLOAD_FORM_PLAN, _pages
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN


def _review(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form"))
    world.agent.run_until_idle()


def _edit(world: World, instruction: str, change_set: dict[str, Any]) -> None:
    """Reply to the review in front of the user with `instruction`, which the LLM reads as `change_set`."""
    world.llm.script(change_set)
    world.chat.user_sends(ME, instruction)
    world.agent.run_until_idle()


def test_a_field_edit_sends_a_fresh_review_showing_old_and_new_and_keeps_a_new_fill_plan_version(
        world: World) -> None:
    _review(world)

    _edit(world, "change notice period to immediate", {"fields": [{"label": "Notice period", "value": "Immediate"}]})

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    assert [t.status for t in application.history][-2:] == [Status.AWAITING_REVIEW, Status.AWAITING_REVIEW]
    assert application.fill_plan_version == 2
    assert "change notice period to immediate" in world.llm.requests[-1].data
    review = world.chat.sent[-1]
    assert review.text == (
        "Acme Robotics: Machine Learning Engineer\n"
        f"{application.apply_url}\n"
        "\n"
        "Changed as you asked (the screenshots show the form before the change):\n"
        "• Notice period: 30 days → Immediate\n"
        "\n"
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "• Phone number: +91 98765 43210\n"
        "• LinkedIn profile: https://www.linkedin.com/in/asha-verma-sample\n"
        "• Are you willing to relocate to Bengaluru?: Yes\n"
        "\n"
        "Your answers:\n"
        "• Notice period: Immediate"
    )
    assert [b.label for b in review.buttons] == ["Submit", "Edit", "Skip"]
    assert len(review.photos) == 1


def test_an_ambiguous_edit_gets_a_clarifying_question_and_changes_nothing(world: World) -> None:
    _review(world)
    review = world.chat.sent[-1]

    _edit(world, "change the link", {"question": "Which link: your LinkedIn profile, or another?"})

    [application] = world.agent.applications()
    assert application.fill_plan_version == 1
    assert [t.status for t in application.history][-2:] == [Status.FILLING, Status.AWAITING_REVIEW]
    assert world.chat.sent[-1].text == (
        "Acme Robotics: Machine Learning Engineer: Which link: your LinkedIn profile, or another?")
    # Nothing changed, so the review shown is still the one to approve.
    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()
    assert world.fixtures.submissions("google-form") == [APPROVED_ANSWERS]


def test_the_answer_to_a_clarifying_question_carries_the_edit_on(world: World) -> None:
    _review(world)
    _edit(world, "make it longer", {"question": "What should be longer: your notice period?"})

    _edit(world, "yes, 60 days or more", {"fields": [{"label": "Notice period", "value": "60 days or more"}]})

    data = world.llm.requests[-1].data
    assert all(said in data for said in ("make it longer", "What should be longer", "yes, 60 days or more"))
    assert "• Notice period: 30 days → 60 days or more\n" in world.chat.sent[-1].text


def test_an_edit_that_touches_the_wrong_field_shows_as_such_in_the_old_to_new_list(world: World) -> None:
    _review(world)

    # Asked about the notice period, the LLM changes the phone number instead.
    _edit(world, "change notice period to immediate", {"fields": [{"label": "Phone number", "value": "Immediate"}]})

    review = world.chat.sent[-1].text
    assert ("Changed as you asked (the screenshots show the form before the change):\n"
            "• Phone number: +91 98765 43210 → Immediate\n") in review
    assert "• Notice period: 30 days\n" in review


def test_changes_the_form_cannot_take_are_refused_and_listed(world: World) -> None:
    _review(world)

    _edit(world, "notice period 45 days, no phone, add my website", {"fields": [
        {"label": "Notice period", "value": "45 days"},
        {"label": "Phone number", "value": ""},
        {"label": "Website", "value": "https://asha.example"},
    ]})

    [application] = world.agent.applications()
    assert application.fill_plan_version == 1
    assert world.chat.sent[-1].text == (
        "Acme Robotics: Machine Learning Engineer: I changed nothing.\n"
        "• Not changed: Notice period, since it offers only Immediate, 15 days, 30 days, 60 days or more\n"
        "• Not changed: Phone number, since it's required\n"
        '• Not changed: "Website", since the form has no field by that name'
    )


def test_submit_on_a_review_from_before_an_edit_sends_nothing_and_points_to_the_latest(world: World) -> None:
    _review(world)
    before = world.chat.sent[-1]
    _edit(world, "change notice period to immediate", {"fields": [{"label": "Notice period", "value": "Immediate"}]})
    latest = world.chat.sent[-1]

    world.chat.user_taps(ME, before, "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    assert world.fixtures.submissions("google-form") == []
    notice, resent = world.chat.sent[-2:]
    assert notice.text == (
        "Acme Robotics: Machine Learning Engineer: that review is out of date, so I sent nothing. Here is the latest:")
    assert "• Notice period: Immediate" in resent.text
    assert [b.data for b in resent.buttons] == [b.data for b in latest.buttons]


def test_a_message_with_a_link_is_still_a_batch_while_a_review_is_in_front(world: World) -> None:
    _review(world)

    world.chat.user_sends(ME, f"also this one {world.fixtures.url('google-form')}")
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text.startswith("Found 1 Lead: 0 new.\n")


def test_after_tapping_edit_a_message_with_a_link_is_an_edit(world: World) -> None:
    _review(world)

    world.chat.user_taps(ME, world.chat.sent[-1], "Edit")
    world.agent.run_until_idle()
    assert world.chat.sent[-1].text == (
        "Acme Robotics: Machine Learning Engineer: what should I change? Reply in plain words.")
    _edit(world, "use https://www.linkedin.com/in/asha-v for LinkedIn",
          {"fields": [{"label": "LinkedIn profile", "value": "https://www.linkedin.com/in/asha-v"}]})

    assert len(world.agent.applications()) == 1
    assert ("• LinkedIn profile: https://www.linkedin.com/in/asha-verma-sample → https://www.linkedin.com/in/asha-v\n"
            in world.chat.sent[-1].text)


def test_the_answer_to_a_clarifying_question_may_hold_a_link(world: World) -> None:
    _review(world)
    _edit(world, "change the link", {"question": "Which link, and to what?"})

    _edit(world, "LinkedIn, to https://www.linkedin.com/in/asha-v",
          {"fields": [{"label": "LinkedIn profile", "value": "https://www.linkedin.com/in/asha-v"}]})

    assert len(world.agent.applications()) == 1
    assert "• LinkedIn profile: " in world.chat.sent[-1].text


def test_a_resume_edit_that_changes_nothing_says_why(world: World) -> None:
    _resume_review(world)

    _edit(world, "put the made-up project back", {"resume_add": ["proj-99"]})

    assert world.chat.sent[-1].text == (
        "Orbital Data: LLM Engineer: I changed nothing.\n"
        "• Not changed: the Tailored Resume, since it already has what you asked for, or I couldn't find it in your "
        "Master Resume")


def _resume_review(world: World) -> None:
    """The upload fixture's review, its Tailored Resume leaving out the LangGraph project, Agentic research
    assistant."""
    world.llm.script(UPLOAD_FORM_PLAN, {"items": ["exp-1-b1", "exp-1-b3", "proj-4"]})
    world.chat.user_sends(ME, world.fixtures.url("upload-form"))
    world.agent.run_until_idle()


def test_a_resume_edit_sends_a_new_pdf_and_change_list_in_the_fresh_review(world: World) -> None:
    _resume_review(world)
    before = world.chat.sent[-1]
    assert before.document is not None and "Agentic research assistant" not in _pages(before.document.content)[0]

    _edit(world, "put the LangGraph project back", {"resume_add": ["proj-1"]})

    review = world.chat.sent[-1]
    assert review.document is not None
    assert review.document.name == "Asha_Verma_Resume.pdf"
    [page] = _pages(review.document.content)
    assert "Agentic research assistant" in page and "LLM eval dashboard" in page
    assert page.index("Agentic research assistant") < page.index("LLM eval dashboard")
    assert review.text == (
        "Orbital Data: LLM Engineer\n"
        f"{world.fixtures.url('upload-form')}\n"
        "\n"
        "Changed as you asked (the screenshots show the form before the change):\n"
        "• Tailored Resume: added Agentic research assistant\n"
        "\n"
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "\n"
        "Tailored Resume, attached:\n"
        "• Resume/CV: Asha_Verma_Resume.pdf\n"
        "Dropped: 6 Nimbus Analytics bullets, Kestrel Software, Lumen Labs, Freelance, Resume parser, "
        "Android expense tracker, Semantic code search, Kaggle tabular competition, Speech-to-notes app, "
        "Personal finance chatbot"
    )

    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()
    [submission] = world.fixtures.submissions("upload-form")
    assert base64.b64decode(submission["resume"]["base64"]) == review.document.content


def test_a_resume_edit_can_take_an_item_out(world: World) -> None:
    _resume_review(world)

    _edit(world, "drop the eval dashboard project", {"resume_remove": ["proj-4"]})

    review = world.chat.sent[-1]
    assert review.document is not None
    assert "LLM eval dashboard" not in _pages(review.document.content)[0]
    assert "\n• Tailored Resume: took out LLM eval dashboard\n" in review.text


def test_a_resume_edit_on_a_form_without_a_resume_is_refused(world: World) -> None:
    _review(world)

    _edit(world, "put the LangGraph project back", {"resume_add": ["proj-1"]})

    assert world.chat.sent[-1].text == (
        "Acme Robotics: Machine Learning Engineer: I changed nothing.\n"
        "• Not changed: the Tailored Resume, since this form takes no resume")


def test_a_post_asking_for_a_cv_by_email_is_still_a_batch_while_a_review_is_in_front(world: World) -> None:
    _review(world)

    world.llm.script(EMAIL_PLAN, SELECTION, EMAIL_BODY)
    world.chat.user_sends(ME, POST)
    world.agent.run_until_idle()

    assert [a.title for a in world.agent.applications()] == ["Acme Robotics: Machine Learning Engineer",
                                                             "Acme: Data Analyst"]


def test_approving_the_edited_review_submits_the_edited_value(world: World) -> None:
    _review(world)
    _edit(world, "change notice period to immediate", {"fields": [{"label": "Notice period", "value": "Immediate"}]})

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert world.fixtures.submissions("google-form") == [{**APPROVED_ANSWERS, "notice_period": "Immediate"}]
