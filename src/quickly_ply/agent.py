"""The agent: everything between the chat transport and the other five adapters.

It turns chat updates into work, and works through Queued Applications.
"""

from __future__ import annotations

from datetime import timedelta, timezone
from functools import partial
from pathlib import Path

from quickly_ply.fill_plan import build_fill_plan
from quickly_ply.form_work import Blocked, FillOutcome, JobClosed, fill_application, submit_application
from quickly_ply.intake import Drop, Listing, take_batch, take_lead, take_role
from quickly_ply.lifecycle import ALLOWED, Application, ConfirmedBy, DisallowedTransition, Status, Tracker
from quickly_ply.listings import find_roles
from quickly_ply.ports import (LLM, BrowserProvider, Button, ChatTransport, Clock, FileStore, LinkResolver, Outgoing,
                               TextReceived)
from quickly_ply.profile import fact_label, load_profile


class Agent:
    def __init__(
        self,
        *,
        profile_file: Path,
        data_dir: Path,
        allowed_user_id: int,
        chat: ChatTransport,
        browser: BrowserProvider,
        links: LinkResolver,
        llm: LLM,
        files: FileStore,
        clock: Clock,
    ) -> None:
        self._profile = load_profile(profile_file)
        self._tracker = Tracker(data_dir, clock)
        self._allowed_user_id = allowed_user_id
        self._chat = chat
        self._browser = browser
        self._links = links
        self._llm = llm
        self._files = files
        self._find_roles = partial(find_roles, browser, llm)

    def applications(self) -> list[Application]:
        return self._tracker.all()

    def run_until_idle(self) -> None:
        """Handle every chat update that has arrived, then fill every Queued Application."""
        for update in self._chat.receive():
            if update.user_id != self._allowed_user_id:
                continue  # The bot answers only its owner; anyone else gets silence.
            if isinstance(update, TextReceived):
                self._on_batch(update.text)
            else:
                self._on_button(update.data)
        while (application := self._tracker.next_queued()) is not None:
            self._fill(application)

    def _on_batch(self, text: str) -> None:
        receipt = take_batch(text, self._tracker, self._links)
        lines = [f"Found {receipt.found} Lead{'' if receipt.found == 1 else 's'}: {len(receipt.new)} new."]
        buttons: list[Button] = []
        for drop in receipt.drops:
            line, reopen = _drop_line(drop)
            lines.append(f"• {line}")
            buttons += reopen
        lines += [f"• {_snippet(post)} — applying by email isn't supported yet" for post in receipt.email_posts]
        lines += [f"• {_snippet(post)} — no way to apply found" for post in receipt.no_way_to_apply]
        self._chat.send(Outgoing("\n".join(lines), buttons=tuple(buttons)))
        # Telling a listing from an application page means opening it, so the receipt goes first.
        for lead in receipt.new:
            if isinstance(placed := take_lead(lead, self._tracker, self._find_roles), Listing):
                self._ask_for_roles(placed)

    def _ask_for_roles(self, listing: Listing) -> None:
        shown = listing.choices[:_MAX_ROLE_BUTTONS]
        lists = "several roles" if len(shown) == len(listing.choices) else (
            f"{len(listing.choices)} roles. Here are the first {len(shown)}")
        self._chat.send(Outgoing(f"{listing.url} lists {lists}. Which do you want to apply for?",
                                 buttons=tuple(Button(c.title, f"role:{c.id}") for c in shown)))

    def _on_role(self, choice_id: int) -> None:
        """A role chosen from a Listing becomes a Lead of its own, under the usual dedup rules."""
        if (choice := self._tracker.role_choice(choice_id)) is None:
            self._chat.send(Outgoing("That button is out of date. Paste the careers page again to pick a role."))
            return
        placed = take_role(choice, self._tracker, self._links)
        if isinstance(placed, Drop):
            line, reopen = _drop_line(placed)
            self._chat.send(Outgoing(line, buttons=reopen))
        else:
            self._chat.send(Outgoing(f"Added {choice.title}."))  # It's filled at the end of run_until_idle.

    def _on_button(self, data: str) -> None:
        action, _, raw_id = data.partition(":")
        if action == "role":  # The only button whose id isn't an Application's.
            self._on_role(int(raw_id))
            return
        application_id = int(raw_id)
        if action == "skip":
            if application := self._move_or_explain(application_id, Status.SKIPPED, "it can't be skipped"):
                self._chat.send(Outgoing(f"Skipped {application.title}."))
        elif action == "submit":
            # Only Awaiting Review can move to Submitting, so an old Submit button can never send it twice.
            if application := self._move_or_explain(application_id, Status.SUBMITTING, "it can't be submitted"):
                self._submit(application)
        elif action in ("went-through", "applied"):
            # Either way the user says they applied: "It went through" answers an Unconfirmed prompt, "I applied"
            # a handoff they finished by hand.
            if application := self._move_or_explain(application_id, Status.SUBMITTED, "that answer is too late",
                                                    confirmed_by=ConfirmedBy.USER):
                self._chat.send(Outgoing(f"Marked {application.title} Submitted ✓"))
        elif action == "didnt":
            if application := self._move_or_explain(application_id, Status.AWAITING_REVIEW,
                                                    "that answer is too late"):
                self._send_review(application)
        elif action == "reopen":
            # Only Skipped and Closed move back to Queued; the fill runs at the end of run_until_idle.
            if application := self._move_or_explain(application_id, Status.QUEUED, "it can't be reopened"):
                self._chat.send(Outgoing(f"Reopened {application.title}."))

    def _move_or_explain(self, application_id: int, to: Status, refusal: str,
                         confirmed_by: ConfirmedBy | None = None) -> Application | None:
        """Move the Application, or tell the user why it can't move and return None."""
        try:
            return self._tracker.move(application_id, to, confirmed_by=confirmed_by)
        except DisallowedTransition as e:
            application = self._tracker.get(application_id)
            self._chat.send(Outgoing(f"{application.title} is {e.current}, so {refusal}."))
            return None

    def _submit(self, application: Application) -> None:
        assert application.fill_plan is not None
        try:
            outcome = submit_application(self._browser, application.apply_url, application.fill_plan)
        except JobClosed:
            self._tracker.move(application.id, Status.CLOSED)
            self._chat.send(Outgoing(
                f"{application.title}: this job stopped accepting applications before I could send it, "
                "so I marked it Closed. Nothing was sent."))
            return
        except Blocked as e:
            self._hand_over(application, f"I stopped before sending, because {e}. Nothing was sent.")
            return
        if outcome.confirmed:
            self._tracker.move(application.id, Status.SUBMITTED, confirmed_by=ConfirmedBy.SITE)
            self._chat.send(Outgoing(f"Submitted ✓ {application.title}", photo=outcome.screenshot))
        else:
            # Never retried: a retry could send a second, real application.
            self._tracker.move(application.id, Status.UNCONFIRMED)
            self._chat.send(Outgoing(
                f"{application.title}: I pressed Submit, but the site showed no confirmation. "
                "Check your email, then tell me what happened.",
                photo=outcome.screenshot,
                buttons=(Button("It went through", f"went-through:{application.id}"),
                         Button("It didn't", f"didnt:{application.id}")),
            ))

    def _fill(self, application: Application) -> None:
        self._tracker.move(application.id, Status.FILLING)
        try:
            outcome = fill_application(self._browser, application.apply_url,
                                       partial(build_fill_plan, self._llm, self._profile))
        except JobClosed:
            self._tracker.move(application.id, Status.CLOSED)
            self._chat.send(Outgoing(
                f"{application.title}: this job is no longer accepting applications, so I marked it Closed."))
            return
        except Blocked as e:
            if e.filled is not None:  # Keep what was planned, so the handoff can offer it.
                self._record(application, e.filled)
            self._hand_over(application, f"I couldn't fill this in, because {e}.")
            return
        self._record(application, outcome)
        self._send_review(self._tracker.move(application.id, Status.AWAITING_REVIEW))

    def _record(self, application: Application, filled: FillOutcome) -> None:
        planned = filled.planned
        self._tracker.record_fill_plan(application.id, planned.company, planned.role, planned.fill_plan,
                                       filled.screenshot)

    def _hand_over(self, application: Application, why: str) -> None:
        """Mark the Application Needs Me and give the user everything prepared for finishing it by hand."""
        application = self._tracker.move(application.id, Status.NEEDS_ME)
        if application.fill_plan is not None:
            values = [(entry.label, entry.value) for entry in application.fill_plan.entries]
        else:
            # Nothing was planned, so offer the Profile values a form usually asks for.
            values = [(fact_label(key), value) for key, value in self._profile.facts().items()]
        lines = [f"{application.title}: {why}", f"It's yours to finish: {application.apply_url}", "",
                 "Ready to copy:"]
        lines += [f"• {label}: {value}" for label, value in values]
        self._chat.send(Outgoing(
            "\n".join(lines),
            buttons=(Button("I applied", f"applied:{application.id}"), Button("Skip", f"skip:{application.id}")),
            copyable=tuple(value for _, value in values),
        ))

    def _send_review(self, application: Application) -> None:
        assert application.fill_plan is not None
        lines = [application.title, application.apply_url, "", "From your Profile:"]
        lines += [f"• {entry.label}: {entry.value}" for entry in application.fill_plan.entries]
        self._chat.send(Outgoing(
            "\n".join(lines),
            photo=self._tracker.screenshot(application.id),
            buttons=(Button("Submit", f"submit:{application.id}"), Button("Skip", f"skip:{application.id}")),
        ))


