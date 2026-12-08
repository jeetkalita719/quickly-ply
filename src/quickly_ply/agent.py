"""The agent: everything between the chat transport and the other five adapters.

It turns chat updates into work, and works through Queued Applications.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from difflib import SequenceMatcher
from functools import partial
from pathlib import Path
from typing import Any, NoReturn
from urllib.parse import urlsplit

from quickly_ply.drafting import add_drafts
from quickly_ply.editing import ClarifyingQuestion, edit
from quickly_ply.email_apply import email_of, plan_email
from quickly_ply.fill_plan import (JOB_DESCRIPTION, FillPlan, FillPlanEntry, FormField, PlannedApplication, Source,
                                   answer_options, asks, build_fill_plan)
from quickly_ply.form_work import (Blocked, FillOutcome, FormChanged, JobClosed, LiveViewHold, LiveViewNeeded, Portal,
                                   Wait, fill_application, submit_application)
from quickly_ply.intake import (Drop, Listing, email_address, holds_lead, pasted_text, take_batch, take_lead,
                                take_role)
from quickly_ply.lifecycle import (ALLOWED, Application, ConfirmedBy, DisallowedTransition, PortalSession, Status,
                                   Tracker)
from quickly_ply.listings import find_roles
from quickly_ply.ports import (LLM, BrowserProvider, Button, ChatTransport, Clock, Document, FileReceived, FileStore,
                               LinkResolver, MalformedReply, Outgoing, TextReceived)
from quickly_ply.profile import (Profile, ProfileError, SavedAnswer, SavedAnswers, fact_label, load_profile,
                                 parse_profile, save_profile_file)
from quickly_ply.tailoring import add_tailored_resume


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
        self._profile_file = profile_file
        self._profile = load_profile(profile_file)
        self._saved_answers = SavedAnswers(data_dir)
        self._tracker = Tracker(data_dir, clock)
        self._allowed_user_id = allowed_user_id
        self._chat = chat
        self._browser = browser
        self._links = links
        self._llm = llm
        self._files = files
        self._clock = clock
        self._find_roles = partial(find_roles, browser, llm)
        # The Missing Answer last put in front of the user, as (Application ID, field index), so each is asked once.
        self._asked: tuple[int, int] | None = None
        # Applications in Awaiting Input on a CAPTCHA or a login, by ID, each with its browser left open for the live
        # view.
        self._holds: dict[int, LiveViewHold[Any]] = {}
        # The Applications whose reviews have been sent, each with the length its history had then. While one has not
        # moved since, its review is in front of the user and the rest wait. After a restart the oldest is sent again.
        self._reviews_sent: dict[int, int] = {}
        # The Application whose review was sent last: while it is still current, a reply in plain words edits it.
        self._last_review: int | None = None
        # An edit under way, because the user tapped Edit or was asked a question back, as (Application ID, its
        # history's length, the conversation so far). Their next message carries it on, even one with a link, while
        # the review it edits is still current.
        self._editing: tuple[int, int, list[str]] | None = None
        # With no backup taken yet, the first is due the night after the agent first starts.
        self._started = clock.now()
        # After a backup fails, when to try it again. The user is told about the first failure only.
        self._backup_retry_at: datetime | None = None
        # The next evening's reminder time. One missed while the agent was down is not caught up on.
        self._next_reminder = _next_at(self._started, _REMINDER_TIME)

    def applications(self) -> list[Application]:
        return self._tracker.all()

    def portal_sessions(self) -> list[PortalSession]:
        return self._tracker.portal_sessions()

    def close(self) -> None:
        """Close the browsers left open on CAPTCHAs and logins."""
        for hold in self._holds.values():
            hold.close()
        self._holds.clear()

    def run_until_idle(self) -> None:
        """Back up the tracker if tonight's backup is due, handle every chat update that has arrived, then fill every
        Queued Application."""
        self._back_up_if_due()
        self._remind_if_due()
        for update in self._chat.receive():
            if update.user_id != self._allowed_user_id:
                continue  # The bot answers only its owner; anyone else gets silence.
            if isinstance(update, TextReceived):
                # While a question waiting for a typed answer is in front of the user, their next message
                # answers it, unless it's a command. A question with buttons is answered by tapping, so text is
                # still a Batch.
                waiting = self._waiting_question()
                command = update.text.split(maxsplit=1)[0] if update.text.strip() else ""
                if command in ("/status", "/profile"):
                    self._on_command(command)
                elif waiting and answer_options(waiting.field) is None:
                    self._answer(waiting, update.text.strip())
                elif command.startswith("/"):
                    self._chat.send(Outgoing("I know /status and /profile. To apply, paste job posts."))
                elif (reviewed := self._review_in_front()) and (
                        self._edit_under_way(reviewed) is not None or not holds_lead(update.text)):
                    # A reply to the review in front of the user edits it. Unless an edit is under way, a message
                    # with a link or an email address is still a Batch, so pasting job posts works whatever is in
                    # front of them.
                    self._on_edit(reviewed, update.text.strip())
                else:
                    self._on_batch(update.text)
            elif isinstance(update, FileReceived):
                self._on_profile_file(update.name, update.content)  # The only file the bot takes.
            else:
                self._on_button(update.data)
            self._show_next_review()
        self._carry_on_after_live_views()
        self._show_next_review()
        while (application := self._next_to_fill()) is not None:
            self._fill(application)
            # A solved CAPTCHA's token expires within minutes, so it mustn't wait behind the whole queue.
            self._carry_on_after_live_views()
            self._show_next_review()

    def _next_to_fill(self) -> Application | None:
        """The oldest Queued Application, passing over any whose tenant's Portal Session is open in a browser held
        for the live view: a second browser saving into it could corrupt it, as Kernel warns. Each passed over is
        filled once that browser closes, starting from the login made in it."""
        held = {hold.portal_session for hold in self._holds.values()}
        return next((a for a in self._tracker.queued()
                     if _portal_session_name(_tenant(a.apply_url)) not in held), None)

    def _back_up_if_due(self) -> None:
        """Copy the tracker database to the file store once the nightly backup time has passed since the last
        backup. The last backup is kept in the tracker, so a night the agent was down for is caught up on start.

        A backup that fails is tried again an hour later rather than stopping the work, and the user hears about it
        once, not on every try."""
        now = self._clock.now()
        if self._backup_retry_at is not None and now < self._backup_retry_at:
            return
        if now < _next_at(self._tracker.last_backup() or self._started, _BACKUP_TIME):
            return
        try:
            stored = self._files.put(f"tracker-{now.astimezone(_IST):%Y-%m-%d}.sqlite3", self._tracker.snapshot(),
                                     "application/vnd.sqlite3")
        except Exception as e:
            if self._backup_retry_at is None:
                self._chat.send(Outgoing(f"Last night's backup of your tracker didn't go through "
                                         f"({type(e).__name__}: {str(e)[:300]}). I'll keep trying every hour."))
            self._backup_retry_at = now + _BACKUP_RETRY
            return
        self._backup_retry_at = None
        self._tracker.record_backup(stored.id)

    def _remind_if_due(self) -> None:
        """At the evening reminder time, list every Application that has waited on the user's review or input for
        over a day. The time passes, reminder or not, so there is at most one a day, and an evening the agent
        wasn't polling in is skipped rather than reminded of the next morning."""
        now, due = self._clock.now(), self._next_reminder
        if now < due:
            return
        self._next_reminder = _next_at(now, _REMINDER_TIME)
        if now.astimezone(_IST).date() != due.astimezone(_IST).date():
            return
        forgotten = [a for a in self._tracker.all() if a.status in _REMINDED_OF
                     and now - a.history[-1].at > _REMIND_AFTER]
        if forgotten:
            lines = ["Reminder: waiting on you for over a day:"]
            for a in forgotten:
                lines.append(f"• {a.title} — {_REMINDED_OF[a.status]} since {_day(a.history[-1].at)}")
            self._chat.send(Outgoing("\n".join(lines)))

    def _on_command(self, command: str) -> None:
        if command == "/status":
            self._chat.send(Outgoing(_status(self._tracker.all())))
        else:
            self._chat.send(Outgoing(_profile_summary(self._profile, self._saved_answers.all())))

    def _on_profile_file(self, name: str, content: bytes) -> None:
        """Replace the Profile with the file the user sent, but only once it validates."""
        try:
            profile = parse_profile(content, "it")
        except ProfileError as e:
            self._chat.send(Outgoing(f"I kept your current Profile. I read {name} as a Profile update, but {e}."))
            return
        save_profile_file(self._profile_file, content)
        self._profile = profile
        # A Fill Plan already built keeps its values, so what the user reviewed is what gets sent.
        self._chat.send(Outgoing(f"Profile updated from {name}. Applications filled from now on use it; "
                                 "ones already filled keep their values."))

    def _on_batch(self, text: str) -> None:
        receipt = take_batch(text, self._tracker, self._links)
        lines = [f"Found {receipt.found} Lead{_s(receipt.found)}: {len(receipt.new)} new."]
        buttons: list[Button] = []
        for drop in receipt.drops:
            line, reopen = _drop_line(drop)
            lines.append(f"• {line}")
            buttons += reopen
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
        raw_id, *details = raw_id.split(":")
        application_id = int(raw_id)
        if action == "answer":
            # answer:<Application>:<field index>:<option index, or "blank">
            raw_field, choice = details
            self._answer_button(application_id, int(raw_field), choice)
        elif action == "edit":
            self._on_edit_button(application_id)
        elif action == "skip":
            if application := self._move_or_explain(application_id, Status.SKIPPED, "it can't be skipped"):
                self._chat.send(Outgoing(f"Skipped {application.title}."))
        elif action == "submit":
            # submit:<Application>:<Fill Plan version>. Approving applies only to the version the user was shown.
            application = self._tracker.get(application_id)
            if application.status is Status.AWAITING_REVIEW and details != [str(application.fill_plan_version)]:
                self._chat.send(Outgoing(f"{application.title}: that review is out of date, so I sent nothing. "
                                         "Here is the latest:"))
                self._send_review(application)
                return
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
                self._send_review(application)  # The user's own answer brought it back, so it doesn't queue.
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

    def _submit(self, application: Application, submit: Callable[[], Any] | None = None) -> None:
        """Submit a Submitting Application by replaying its Fill Plan, or by `submit` when one is given, such as
        carrying on after a CAPTCHA. A form that changed since its review is filled in again instead, and comes back
        for a fresh review."""
        fill_plan = application.fill_plan
        assert fill_plan is not None
        try:
            outcome = (submit or (lambda: submit_application(self._browser, self._files, application.apply_url,
                                                             fill_plan, self._start_portal_session(application))))()
        except FormChanged:
            self._fill_afresh(application)  # Still Submitting, which is how _run_fill tells it's a rebuild.
            return
        except LiveViewNeeded as e:
            self._await_live_view(application, e.hold)
            return
        except JobClosed:
            self._tracker.move(application.id, Status.CLOSED)
            self._chat.send(Outgoing(
                f"{application.title}: this job stopped accepting applications before I could send it, "
                "so I marked it Closed. Nothing was sent."))
            return
        except Blocked as e:
            self._hand_over(application, f"I stopped before sending, because {e}. Nothing was sent.")
            return
        if isinstance(outcome, FillOutcome):
            # Carrying on after a CAPTCHA met while filling in a changed form again: the rebuild, not a submit.
            self._run_fill(application, lambda: outcome)
            return
        if outcome.confirmed:
            self._tracker.move(application.id, Status.SUBMITTED, confirmed_by=ConfirmedBy.SITE)
            self._chat.send(Outgoing(f"Submitted ✓ {application.title}", photos=(outcome.screenshot,)))
        else:
            # Never retried: a retry could send a second, real application.
            self._tracker.move(application.id, Status.UNCONFIRMED)
            self._chat.send(Outgoing(
                f"{application.title}: I pressed Submit, but the site showed no confirmation. "
                "Check your email, then tell me what happened.",
                photos=(outcome.screenshot,),
                buttons=(Button("It went through", f"went-through:{application.id}"),
                         Button("It didn't", f"didnt:{application.id}")),
            ))

    def _fill(self, application: Application) -> None:
        self._fill_afresh(self._tracker.move(application.id, Status.FILLING))

    def _fill_afresh(self, application: Application) -> None:
        """Fill a Filling Application from the start: open its Apply URL and plan its form, Tailored Resume and
        drafts included. A Submitting one whose form changed since its review is filled in again the same way. An
        Email-apply Lead's email is planned instead, with no page to open."""
        if (address := email_address(application.apply_url)) is not None:
            try:
                planned = self._tailor_and_draft(plan_email(self._llm, self._profile, address,
                                                            application.post_text))
            except MalformedReply:
                self._hand_over(application, f"I couldn't prepare the email, because {_MALFORMED_REPLY}.")
                return
            self._prepare_email(application, planned)
            return
        plan = partial(self._plan, pasted_text(application.post_text))
        self._run_fill(application, lambda: fill_application(self._browser, self._files, application.apply_url, plan,
                                                             portal=self._start_portal_session(application)))

    def _fill_answered(self, application: Application, planned: PlannedApplication) -> None:
        """Fill a Filling Application whose Missing Answers are all answered, planning any page of its form not
        planned yet. An Email-apply Lead's email has nothing left to plan, so it is handed over."""
        if email_address(application.apply_url) is not None:
            self._prepare_email(application, planned)
            return
        # A later page without a job description of its own keeps the one the earlier pages had, even the user's.
        plan = partial(self._plan, planned.job_description or pasted_text(application.post_text))
        self._run_fill(application, lambda: fill_application(self._browser, self._files, application.apply_url,
                                                             plan, planned, self._start_portal_session(application)))

    def _start_portal_session(self, application: Application) -> Portal:
        """The Portal Session of the Application's portal tenant for work about to start, recording it as used now if one
        is saved."""
        tenant = _tenant(application.apply_url)
        saved = self._tracker.portal_session(tenant) is not None
        if saved:
            self._tracker.use_portal_session(tenant)
        return Portal(_portal_session_name(tenant), saved)

    def _plan(self, described: str, fields: list[FormField], page_text: str) -> PlannedApplication:
        """The Fill Plan for one page of a form, Tailored Resume and drafts included. `described` is the job
        description to use if the page has none."""
        try:
            planned = build_fill_plan(self._llm, self._profile, self._saved_answers.all(), fields, page_text,
                                      described)
            return self._tailor_and_draft(planned)
        except MalformedReply as e:
            raise Blocked(_MALFORMED_REPLY) from e

    def _tailor_and_draft(self, planned: PlannedApplication) -> PlannedApplication:
        """The plan with its Tailored Resume and drafts, once it has a job description to write them for."""
        planned = add_tailored_resume(self._llm, self._profile, self._files, planned)
        return add_drafts(self._llm, self._profile, self._files, planned)

    def _run_fill(self, application: Application, fill: Callable[[], FillOutcome]) -> None:
        """Fill a Filling Application, then pause it on a Missing Answer or send its review. A closed job is marked
        Closed, and a Blocked page is handed over.

        A Submitting Application is being filled in again because its form changed since its review. Its fresh
        review lists what changed and goes out straight away, since the user's Submit caused it."""
        rebuilding = application.status is Status.SUBMITTING
        try:
            outcome = fill()
        except JobClosed:
            self._tracker.move(application.id, Status.CLOSED)
            self._chat.send(Outgoing(
                f"{application.title}: this job is no longer accepting applications, so I marked it Closed."
                + (" Nothing was sent." if rebuilding else "")))
            return
        except Blocked as e:
            if e.filled is not None:  # Keep what was planned, so the handoff can offer it.
                self._record(application, e.filled)
            if rebuilding:
                self._hand_over(application, f"{_FORM_CHANGED.capitalize()}, and I couldn't fill it in again, "
                                             f"because {e}. Nothing was sent.")
            else:
                self._hand_over(application, f"I couldn't fill this in, because {e}.")
            return
        except LiveViewNeeded as e:
            self._await_live_view(application, e.hold)
            return
        if not outcome.screenshots:
            self._tracker.record_unfinished(application.id, outcome.planned)
            self._tracker.move(application.id, Status.AWAITING_INPUT)
            if rebuilding:  # The user tapped Submit, so a question instead needs saying why.
                self._chat.send(Outgoing(f"{application.title}: {_FORM_CHANGED}, so I sent nothing and am filling "
                                         "it in again."))
            self._ask_next()
            return
        approved = application.fill_plan
        self._record(application, outcome)
        application = self._tracker.move(application.id, Status.AWAITING_REVIEW)
        if rebuilding and approved is not None and application.fill_plan is not None:
            self._send_review(application, [f"{_FORM_CHANGED.capitalize()}, so I sent nothing and filled it in again:",
                                            *_form_changes(approved.fields, application.fill_plan.fields)])
        else:
            self._show_next_review()  # Its review goes out now, or waits its turn behind the one in front.

    def _prepare_email(self, application: Application, planned: PlannedApplication) -> None:
        """Hand a Filling Email-apply Lead's email over for the user to send, or first ask for the job description
        if the post had none."""
        if planned.question is not None:
            self._tracker.record_unfinished(application.id, planned)
            self._tracker.move(application.id, Status.AWAITING_INPUT)
            self._ask_next()
            return
        self._tracker.record_fill_plan(application.id, planned.company, planned.role, planned.fill_plan, [])
        self._hand_over_email(self._tracker.move(application.id, Status.NEEDS_ME))

    def _await_live_view(self, application: Application, hold: LiveViewHold[Any]) -> None:
        """Put the Application in Awaiting Input on a CAPTCHA or a login and send the user the live view to clear it
        in. The prompt goes out straight away: it is caused by what the user or the agent is doing now, so it never
        waits behind reviews."""
        self._holds[application.id] = hold
        self._tracker.move(application.id, Status.AWAITING_INPUT)
        tenant = _tenant(application.apply_url)
        if hold.wait is Wait.CAPTCHA:
            ask = "a CAPTCHA is in the way. Solve it in the live view and I'll carry on from there"
        elif self._tracker.portal_session(tenant) is not None:
            ask = (f"your login to {tenant} has expired. Log in again in the live view and I'll carry on from there. "
                   "I never see your password")
        else:
            ask = (f"{tenant} asks you to log in. Log in in the live view, or sign up there if you have no account "
                   "yet, and I'll carry on from there. I never see your password")
        self._chat.send(Outgoing(f"{application.title}: {ask}:\n{hold.live_view_url}"))

    def _carry_on_after_live_views(self) -> None:
        """Every Application whose CAPTCHA the user has solved, or who has logged in, in the live view returns to the
        status it paused from, and its work carries on. A login is saved as the tenant's Portal Session. One left
        waiting for too long is handed over.

        A wait whose browser this agent doesn't hold, because it was left open before a restart, can't be carried on
        from. Its work starts over in a fresh browser instead, which sends a fresh live-view link if the CAPTCHA or
        login wall is still there. Nothing was sent before it, so starting over can't send anything twice.
        """
        for application in self._tracker.awaiting_input():
            if self._question(application.id) is not None:
                continue  # Waiting on a Missing Answer, not the live view.
            hold = self._holds.get(application.id)
            if hold is None:
                self._return_from_live_view(application, None)
            elif self._clock.now() - application.history[-1].at >= _LIVE_VIEW_PATIENCE:
                del self._holds[application.id]
                hold.close()
                self._return_from_live_view(application, partial(_gave_up, hold.wait))
            elif not hold.waiting():
                del self._holds[application.id]
                if hold.wait is Wait.LOGIN:
                    # Saved into the Portal Session by the browser provider once the work closes the browser.
                    self._tracker.use_portal_session(_tenant(application.apply_url))
                self._return_from_live_view(application, hold.resume)

    def _return_from_live_view(self, application: Application, carry_on: Callable[[], Any] | None) -> None:
        """Return an Application from a CAPTCHA or a login to the status it paused from, and carry on its work with
        `carry_on`, or from the start if None."""
        application = self._tracker.resume(application.id)
        if application.status is Status.SUBMITTING:
            self._submit(application, carry_on)
        elif carry_on is not None:
            self._run_fill(application, carry_on)
        elif (planned := self._tracker.unfinished(application.id)) and planned.question is None:
            # Every Missing Answer was already answered, so fill those answers rather than plan again.
            self._fill_answered(application, planned)
        else:
            self._fill_afresh(application)

    def _question(self, application_id: int) -> _Question | None:
        """The Missing Answer an Application is waiting on, if it is."""
        application = self._tracker.get(application_id)
        planned = self._tracker.unfinished(application_id)
        if application.status is not Status.AWAITING_INPUT or planned is None or planned.question is None:
            return None
        return _Question(application, planned)

    def _waiting_question(self) -> _Question | None:
        """The Missing Answer the user should answer now: the oldest waiting Application's next question."""
        for application in self._tracker.awaiting_answers():
            if question := self._question(application.id):
                return question
        return None

    def _ask_next(self) -> None:
        """Ask the waiting Missing Answer, unless it's the question already in front of the user."""
        waiting = self._waiting_question()
        if waiting is None or self._asked == waiting.key:
            return
        self._asked = waiting.key
        if waiting.key[1] == JOB_DESCRIPTION:
            # An Email-apply Lead has no page to look on.
            looked = "in" if email_address(waiting.application.apply_url) is not None else "on the page or in"
            self._chat.send(Outgoing(
                f"{waiting.application.title}: I found no job description {looked} what you pasted. Reply with a "
                "one-line description of the role, so I can tailor your application to it."))
            return
        application_id, field_index = waiting.key
        options = answer_options(waiting.field)
        buttons = [Button(option, f"answer:{application_id}:{field_index}:{i}") for i, option in enumerate(options or [])]
        if not waiting.field.required:
            buttons.append(Button("Leave it blank", f"answer:{application_id}:{field_index}:blank"))
        self._chat.send(Outgoing(
            f"{waiting.application.title} asks something your Profile doesn't answer:\n{waiting.field.label}\n\n"
            + ("Reply with your answer." if options is None else "Tap your answer."),
            buttons=tuple(buttons),
        ))

    def _answer_button(self, application_id: int, field_index: int, choice: str) -> None:
        waiting = self._question(application_id)
        if waiting is None or waiting.key != (application_id, field_index):
            title = self._tracker.get(application_id).title
            self._chat.send(Outgoing(f"{title}: that question was already answered."))
            return
        options = answer_options(waiting.field) or []
        self._answer(waiting, "" if choice == "blank" else options[int(choice)])

    def _answer(self, waiting: _Question, value: str) -> None:
        """Answer an Application's waiting Missing Answer, then fill it once nothing is left to ask."""
        application_id, application = waiting.application.id, waiting.application
        describes_job = waiting.key[1] == JOB_DESCRIPTION
        if value and not describes_job:  # A job's description is no answer for another form.
            self._saved_answers.save(waiting.field.label, value)
        planned = waiting.planned.answer(value)
        if describes_job:
            try:
                planned = self._tailor_and_draft(planned)
            except MalformedReply:
                self._hand_over(self._tracker.move(application_id, Status.FILLING),
                                f"I couldn't fill this in, because {_MALFORMED_REPLY}.")
                self._ask_next()
                return
        # Kept even once complete, so a CAPTCHA met while filling it can't bring back the question just answered.
        self._tracker.record_unfinished(application_id, planned)
        if planned.question is None:
            # Back to Filling, or to Submitting for a form being filled in again because it changed.
            self._fill_answered(self._tracker.resume(application_id), planned)
        self._ask_next()

    def _record(self, application: Application, filled: FillOutcome) -> None:
        planned = filled.planned
        fill_plan = planned.fill_plan.model_copy(update={"fields": planned.fields})
        self._tracker.record_fill_plan(application.id, planned.company, planned.role, fill_plan, filled.screenshots)

    def _hand_over(self, application: Application, why: str) -> None:
        """Mark the Application Needs Me and give the user everything prepared for finishing it by hand."""
        application = self._tracker.move(application.id, Status.NEEDS_ME)
        if application.fill_plan is not None:
            # A drafted file, such as a cover letter PDF, is offered as the text it holds, to paste or upload anew.
            values = [(entry.label, entry.file_text or entry.value) for entry in application.fill_plan.entries]
            # The Tailored Resume comes as the document; its file name isn't something to paste, but a share link
            # to it is.
            copyable = [entry.file_text or entry.value for entry in application.fill_plan.entries
                        if entry.source is not Source.TAILORED_RESUME or entry.share_link]
        else:
            # Nothing was planned, so offer the Profile values a form usually asks for.
            values = [(fact_label(key), value) for key, value in self._profile.facts().items()]
            copyable = [value for _, value in values]
        where = email_address(application.apply_url) or application.apply_url  # An Email-apply Lead's, by address.
        lines = [f"{application.title}: {why}", f"It's yours to finish: {where}", "",
                 "Ready to copy:"]
        lines += [f"• {label}: {value}" for label, value in values]
        self._chat.send(Outgoing(
            "\n".join(lines),
            document=self._resume(application.fill_plan),
            buttons=_handoff_buttons(application),
            copyable=tuple(copyable),
        ))

    def _review_in_front(self) -> Application | None:
        """The Application whose review the user last saw, while that review is still current."""
        if self._last_review is None:
            return None
        application = self._tracker.get(self._last_review)
        if application.status is not Status.AWAITING_REVIEW or not self._review_sent(application):
            return None
        return application

    def _edit_under_way(self, application: Application) -> list[str] | None:
        """The conversation so far of an edit under way on the Application's current review, or None if there is
        none."""
        if self._editing is None or self._editing[:2] != (application.id, len(application.history)):
            return None
        return self._editing[2]

    def _on_edit_button(self, application_id: int) -> None:
        """Start an edit of a review whatever the user's next message holds, even a link."""
        application = self._tracker.get(application_id)
        if application.status is not Status.AWAITING_REVIEW or not self._review_sent(application):
            self._chat.send(Outgoing(f"{application.title} is {application.status}, so it can't be edited."))
            return
        self._last_review = application.id
        self._editing = (application.id, len(application.history), [])
        self._chat.send(Outgoing(f"{application.title}: what should I change? Reply in plain words."))

    def _on_edit(self, application: Application, text: str) -> None:
        """Edit an Application's Fill Plan as the user asked in plain words, then send its fresh review listing each
        change old → new. A request that could mean more than one thing is asked about instead, changing nothing."""
        assert application.fill_plan is not None
        conversation = [*(self._edit_under_way(application) or []), text]
        self._editing = None
        try:
            edited = edit(self._llm, self._profile, self._files, application.company or "", application.role or "",
                          application.fill_plan, conversation)
        except MalformedReply:
            self._chat.send(Outgoing(f"{application.title}: I couldn't make that edit, because {_MALFORMED_REPLY}. "
                                     "Nothing changed."))
            return
        if isinstance(edited, ClarifyingQuestion):
            self._editing = (application.id, len(application.history), [*conversation, edited.text])
            self._chat.send(Outgoing(f"{application.title}: {edited.text}"))
            return
        if edited.fill_plan is None:
            self._chat.send(Outgoing("\n".join([f"{application.title}: I changed nothing.", *edited.refused])))
            return
        self._tracker.record_edit(application.id, edited.fill_plan)
        application = self._tracker.move(application.id, Status.AWAITING_REVIEW)
        self._send_review(application, ["Changed as you asked (the screenshots show the form before the change):",
                                        *edited.changes, *edited.refused])

    def _hand_over_email(self, application: Application) -> None:
        """Give the user a Needs Me Email-apply Lead's email, ready to send with its Tailored Resume. The agent never
        sends it."""
        assert application.fill_plan is not None
        email = email_of(application.fill_plan)
        lines = [f"{application.title}: this post asks for your CV by email. I don't send email, so here it is ready "
                 "for you to send, with your Tailored Resume attached.", *self._duplicate_warnings(application), "",
                 f"To: {email.to}", f"Subject: {email.subject}", "", email.body]
        if email.warning is not None:
            lines += ["", f"⚠ {email.warning}"]
        self._chat.send(Outgoing(
            "\n".join(lines),
            document=self._resume(application.fill_plan),
            buttons=_handoff_buttons(application),
            copyable=(email.to, email.subject, email.body),
        ))

    def _show_next_review(self) -> None:
        """Send the review that has waited longest, unless a review is already in front of the user."""
        waiting = self._tracker.awaiting_review()
        if waiting and not any(self._review_sent(a) for a in waiting):
            self._send_review(waiting[0])

    def _review_sent(self, application: Application) -> bool:
        """Whether the review for the Application's current stay in Awaiting Review has been sent."""
        return self._reviews_sent.get(application.id) == len(application.history)

    def _send_review(self, application: Application, changed: list[str] | None = None) -> None:
        """Send an Application's review, with a footer counting the reviews still waiting behind it. Applications
        still being filled count too: the first review of a Batch goes out without waiting for the rest of it.

        `changed` heads a list of what changed since the user last saw it: how the form changed, when it was filled
        in again, or what the user asked to change."""
        assert application.fill_plan is not None
        self._reviews_sent[application.id] = len(application.history)
        self._last_review = application.id
        behind = sum(a.status in (Status.QUEUED, Status.FILLING)
                     or (a.status is Status.AWAITING_REVIEW and not self._review_sent(a))
                     for a in self._tracker.all())
        lines = [application.title, application.apply_url, *self._duplicate_warnings(application)]
        if changed is not None:
            lines += ["", *changed]
        for heading in _REVIEW_SECTIONS:
            entries = [e for e in application.fill_plan.entries if _review_section(e) == heading]
            if entries:
                lines += ["", heading]
                typed_values = {e.value for e in entries if e.file_id is None}
                lines += [_review_line(e, typed_values) for e in entries]
                if heading == _TAILORED and (resume := application.fill_plan.tailored_resume) is not None:
                    lines += resume.changes
                    if resume.gaps:
                        lines += ["", "Gaps, in the job but not in your Master Resume:"]
                        lines += [f"• {gap}" for gap in resume.gaps]
        if behind:
            lines += ["", f"{behind} more waiting"]
        self._chat.send(Outgoing(
            "\n".join(lines),
            photos=tuple(self._tracker.screenshots(application.id)),
            document=self._resume(application.fill_plan),
            buttons=(Button("Submit", f"submit:{application.id}:{application.fill_plan_version}"),
                     Button("Edit", f"edit:{application.id}"), Button("Skip", f"skip:{application.id}")),
        ))

    def _duplicate_warnings(self, application: Application) -> list[str]:
        """A line for each earlier Application that is likely the same opening. A warning only: the user can still
        go ahead."""
        return [f"⚠ Possible duplicate: you started {earlier.title} on {_day(earlier.history[0].at)}, through "
                f"{email_address(earlier.apply_url) or earlier.apply_url}. It is {earlier.status}."
                for earlier in self._tracker.earlier_matches(application)]

    def _resume(self, fill_plan: FillPlan | None) -> Document | None:
        """The Tailored Resume a Fill Plan uploads, to send with a message about it."""
        if fill_plan is None or (resume := fill_plan.tailored_resume) is None:
            return None
        return Document(resume.name, self._files.get(resume.file_id))


