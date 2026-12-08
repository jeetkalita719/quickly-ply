"""Ticket 20: posts that ask for a CV by email are prepared and handed to the user, who sends the email."""

from __future__ import annotations

import json
from typing import Any

from quickly_ply.lifecycle import ConfirmedBy, Status
from quickly_ply.ports import Outgoing
from tests.conftest import ME, World
from tests.test_tailored_resume import SELECTION

POST = "Hiring a Data Analyst at Acme, Pune. SQL and Python a must. Send your CV to HR@acme.example."

# What the scripted LLM reads from POST.
EMAIL_PLAN = {"company": "Acme", "role": "Data Analyst", "post_describes_job": True}

BODY = ("Dear Acme hiring team,\n\n"
        "I am applying for the Data Analyst role. At Nimbus Analytics I wrote evaluation harnesses in pytest that "
        "score answer accuracy on a 400-question gold set before each release, and I would bring the same care "
        "with data to your team.\n\n"
        "My resume is attached. Thank you for reading.\n\n"
        "Asha Verma")
EMAIL_BODY = {"text": BODY, "grounding": ["exp-1-b3"]}


def _paste(world: World, post: str, *replies: dict[str, Any]) -> Outgoing:
    """Paste a post, with the LLM scripted to give `replies`, and return the last message the agent sent."""
    world.llm.script(*replies)
    world.chat.user_sends(ME, post)
    world.agent.run_until_idle()
    return world.chat.sent[-1]


def test_a_post_asking_for_a_cv_by_email_is_handed_over_with_a_ready_to_send_email(world: World) -> None:
    handoff = _paste(world, POST, EMAIL_PLAN, SELECTION, EMAIL_BODY)

    assert world.chat.sent[0].text == "Found 1 Lead: 1 new."
    [application] = world.agent.applications()
    assert application.apply_url.startswith("mailto:hr@acme.example?post=")
    assert application.title == "Acme: Data Analyst"
    assert application.status is Status.NEEDS_ME
    assert [t.status for t in application.history] == [Status.QUEUED, Status.FILLING, Status.NEEDS_ME]
    assert handoff.text == (
        "Acme: Data Analyst: this post asks for your CV by email. I don't send email, so here it is ready for you "
        "to send, with your Tailored Resume attached.\n"
        "\n"
        "To: hr@acme.example\n"
        "Subject: Application for Data Analyst – Asha Verma\n"
        "\n"
        f"{BODY}"
    )
    assert handoff.copyable == ("hr@acme.example", "Application for Data Analyst – Asha Verma", BODY)
    assert [b.label for b in handoff.buttons] == ["I applied", "Skip"]
    assert handoff.document is not None
    assert handoff.document.name == "Asha_Verma_Resume.pdf"
    assert handoff.document.content == world.files.stored()[0][1]

    # The resume is tailored to the post, and the body is drafted within the Profile's style limits.
    assert json.loads(world.llm.requests[1].data)["job"] == {"company": "Acme", "role": "Data Analyst",
                                                             "description": POST}
    drafted = json.loads(world.llm.requests[2].data)
    assert drafted["question"] == "Email body"
    assert drafted["limits"]["max_words"] == 100


def test_a_post_that_is_only_an_email_address_asks_for_the_job_before_the_handoff(world: World) -> None:
    question = _paste(world, "careers@nimbus.example", {"company": "", "role": "", "post_describes_job": False})

    [application] = world.agent.applications()
    assert application.apply_url.startswith("mailto:careers@nimbus.example?post=")
    assert application.status is Status.AWAITING_INPUT
    assert question.text == (
        "nimbus.example: Role not named: I found no job description in what you pasted. Reply with a one-line "
        "description of the role, so I can tailor your application to it.")

    world.llm.script(SELECTION, EMAIL_BODY)
    world.chat.user_sends(ME, "Junior data analyst working on SQL dashboards")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    handoff = world.chat.sent[-1]
    assert handoff.text.startswith("nimbus.example: Role not named: this post asks for your CV by email.")
    assert "\nTo: careers@nimbus.example\nSubject: Job application – Asha Verma\n" in handoff.text
    assert handoff.document is not None
    assert json.loads(world.llm.requests[1].data)["job"]["description"] == (
        "Junior data analyst working on SQL dashboards")