# Enough to choose from on a phone, and well inside Telegram's limit on buttons per message.
_MAX_ROLE_BUTTONS = 30


def _drop_line(drop: Drop) -> tuple[str, tuple[Button, ...]]:
    """Why a Lead created nothing, and a Reopen button if its Application can be reopened."""
    if drop.existing is None:
        return f"{drop.apply_url} — repeated in this Batch", ()
    line = f"{drop.existing.title} — {_why_dropped(drop.existing)}"
    if (drop.existing.status, Status.QUEUED) in ALLOWED:  # Skipped and Closed can be reopened.
        return line, (Button(f"Reopen {drop.existing.title}", f"reopen:{drop.existing.id}"),)
    return line, ()


def _snippet(post: str, limit: int = 50) -> str:
    """The start of a post, quoted, cut at a word so the user recognises it in the receipt."""
    text = " ".join(post.split())
    if len(text) > limit:
        text = text[:limit + 1].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
    return f'"{text}"'


# The user is in India, which has no daylight saving, so a fixed offset is exact.
_IST = timezone(timedelta(hours=5, minutes=30), "IST")


def _why_dropped(application: Application) -> str:
    """Why a Lead for an already-tracked Application created nothing, in the receipt's words."""
    since = application.history[-1].at.astimezone(_IST)  # When it reached its current status.
    on = f"on {since:%b} {since.day}"
    return {
        Status.QUEUED: "already queued",
        Status.FILLING: "being filled in now",
        Status.AWAITING_INPUT: "waiting on your answer",
        Status.AWAITING_REVIEW: "in review",
        Status.SUBMITTING: "being submitted now",
        Status.SUBMITTED: "already submitted",
        Status.UNCONFIRMED: "waiting for you to say whether it went through",
        Status.NEEDS_ME: "handed to you to finish",
        Status.SKIPPED: f"you skipped this {on}",
        Status.CLOSED: f"found closed {on}",
    }[application.status]