@dataclass(frozen=True)
class _Question:
    """A Missing Answer an Application is waiting on."""

    application: Application
    planned: PlannedApplication

    @property
    def key(self) -> tuple[int, int]:
        """Which question this is: the Application's ID and the field's index on its form."""
        return self.application.id, self.planned.missing[0]

    @property
    def field(self) -> FormField:
        assert self.planned.question is not None
        return self.planned.question


_PROFILE, _DERIVED, _DRAFTED, _TAILORED, _ANSWERED, _REUSED, _WITHHELD, _DECLARED = _REVIEW_SECTIONS = (
    "From your Profile:",
    "Worked out from your Profile, check these:",
    "Drafted for you, check these:",
    "Tailored Resume, attached:",
    "Your answers:",
    "Saved Answers I reused, check they fit:",
    "Withheld (no answer in your Profile):",
    "Declarations I ticked:",
)


def _handoff_buttons(application: Application) -> tuple[Button, ...]:
    """The buttons on a handoff, for the user to say how finishing it by hand went."""
    return Button("I applied", f"applied:{application.id}"), Button("Skip", f"skip:{application.id}")


def _review_section(entry: FillPlanEntry) -> str:
    """The review section an entry is listed under. Reused Saved Answers get their own, so a reuse that doesn't
    fit the new question stands out, and so do answers worked out from the Profile rather than copied from it."""
    if entry.derived:
        return _DERIVED
    if entry.source is Source.SAVED_ANSWER:
        return _REUSED if entry.reused else _ANSWERED
    return {Source.PROFILE: _PROFILE, Source.DRAFTED: _DRAFTED, Source.TAILORED_RESUME: _TAILORED,
            Source.WITHHELD_ANSWER: _WITHHELD, Source.DECLARATION: _DECLARED, Source.EDITED: _ANSWERED}[entry.source]


