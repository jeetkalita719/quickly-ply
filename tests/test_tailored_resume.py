"""Ticket 11: a one-page Tailored Resume, selected from the Master Resume, reviewed and uploaded."""

from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from quickly_ply.agent import Agent
from quickly_ply.lifecycle import Status
from tests.conftest import ME, SAMPLE_PROFILE, START, World
from tests.standins.browser import LocalChromium
from tests.standins.chat import InMemoryChat
from tests.standins.clock import ControllableClock
from tests.standins.files import InMemoryFileStore
from tests.standins.fixture_server import FixtureServer
from tests.standins.links import ShortLinks
from tests.standins.llm import ScriptedLLM

# What the scripted LLM answers for the upload fixture's fields.
UPLOAD_FORM_PLAN = {
    "company": "Orbital Data",
    "role": "LLM Engineer",
    "page_has_job_description": True,
    "fields": [
        {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
        {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
    ],
}

# The Master Resume items the scripted LLM picks for the job, most relevant first.
SELECTION = {"items": ["exp-1-b1", "exp-1-b3", "proj-4", "exp-1-b2", "proj-1"]}


def _review(world: World, selection: dict[str, Any] = SELECTION, query: str = "") -> None:
    world.llm.script(UPLOAD_FORM_PLAN, selection)
    world.chat.user_sends(ME, world.fixtures.url("upload-form") + query)
    world.agent.run_until_idle()


def _pages(pdf: bytes) -> list[str]:
    """The text of each page of a PDF, with its line breaks undone."""
    return [" ".join(page.extract_text().split()) for page in PdfReader(io.BytesIO(pdf)).pages]


def test_the_review_attaches_a_one_page_tailored_resume_and_what_changed(world: World) -> None:
    _review(world)

    review = world.chat.sent[-1]
    assert review.document is not None
    assert review.document.name == "Asha_Verma_Resume.pdf"
    [page] = _pages(review.document.content)
    assert "Nimbus Analytics" in page and "Machine Learning Engineer" in page
    assert page.index("Wrote evaluation harnesses") < page.index("Cut LLM inference cost")
    assert page.index("LLM eval dashboard") < page.index("Agentic research assistant")
    assert "Kestrel Software" not in page and "Resume parser" not in page
    assert review.text == (
        "Orbital Data: LLM Engineer\n"
        f"{world.fixtures.url('upload-form')}\n"
        "\n"
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "\n"
        "Tailored Resume, attached:\n"
        "• Resume/CV: Asha_Verma_Resume.pdf\n"
        'Moved up: Nimbus Analytics "Wrote evaluation harnesses in pytest…", LLM eval dashboard\n'
        "Dropped: 5 Nimbus Analytics bullets, Kestrel Software, Lumen Labs, Freelance, Resume parser, "
        "Android expense tracker, Semantic code search, Kaggle tabular competition, Speech-to-notes app, "
        "Personal finance chatbot"
    )


# Every item in the sample Master Resume, in its own order: more than fits on one page.
EVERYTHING = {"items": [
    *(f"exp-1-b{n}" for n in range(1, 9)), *(f"exp-2-b{n}" for n in range(1, 6)),
    *(f"exp-3-b{n}" for n in range(1, 4)), *(f"exp-4-b{n}" for n in range(1, 5)),
    *(f"proj-{n}" for n in range(1, 9)),
]}


def test_a_selection_that_overflows_one_page_loses_its_lowest_ranked_items_before_the_review(world: World) -> None:
    _review(world, EVERYTHING)

    review = world.chat.sent[-1]
    assert review.document is not None
    [page] = _pages(review.document.content)
    assert "Kaggle tabular competition" in page
    assert "Speech-to-notes app" not in page and "Personal finance chatbot" not in page
    assert review.text.endswith(
        "Tailored Resume, attached:\n"
        "• Resume/CV: Asha_Verma_Resume.pdf\n"
        "Dropped to fit one page: Speech-to-notes app, Personal finance chatbot"
    )


def _submit(world: World) -> bytes:
    """Approve the review and submit it. Returns the reviewed Tailored Resume."""
    _review(world)
    review = world.chat.sent[-1]
    assert review.document is not None
    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()
    return review.document.content


def test_the_file_field_receives_the_reviewed_resume_under_a_neutral_name(world: World) -> None:
    reviewed = _submit(world)

    [submission] = world.fixtures.submissions("upload-form")
    assert submission["full_name"] == "Asha Verma"
    assert submission["resume"]["name"] == "Asha_Verma_Resume.pdf"
    assert submission["resume"]["type"] == "application/pdf"
    assert base64.b64decode(submission["resume"]["base64"]) == reviewed


def test_the_resume_sent_is_kept_with_the_application(world: World) -> None:
    reviewed = _submit(world)

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert application.fill_plan is not None and application.fill_plan.tailored_resume is not None
    sent = world.files.get(application.fill_plan.tailored_resume.file_id)
    assert sent == reviewed
    [submission] = world.fixtures.submissions("upload-form")
    assert base64.b64decode(submission["resume"]["base64"]) == sent


def test_a_resume_the_form_drops_stops_the_submit_and_comes_with_the_handoff(world: World) -> None:
    _review(world, query="?reject-resume")
    review = world.chat.sent[-1]

    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    handoff = world.chat.sent[-1]
    assert handoff.text.startswith(
        "Orbital Data: LLM Engineer: I stopped before sending, because 'Resume/CV' holds '' instead of "
        "'Asha_Verma_Resume.pdf'. Nothing was sent.")
    assert handoff.document == review.document
    # The resume comes as the document; its file name isn't something to paste.
    assert handoff.copyable == ("Asha Verma", "asha.verma.sample@example.com")
    assert world.fixtures.submissions("upload-form") == []


def test_ids_the_master_resume_does_not_have_and_repeats_are_ignored(world: World) -> None:
    _review(world, {"items": ["exp-9-b1", "exp-1-b3", "exp-1-b3", "edu-1", "made-up"]})

    review = world.chat.sent[-1]
    assert review.document is not None
    [page] = _pages(review.document.content)
    assert page.count("Wrote evaluation harnesses") == 1
    assert "Built a retrieval-augmented support assistant" not in page
    assert "\nDropped: 7 Nimbus Analytics bullets, Kestrel Software," in review.text


def test_a_master_resume_too_long_to_trim_to_one_page_is_flagged_in_the_review(
    tmp_path: Path, fixtures: FixtureServer, browser: LocalChromium
) -> None:
    profile = json.loads(SAMPLE_PROFILE.read_text(encoding="utf-8"))
    profile["master_resume"]["summary"] = " ".join([profile["master_resume"]["summary"]] * 80)
    profile_file = tmp_path / "profile.json"
    profile_file.write_text(json.dumps(profile), encoding="utf-8")
    chat, llm = InMemoryChat(), ScriptedLLM(UPLOAD_FORM_PLAN, SELECTION)
    agent = Agent(profile_file=profile_file, data_dir=tmp_path, allowed_user_id=ME, chat=chat, browser=browser,
                  links=ShortLinks(), llm=llm, files=InMemoryFileStore(), clock=ControllableClock(START))

    chat.user_sends(ME, fixtures.url("upload-form"))
    agent.run_until_idle()

    assert chat.sent[-1].text.endswith(
        "\nStill longer than one page, even with every bullet and project dropped: shorten the summary, education "
        "or skills in your Master Resume")
