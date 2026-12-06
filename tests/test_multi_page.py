"""Ticket 09: multi-page forms and the final-button rule."""

from __future__ import annotations

from quickly_ply.lifecycle import Status
from tests.conftest import ME, World

# What the scripted LLM answers for each page of the three-page fixture. The third page only reviews the answers,
# so it has no fields to plan.
PAGE_1_PLAN = {
    "company": "Globex",
    "role": "Data Scientist",
    "fields": [
        {"label": "Full name", "profile_key": "contact.full_name", "value": "Asha Verma"},
        {"label": "Email", "profile_key": "contact.email", "value": "asha.verma.sample@example.com"},
    ],
}
PAGE_2_PLAN = {
    "company": "Globex",
    "role": "Data Scientist",
    "fields": [
        {"label": "Notice period", "profile_key": "standard_answers.notice_period", "value": "30 days"},
        {"label": "Are you willing to relocate to Pune?", "profile_key": "standard_answers.willing_to_relocate",
         "value": "Yes"},
    ],
}
# What the fixture receives when that Fill Plan is submitted.
ANSWERS = {
    "full_name": "Asha Verma",
    "email": "asha.verma.sample@example.com",
    "notice_period": "30 days",
    "relocate": "Yes",
}
PNG = b"\x89PNG\r\n\x1a\n"


def _review(world: World) -> None:
    world.llm.script(PAGE_1_PLAN, PAGE_2_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("multi-page-form"))
    world.agent.run_until_idle()


def test_a_three_page_form_gets_one_fill_plan_and_a_review_with_a_screenshot_of_each_page(world: World) -> None:
    _review(world)

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    review = world.chat.sent[-1]
    assert review.text == (
        "Globex: Data Scientist\n"
        f"{application.apply_url}\n"
        "\n"
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "• Notice period: 30 days\n"
        "• Are you willing to relocate to Pune?: Yes"
    )
    assert len(review.photos) == 3
    assert all(photo.startswith(PNG) for photo in review.photos)
    assert len(set(review.photos)) == 3  # One of each page, not the same page three times.


def test_filling_never_presses_a_final_button_or_one_it_cannot_classify(world: World) -> None:
    _review(world)

    # The fixture's pages carry Submit, Send, Apply, Finish, Back and Proceed buttons beside Next and Continue.
    assert world.fixtures.final_clicks("multi-page-form") == []
    assert world.fixtures.submissions("multi-page-form") == []


def test_approval_replays_every_page_and_only_then_presses_submit(world: World) -> None:
    _review(world)

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.SUBMITTED
    assert world.fixtures.submissions("multi-page-form") == [ANSWERS]
    assert world.fixtures.final_clicks("multi-page-form") == ["Submit"]
    assert world.chat.sent[-1].text == "Submitted ✓ Globex: Data Scientist"


def test_a_missing_answer_on_a_later_page_is_asked_then_the_fill_carries_on_to_the_end(world: World) -> None:
    world.llm.script(PAGE_1_PLAN, {**PAGE_2_PLAN, "fields": PAGE_2_PLAN["fields"][:1]})
    world.chat.user_sends(ME, world.fixtures.url("multi-page-form"))
    world.agent.run_until_idle()
    question = world.chat.sent[-1]

    world.chat.user_taps(ME, question, "Yes")
    world.agent.run_until_idle()

    assert question.text == (
        "Globex: Data Scientist asks something your Profile doesn't answer:\n"
        "Are you willing to relocate to Pune?\n\nTap your answer."
    )
    review = world.chat.sent[-1]
    assert review.text.endswith(
        "From your Profile:\n"
        "• Full name: Asha Verma\n"
        "• Email: asha.verma.sample@example.com\n"
        "• Notice period: 30 days\n"
        "\n"
        "Your answers:\n"
        "• Are you willing to relocate to Pune?: Yes"
    )
    assert len(review.photos) == 3
    assert len(world.llm.requests) == 2  # The pages planned before the question aren't planned again.


# What the scripted LLM answers for each page of the Workday-style flow's form, and the Master Resume items it picks
# for the Tailored Resume its second page takes.
WORKDAY_FLOW_PLANS = (
    {"company": "Initech", "role": "Platform Engineer", "page_has_job_description": True, "fields": [
        {"label": "First Name", "profile_key": "contact.first_name", "value": "Asha"},
        {"label": "Country", "profile_key": "contact.country", "value": "India"},
    ]},
    {"company": "Initech", "role": "Platform Engineer", "page_has_job_description": True, "fields": [
        {"label": "LinkedIn", "profile_key": "contact.linkedin", "value": "https://www.linkedin.com/in/asha-verma-sample"},
    ]},
    {"items": ["exp-1-b1", "exp-1-b2"]},
)
WORKDAY_FLOW_PAGES = ("workday-flow-job", "workday-flow-start", "workday-flow-form")


def test_the_known_non_final_controls_are_no_obstacle_and_no_final_click(world: World) -> None:
    # The job page's Apply leads to Apply Manually, then to a form carrying a navigation menu, a dropdown trigger,
    # an error summary, upload helpers and "Save and Continue".
    world.llm.script(*WORKDAY_FLOW_PLANS)
    world.chat.user_sends(ME, world.fixtures.url("workday-flow-job"))
    world.agent.run_until_idle()
    review = world.chat.sent[-1]

    assert [world.fixtures.final_clicks(page) for page in WORKDAY_FLOW_PAGES] == [[], [], []]
    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()

    assert review.text.startswith("Initech: Platform Engineer\n")
    assert len(review.photos) == 2
    assert world.fixtures.submissions("workday-flow-form") == [{
        "first_name": "Asha",
        "country": "India",
        "linkedin": "https://www.linkedin.com/in/asha-verma-sample",
        "resume": "Asha_Verma_Resume.pdf",
    }]
    assert [world.fixtures.final_clicks(page) for page in WORKDAY_FLOW_PAGES] == [[], [], ["Submit"]]