def _review_line(entry: FillPlanEntry, typed_values: set[str]) -> str:
    """An entry's line in the review. `typed_values` holds the values typed into the fields listed beside it, so a
    drafted file holding the same text as one of them, such as a cover letter both typed and uploaded, points to it
    instead of repeating it."""
    if entry.source is Source.DECLARATION:
        return f"• {entry.label}"  # A ticked declaration's label is what the user is agreeing to.
    if entry.reused:
        return f'• {entry.label}: {entry.value} (your answer to "{entry.saved_question}")'
    if entry.replaces is not None:
        return f"• {entry.label}: {entry.replaces} → {entry.value}"
    if entry.share_link:  # The user should know whoever gets it can open the resume.
        return f"• {entry.label}: {entry.value}, open to anyone with the link"
    if entry.file_text is not None and entry.file_text in typed_values:
        return f"• {entry.label}: {entry.value}, the same letter as a PDF"
    shown = entry.value if entry.file_text is None else f"{entry.value}, which reads: {entry.file_text}"
    warning = "" if entry.warning is None else f"\n  ⚠ {entry.warning}"
    return f"• {entry.label}: {shown}{warning}"


# Why a Submitting Application is being filled in again, in every message about it.
_FORM_CHANGED = "the form changed after you approved it"


def _form_changes(approved: list[FormField], rebuilt: list[FormField]) -> list[str]:
    """How a form changed between the Fill Plan the user approved and the one rebuilt from it, one line per change,
    in form order: fields added, removed or relabelled, and fields that ask differently. A field relabelled is one
    whose label changed in place, the fields around it staying."""
    lines: list[str] = []
    alignment = SequenceMatcher(None, [(f.page, f.label) for f in approved], [(f.page, f.label) for f in rebuilt],
                                autojunk=False)
    for op, a_from, a_to, b_from, b_to in alignment.get_opcodes():
        was, now = approved[a_from:a_to], rebuilt[b_from:b_to]
        if op == "replace" and len(was) == len(now) and all(a.page == b.page for a, b in zip(was, now)):
            lines += [f"• Relabelled: {a.label} → {b.label}" for a, b in zip(was, now)]
            pairs = list(zip(was, now))
        elif op == "equal":
            pairs = list(zip(was, now))
        else:
            lines += [f"• Gone: {a.label}" for a in was]
            lines += [f"• New: {b.label}" for b in now]
            continue
        for a, b in pairs:
            before, after = asks(a), asks(b)
            if before.kind is not after.kind:
                lines.append(f"• {b.label} is now a {b.kind} field (it was a {a.kind} field)")
            elif before.options != after.options:
                lines.append(f"• {b.label} now offers {', '.join(b.options) or 'no options I can read'} "
                             f"(it offered {', '.join(a.options) or 'no options I could read'})")
            if before.required != after.required:
                lines.append(f"• {b.label} is now {'required' if b.required else 'optional'}")
    # The replay saw a change the rebuild no longer does, such as a page that drew itself differently once.
    return lines or ["• Nothing I can point to now: it may have changed only for a moment."]


