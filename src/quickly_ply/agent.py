"""The agent: everything between the chat transport and the other five adapters.

It turns chat updates into work, and works through Queued Applications.
"""

from __future__ import annotations

from datetime import timedelta, timezone
from functools import partial
from pathlib import Path

from quickly_ply.fill_plan import FillPlanEntry, PlannedApplication, Source, answer_options, build_fill_plan
from quickly_ply.form_work import ReplayBlocked, fill_answered, fill_application, submit_application
from quickly_ply.intake import take_batch
from quickly_ply.lifecycle import ALLOWED, Application, ConfirmedBy, DisallowedTransition, Status, Tracker
from quickly_ply.ports import (LLM, BrowserProvider, Button, ChatTransport, Clock, FileStore, LinkResolver, Outgoing,
                               TextReceived)
from quickly_ply.profile import SavedAnswers, load_profile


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
        self._saved_answers = SavedAnswers(data_dir)
        self._tracker = Tracker(data_dir, clock)
        self._allowed_user_id = allowed_user_id
        self._chat = chat
        self._browser = browser
        self._links = links
        self._llm = llm
        self._files = files
        # The Missing Answer last put in front of the user, as (Application ID, field index), so each is asked once.
        self._asked: tuple[int, int] | None = None

    def applications(self) -> list[Application]:
        return self._tracker.all()

    def run_until_idle(self) -> None:
        """Handle every chat update that has arrived, then fill every Queued Application."""
        for update in self._chat.receive():
            if update.user_id != self._allowed_user_id:
                continue  # The bot answers only its owner; anyone else gets silence.
            if isinstance(update, TextReceived):
                # While a question waiting for a typed answer is in front of the user, their next message
                # answers it. A question with buttons is answered by tapping, so text is still a Batch.
                waiting = self._waiting_question()
                if waiting and (question := waiting[1].question) and answer_options(question) is None:
                    self._answer(waiting[0].id, waiting[1].missing[0], update.text.strip())
                else:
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
            if drop.existing is None:
                lines.append(f"• {drop.apply_url} — repeated in this Batch")
                continue
            lines.append(f"• {drop.existing.title} — {_why_dropped(drop.existing)}")
            if (drop.existing.status, Status.QUEUED) in ALLOWED:  # Skipped and Closed can be reopened.
                buttons.append(Button(f"Reopen {drop.existing.title}", f"reopen:{drop.existing.id}"))
        lines += [f"• {_snippet(post)} — applying by email isn't supported yet" for post in receipt.email_posts]
        lines += [f"• {_snippet(post)} — no way to apply found" for post in receipt.no_way_to_apply]
        self._chat.send(Outgoing("\n".join(lines), buttons=tuple(buttons)))

    def _on_button(self, data: str) -> None:
        action, _, rest = data.partition(":")
        raw_id, *details = rest.split(":")
        application_id = int(raw_id)
        if action == "answer":
            # answer:<Application>:<field index>:<option index, or "blank">
            raw_field, choice = details
            self._answer_button(application_id, int(raw_field), choice)
        elif action == "skip":
            if application := self._move_or_explain(application_id, Status.SKIPPED, "it can't be skipped"):
                self._chat.send(Outgoing(f"Skipped {application.title}."))
        elif action == "submit":
            # Only Awaiting Review can move to Submitting, so an old Submit button can never send it twice.
            if application := self._move_or_explain(application_id, Status.SUBMITTING, "it can't be submitted"):
                self._submit(application)
        elif action == "went-through":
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
        except ReplayBlocked as e:
            self._tracker.move(application.id, Status.NEEDS_ME)
            self._chat.send(Outgoing(
                f"{application.title}: I stopped before sending, because {e}. Nothing was sent.\n"
                f"It's yours to finish: {application.apply_url}"
            ))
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
        outcome = fill_application(self._browser, application.apply_url,
                                   partial(build_fill_plan, self._llm, self._profile, self._saved_answers.all()))
        if outcome.screenshot is None:
            self._tracker.record_unfinished(application.id, outcome.planned)
            self._tracker.move(application.id, Status.AWAITING_INPUT)
            self._ask_next()
            return
        self._to_review(application.id, outcome.planned, outcome.screenshot)

    def _to_review(self, application_id: int, planned: PlannedApplication, screenshot: bytes) -> None:
        self._tracker.record_fill_plan(application_id, planned.company, planned.role, planned.fill_plan, screenshot)
        self._send_review(self._tracker.move(application_id, Status.AWAITING_REVIEW))

    def _waiting_question(self) -> tuple[Application, PlannedApplication] | None:
        """The Missing Answer the user should answer now: the oldest waiting Application's next question."""
        for application in self._tracker.awaiting_answers():
            planned = self._tracker.unfinished(application.id)
            if planned is not None and planned.question is not None:
                return application, planned
        return None

    def _ask_next(self) -> None:
        """Ask the waiting Missing Answer, unless it's the question already in front of the user."""
        waiting = self._waiting_question()
        if waiting is None:
            return
        application, planned = waiting
        if self._asked == (application.id, planned.missing[0]):
            return
        field_index = planned.missing[0]
        self._asked = (application.id, field_index)
        question = planned.question
        assert question is not None
        options = answer_options(question)
        buttons = [Button(option, f"answer:{application.id}:{field_index}:{i}") for i, option in enumerate(options or [])]
        if not question.required:
            buttons.append(Button("Leave it blank", f"answer:{application.id}:{field_index}:blank"))
        self._chat.send(Outgoing(
            f"{application.title} asks something your Profile doesn't answer:\n{question.label}\n\n"
            + ("Reply with your answer." if options is None else "Tap your answer."),
            buttons=tuple(buttons),
        ))

    def _answer_button(self, application_id: int, field_index: int, choice: str) -> None:
        planned = self._tracker.unfinished(application_id)
        if planned is None or planned.missing[:1] != [field_index]:
            self._answer(application_id, field_index, "")  # Stale: _answer explains it was already answered.
            return
        options = answer_options(planned.fields[field_index]) or []
        self._answer(application_id, field_index, "" if choice == "blank" else options[int(choice)])

    def _answer(self, application_id: int, field_index: int, value: str) -> None:
        """Answer an Application's waiting Missing Answer, then fill it once nothing is left to ask."""
        application = self._tracker.get(application_id)
        planned = self._tracker.unfinished(application_id)
        if application.status is not Status.AWAITING_INPUT or planned is None or planned.missing[:1] != [field_index]:
            self._chat.send(Outgoing(f"{application.title}: that question was already answered."))
            return
        if value:
            self._saved_answers.save(planned.fields[field_index].label, value)
        planned = planned.answer(value)
        if planned.question is not None:
            self._tracker.record_unfinished(application_id, planned)
        else:
            self._tracker.move(application_id, Status.FILLING)
            try:
                outcome = fill_answered(self._browser, application.apply_url, planned)
            except ReplayBlocked as e:
                self._tracker.move(application_id, Status.NEEDS_ME)
                self._chat.send(Outgoing(
                    f"{application.title}: I couldn't finish filling it in, because {e}. Nothing was sent.\n"
                    f"It's yours to finish: {application.apply_url}"
                ))
            else:
                assert outcome.screenshot is not None
                self._to_review(application_id, planned, outcome.screenshot)
        self._ask_next()

    def _send_review(self, application: Application) -> None:
        assert application.fill_plan is not None
        lines = [application.title, application.apply_url]
        for source, heading in _REVIEW_SECTIONS.items():
            entries = [e for e in application.fill_plan.entries if e.source is source]
            if entries:
                lines += ["", heading]
                lines += [_review_line(e) for e in entries]
        self._chat.send(Outgoing(
            "\n".join(lines),
            photo=self._tracker.screenshot(application.id),
            buttons=(Button("Submit", f"submit:{application.id}"), Button("Skip", f"skip:{application.id}")),
        ))


# The review's sections, in order, by where each value came from.
_REVIEW_SECTIONS = {
    Source.PROFILE: "From your Profile:",
    Source.MISSING_ANSWER: "Your answers:",
    Source.SAVED_ANSWER: "Saved Answers I reused, check they fit:",
    Source.WITHHELD_ANSWER: "Withheld (no answer in your Profile):",
    Source.DECLARATION: "Declarations I ticked:",
}


def _review_line(entry: FillPlanEntry) -> str:
    if entry.source is Source.DECLARATION:
        return f"• {entry.label}"  # A ticked declaration's label is what the user is agreeing to.
    if entry.source is Source.SAVED_ANSWER:
        return f'• {entry.label}: {entry.value} (your answer to "{entry.saved_question}")'
    return f"• {entry.label}: {entry.value}"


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
