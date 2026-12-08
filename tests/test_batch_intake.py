"""Ticket 05: batch intake, dedup and receipts."""

from __future__ import annotations

from datetime import timedelta

from quickly_ply.lifecycle import Status
from quickly_ply.ports import Outgoing
from tests.conftest import ME, World
from tests.test_email_apply import EMAIL_BODY, EMAIL_PLAN
from tests.test_tailored_resume import SELECTION
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN


def test_a_whatsapp_paste_gives_one_lead_per_post_with_the_prefixes_stripped(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN, GOOGLE_FORM_PLAN)
    first, second = world.fixtures.url("google-form?job=1"), world.fixtures.url("google-form?job=2")

    world.chat.user_sends(ME, (
        f"[01/12/2026, 10:15] Priya HR: Hiring ML Engineers at Acme!\nApply here: {first}\n"
        f"[01/12/2026, 10:20] Jobs Bot: Data role, Bengaluru, 2+ yrs. {second}"
    ))
    world.agent.run_until_idle()

    assert world.chat.sent[0].text == "Found 2 Leads: 2 new."
    assert [(a.apply_url, a.post_text) for a in world.agent.applications()] == [
        (first, f"Hiring ML Engineers at Acme!\nApply here: {first}"),
        (second, f"Data role, Bengaluru, 2+ yrs. {second}"),
    ]


