"""Ticket 12: rewording toward the job, checked so it never adds a claim, and Gaps shown in the review."""

from __future__ import annotations

import json
from typing import Any

from quickly_ply.lifecycle import Status
from tests.conftest import ME, World
from tests.test_drafted_answers import QUESTIONS_FORM_PLAN, SHORT, draft
from tests.test_multi_page import WORKDAY_FLOW_PLANS
from tests.test_tailored_resume import UPLOAD_FORM_PLAN, _pages


def _review(world: World, selection: dict[str, Any], post: str = "") -> str:
    """Send the upload fixture, with `post` pasted around its link, and return the review's text. The page of the
    review's resume is in `world.chat.sent[-1]`."""
    world.llm.script(UPLOAD_FORM_PLAN, selection)
    world.chat.user_sends(ME, f"{post} {world.fixtures.url('upload-form')}".strip())
    world.agent.run_until_idle()
    return world.chat.sent[-1].text


def _page(world: World) -> str:
    document = world.chat.sent[-1].document
    assert document is not None
    [page] = _pages(document.content)
    return page


def _reworded(text: str) -> dict[str, Any]:
    """A selection of two bullets, the second reworded to `text`."""
    return {"items": ["exp-1-b1", "exp-1-b3"], "rephrasings": [{"id": "exp-1-b3", "text": text}]}


def test_a_rewording_that_keeps_the_facts_is_used_and_listed_as_a_change(world: World) -> None:
    review = _review(world, _reworded(
        "Built pytest evaluation harnesses scoring answer accuracy on a 400-question gold set before every release."))

    page = _page(world)
    assert "Built pytest evaluation harnesses scoring answer accuracy" in page
    assert "Wrote evaluation harnesses" not in page
    assert '\nReworded: Nimbus Analytics "Wrote evaluation harnesses in pytest…"\n' in review


def _uses_the_original_bullet(world: World, review: str) -> None:
    page = _page(world)
    assert "Wrote evaluation harnesses in pytest that score answer accuracy" in page
    assert "Reworded" not in review


def test_a_rewording_that_adds_a_number_is_rejected_for_the_original_bullet(world: World) -> None:
    review = _review(world, _reworded(
        "Wrote pytest evaluation harnesses that lifted answer accuracy by 12% on a 400-question gold set."))

    _uses_the_original_bullet(world, review)
    assert "12%" not in _page(world)


def test_a_rewording_that_changes_what_a_number_counts_is_rejected_for_the_original_bullet(world: World) -> None:
    review = _review(world, _reworded(
        "Wrote pytest evaluation harnesses that raised answer accuracy by 400% before each release."))

    _uses_the_original_bullet(world, review)


def test_a_rewording_that_adds_a_skill_the_master_resume_lacks_is_rejected_for_the_original_bullet(
    world: World,
) -> None:
    review = _review(world, _reworded(
        "Wrote evaluation harnesses in pytest and Ragas that score answer accuracy on a 400-question gold set."))

    _uses_the_original_bullet(world, review)
    assert "Ragas" not in _page(world)


def test_a_requirement_the_master_resume_lacks_is_a_gap_in_the_review_and_never_in_the_resume(world: World) -> None:
    selection = _reworded("Wrote evaluation harnesses in pytest, run on kubernetes, that score answer accuracy on "
                          "a 400-question gold set.")
    # pytest is in the Master Resume, so it isn't a Gap whatever the LLM says.
    review = _review(world, {**selection, "gaps": ["Kubernetes", "pytest"]})

    assert review.endswith("\n\nGaps, in the job but not in your Master Resume:\n• Kubernetes")
    assert "kubernetes" not in _page(world).casefold()
    assert "Reworded" not in review


def _tailoring_job(world: World) -> dict[str, Any]:
    """The job the Tailored Resume was tailored to, as the LLM was given it."""
    job: dict[str, Any] = json.loads(world.llm.requests[-1].data)["job"]
    return job


def test_the_page_job_description_wins_over_different_pasted_text(world: World) -> None:
    _review(world, {"items": ["exp-1-b1"]}, post="Orbital Data wants a Rust engineer for embedded firmware. Apply:")

    description = _tailoring_job(world)["description"]
    assert "build retrieval-augmented assistants" in description
    assert "Rust" not in description


def test_without_a_page_job_description_the_pasted_text_is_used(world: World) -> None:
    world.llm.script({**UPLOAD_FORM_PLAN, "page_has_job_description": False}, {"items": ["exp-1-b1"]})
    world.chat.user_sends(ME, f"Orbital Data wants an LLM engineer for RAG work. {world.fixtures.url('upload-form')}")
    world.agent.run_until_idle()

    assert _tailoring_job(world)["description"] == "Orbital Data wants an LLM engineer for RAG work."


def test_with_no_job_description_anywhere_the_user_is_asked_for_a_one_line_description(world: World) -> None:
    world.llm.script({**UPLOAD_FORM_PLAN, "page_has_job_description": False})
    world.chat.user_sends(ME, world.fixtures.url("upload-form"))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT
    question = world.chat.sent[-1]
    assert question.text == (
        "Orbital Data: LLM Engineer: I found no job description on the page or in what you pasted. Reply with a "
        "one-line description of the role, so I can tailor your application to it.")
    assert question.buttons == ()

    world.llm.script({"items": ["exp-1-b1"]})
    world.chat.user_sends(ME, "LLM engineer building RAG assistants")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    assert _tailoring_job(world)["description"] == "LLM engineer building RAG assistants"
    review = world.chat.sent[-1]
    assert review.document is not None and "Built a retrieval-augmented support assistant" in _page(world)
    # It describes this job only, so it isn't kept as a Saved Answer for later forms.
    assert "Your answers" not in review.text
    world.chat.user_sends(ME, "/profile")
    world.agent.run_until_idle()
    assert "Saved Answers" not in world.chat.sent[-1].text


def test_a_draft_that_adds_a_claim_is_retried_and_then_shown_with_a_warning(world: World) -> None:
    claims = draft(0, text=f"I lifted answer accuracy by 12% with TensorFlow. {draft(45)['text']}")
    world.llm.script(QUESTIONS_FORM_PLAN, claims, claims, SHORT)
    world.chat.user_sends(ME, world.fixtures.url("questions-form"))
    world.agent.run_until_idle()

    retry = json.loads(world.llm.requests[2].data)
    assert retry["rejected"]["problems"] == ['adds "12%", "TensorFlow", which your Master Resume doesn\'t have']
    # The company and employers it names, and the proudest-of draft, add nothing.
    assert world.chat.sent[-1].text.count("⚠") == 1
    assert (f"• Why do you want to join Orbital Data?: {claims['text']}\n"
            '  ⚠ Still fails my checks after a retry: adds "12%", "TensorFlow", which your Master Resume doesn\'t '
            "have\n") in world.chat.sent[-1].text


def test_a_later_page_that_needs_a_job_description_asks_for_one_without_planning_again(world: World) -> None:
    page_1, page_2, selection = WORKDAY_FLOW_PLANS
    world.llm.script({**page_1, "page_has_job_description": False}, {**page_2, "page_has_job_description": False})
    world.chat.user_sends(ME, world.fixtures.url("workday-flow-job"))
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text.startswith("Initech: Platform Engineer: I found no job description")
    world.llm.script(selection)
    world.chat.user_sends(ME, "Platform engineer running a Python data platform")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    assert _tailoring_job(world)["description"] == "Platform engineer running a Python data platform"
    assert world.chat.sent[-1].document is not None
    assert len(world.llm.requests) == 3  # Both pages planned once, then the Tailored Resume.