# How long a CAPTCHA may wait to be solved, or a login to be made, before the Application is handed over, closing its
# browser. It matches the cloud browser's own session timeout.
_LIVE_VIEW_PATIENCE = timedelta(minutes=15)

# Why an Application is handed over when the LLM replies out of shape. Nothing built from such a reply is trusted,
# since a page that could steer the LLM off its shape could steer what it said too.
_MALFORMED_REPLY = "my LLM replied in a shape I didn't ask for"


def _gave_up(wait: Wait) -> NoReturn:
    # Carrying on after giving up is being Blocked, so the hand-over says why in the usual words.
    minutes = _LIVE_VIEW_PATIENCE.seconds // 60
    raise Blocked(f"the CAPTCHA wasn't solved within {minutes} minutes" if wait is Wait.CAPTCHA
                  else f"you didn't log in within {minutes} minutes")


def _tenant(apply_url: str) -> str:
    """The portal tenant an Apply URL belongs to: its host, so each Workday tenant, say, has a Portal Session of its
    own. A login met on another host while applying, such as a careers page's portal, is saved with it too."""
    return urlsplit(apply_url).netloc.lower()


def _portal_session_name(tenant: str) -> str:
    """The tenant's Portal Session's name with the browser provider: one a provider's profile names accept."""
    return "qp-" + re.sub(r"[^a-z0-9]+", "-", tenant).strip("-")