def test_a_shortened_link_and_a_tracking_tagged_link_to_one_job_make_one_application(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    short = world.links.add("https://bit.ly/acme-ml",
                            world.fixtures.url("google-form?utm_source=whatsapp&utm_medium=social&usp=sf_link"))
    tagged = world.fixtures.url("google-form?fbclid=IwAR0abc&utm_campaign=dec")

    world.chat.user_sends(ME, f"Acme is hiring! {short}\nSame job, other link: {tagged}")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.apply_url == world.fixtures.url("google-form")


def _paste(world: World, text: str) -> Outgoing:
    """Send a Batch and return its receipt."""
    sent_before = len(world.chat.sent)
    world.chat.user_sends(ME, text)
    world.agent.run_until_idle()
    return world.chat.sent[sent_before]


def test_resending_a_lead_in_review_creates_nothing_and_the_receipt_says_why(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    url = world.fixtures.url("google-form")
    _paste(world, url)

    receipt = _paste(world, f"Still open? {url}?utm_source=whatsapp")

    assert len(world.agent.applications()) == 1
    assert receipt.text == "Found 1 Lead: 0 new.\n• Acme Robotics: Machine Learning Engineer — in review"
    assert receipt.buttons == ()


def _skip(world: World, url: str) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    _paste(world, url)
    world.chat.user_taps(ME, world.chat.sent[-1], "Skip")
    world.agent.run_until_idle()


def test_resending_a_skipped_lead_says_when_it_was_skipped_and_offers_reopen(world: World) -> None:
    url = world.fixtures.url("google-form")
    # 19:00 UTC on Dec 1 is already Dec 2 in India, where the user is.
    world.clock.advance(timedelta(hours=9, minutes=30))
    _skip(world, url)
    world.clock.advance(timedelta(days=3))

    receipt = _paste(world, url)

    assert len(world.agent.applications()) == 1
    assert receipt.text == "Found 1 Lead: 0 new.\n• Acme Robotics: Machine Learning Engineer — you skipped this on Dec 2"
    assert [b.label for b in receipt.buttons] == ["Reopen Acme Robotics: Machine Learning Engineer"]


def test_reopen_moves_a_skipped_application_back_to_queued_and_it_comes_back_for_review(world: World) -> None:
    url = world.fixtures.url("google-form")
    _skip(world, url)
    receipt = _paste(world, url)
    world.llm.script(GOOGLE_FORM_PLAN)

    world.chat.user_taps(ME, receipt, "Reopen Acme Robotics: Machine Learning Engineer")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert [t.status for t in application.history][3:] == [
        Status.SKIPPED, Status.QUEUED, Status.FILLING, Status.AWAITING_REVIEW,
    ]
    assert world.chat.sent[-2].text == "Reopened Acme Robotics: Machine Learning Engineer."
    assert [b.label for b in world.chat.sent[-1].buttons] == ["Submit", "Edit", "Skip"]


def test_an_old_reopen_button_cannot_reopen_twice(world: World) -> None:
    url = world.fixtures.url("google-form")
    _skip(world, url)
    receipt = _paste(world, url)
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_taps(ME, receipt, "Reopen Acme Robotics: Machine Learning Engineer")
    world.agent.run_until_idle()

    world.chat.user_taps(ME, receipt, "Reopen Acme Robotics: Machine Learning Engineer")
    world.agent.run_until_idle()

    [application] = world.agent.applications()
    assert application.status is Status.AWAITING_REVIEW
    assert world.chat.sent[-1].text == (
        "Acme Robotics: Machine Learning Engineer is Awaiting Review, so it can't be reopened."
    )


def test_resending_a_submitted_lead_twice_in_one_batch_explains_both_drops(world: World) -> None:
    url = world.fixtures.url("google-form")
    world.llm.script(GOOGLE_FORM_PLAN)
    _paste(world, url)
    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    receipt = _paste(world, f"{url}\n{world.fixtures.url('google-form?utm_source=whatsapp')}")

    assert len(world.agent.applications()) == 1
    assert receipt.text == (
        "Found 2 Leads: 0 new.\n"
        "• Acme Robotics: Machine Learning Engineer — already submitted\n"
        f"• {url} — repeated in this Batch"
    )
    assert receipt.buttons == ()
    assert len(world.fixtures.submissions("google-form")) == 1


def test_a_post_with_no_way_to_apply_is_listed_in_the_receipt_and_creates_nothing(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)
    url = world.fixtures.url("google-form")

    receipt = _paste(world, (
        "[01/12/2026, 10:15] Ravi: Python dev needed urgently for a fintech startup in Pune, DM me for details\n"
        f"[01/12/2026, 10:16] Priya HR: ML Engineer at Acme {url}\n"
        "[01/12/2026, 10:17] Ravi: Walk-in drive Saturday, call +91 90000 00000"
    ))

    assert [a.apply_url for a in world.agent.applications()] == [url]
    assert receipt.text == (
        "Found 1 Lead: 1 new.\n"
        '• "Python dev needed urgently for a fintech startup…" — no way to apply found\n'
        '• "Walk-in drive Saturday, call +91 90000 00000" — no way to apply found'
    )


def test_a_post_asking_for_a_cv_by_email_is_a_lead_but_a_link_beside_the_address_wins(world: World) -> None:
    url = world.fixtures.url("google-form")
    world.llm.script(EMAIL_PLAN, SELECTION, EMAIL_BODY, GOOGLE_FORM_PLAN)

    receipt = _paste(world, (
        "[01/12/2026, 10:15] Priya HR: Hiring a data analyst. Send your CV to hr@acme.example\n"
        f"[01/12/2026, 10:16] Priya HR: ML Engineer at Acme {url}, questions to hr@acme.example"
    ))

    assert receipt.text == "Found 2 Leads: 2 new."
    email_lead, link_lead = world.agent.applications()
    assert email_lead.apply_url.startswith("mailto:hr@acme.example?post=")
    assert link_lead.apply_url == url


def test_links_differing_only_in_parameter_order_or_a_closing_bracket_are_one_application(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN)

    _paste(world, (
        f"ML Engineer (apply: {world.fixtures.url('google-form?team=ml&level=2')})\n"
        f"Same one: {world.fixtures.url('google-form?level=2&team=ml')}."
    ))

    [application] = world.agent.applications()
    assert application.apply_url == world.fixtures.url("google-form?level=2&team=ml")
