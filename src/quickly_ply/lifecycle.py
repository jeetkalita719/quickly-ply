"""Application lifecycle: owns each Application's status and history.

Every status change goes through `Tracker.move`, which checks it against the spec's transition table and
records it with a timestamp.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from difflib import SequenceMatcher
from enum import StrEnum
from pathlib import Path

from quickly_ply.fill_plan import FillPlan, PlannedApplication, Source
from quickly_ply.listings import Role
from quickly_ply.ports import Clock


class Status(StrEnum):
    QUEUED = "Queued"
    FILLING = "Filling"
    AWAITING_INPUT = "Awaiting Input"
    AWAITING_REVIEW = "Awaiting Review"
    SUBMITTING = "Submitting"
    SUBMITTED = "Submitted"
    UNCONFIRMED = "Unconfirmed"
    NEEDS_ME = "Needs Me"
    SKIPPED = "Skipped"
    CLOSED = "Closed"


class ConfirmedBy(StrEnum):
    """Which of the two ways an Application reached Submitted."""

    SITE = "site"
    USER = "user"


S = Status
ALLOWED: frozenset[tuple[Status, Status]] = frozenset({
    (S.QUEUED, S.FILLING),
    (S.FILLING, S.AWAITING_INPUT),
    (S.AWAITING_INPUT, S.FILLING),
    (S.FILLING, S.AWAITING_REVIEW),
    (S.FILLING, S.NEEDS_ME),
    (S.FILLING, S.CLOSED),
    (S.AWAITING_REVIEW, S.AWAITING_REVIEW),
    (S.AWAITING_REVIEW, S.SUBMITTING),
    (S.AWAITING_REVIEW, S.SKIPPED),
    (S.SUBMITTING, S.AWAITING_INPUT),
    (S.AWAITING_INPUT, S.SUBMITTING),
    (S.SUBMITTING, S.SUBMITTED),
    (S.SUBMITTING, S.UNCONFIRMED),
    (S.SUBMITTING, S.AWAITING_REVIEW),
    (S.SUBMITTING, S.NEEDS_ME),
    (S.SUBMITTING, S.CLOSED),
    (S.UNCONFIRMED, S.SUBMITTED),
    (S.UNCONFIRMED, S.AWAITING_REVIEW),
    (S.NEEDS_ME, S.SUBMITTED),
    (S.NEEDS_ME, S.SKIPPED),
    (S.SKIPPED, S.QUEUED),
    (S.CLOSED, S.QUEUED),
})


class DisallowedTransition(Exception):
    def __init__(self, current: Status, wanted: Status) -> None:
        super().__init__(f"an Application can't go from {current} to {wanted}")
        self.current = current
        self.wanted = wanted


@dataclass(frozen=True)
class Transition:
    status: Status
    at: datetime


@dataclass(frozen=True)
class Application:
    id: int
    apply_url: str
    post_text: str
    status: Status
    company: str | None
    role: str | None
    history: tuple[Transition, ...]
    fill_plan: FillPlan | None
    confirmed_by: ConfirmedBy | None
    fill_plan_version: int | None = None  # The latest Fill Plan's version, counting from 1.

    @property
    def withheld_answers(self) -> list[str]:
        """The questions the latest Fill Plan answered "Prefer not to say", which the user may later turn into
        Saved Answers."""
        if self.fill_plan is None:
            return []
        return [e.label for e in self.fill_plan.entries if e.source is Source.WITHHELD_ANSWER]

    @property
    def title(self) -> str:
        """How the user recognises the Application in chat: "Company: Role", or its Apply URL until a Fill Plan
        has named them."""
        if self.company is None or self.role is None:
            return self.apply_url
        return f"{self.company}: {self.role}"


@dataclass(frozen=True)
class RoleChoice:
    """One role a Listing offered the user, kept so they can choose it later. `link` is the role's link as the
    Listing gave it, and `post_text` is the text pasted with the Listing."""

    id: int
    title: str
    link: str
    post_text: str


@dataclass(frozen=True)
class PortalSession:
    """A login the user made once on a portal tenant (a host, such as one Workday tenant), which later Applications
    on that tenant reuse. Only when it was made and last used is kept here: the login itself is held by the browser
    provider, and no password is kept anywhere (ADR-0003)."""

    tenant: str
    created: datetime
    last_used: datetime


_SCHEMA = """
CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY,
    apply_url TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL,
    company TEXT,
    role TEXT,
    confirmed_by TEXT,
    post_text TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS transitions (
    application_id INTEGER NOT NULL REFERENCES applications(id),
    seq INTEGER NOT NULL,
    status TEXT NOT NULL,
    at TEXT NOT NULL,
    PRIMARY KEY (application_id, seq)
);
CREATE TABLE IF NOT EXISTS role_choices (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    link TEXT NOT NULL,
    post_text TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS fill_plans (
    application_id INTEGER NOT NULL REFERENCES applications(id),
    version INTEGER NOT NULL,
    plan TEXT NOT NULL,
    screenshot_file TEXT NOT NULL,
    PRIMARY KEY (application_id, version)
);
CREATE TABLE IF NOT EXISTS unfinished_plans (
    application_id INTEGER PRIMARY KEY REFERENCES applications(id),
    planned TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS backups (
    id INTEGER PRIMARY KEY,
    taken_at TEXT NOT NULL,
    file_id TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS portal_sessions (
    tenant TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    last_used_at TEXT NOT NULL
);
"""


class Tracker:
    """Every Application, its status history and its Fill Plan versions, in SQLite on the data volume. It also
    keeps the roles each Listing offered, since a Listing never becomes an Application itself, when it was last
    backed up, and the Portal Sessions saved."""

    def __init__(self, data_dir: Path, clock: Clock) -> None:
        self._files = data_dir / "files"
        self._files.mkdir(parents=True, exist_ok=True)
        self._clock = clock
        self._db = sqlite3.connect(data_dir / "tracker.sqlite3")
        self._db.executescript(_SCHEMA)
        columns = {row[1] for row in self._db.execute("PRAGMA table_info(applications)")}
        if "post_text" not in columns:  # A tracker created before ticket 05.
            self._db.execute("ALTER TABLE applications ADD COLUMN post_text TEXT NOT NULL DEFAULT ''")
        if "screenshot_files" not in {row[1] for row in self._db.execute("PRAGMA table_info(fill_plans)")}:
            # A tracker created before ticket 09 keeps one screenshot per Fill Plan, in `screenshot_file`.
            self._db.execute("ALTER TABLE fill_plans ADD COLUMN screenshot_files TEXT")

    def find(self, apply_url: str) -> Application | None:
        row = self._db.execute("SELECT id FROM applications WHERE apply_url = ?", (apply_url,)).fetchone()
        return self.get(row[0]) if row else None

    def create(self, apply_url: str, post_text: str) -> Application:
        """A Queued Application for a new Lead, keeping the post text that came with it."""
        with self._db:
            cur = self._db.execute("INSERT INTO applications (apply_url, post_text, status) VALUES (?, ?, ?)",
                                   (apply_url, post_text, Status.QUEUED))
            assert cur.lastrowid is not None
            self._record(cur.lastrowid, Status.QUEUED)
        return self.get(cur.lastrowid)

    def offer_roles(self, post_text: str, roles: list[Role]) -> list[RoleChoice]:
        """Keep the roles a Listing offered, with the text pasted with it, so the user can choose them later."""
        with self._db:
            ids = [self._db.execute("INSERT INTO role_choices (title, link, post_text) VALUES (?, ?, ?)",
                                    (role.title, role.link, post_text)).lastrowid for role in roles]
        return [RoleChoice(i, role.title, role.link, post_text) for i, role in zip(ids, roles) if i is not None]

    def role_choice(self, choice_id: int) -> RoleChoice | None:
        row = self._db.execute("SELECT title, link, post_text FROM role_choices WHERE id = ?",
                               (choice_id,)).fetchone()
        return RoleChoice(choice_id, *row) if row else None

    def move(self, application_id: int, to: Status, *, confirmed_by: ConfirmedBy | None = None) -> Application:
        """Change an Application's status. A move to Submitted must say who confirmed it."""
        assert (to is Status.SUBMITTED) == (confirmed_by is not None), "only Submitted records who confirmed it"
        application = self.get(application_id)
        if not _allowed(application, to):
            raise DisallowedTransition(application.status, to)
        with self._db:
            self._db.execute("UPDATE applications SET status = ?, confirmed_by = ? WHERE id = ?",
                             (to, confirmed_by, application_id))
            self._record(application_id, to)
        return self.get(application_id)

    def resume(self, application_id: int) -> Application:
        """Return an Application in Awaiting Input to the status it paused from."""
        application = self.get(application_id)
        return self.move(application_id, application.history[-2].status)

    def record_unfinished(self, application_id: int, planned: PlannedApplication) -> None:
        """Keep a Fill Plan that is waiting on Missing Answers, replacing any earlier one."""
        with self._db:
            self._db.execute("UPDATE applications SET company = ?, role = ? WHERE id = ?",
                             (planned.company, planned.role, application_id))
            self._db.execute("INSERT OR REPLACE INTO unfinished_plans VALUES (?, ?)",
                             (application_id, planned.model_dump_json()))

    def unfinished(self, application_id: int) -> PlannedApplication | None:
        row = self._db.execute("SELECT planned FROM unfinished_plans WHERE application_id = ?",
                               (application_id,)).fetchone()
        return PlannedApplication.model_validate_json(row[0]) if row else None

    def awaiting_answers(self) -> list[Application]:
        """Applications in Awaiting Input on a Missing Answer, oldest first."""
        return [self.get(row[0]) for row in self._db.execute(
            "SELECT a.id FROM applications a JOIN unfinished_plans u ON u.application_id = a.id "
            "WHERE a.status = ? ORDER BY a.id", (Status.AWAITING_INPUT,))]

    def awaiting_input(self) -> list[Application]:
        """Applications in Awaiting Input, on whatever they wait for, oldest first."""
        return [self.get(row[0]) for row in self._db.execute(
            "SELECT id FROM applications WHERE status = ? ORDER BY id", (Status.AWAITING_INPUT,))]

    def awaiting_review(self) -> list[Application]:
        """Applications in Awaiting Review, the one that has waited longest first: the order their reviews are
        shown in."""
        waiting = [self.get(row[0]) for row in self._db.execute(
            "SELECT id FROM applications WHERE status = ?", (Status.AWAITING_REVIEW,))]
        return sorted(waiting, key=lambda a: (a.history[-1].at, a.id))

    def earlier_matches(self, application: Application) -> list[Application]:
        """Earlier Applications, through other Apply URLs, whose company and role closely match this one's: likely
        the same opening, applied to twice."""
        company, role = application.company, application.role
        if company is None or role is None:
            return []
        return [earlier for earlier in self.all() if earlier.id < application.id
                and earlier.company is not None and _closely_match(earlier.company, company)
                and earlier.role is not None and _closely_match(earlier.role, role)]

    def record_fill_plan(self, application_id: int, company: str, role: str, plan: FillPlan,
                         screenshots: list[bytes]) -> None:
        """Keep a new Fill Plan version, with a screenshot of each page of the form it was filled into, or none for
        an Email-apply Lead's email, which has no form. Any unfinished Fill Plan it completes is dropped."""
        (version,) = self._db.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 FROM fill_plans WHERE application_id = ?", (application_id,)
        ).fetchone()
        screenshot_files = [f"application-{application_id}-plan-{version}-page-{n}.png"
                            for n in range(1, len(screenshots) + 1)]
        for screenshot_file, screenshot in zip(screenshot_files, screenshots, strict=True):
            (self._files / screenshot_file).write_bytes(screenshot)
        with self._db:
            self._db.execute("UPDATE applications SET company = ?, role = ? WHERE id = ?",
                             (company, role, application_id))
            self._db.execute(
                "INSERT INTO fill_plans (application_id, version, plan, screenshot_file, screenshot_files) "
                "VALUES (?, ?, ?, ?, ?)",
                (application_id, version, plan.model_dump_json(), next(iter(screenshot_files), ""),
                 json.dumps(screenshot_files)))
            self._db.execute("DELETE FROM unfinished_plans WHERE application_id = ?", (application_id,))

    def record_edit(self, application_id: int, plan: FillPlan) -> None:
        """Keep a new Fill Plan version made by editing the latest one. An edit needs no browser (ADR-0001), so it
        keeps the latest one's screenshots."""
        version, screenshot_file, screenshot_files = self._db.execute(
            "SELECT version, screenshot_file, screenshot_files FROM fill_plans WHERE application_id = ? "
            "ORDER BY version DESC LIMIT 1",
            (application_id,),
        ).fetchone()
        with self._db:
            self._db.execute(
                "INSERT INTO fill_plans (application_id, version, plan, screenshot_file, screenshot_files) "
                "VALUES (?, ?, ?, ?, ?)",
                (application_id, version + 1, plan.model_dump_json(), screenshot_file, screenshot_files))

    def screenshots(self, application_id: int) -> list[bytes]:
        """The screenshots taken with the latest Fill Plan, one per page of the form."""
        screenshot_file, screenshot_files = self._db.execute(
            "SELECT screenshot_file, screenshot_files FROM fill_plans WHERE application_id = ? "
            "ORDER BY version DESC LIMIT 1",
            (application_id,),
        ).fetchone()
        names = json.loads(screenshot_files) if screenshot_files else [screenshot_file]
        return [(self._files / str(name)).read_bytes() for name in names]

    def queued(self) -> list[Application]:
        """Queued Applications, oldest first: the order they are filled in."""
        return [self.get(row[0]) for row in self._db.execute(
            "SELECT id FROM applications WHERE status = ? ORDER BY id", (Status.QUEUED,))]

    def all(self) -> list[Application]:
        return [self.get(row[0]) for row in self._db.execute("SELECT id FROM applications ORDER BY id")]

    def get(self, application_id: int) -> Application:
        apply_url, post_text, status, company, role, confirmed_by = self._db.execute(
            "SELECT apply_url, post_text, status, company, role, confirmed_by FROM applications WHERE id = ?",
            (application_id,),
        ).fetchone()
        history = tuple(
            Transition(Status(s), datetime.fromisoformat(at)) for s, at in self._db.execute(
                "SELECT status, at FROM transitions WHERE application_id = ? ORDER BY seq", (application_id,))
        )
        plan_row = self._db.execute(
            "SELECT plan, version FROM fill_plans WHERE application_id = ? ORDER BY version DESC LIMIT 1",
            (application_id,),
        ).fetchone()
        fill_plan = FillPlan.model_validate_json(plan_row[0]) if plan_row else None
        return Application(application_id, apply_url, post_text, Status(status), company, role, history, fill_plan,
                           ConfirmedBy(confirmed_by) if confirmed_by else None, plan_row[1] if plan_row else None)

    def snapshot(self) -> bytes:
        """The whole database as one consistent SQLite file, to back up."""
        return self._db.serialize()

    def record_backup(self, file_id: str) -> None:
        """Note that a snapshot was backed up, as the file store's `file_id`, now."""
        with self._db:
            self._db.execute("INSERT INTO backups (taken_at, file_id) VALUES (?, ?)",
                             (self._clock.now().isoformat(), file_id))

    def last_backup(self) -> datetime | None:
        row = self._db.execute("SELECT taken_at FROM backups ORDER BY id DESC LIMIT 1").fetchone()
        return datetime.fromisoformat(row[0]) if row else None

    def portal_session(self, tenant: str) -> PortalSession | None:
        row = self._db.execute("SELECT created_at, last_used_at FROM portal_sessions WHERE tenant = ?",
                               (tenant,)).fetchone()
        return PortalSession(tenant, datetime.fromisoformat(row[0]), datetime.fromisoformat(row[1])) if row else None

    def portal_sessions(self) -> list[PortalSession]:
        return [s for (tenant,) in self._db.execute("SELECT tenant FROM portal_sessions ORDER BY created_at, tenant")
                if (s := self.portal_session(tenant)) is not None]

    def use_portal_session(self, tenant: str) -> None:
        """Note that the tenant's Portal Session is in use now, saving it if it is new, as after a first login."""
        now = self._clock.now().isoformat()
        with self._db:
            self._db.execute("INSERT INTO portal_sessions VALUES (?, ?, ?) "
                             "ON CONFLICT (tenant) DO UPDATE SET last_used_at = excluded.last_used_at",
                             (tenant, now, now))

    def _record(self, application_id: int, status: Status) -> None:
        self._db.execute(
            "INSERT INTO transitions VALUES (?, (SELECT COUNT(*) FROM transitions WHERE application_id = ?), ?, ?)",
            (application_id, application_id, status, self._clock.now().isoformat()),
        )


# Words that name a company's legal form, not the company: "Acme Inc." and "Acme" are one employer.
_LEGAL_FORMS = frozenset({"inc", "incorporated", "llc", "llp", "ltd", "limited", "pvt", "private", "corp",
                          "corporation", "co", "company", "gmbh", "plc"})
# How alike two names must be to count as the same. A seniority word added to a role ("Senior …") falls short.
_CLOSE_MATCH = 0.9


def _closely_match(a: str, b: str) -> bool:
    """Whether two company names, or two role titles, likely name the same thing, ignoring case, punctuation and
    legal forms."""
    return SequenceMatcher(None, _name_key(a), _name_key(b)).ratio() >= _CLOSE_MATCH


def _name_key(name: str) -> str:
    words = re.findall(r"[a-z0-9]+", name.lower())
    while len(words) > 1 and words[-1] in _LEGAL_FORMS:
        words.pop()
    return " ".join(words)


def _allowed(application: Application, to: Status) -> bool:
    if (application.status, to) not in ALLOWED:
        return False
    if application.status is Status.AWAITING_INPUT:
        # Awaiting Input returns to whichever status it paused from.
        return application.history[-2].status is to
    return True
