"""Ticket 07: Missing Answers, Saved Answers and Withheld Answers."""

from __future__ import annotations

import json

from quickly_ply.lifecycle import Status
from quickly_ply.ports import Button
from tests.conftest import ME, World

PYTORCH = "How many years of PyTorch experience do you have?"
TRAVEL = "Are you willing to travel abroad for up to two weeks a quarter?"
GENDER = "Gender (voluntary)"
CONFIRM = "I confirm the information I have provided is accurate."

# What the scripted LLM answers for the screening fixture: the Profile answers three fields, one of them
# optional; the PyTorch and travel questions are left out because nothing answers them.
SCREENING_PLAN = {
    "company": "Bluefin Labs",
    "role": "Data Scientist",
    "fields": [
        {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
        {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
        {"label": "GitHub profile", "profile_key": "contact.github", "value": "https://github.com/asha-verma-sample"},
    ],
    "declarations": [CONFIRM],
    "withheld": [{"label": GENDER, "value": "Prefer not to say"}],
}


def _paste_screening_form(world: World) -> None:
    world.llm.script(SCREENING_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("screening-form"))
    world.agent.run_until_idle()


def test_a_question_the_profile_cannot_answer_is_asked_in_chat(world: World) -> None:
    _paste_screening_form(world)

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT
    assert [t.status for t in application.history] == [Status.QUEUED, Status.FILLING, Status.AWAITING_INPUT]
    question = world.chat.sent[-1]
    assert question.text == (
        "Bluefin Labs: Data Scientist asks something your Profile doesn't answer:\n"
        f"{PYTORCH}\n"
        "\n"
        "Reply with your answer."
    )
    assert question.buttons == ()
    assert world.fixtures.submissions("screening-form") == []


def _answer_screening_questions(world: World) -> None:
    world.chat.user_sends(ME, "2 years")
    world.agent.run_until_idle()
    world.chat.user_taps(ME, world.chat.sent[-1], "Yes")
    world.agent.run_until_idle()


def test_the_travel_question_offers_the_form_s_options_as_buttons(world: World) -> None:
    _paste_screening_form(world)

    world.chat.user_sends(ME, "2 years")
    world.agent.run_until_idle()

    question = world.chat.sent[-1]
    assert question.text == (
        "Bluefin Labs: Data Scientist asks something your Profile doesn't answer:\n"
        f"{TRAVEL}\n"
        "\n"
        "Tap your answer."
    )
    assert [b.label for b in question.buttons] == ["Yes", "No"]


def test_answering_every_question_finishes_filling_and_sends_the_review(world: World) -> None:
    _paste_screening_form(world)

    _answer_screening_questions(world)

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    assert [t.status for t in application.history] == [
        Status.QUEUED, Status.FILLING, Status.AWAITING_INPUT, Status.FILLING, Status.AWAITING_REVIEW,
    ]
    assert application.fill_plan is not None
    assert [(e.label, e.required, e.value, e.source) for e in application.fill_plan.entries] == [
        ("Full name", True, "Asha Verma", "Profile"),
        ("Email", True, "asha.verma.sample@example.com", "Profile"),
        ("GitHub profile", False, "https://github.com/asha-verma-sample", "Profile"),
        (PYTORCH, True, "2 years", "Saved Answer"),
        (TRAVEL, True, "Yes", "Saved Answer"),
        (GENDER, False, "Prefer not to say", "Withheld Answer"),
        (CONFIRM, True, "Yes", "declaration"),
    ]


def test_the_review_lists_your_answers_the_withheld_answer_and_the_declaration(world: World) -> None:
    _paste_screening_form(world)

    _answer_screening_questions(world)

    review = world.chat.sent[-1]
    assert review.text == (
        "Bluefin Labs: Data Scientist\n"
        f"{world.fixtures.url('screening-form')}\n"
        "\n"
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "• GitHub profile: https://github.com/asha-verma-sample\n"
        "\n"
        "Your answers:\n"
        f"• {PYTORCH}: 2 years\n"
        f"• {TRAVEL}: Yes\n"
        "\n"
        "Withheld (no answer in your Profile):\n"
        f"• {GENDER}: Prefer not to say\n"
        "\n"
        "Declarations I ticked:\n"
        f"• {CONFIRM}"
    )
    assert [b.label for b in review.buttons] == ["Submit", "Edit", "Skip"]


def test_submitting_sends_the_answers_the_withheld_answer_and_the_ticked_declaration(world: World) -> None:
    _paste_screening_form(world)
    _answer_screening_questions(world)

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert world.fixtures.submissions("screening-form") == [{
        "full_name": "Asha Verma",
        "email": "asha.verma.sample@example.com",
        "github": "https://github.com/asha-verma-sample",
        "pytorch": "2 years",
        "travel": "Yes",
        "gender": "Prefer not to say",
        "confirm": True,
    }]


def test_the_withheld_answer_is_recorded_for_the_application(world: World) -> None:
    _paste_screening_form(world)

    _answer_screening_questions(world)

    [application] = world.agent.applications()
    assert application.withheld_answers == [GENDER]


SECOND_PYTORCH = "Years of hands-on PyTorch experience"
SECOND_TRAVEL = "Can you travel internationally for about two weeks every quarter?"
REFERRAL = "Referral code (if any)"
PRIVACY = "I agree to Orbit Health processing my data under its privacy policy."

# The second form's plan: its PyTorch and travel questions are answered by the Saved Answers from the first.
SECOND_SCREENING_PLAN = {
    "company": "Orbit Health",
    "role": "ML Engineer",
    "fields": [
        {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
        {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
        {"label": SECOND_PYTORCH, "profile_key": "saved_answers.1", "value": "2 years"},
        {"label": SECOND_TRAVEL, "profile_key": "saved_answers.2", "value": "Yes"},
    ],
    "declarations": [PRIVACY],
}


def _apply_to_second_form(world: World) -> None:
    _paste_screening_form(world)
    _answer_screening_questions(world)
    world.llm.script(SECOND_SCREENING_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("second-screening-form"))
    world.agent.run_until_idle()


def test_answers_are_kept_as_saved_answers_for_the_llm_to_match_by_meaning(world: World) -> None:
    _apply_to_second_form(world)

    data = json.loads(world.llm.requests[-1].data)
    assert data["saved_answers"] == {
        "saved_answers.1": {"question": PYTORCH, "answer": "2 years"},
        "saved_answers.2": {"question": TRAVEL, "answer": "Yes"},
    }


def test_an_optional_question_can_be_left_blank(world: World) -> None:
    _apply_to_second_form(world)

    question = world.chat.sent[-1]
    assert question.text.endswith(f"{REFERRAL}\n\nReply with your answer.")
    world.chat.user_taps(ME, question, "Leave it blank")
    world.agent.run_until_idle()

    second = world.agent.applications()[1]
    assert second.status is Status.AWAITING_REVIEW
    assert second.fill_plan is not None
    assert REFERRAL not in [e.label for e in second.fill_plan.entries]


def test_a_reused_saved_answer_is_flagged_in_the_review(world: World) -> None:
    _apply_to_second_form(world)

    world.chat.user_taps(ME, world.chat.sent[-1], "Leave it blank")
    world.agent.run_until_idle()
    # The first form's review is still in front of the user, so the second's waits for it.
    [first_review] = [m for m in world.chat.sent if Button("Skip", "skip:1") in m.buttons]
    world.chat.user_taps(ME, first_review, "Skip")
    world.agent.run_until_idle()

    review = world.chat.sent[-1]
    assert review.text == (
        "Orbit Health: ML Engineer\n"
        f"{world.fixtures.url('second-screening-form')}\n"
        "\n"
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "\n"
        "Saved Answers I reused, check they fit:\n"
        f"• {SECOND_PYTORCH}: 2 years (your answer to \"{PYTORCH}\")\n"
        f"• {SECOND_TRAVEL}: Yes (your answer to \"{TRAVEL}\")\n"
        "\n"
        "Declarations I ticked:\n"
        f"• {PRIVACY}"
    )
    second = world.agent.applications()[1]
    assert second.fill_plan is not None
    assert [(e.label, e.source) for e in second.fill_plan.entries if e.source == "Saved Answer"] == [
        (SECOND_PYTORCH, "Saved Answer"), (SECOND_TRAVEL, "Saved Answer"),
    ]


def test_the_llm_cannot_withhold_with_a_real_answer_or_tick_a_field_that_is_not_a_checkbox(world: World) -> None:
    world.llm.script({
        "company": "Bluefin Labs",
        "role": "Data Scientist",
        "fields": [
            {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
            {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
            {"label": "GitHub profile", "profile_key": "contact.github", "value": "x"},
            # A Saved Answer that doesn't exist.
            {"label": PYTORCH, "profile_key": "saved_answers.7", "value": "5 years"},
        ],
        # A declaration that isn't a checkbox.
        "declarations": [TRAVEL, CONFIRM],
        # "Withheld" with an option that answers the question instead of declining it.
        "withheld": [{"label": GENDER, "value": "Female"}],
    })
    world.chat.user_sends(ME, world.fixtures.url("screening-form"))
    world.agent.run_until_idle()

    world.chat.user_sends(ME, "2 years")
    world.agent.run_until_idle()
    world.chat.user_taps(ME, world.chat.sent[-1], "No")
    world.agent.run_until_idle()

    question = world.chat.sent[-1]
    assert question.text.endswith(f"{GENDER}\n\nTap your answer.")
    assert [b.label for b in question.buttons] == ["Female", "Male", "Non-binary", "Prefer not to say",
                                                   "Leave it blank"]


def test_text_sent_while_a_question_waits_for_a_tap_is_a_new_batch(world: World) -> None:
    _paste_screening_form(world)
    world.chat.user_sends(ME, "2 years")
    world.agent.run_until_idle()
    world.llm.script(SECOND_SCREENING_PLAN)

    world.chat.user_sends(ME, world.fixtures.url("second-screening-form"))
    world.agent.run_until_idle()

    assert [a.apply_url for a in world.agent.applications()] == [
        world.fixtures.url("screening-form"), world.fixtures.url("second-screening-form"),
    ]


def test_only_one_question_is_in_front_of_the_user_at_a_time(world: World) -> None:
    _paste_screening_form(world)
    world.chat.user_sends(ME, "2 years")
    world.agent.run_until_idle()
    travel_question = world.chat.sent[-1]
    world.llm.script(SECOND_SCREENING_PLAN | {"fields": SECOND_SCREENING_PLAN["fields"][:2]})

    world.chat.user_sends(ME, world.fixtures.url("second-screening-form"))
    world.agent.run_until_idle()

    # The second Application waits its turn: only its receipt was sent.
    assert world.chat.sent[-1].text == "Found 1 Lead: 1 new."
    assert world.agent.applications()[1].status is Status.AWAITING_INPUT
    world.chat.user_taps(ME, travel_question, "Yes")
    world.agent.run_until_idle()
    review, next_question = world.chat.sent[-2:]
    assert review.text.startswith("Bluefin Labs: Data Scientist\n")
    assert next_question.text.startswith(f"Orbit Health: ML Engineer asks something your Profile doesn't answer:\n"
                                         f"{SECOND_PYTORCH}\n")


def test_tapping_an_already_answered_question_changes_nothing(world: World) -> None:
    _paste_screening_form(world)
    world.chat.user_sends(ME, "2 years")
    world.agent.run_until_idle()
    travel_question = world.chat.sent[-1]
    world.chat.user_taps(ME, travel_question, "Yes")
    world.agent.run_until_idle()
    [answered] = world.agent.applications()

    world.chat.user_taps(ME, travel_question, "No")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.history == answered.history
    assert application.fill_plan == answered.fill_plan
    assert world.chat.sent[-1].text == "Bluefin Labs: Data Scientist: that question was already answered."


def test_a_required_question_is_never_withheld(world: World) -> None:
    world.llm.script(SCREENING_PLAN | {
        "fields": SCREENING_PLAN["fields"][1:],
        "withheld": [{"label": "Full name", "value": "Prefer not to say"}, {"label": GENDER, "value": "Prefer not to say"}],
    })

    world.chat.user_sends(ME, world.fixtures.url("screening-form"))
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text.splitlines()[1] == "Full name"


def test_a_saved_answer_is_reused_on_a_choice_only_as_the_answer_the_user_gave(world: World) -> None:
    _paste_screening_form(world)
    _answer_screening_questions(world)  # Travel: "Yes".
    world.llm.script(SECOND_SCREENING_PLAN | {"fields": [
        {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
        {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
        {"label": SECOND_PYTORCH, "profile_key": "saved_answers.1", "value": "2 years"},
        # The user saved "Yes"; the LLM picks the other option.
        {"label": SECOND_TRAVEL, "profile_key": "saved_answers.2", "value": "No"},
    ]})

    world.chat.user_sends(ME, world.fixtures.url("second-screening-form"))
    world.agent.run_until_idle()

    assert world.chat.sent[-1].text.splitlines()[1] == SECOND_TRAVEL


def test_a_checkbox_is_only_ticked_from_the_profile_with_a_yes_or_no(world: World) -> None:
    world.llm.script(SCREENING_PLAN | {
        "fields": [
            {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
            {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
            {"label": "GitHub profile", "profile_key": "contact.github", "value": "https://github.com/asha-verma-sample"},
            # A Profile fact that isn't a Yes or No can't say whether to tick the box.
            {"label": CONFIRM, "profile_key": "standard_answers.willing_to_relocate", "value": "Yes, within India"},
        ],
        "declarations": [],
    })
    world.chat.user_sends(ME, world.fixtures.url("screening-form"))
    world.agent.run_until_idle()
    world.chat.user_sends(ME, "2 years")
    world.agent.run_until_idle()

    world.chat.user_taps(ME, world.chat.sent[-1], "Yes")
    world.agent.run_until_idle()

    question = world.chat.sent[-1]
    assert question.text.endswith(f"{CONFIRM}\n\nTap your answer.")
    assert [b.label for b in question.buttons] == ["Yes", "No"]