def test_i_applied_marks_it_submitted_as_confirmed_by_the_user(world: World) -> None:
    handoff = _paste(world, POST, EMAIL_PLAN, SELECTION, EMAIL_BODY)

    world.chat.user_taps(ME, handoff, "I applied")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert application.confirmed_by is ConfirmedBy.USER
    assert world.chat.sent[-1].text == "Marked Acme: Data Analyst Submitted ✓"


def test_the_same_post_pasted_again_is_the_same_lead(world: World) -> None:
    _paste(world, POST, EMAIL_PLAN, SELECTION, EMAIL_BODY)

    receipt = _paste(world, f"[02/12/2026, 09:00] Priya HR: {POST.upper()}")

    assert len(world.agent.applications()) == 1
    assert receipt.text == "Found 1 Lead: 0 new.\n• Acme: Data Analyst — handed to you to finish"


def test_another_role_with_its_cv_sent_to_the_same_address_is_a_lead_of_its_own(world: World) -> None:
    _paste(world, POST, EMAIL_PLAN, SELECTION, EMAIL_BODY)

    handoff = _paste(world, "Acme is also hiring a Data Engineer: Spark, Airflow. CV to hr@acme.example",
                     {"company": "Acme", "role": "Data Engineer", "post_describes_job": True}, SELECTION, EMAIL_BODY)

    assert [a.title for a in world.agent.applications()] == ["Acme: Data Analyst", "Acme: Data Engineer"]
    assert "\nTo: hr@acme.example\nSubject: Application for Data Engineer – Asha Verma\n" in handoff.text
    assert "Possible duplicate" not in handoff.text


def test_a_reworded_repost_of_the_same_role_comes_with_a_duplicate_warning(world: World) -> None:
    _paste(world, POST, EMAIL_PLAN, SELECTION, EMAIL_BODY)

    handoff = _paste(world, "Reposting: Acme needs a Data Analyst, CV to hr@acme.example",
                     EMAIL_PLAN, SELECTION, EMAIL_BODY)

    assert len(world.agent.applications()) == 2
    assert handoff.text.startswith(
        "Acme: Data Analyst: this post asks for your CV by email. I don't send email, so here it is ready for you "
        "to send, with your Tailored Resume attached.\n"
        "⚠ Possible duplicate: you started Acme: Data Analyst on Dec 1, through hr@acme.example. It is "
        "Needs Me.\n")


def test_a_post_the_llm_cannot_read_is_handed_over_with_the_address(world: World) -> None:
    handoff = _paste(world, POST, {"company": "Acme", "role": ["Data Analyst"]})

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    assert "\nIt's yours to finish: hr@acme.example\n" in handoff.text
    assert [b.label for b in handoff.buttons] == ["I applied", "Skip"]


def test_the_cv_goes_to_the_address_the_post_asks_for_it_at(world: World) -> None:
    handoff = _paste(world, "Data Analyst at Acme. Questions: info@acme.example. Mail your resume to hr@acme.example",
                     EMAIL_PLAN, SELECTION, EMAIL_BODY)

    assert "\nTo: hr@acme.example\n" in handoff.text


def test_a_skipped_email_lead_can_be_reopened_and_is_prepared_again(world: World) -> None:
    handoff = _paste(world, POST, EMAIL_PLAN, SELECTION, EMAIL_BODY)
    world.chat.user_taps(ME, handoff, "Skip")
    world.agent.run_until_idle()
    receipt = _paste(world, POST)

    world.llm.script(EMAIL_PLAN, SELECTION, EMAIL_BODY)
    world.chat.user_taps(ME, receipt, "Reopen Acme: Data Analyst")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    assert world.chat.sent[-1].text.startswith("Acme: Data Analyst: this post asks for your CV by email.")
