"""Ticket 13: custom questions and cover letters get drafts, checked against the Profile's style limits."""

from __future__ import annotations

import base64
import io
import json
from typing import Any

from pypdf import PdfReader

from tests.conftest import ME, SAMPLE_PROFILE, World

# What the scripted LLM answers for the questions fixture's fields.
QUESTIONS_FORM_PLAN = {
    "company": "Orbital Data",
    "role": "LLM Engineer",
    "page_has_job_description": True,
    "fields": [
        {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
        {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
    ],
    "custom_questions": ["Why do you want to join Orbital Data?", "In a sentence or two, what are you proudest of?"],
}

_WORDS = ("I built a retrieval-augmented support assistant at Nimbus Analytics, and that work maps directly onto "
          "the assistants Orbital Data is hiring an engineer to build.").split()


def draft(words: int, grounding: tuple[str, ...] = ("exp-1-b1",), text: str | None = None) -> dict[str, Any]:
    """A scripted draft of `words` words that keeps to the style, unless told otherwise."""
    return {"text": text if text is not None else " ".join((_WORDS * (words // len(_WORDS) + 1))[:words]),
            "grounding": list(grounding)}


# A draft short enough for the proudest-of field's 200 characters.
SHORT = draft(25)


def _review(world: World, *drafts: dict[str, Any], fixture: str = "questions-form",
            plan: dict[str, Any] = QUESTIONS_FORM_PLAN) -> None:
    world.llm.script(plan, *drafts)
    world.chat.user_sends(ME, world.fixtures.url(fixture))
    world.agent.run_until_idle()


def test_a_custom_question_gets_a_drafted_answer_shown_for_judgment(world: World) -> None:
    _review(world, draft(60), SHORT)

    review = world.chat.sent[-1]
    assert review.text == (
        "Orbital Data: LLM Engineer\n"
        f"{world.fixtures.url('questions-form')}\n"
        "\n"
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "\n"
        "Drafted for you, check these:\n"
        f"• Why do you want to join Orbital Data?: {draft(60)['text']}\n"
        f"• In a sentence or two, what are you proudest of?: {SHORT['text']}"
    )
    data = json.loads(world.llm.requests[1].data)
    assert data["question"] == "Why do you want to join Orbital Data?"
    assert data["limits"] == {"min_words": 40, "max_words": 100, "max_characters": None,
                              "banned_phrases": ["passionate", "synergy", "I am writing to express",
                                                 "fast-paced environment", "team player"]}

    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()
    [submission] = world.fixtures.submissions("questions-form")
    assert submission["why"] == draft(60)["text"]
    assert submission["proud"] == SHORT["text"]


def test_a_draft_over_the_word_limit_is_retried_once(world: World) -> None:
    _review(world, draft(130), draft(70), SHORT)

    review = world.chat.sent[-1]
    assert f"• Why do you want to join Orbital Data?: {draft(70)['text']}\n" in review.text
    assert "⚠" not in review.text
    retry = json.loads(world.llm.requests[2].data)
    assert retry["question"] == "Why do you want to join Orbital Data?"
    assert retry["rejected"] == {"text": draft(130)["text"], "problems": ["130 words, more than 100"]}


def test_a_draft_that_still_fails_after_its_retry_is_shown_with_a_warning(world: World) -> None:
    stock = draft(0, text=f"I am a Passionate team player. {draft(50)['text']}")
    _review(world, stock, stock, SHORT)

    review = world.chat.sent[-1]
    assert (f"• Why do you want to join Orbital Data?: {stock['text']}\n"
            '  ⚠ Still fails my checks after a retry: uses "passionate"; uses "team player"\n') in review.text
    retry = json.loads(world.llm.requests[2].data)
    assert retry["rejected"]["problems"] == ['uses "passionate"', 'uses "team player"']


def test_a_draft_that_draws_on_nothing_in_the_master_resume_is_retried(world: World) -> None:
    _review(world, draft(60, grounding=("made-up", "exp-9-b1")), draft(60, grounding=("proj-1",)), SHORT)

    retry = json.loads(world.llm.requests[2].data)
    assert retry["rejected"]["problems"] == ["draws on nothing in your Master Resume"]
    assert "⚠" not in world.chat.sent[-1].text


def test_a_field_with_its_own_lower_character_limit_keeps_to_it(world: World) -> None:
    _review(world, draft(60), draft(45), SHORT)

    proud = json.loads(world.llm.requests[2].data)
    assert proud["question"] == "In a sentence or two, what are you proudest of?"
    # 200 characters can't hold the style's 40 words, so the field's limit is the one that counts.
    assert proud["limits"]["max_characters"] == 200 and proud["limits"]["min_words"] is None
    retry = json.loads(world.llm.requests[3].data)
    assert retry["rejected"]["problems"] == [f"{len(draft(45)['text'])} characters, more than the field takes (200)"]
    assert world.chat.sent[-1].text.endswith(f"• In a sentence or two, what are you proudest of?: {SHORT['text']}")


def test_a_draft_still_too_long_for_its_field_is_cut_to_fit_so_the_form_takes_it_whole(world: World) -> None:
    _review(world, draft(60), draft(45), draft(45))

    review = world.chat.sent[-1]
    cut = draft(45)["text"][:201].rsplit(" ", 1)[0]
    assert len(cut) <= 200
    assert review.text.endswith(
        f"• In a sentence or two, what are you proudest of?: {cut}\n"
        f"  ⚠ Still fails my checks after a retry: {len(draft(45)['text'])} characters, more than the field takes "
        "(200), so I cut it to fit"
    )

    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()
    [submission] = world.fixtures.submissions("questions-form")
    assert submission["proud"] == cut


# The cover-letter fixture's Profile fields; its cover-letter fields are known by their labels.
COVER_LETTER_FORM_PLAN = {**QUESTIONS_FORM_PLAN, "custom_questions": []}


def test_a_cover_letter_is_drafted_once_for_its_text_box_and_as_a_pdf_for_its_file_field(world: World) -> None:
    letter = draft(180)
    _review(world, draft(250), letter, fixture="cover-letter-form", plan=COVER_LETTER_FORM_PLAN)

    first, retry = (json.loads(r.data) for r in world.llm.requests[1:])
    assert first["question"] == "Cover letter"
    assert first["limits"]["max_words"] == 200
    assert retry["rejected"]["problems"] == ["250 words, more than 200"]
    review = world.chat.sent[-1]
    assert review.text.endswith(
        "Drafted for you, check these:\n"
        f"• Cover letter: {letter['text']}\n"
        f"• Cover letter (PDF): Asha_Verma_Cover_Letter.pdf, the same letter as a PDF"
    )

    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()
    [submission] = world.fixtures.submissions("cover-letter-form")
    assert submission["letter"] == letter["text"]
    assert submission["letter_file"]["name"] == "Asha_Verma_Cover_Letter.pdf"
    assert submission["letter_file"]["type"] == "application/pdf"
    pdf = PdfReader(io.BytesIO(base64.b64decode(submission["letter_file"]["base64"])))
    assert len(pdf.pages) == 1
    # Without whitespace, since a line can break after the hyphen in "retrieval-augmented".
    shown = "".join(pdf.pages[0].extract_text().split())
    assert shown.startswith("AshaVerma") and "".join(letter["text"].split()) in shown


def test_the_style_limits_are_the_profiles(world: World) -> None:
    profile = json.loads(SAMPLE_PROFILE.read_text(encoding="utf-8"))
    profile["drafting"] = {"min_words": 20, "max_words": 50, "cover_letter_max_words": 120,
                           "banned_phrases": ["maps directly"]}
    world.chat.user_sends_file(ME, "profile.json", json.dumps(profile).encode())
    world.agent.run_until_idle()

    clean = draft(0, text="I built a support assistant at Nimbus Analytics, which is the kind of assistant Orbital "
                          "Data is hiring an engineer to build.")
    _review(world, draft(45), clean, clean)

    first, retry = (json.loads(r.data) for r in world.llm.requests[1:3])
    assert first["limits"] == {"min_words": 20, "max_words": 50, "max_characters": None,
                               "banned_phrases": ["maps directly"]}
    assert retry["rejected"]["problems"] == ['uses "maps directly"']
    assert "⚠" not in world.chat.sent[-1].text

    world.llm.script(COVER_LETTER_FORM_PLAN, draft(150), draft(100))
    world.chat.user_sends(ME, world.fixtures.url("cover-letter-form"))
    world.agent.run_until_idle()
    letter, letter_retry = (json.loads(r.data) for r in world.llm.requests[5:])
    assert letter["limits"]["max_words"] == 120
    assert letter_retry["rejected"]["problems"] == ["150 words, more than 120", 'uses "maps directly"']
