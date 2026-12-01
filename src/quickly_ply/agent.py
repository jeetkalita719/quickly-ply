"""The agent: everything between the chat transport and the other four adapters.

It turns chat updates into work, and works through Queued Applications.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

from quickly_ply.fill_plan import build_fill_plan
from quickly_ply.form_work import ReplayBlocked, fill_application, submit_application
from quickly_ply.intake import read_batch
from quickly_ply.lifecycle import Application, ConfirmedBy, DisallowedTransition, Status, Tracker
from quickly_ply.ports import LLM, BrowserProvider, Button, ChatTransport, Clock, FileStore, Outgoing, TextReceived
from quickly_ply.profile import load_profile


class Agent:
    def __init__(
        self,
        *,
        profile_file: Path,
        data_dir: Path,
        allowed_user_id: int,
        chat: ChatTransport,
        browser: BrowserProvider,
        llm: LLM,
        files: FileStore,
        clock: Clock,
    ) -> None:
        self._profile = load_profile(profile_file)
        self._tracker = Tracker(data_dir, clock)
        self._allowed_user_id = allowed_user_id
        self._chat = chat
        self._browser = browser
        self._llm = llm
        self._files = files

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
        leads = read_batch(text)
        new = 0
        for lead in leads:
            # One Application per Apply URL, ever. Ticket 05 explains each drop in the receipt.
            if self._tracker.find(lead.apply_url) is None:
                self._tracker.create(lead.apply_url)
                new += 1
        self._chat.send(Outgoing(f"Found {len(leads)} Lead{'' if len(leads) == 1 else 's'}: {new} new."))

    def _on_button(self, data: str) -> None:
        action, _, raw_id = data.partition(":")
        application_id = int(raw_id)
        if action == "skip":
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
                                   partial(build_fill_plan, self._llm, self._profile))
        planned = outcome.planned
        self._tracker.record_fill_plan(application.id, planned.company, planned.role, planned.fill_plan,
                                       outcome.screenshot)
        self._send_review(self._tracker.move(application.id, Status.AWAITING_REVIEW))

    def _send_review(self, application: Application) -> None:
        assert application.fill_plan is not None
        lines = [application.title, application.apply_url, "", "From your Profile:"]
        lines += [f"• {entry.label}: {entry.value}" for entry in application.fill_plan.entries]
        self._chat.send(Outgoing(
            "\n".join(lines),
            photo=self._tracker.screenshot(application.id),
            buttons=(Button("Submit", f"submit:{application.id}"), Button("Skip", f"skip:{application.id}")),
        ))
