"""Ticket 16: review queue, reminder and duplicate warning."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from quickly_ply.lifecycle import Status
from quickly_ply.ports import Outgoing
from tests.conftest import ME, World
from tests.test_walking_skeleton import GOOGLE_FORM_PLAN

IST = timezone(timedelta(hours=5, minutes=30))


def _plan(company: str, role: str) -> dict[str, object]:
    return {**GOOGLE_FORM_PLAN, "company": company, "role": role}


def _reviews(sent: list[Outgoing]) -> list[Outgoing]:
    return [m for m in sent if any(b.label == "Submit" for b in m.buttons)]


def _three_waiting(world: World) -> None:
    world.llm.script(_plan("Acme Robotics", "Machine Learning Engineer"), _plan("Globex", "Data Scientist"),
                     _plan("Initech", "MLOps Engineer"))
    world.chat.user_sends(ME, "\n".join(world.fixtures.url(f"google-form?job={n}") for n in (1, 2, 3)))
    world.agent.run_until_idle()


def test_three_applications_awaiting_review_send_one_review_with_the_rest_counted(world: World) -> None:
    _three_waiting(world)

    [review] = _reviews(world.chat.sent)
    assert review.text.startswith("Acme Robotics: Machine Learning Engineer\n")
    assert review.text.endswith("\n\n2 more waiting")


def test_acting_on_a_review_sends_the_next_oldest(world: World) -> None:
    _three_waiting(world)

    world.chat.user_taps(ME, world.chat.sent[-1], "Skip")
    world.agent.run_until_idle()

    first, second = _reviews(world.chat.sent)
    assert world.chat.sent[-2].text == "Skipped Acme Robotics: Machine Learning Engineer."
    assert world.chat.sent[-1] is second
    assert second.text.startswith("Globex: Data Scientist\n")
    assert second.text.endswith("\n\n1 more waiting")

    world.chat.user_taps(ME, second, "Submit")
    world.agent.run_until_idle()

    third = _reviews(world.chat.sent)[-1]
    assert world.chat.sent[-2].text == "Submitted ✓ Globex: Data Scientist"
    assert third.text.startswith("Initech: MLOps Engineer\n")
    assert "more waiting" not in third.text


def test_a_captcha_right_after_submit_is_shown_at_once_ahead_of_the_waiting_reviews(world: World) -> None:
    world.llm.script(_plan("Acme Robotics", "Machine Learning Engineer"), _plan("Globex", "Data Scientist"))
    world.chat.user_sends(ME, f"{world.fixtures.url('google-form?captcha-at-submit&job=1')}\n"
                              f"{world.fixtures.url('google-form?job=2')}")
    world.agent.run_until_idle()

    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()

    captcha_prompt, next_review = world.chat.sent[-2:]
    assert captcha_prompt.text.startswith("Acme Robotics: Machine Learning Engineer: a CAPTCHA is in the way.")
    assert next_review.text.startswith("Globex: Data Scientist\n")


def _reminders(sent: list[Outgoing]) -> list[Outgoing]:
    return [m for m in sent if m.text.startswith("Reminder:")]


def _one_waiting(world: World) -> None:
    """One Application reaches Awaiting Review at 15:00 IST on Dec 1, when the clock starts."""
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, world.fixtures.url("google-form"))
    world.agent.run_until_idle()


def _run_at(world: World, ist: datetime) -> None:
    world.clock.advance(ist - world.clock.now())
    world.agent.run_until_idle()


def test_no_reminder_at_8_pm_for_what_has_waited_less_than_a_day(world: World) -> None:
    _one_waiting(world)

    _run_at(world, datetime(2026, 12, 1, 20, 0, tzinfo=IST))

    assert _reminders(world.chat.sent) == []


def test_the_reminder_comes_at_8_pm_only_and_at_most_once_a_day(world: World) -> None:
    _one_waiting(world)

    _run_at(world, datetime(2026, 12, 2, 16, 0, tzinfo=IST))  # Over a day, but not 8 PM yet.
    assert _reminders(world.chat.sent) == []

    _run_at(world, datetime(2026, 12, 2, 20, 0, tzinfo=IST))
    [reminder] = _reminders(world.chat.sent)
    assert reminder.text == ("Reminder: waiting on you for over a day:\n"
                             "• Acme Robotics: Machine Learning Engineer — in review since Dec 1")

    _run_at(world, datetime(2026, 12, 2, 21, 30, tzinfo=IST))
    assert len(_reminders(world.chat.sent)) == 1

    _run_at(world, datetime(2026, 12, 3, 20, 5, tzinfo=IST))
    assert len(_reminders(world.chat.sent)) == 2


def test_the_same_company_and_role_through_another_link_warns_without_blocking_submit(world: World) -> None:
    first_url, second_url = world.fixtures.url("google-form?job=1"), world.fixtures.url("google-form?job=2")
    world.llm.script(GOOGLE_FORM_PLAN)
    world.chat.user_sends(ME, first_url)
    world.agent.run_until_idle()
    world.chat.user_taps(ME, world.chat.sent[-1], "Submit")
    world.agent.run_until_idle()
    world.clock.advance(timedelta(days=2))

    world.llm.script(_plan("Acme Robotics Inc.", "Machine Learning Engineer"))
    world.chat.user_sends(ME, second_url)
    world.agent.run_until_idle()

    review = world.chat.sent[-1]
    assert review.text.startswith(
        f"Acme Robotics Inc.: Machine Learning Engineer\n{second_url}\n"
        f"⚠ Possible duplicate: you started Acme Robotics: Machine Learning Engineer on Dec 1, through "
        f"{first_url}. It is Submitted.\n")
    world.chat.user_taps(ME, review, "Submit")
    world.agent.run_until_idle()
    assert [a.status for a in world.agent.applications()] == [Status.SUBMITTED, Status.SUBMITTED]


def test_a_different_role_at_the_same_company_is_no_duplicate(world: World) -> None:
    world.llm.script(GOOGLE_FORM_PLAN, _plan("Acme Robotics", "Product Designer"))
    world.chat.user_sends(ME, f"{world.fixtures.url('google-form?job=1')}\n{world.fixtures.url('google-form?job=2')}")
    world.agent.run_until_idle()
    world.chat.user_taps(ME, world.chat.sent[-1], "Skip")
    world.agent.run_until_idle()

    assert "Possible duplicate" not in world.chat.sent[-1].text
