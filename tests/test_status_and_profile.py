"""Ticket 17: /status, /profile and Profile updates."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from quickly_ply.agent import Agent
from quickly_ply.lifecycle import Status
from tests.conftest import ME, SAMPLE_PROFILE, START, STRANGER, World
from tests.standins.browser import LocalChromium
from tests.standins.chat import InMemoryChat
from tests.standins.clock import ControllableClock
from tests.standins.files import InMemoryFileStore
from tests.standins.links import ShortLinks
from tests.standins.llm import ScriptedLLM
from tests.test_answers import PYTORCH, _paste_screening_form
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN


def _paste(world: World, fixture: str, plan: dict[str, Any] | None = None) -> None:
    if plan is not None:
        world.llm.script(plan)
    world.chat.user_sends(ME, world.fixtures.url(fixture))
    world.agent.run_until_idle()


def test_status_counts_every_status_and_lists_what_is_waiting(world: World) -> None:
    _paste(world, "google-form?no-confirmation", GOOGLE_FORM_PLAN)
    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")  # Unconfirmed
    world.agent.run_until_idle()
    _paste(world, "google-form", GOOGLE_FORM_PLAN)  # Awaiting Review
    _paste(world, "closed-job")  # Closed
    _paste(world, "broken-page")  # Needs Me
    _paste_screening_form(world)  # Awaiting Input, last: while it waits, text answers its question
    assert sorted(a.status for a in world.agent.applications()) == sorted(
        [Status.AWAITING_REVIEW, Status.UNCONFIRMED, Status.CLOSED, Status.NEEDS_ME, Status.AWAITING_INPUT])

    world.chat.user_sends(ME, "/status")
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text == (
        "5 Applications:\n"
        "• Awaiting Input: 1\n"
        "• Awaiting Review: 1\n"
        "• Unconfirmed: 1\n"
        "• Needs Me: 1\n"
        "• Closed: 1\n"
        "\n"
        "Awaiting Review:\n"
        "• Acme Robotics: Machine Learning Engineer\n"
        "\n"
        "Awaiting Input:\n"
        "• Bluefin Labs: Data Scientist\n"
        "\n"
        "Needs Me:\n"
        f"• {world.fixtures.url('broken-page')}\n"
        "\n"
        "Unconfirmed:\n"
        "• Acme Robotics: Machine Learning Engineer"
    )


def test_status_with_nothing_tracked_says_so(world: World) -> None:
    world.chat.user_sends(ME, "/status")
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text == "No Applications yet. Paste a job post to start."
    assert world.agent.applications() == []


def test_a_command_sent_while_a_question_waits_does_not_answer_it(world: World) -> None:
    _paste_screening_form(world)
    question = world.chat.sent[-1]

    world.chat.user_sends(ME, "/status")
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text.startswith("1 Application:\n• Awaiting Input: 1\n")
    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT

    # The question is still the one waiting, so the next reply answers it.
    world.chat.user_sends(ME, "2 years")
    world.agent.run_until_idle()
    assert question.text.endswith(f"{PYTORCH}\n\nReply with your answer.")
    assert world.chat.sent[-1].text != question.text
    assert world.chat.sent[-1].buttons  # The travel question, answered with buttons.


def test_a_typed_answer_that_starts_with_a_slash_still_answers_the_question(world: World) -> None:
    _paste_screening_form(world)

    world.chat.user_sends(ME, "/2 years, give or take")
    world.agent.run_until_idle()

    world.chat.user_sends(ME, "/profile")
    world.agent.run_until_idle()
    assert world.chat.sent[-1].text.endswith(f"Saved Answers:\n• {PYTORCH}: /2 years, give or take")


def test_an_unknown_command_lists_the_commands(world: World) -> None:
    world.chat.user_sends(ME, "/start")
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text == "I know /status and /profile. To apply, paste job posts."
    assert world.agent.applications() == []


SAMPLE_PROFILE_SUMMARY = """Your Profile

Contact:
• Name: Asha Verma
• Email: asha.verma.sample@example.com
• Phone: +91 98765 43210
• Location: Bengaluru, Karnataka, India
• LinkedIn: https://www.linkedin.com/in/asha-verma-sample
• GitHub: https://github.com/asha-verma-sample
• Portfolio: https://asha-verma-sample.dev

Standard answers:
• Notice period: 30 days
• Current ctc: 12 LPA
• Expected ctc: 18 LPA
• Total experience years: 3
• Work authorization: Indian citizen; authorized to work in India without sponsorship
• Requires visa sponsorship for india: No
• Willing to relocate: Yes, within India
• Remote preference: Open to remote, hybrid or on-site
• Earliest start date: Within 30 days of offer
• How did you hear: Job posting shared in a community channel

Drafting: 40 to 100 words, never "passionate", "synergy", "I am writing to express", "fast-paced environment", \
"team player"