# The statuses /status lists the Applications of: each waits on the user.
_ON_THE_USER = (Status.AWAITING_REVIEW, Status.AWAITING_INPUT, Status.NEEDS_ME, Status.UNCONFIRMED)


def _status(applications: list[Application]) -> str:
    """The /status message: how many Applications are in each status, then every one waiting on the user."""
    if not applications:
        return "No Applications yet. Paste a job post to start."
    lines = [f"{len(applications)} Application{_s(len(applications))}:"]
    lines += [f"• {status}: {count}" for status in Status
              if (count := sum(a.status is status for a in applications))]
    for status in _ON_THE_USER:
        if listed := [a for a in applications if a.status is status]:
            lines += ["", f"{status}:"]
            lines += [f"• {a.title}" for a in listed]
    return "\n".join(lines)


def _profile_summary(profile: Profile, saved_answers: list[SavedAnswer]) -> str:
    """The /profile message: every Profile value a form takes, and the Master Resume in outline. Bullet and
    project texts are left out, to keep it readable on a phone."""
    contact, resume = profile.contact, profile.master_resume
    lines = ["Your Profile", "", "Contact:", f"• Name: {contact.full_name}",
             f"• Email: {contact.email}", f"• Phone: {contact.phone}"]
    if location := ", ".join(p for p in (contact.city, contact.state, contact.country) if p):
        lines.append(f"• Location: {location}")
    lines += [f"• {label}: {value}" for label, value in
              (("LinkedIn", contact.linkedin), ("GitHub", contact.github), ("Portfolio", contact.portfolio)) if value]
    for heading, section, answers in (("Standard answers", "standard_answers", profile.standard_answers),
                                      ("Diversity", "diversity", profile.diversity)):
        if answers:
            lines += ["", f"{heading}:"]
            lines += [f"• {fact_label(f'{section}.{key}')}: {value}" for key, value in answers.items()]
    drafting = profile.drafting
    style = f"Drafting: {drafting.min_words} to {drafting.max_words} words"
    if drafting.banned_phrases:
        style += ", never " + ", ".join(f'"{phrase}"' for phrase in drafting.banned_phrases)
    lines += ["", style]
    lines += ["", "Master Resume:", resume.summary, "Experience:"]
    lines += [f"• {e.title}, {e.employer}, {e.start} to {e.end} ({len(e.bullets)} bullet{_s(len(e.bullets))})"
              for e in resume.experience]
    if resume.projects:
        lines += ["Projects:", *(f"• {p.name}" for p in resume.projects)]
    if resume.education:
        lines.append("Education:")
        lines += [f"• {e.degree}, {e.institution}, {e.start} to {e.end}" + (f", {e.grade}" if e.grade else "")
                  for e in resume.education]
    if resume.skills:
        lines.append(f"Skills: {', '.join(resume.skills)}")
    if saved_answers:
        lines += ["", "Saved Answers:", *(f"• {a.question}: {a.answer}" for a in saved_answers)]
    return "\n".join(lines)


