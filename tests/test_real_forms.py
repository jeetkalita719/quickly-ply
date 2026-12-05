"""Ticket 22: real-form extraction: dropdown options, prefilled values and derived answers."""

from __future__ import annotations

import json
from typing import Any

from quickly_ply.lifecycle import Status
from tests.conftest import ME, World
from tests.test_answers import GENDER, SCREENING_PLAN
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN

# What the scripted LLM answers for the Workday-style fixture.
WORKDAY_PLAN = {
    "company": "Umbrella Corporation",
    "role": "Research Engineer",
    "fields": [
        {"label": "First Name", "profile_key": "contact.first_name", "value": "Asha"},
        {"label": "Email Address", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
        {"label": "Phone Number", "profile_key": "contact.phone", "value": "+91 98765 43210"},
        {"label": "Country/Region", "profile_key": "contact.country", "value": "India"},
    ],
}


# What the scripted LLM answers for the Greenhouse-style fixture. Nothing answers the office dropdown, whose
# options can't be read.
GREENHOUSE_PLAN = {
    "company": "Initech",
    "role": "Applied Scientist",
    "fields": [
        {"label": "First Name", "profile_key": "contact.first_name", "value": "Asha"},
        {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
        {"label": "Country", "profile_key": "contact.country", "value": "India"},
    ],
}


def _fields_sent_to_llm(world: World) -> list[dict[str, Any]]:
    fields: list[dict[str, Any]] = json.loads(world.llm.requests[-1].data)["fields"]
    return fields


def test_a_workday_label_is_split_into_its_label_its_value_and_required(world: World) -> None:
    world.llm.script(WORKDAY_PLAN)

    world.chat.user_sends(ME, world.fixtures.url("workday-form"))
    world.agent.run_until_idle()

    country = next(f for f in _fields_sent_to_llm(world) if f["kind"] == "select")
    assert (country["label"], country["required"], country["value"]) == ("Country/Region", True, "India")


def test_a_dropdown_s_options_are_read_by_opening_it_before_planning(world: World) -> None:
    world.llm.script(WORKDAY_PLAN)

    world.chat.user_sends(ME, world.fixtures.url("workday-form"))
    world.agent.run_until_idle()

    country = next(f for f in _fields_sent_to_llm(world) if f["label"] == "Country/Region")
    assert country["options"] == ["India", "United States", "Germany"]


def test_prefilled_values_are_kept_unless_the_profile_disagrees_and_the_review_shows_old_to_new(
        world: World) -> None:
    world.llm.script(WORKDAY_PLAN)
    url = world.fixtures.url("workday-form")
    world.chat.user_sends(ME, url)
    world.agent.run_until_idle()
    review = world.chat.sent[-1]

    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()

    # Nothing in the Profile answers the prefilled address, so it is kept rather than asked about.
    assert review.text == (
        "Umbrella Corporation: Research Engineer\n"
        f"{url}\n"
        "\n"
        "From your Profile:\n"
        "• First Name: Asha\n"
        "• Email Address: asha.old@example.com → asha.verma.sample@example.com\n"
        "• Phone Number: +919876543210\n"
        "• Country/Region: India"
    )
    assert world.fixtures.submissions("workday-form") == [{
        "first_name": "Asha",
        "email": "asha.verma.sample@example.com",
        "phone": "+919876543210",  # The Profile agrees, so the portal's formatting is left alone.
        "address": "12 MG Road",
        "country": "India",
    }]


EMPLOYED = "Have you previously been employed by Initrode?"

# What the scripted LLM answers for the Lever-style fixture: Initrode isn't an employer in the sample Master
# Resume, so "previously employed by Initrode?" follows from the Profile as No.
LEVER_PLAN = {
    "company": "Initrode",
    "role": "Machine Learning Engineer",
    "fields": [{"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"}],
    "derived": [{"label": EMPLOYED, "value": "No"}],
}


def test_a_radio_group_whose_options_share_no_container_is_extracted_with_all_its_options(world: World) -> None:
    world.llm.script(LEVER_PLAN)

    world.chat.user_sends(ME, world.fixtures.url("lever-form"))
    world.agent.run_until_idle()

    radios = [f for f in _fields_sent_to_llm(world) if f["kind"] == "radio"]
    assert [(f["label"], f["required"], f["options"]) for f in radios] == [(EMPLOYED, True, ["Yes", "No"])]


def test_an_answer_that_follows_from_the_profile_is_filled_and_listed_for_review(world: World) -> None:
    world.llm.script(LEVER_PLAN)
    url = world.fixtures.url("lever-form")
    world.chat.user_sends(ME, url)
    world.agent.run_until_idle()
    review = world.chat.sent[-1]

    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.fill_plan is not None
    assert [(e.label, e.value, e.source) for e in application.fill_plan.entries] == [
        ("Full name", "Asha Verma", "Profile"),
        (EMPLOYED, "No", "Profile"),
    ]
    # The Master Resume was in what the LLM worked it out from.
    assert "Nimbus Analytics" in world.llm.requests[-1].data
    assert review.text == (
        "Initrode: Machine Learning Engineer\n"
        f"{url}\n"
        "\n"
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "\n"
        "Worked out from your Profile, check these:\n"
        f"• {EMPLOYED}: No"
    )
    assert world.fixtures.submissions("lever-form") == [{"name": "Asha Verma", "previously_employed": "No"}]


def test_a_derived_answer_must_be_one_of_the_field_s_options(world: World) -> None:
    world.llm.script({**LEVER_PLAN, "derived": [
        {"label": "Full name", "value": "Asha V."},  # Not a field with options: the LLM's own words.
        {"label": EMPLOYED, "value": "Never"},  # Not one of the options.
    ]})

    world.chat.user_sends(ME, world.fixtures.url("lever-form"))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT
    assert world.chat.sent[-1].text.endswith(f"\n{EMPLOYED}\n\nTap your answer.")


def test_a_voluntary_question_the_llm_also_derives_an_answer_for_is_still_withheld(world: World) -> None:
    world.llm.script({**SCREENING_PLAN, "derived": [{"label": GENDER, "value": "Female"}]})
    world.chat.user_sends(ME, world.fixtures.url("screening-form"))
    world.agent.run_until_idle()

    world.chat.user_sends(ME, "2 years")
    world.agent.run_until_idle()
    world.chat.user_taps(ME, world.chat.sent[-1], "Yes")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.fill_plan is not None
    [gender] = [e for e in application.fill_plan.entries if e.label == GENDER]
    assert (gender.value, gender.source) == ("Prefer not to say", "Withheld Answer")


def test_a_phone_number_is_split_when_the_form_has_a_separate_country_code_field(world: World) -> None:
    world.llm.script({
        "company": "Vandelay Industries",
        "role": "NLP Engineer",
        "fields": [
            {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
            {"label": "Mobile number", "profile_key": "contact.phone", "value": "+91 98765 43210"},
        ],
    })
    world.chat.user_sends(ME, world.fixtures.url("phone-form"))
    world.agent.run_until_idle()

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    assert world.fixtures.submissions("phone-form") == [
        {"name": "Asha Verma", "country_code": "India (+91)", "mobile": "98765 43210"},
    ]


def test_a_form_that_apply_opens_in_a_new_tab_is_filled_and_submitted_in_that_tab(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("job-page"))
    world.agent.run_until_idle()
    review = world.chat.sent[-1]

    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()

    assert review.text.startswith("Acme Robotics: Machine Learning Engineer\n")
    assert world.fixtures.submissions("google-form") == [{
        "full_name": "Asha Verma",
        "email": "asha.verma.sample@example.com",
        "phone": "+91 98765 43210",
        "linkedin": "https://www.linkedin.com/in/asha-verma-sample",
        "notice_period": "30 days",
        "relocate": "Yes",
    }]
    assert world.chat.sent[-1].text == "Submitted ✓ Acme Robotics: Machine Learning Engineer"


def test_an_apply_button_that_might_send_the_application_is_never_pressed(world: World) -> None:
    url = world.fixtures.url("job-page") + "?one-click"

    world.chat.user_sends(ME, url)
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.NEEDS_ME
    assert world.fixtures.submissions("job-page") == []


def test_a_react_select_dropdown_gets_an_option_chosen_from_its_real_list(world: World) -> None:
    world.llm.script(GREENHOUSE_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("greenhouse-form"))
    world.agent.run_until_idle()
    world.chat.user_taps(ME, world.chat.sent[-1], "Leave it blank")  # The unreadable office dropdown.
    world.agent.run_until_idle()

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    country = next(f for f in _fields_sent_to_llm(world) if f["label"] == "Country")
    assert country["options"] == ["India", "United States", "Germany"]
    assert world.fixtures.submissions("greenhouse-form") == [
        {"first_name": "Asha", "email": "asha.verma.sample@example.com", "country": "India", "office": ""},
    ]
    assert world.chat.sent[-1].text == "Submitted ✓ Initech: Applied Scientist"


def test_a_dropdown_whose_options_cannot_be_read_becomes_a_missing_answer(world: World) -> None:
    world.llm.script({**GREENHOUSE_PLAN, "fields": [
        *GREENHOUSE_PLAN["fields"],
        # The LLM guesses an office, but with no options read there is nothing it can choose.
        {"label": "Preferred office", "profile_key": "contact.city", "value": "Bengaluru"},
    ]})

    world.chat.user_sends(ME, world.fixtures.url("greenhouse-form"))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_INPUT
    question = world.chat.sent[-1]
    assert question.text == (
        "Initech: Applied Scientist asks something your Profile doesn't answer:\n"
        "Preferred office\n"
        "\n"
        "Reply with your answer."
    )
    assert [b.label for b in question.buttons] == ["Leave it blank"]
