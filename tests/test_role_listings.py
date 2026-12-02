"""Ticket 06: careers pages with several roles."""

from __future__ import annotations

from typing import Any

from quickly_ply.lifecycle import Status
from quickly_ply.ports import Button, Outgoing
from tests.conftest import ME, World
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN


def _roles(world: World) -> dict[str, Any]:
    """What the scripted LLM answers for the careers fixture: the roles it lists, by their links on the page."""
    return {"roles": [
        {"title": "Machine Learning Engineer", "link": world.fixtures.url("google-form?job=ml")},
        {"title": "Data Analyst", "link": world.fixtures.url("google-form?job=data&utm_source=careers")},
        {"title": "Platform Engineer", "link": world.fixtures.url("google-form?job=platform")},
    ]}


def _paste_listing(world: World) -> Outgoing:
    """Paste the careers fixture and return the role question."""
    world.llm.script(_roles(world))
    world.chat.user_sends(ME, f"Acme Robotics is hiring, lots of roles: {world.fixtures.url('careers')}")
    world.agent.run_until_idle()
    return world.chat.sent[-1]


def test_a_careers_page_asks_which_roles_with_one_button_each_and_creates_no_application(world: World) -> None:
    question = _paste_listing(world)

    assert world.agent.applications() == []
    assert world.chat.sent[0].text == "Found 1 Lead: 1 new."
    assert question.text == (
        f"{world.fixtures.url('careers')} lists several roles. Which do you want to apply for?"
    )
    assert [b.label for b in question.buttons] == [
        "Machine Learning Engineer", "Data Analyst", "Platform Engineer",
    ]


def test_picking_two_roles_creates_two_applications_each_with_its_roles_apply_url(world: World) -> None:
    question = _paste_listing(world)
    world.llm.script(GOOGLE_FORM_PLAN, GOOGLE_FORM_PLAN)

    world.chat.user_taps(ME, question, "Machine Learning Engineer")
    world.chat.user_taps(ME, question, "Data Analyst")
    world.agent.run_until_idle()

    post = f"Acme Robotics is hiring, lots of roles: {world.fixtures.url('careers')}"
    assert [(a.apply_url, a.post_text, a.status) for a in world.agent.applications()] == [
        (world.fixtures.url("google-form?job=ml"), post, Status.AWAITING_REVIEW),
        # The listing's tracking parameter is dropped, as for any Lead.
        (world.fixtures.url("google-form?job=data"), post, Status.AWAITING_REVIEW),
    ]
    assert [m.text for m in world.chat.sent[2:4]] == ["Added Machine Learning Engineer.", "Added Data Analyst."]


def test_picking_a_role_already_in_review_creates_nothing_and_says_why(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form?job=ml"))
    world.agent.run_until_idle()
    question = _paste_listing(world)

    world.chat.user_taps(ME, question, "Machine Learning Engineer")
    world.agent.run_until_idle()

    assert [a.apply_url for a in world.agent.applications()] == [world.fixtures.url("google-form?job=ml")]
    assert world.chat.sent[-1] == Outgoing("Acme Robotics: Machine Learning Engineer — in review")


def test_picking_the_same_role_twice_creates_one_application(world: World) -> None:
    question = _paste_listing(world)
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_taps(ME, question, "Platform Engineer")
    world.agent.run_until_idle()

    world.chat.user_taps(ME, question, "Platform Engineer")
    world.agent.run_until_idle()

    assert len(world.agent.applications()) == 1
    assert world.chat.sent[-1].text == "Acme Robotics: Machine Learning Engineer — in review"


def test_picking_a_skipped_role_says_when_it_was_skipped_and_offers_reopen(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form?job=data"))
    world.agent.run_until_idle()
    world.chat.user_taps(ME, world.chat.sent[-1], "Skip")
    world.agent.run_until_idle()
    question = _paste_listing(world)

    world.chat.user_taps(ME, question, "Data Analyst")
    world.agent.run_until_idle()

    assert len(world.agent.applications()) == 1
    reply = world.chat.sent[-1]
    assert reply.text == "Acme Robotics: Machine Learning Engineer — you skipped this on Dec 1"
    assert [b.label for b in reply.buttons] == ["Reopen Acme Robotics: Machine Learning Engineer"]


def test_the_llm_cannot_offer_a_role_whose_link_is_not_on_the_page(world: World) -> None:
    roles = _roles(world)
    roles["roles"].append({"title": "Senior Engineer", "link": "https://evil.example/apply"})
    world.llm.script(roles)

    world.chat.user_sends(ME, world.fixtures.url("careers"))
    world.agent.run_until_idle()

    assert [b.label for b in world.chat.sent[-1].buttons] == [
        "Machine Learning Engineer", "Data Analyst", "Platform Engineer",
    ]


def test_a_page_the_llm_finds_one_role_on_is_treated_as_an_application_page(world: World) -> None:
    world.llm.script({"roles": [_roles(world)["roles"][0]]}, GOOGLE_FORM_PLAN)

    world.chat.user_sends(ME, world.fixtures.url("careers"))
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.apply_url == world.fixtures.url("careers")


def test_the_listing_never_offers_itself_as_one_of_its_roles(world: World) -> None:
    roles = _roles(world)
    # The page's own "All jobs" link, tracking-tagged: still the listing, not a role.
    roles["roles"].insert(0, {"title": "All jobs", "link": world.fixtures.url("careers?utm_source=nav")})
    world.llm.script(roles)

    world.chat.user_sends(ME, world.fixtures.url("careers"))
    world.agent.run_until_idle()

    assert [b.label for b in world.chat.sent[-1].buttons] == [
        "Machine Learning Engineer", "Data Analyst", "Platform Engineer",
    ]


def test_a_page_whose_roles_cannot_be_read_still_becomes_an_application_and_the_batch_carries_on(
        world: World) -> None:
    world.llm.script({"not": "a list of roles"}, GOOGLE_FORM_PLAN)
    careers, form = world.fixtures.url("careers"), world.fixtures.url("google-form")

    world.chat.user_sends(ME, f"{careers}\n{form}")
    world.agent.run_until_idle()

    # With no form to fill, the careers page is handed to the user as Needs Me during Filling.
    assert [(a.apply_url, a.status) for a in world.agent.applications()] == [
        (careers, Status.NEEDS_ME), (form, Status.AWAITING_REVIEW),
    ]


def test_a_role_button_the_agent_does_not_know_is_answered_not_crashed_on(world: World) -> None:
    world.chat.user_taps(ME, Outgoing("an old question", buttons=(Button("Gone", "role:999"),)), "Gone")
    world.agent.run_until_idle()

    assert world.chat.sent == [Outgoing("That button is out of date. Paste the careers page again to pick a role.")]
    assert world.agent.applications() == []


def test_a_board_with_many_roles_offers_the_first_thirty(world: World) -> None:
    board = world.fixtures.url("big-careers")
    world.llm.script({"roles": [
        {"title": f"Engineer {n}", "link": world.fixtures.url(f"google-form?job={n}")} for n in range(1, 36)
    ]})

    world.chat.user_sends(ME, board)
    world.agent.run_until_idle()

    question = world.chat.sent[-1]
    assert question.text == f"{board} lists 35 roles. Here are the first 30. Which do you want to apply for?"
    assert [b.label for b in question.buttons] == [f"Engineer {n}" for n in range(1, 31)]
