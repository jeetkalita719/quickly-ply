"""The agent: everything between the chat transport and the other four adapters.

It turns chat updates into work, and works through Queued Applications.
"""

from __future__ import annotations

from functools import partial
from pathlib import Path

from quickly_ply.fill_plan import build_fill_plan
from quickly_ply.form_work import fill_application
from quickly_ply.intake import read_batch
from quickly_ply.lifecycle import Application, DisallowedTransition, Status, Tracker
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
        action, _, application_id = data.partition(":")
        if action == "skip":
            try:
                application = self._tracker.move(int(application_id), Status.SKIPPED)
            except DisallowedTransition as e:
                application = self._tracker.get(int(application_id))
                self._chat.send(Outgoing(f"{application.title} is {e.current}, so it can't be skipped."))
                return
            self._chat.send(Outgoing(f"Skipped {application.title}."))
        elif action == "submit":
            # Approving, replaying and submitting arrive with ticket 03.
            self._chat.send(Outgoing("Submitting isn't built yet. Nothing was sent."))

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