def _s(count: int) -> str:
    """The plural ending for `count` of something."""
    return "" if count == 1 else "s"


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


# When the nightly backup of the tracker is taken: the dead of night in India, when nothing is being worked on.
_BACKUP_TIME = time(3, 0, tzinfo=_IST)
_BACKUP_RETRY = timedelta(hours=1)

# When the daily reminder goes out, and what it reminds of: Applications waiting on the user for longer than this.
_REMINDER_TIME = time(20, 0, tzinfo=_IST)
_REMIND_AFTER = timedelta(hours=24)
_REMINDED_OF = {Status.AWAITING_REVIEW: "in review", Status.AWAITING_INPUT: "waiting on you"}


def _day(at: datetime) -> str:
    """The day of `at` in India, as the user would say it: "Dec 1"."""
    day = at.astimezone(_IST)
    return f"{day:%b} {day.day}"


def _next_at(after: datetime, at: time) -> datetime:
    """The first time of day `at` after `after`."""
    day = after.astimezone(_IST).date()
    due = datetime.combine(day, at)
    return due if due > after else datetime.combine(day + timedelta(days=1), at)


def _why_dropped(application: Application) -> str:
    """Why a Lead for an already-tracked Application created nothing, in the receipt's words."""
    on = f"on {_day(application.history[-1].at)}"  # When it reached its current status.
    return {
        Status.QUEUED: "already queued",
        Status.FILLING: "being filled in now",
        Status.AWAITING_INPUT: "waiting on you",  # For an answer, a login, or a CAPTCHA to be solved.
        Status.AWAITING_REVIEW: "in review",
        Status.SUBMITTING: "being submitted now",
        Status.SUBMITTED: "already submitted",
        Status.UNCONFIRMED: "waiting for you to say whether it went through",
        Status.NEEDS_ME: "handed to you to finish",
        Status.SKIPPED: f"you skipped this {on}",
        Status.CLOSED: f"found closed {on}",
    }[application.status]