Master Resume:
Machine learning engineer with 3 years building LLM applications and data pipelines in Python.
Experience:
• Machine Learning Engineer, Nimbus Analytics, 2023-07 to present (8 bullets)
• Data Engineer, Kestrel Software, 2022-01 to 2023-06 (5 bullets)
• Software Engineering Intern, Lumen Labs, 2021-05 to 2021-12 (3 bullets)
• Python Developer, Freelance, 2020-06 to 2021-04 (4 bullets)
Projects:
• Agentic research assistant
• Resume parser
• Android expense tracker
• LLM eval dashboard
• Semantic code search
• Kaggle tabular competition
• Speech-to-notes app
• Personal finance chatbot
Education:
• B.Tech, Computer Science, Vellore Institute of Technology, 2018 to 2022, 8.4 CGPA
• Class XII, Science, Delhi Public School, Bengaluru, 2016 to 2018, 92%
Skills: Python, SQL, PyTorch, LangChain, LangGraph, FAISS, FastAPI, Airflow, PySpark, PostgreSQL, BigQuery, Docker, \
pytest, Git, dbt, Great Expectations, Django, Kotlin, Streamlit, Scrapy, pandas, Flask, Chroma, Whisper"""


def test_profile_shows_a_readable_summary_of_the_profile(world: World) -> None:
    world.chat.user_sends(ME, "/profile")
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text == SAMPLE_PROFILE_SUMMARY


def test_profile_lists_the_saved_answers_too(world: World) -> None:
    _paste_screening_form(world)
    world.chat.user_sends(ME, "2 years")
    world.agent.run_until_idle()

    world.chat.user_sends(ME, "/profile")
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text == f"{SAMPLE_PROFILE_SUMMARY}\n\nSaved Answers:\n• {PYTORCH}: 2 years"


def _profile_file(**contact: str) -> bytes:
    """The sample Profile file, with some contact details changed."""
    profile = json.loads(SAMPLE_PROFILE.read_text(encoding="utf-8"))
    profile["contact"].update(contact)
    return json.dumps(profile).encode()


NEW_PHONE = "+91 91234 56789"


def test_a_valid_profile_file_replaces_the_profile_for_the_next_application(world: World) -> None:
    world.chat.user_sends_file(ME, "profile.json", _profile_file(phone=NEW_PHONE))
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text == (
        "Profile updated from profile.json. Applications filled from now on use it; "
        "ones already filled keep their values.")
    _paste(world, "google-form", GOOGLE_FORM_PLAN)
    review = world.chat.sent[-1].text
    assert f"• Phone number: {NEW_PHONE}" in review
    world.chat.user_sends(ME, "/profile")
    world.agent.run_until_idle()
    assert f"• Phone: {NEW_PHONE}\n" in world.chat.sent[-1].text


def test_a_replaced_profile_is_still_in_use_after_a_restart(world: World, tmp_path: Path,
                                                            browser: LocalChromium) -> None:
    world.chat.user_sends_file(ME, "profile.json", _profile_file(phone=NEW_PHONE))
    world.agent.run_until_idle()

    chat = InMemoryChat()
    restarted = Agent(profile_file=tmp_path / "profile.json", data_dir=tmp_path, allowed_user_id=ME, chat=chat,
                      browser=browser, links=ShortLinks(), llm=ScriptedLLM(), files=InMemoryFileStore(),
                      clock=ControllableClock(START))
    chat.user_sends(ME, "/profile")
    restarted.run_until_idle()

    assert f"• Phone: {NEW_PHONE}\n" in chat.sent[-1].text


def test_an_invalid_profile_file_is_rejected_with_what_is_wrong_and_the_old_profile_stays(world: World) -> None:
    world.chat.user_sends_file(ME, "profile.json", _profile_file(phone=NEW_PHONE, email="asha at example"))
    world.agent.run_until_idle()

    reply = world.chat.sent[-1].text
    assert reply.startswith(
        "I kept your current Profile. I read profile.json as a Profile update, but it is invalid: contact.email: ")
    assert NEW_PHONE not in reply
    world.chat.user_sends(ME, "/profile")
    world.agent.run_until_idle()
    assert world.chat.sent[-1].text == SAMPLE_PROFILE_SUMMARY
    _paste(world, "google-form", GOOGLE_FORM_PLAN)
    assert "• Phone number: +91 98765 43210" in world.chat.sent[-1].text


def test_a_file_that_is_not_json_is_rejected(world: World) -> None:
    world.chat.user_sends_file(ME, "resume.pdf", b"%PDF-1.7 \xe2\x80\x93 not a Profile")
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text.startswith(
        "I kept your current Profile. I read resume.pdf as a Profile update, but it isn't valid JSON: ")


def test_a_file_that_is_not_text_is_rejected(world: World) -> None:
    world.chat.user_sends_file(ME, "photo.jpg", b"\xff\xd8\xff\xe0 binary")
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text == (
        "I kept your current Profile. I read photo.jpg as a Profile update, but it isn't UTF-8 text.")


def test_a_profile_file_saved_with_a_byte_order_mark_is_accepted(world: World) -> None:
    # As Notepad on Windows saves UTF-8.
    world.chat.user_sends_file(ME, "profile.json", b"\xef\xbb\xbf" + _profile_file(phone=NEW_PHONE))
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text.startswith("Profile updated")


def test_a_file_from_anyone_else_is_ignored(world: World) -> None:
    world.chat.user_sends_file(STRANGER, "profile.json", _profile_file(phone=NEW_PHONE))
    world.agent.run_until_idle()

    assert world.chat.sent == []
    world.chat.user_sends(ME, "/profile")
    world.agent.run_until_idle()
    assert world.chat.sent[-1].text == SAMPLE_PROFILE_SUMMARY
