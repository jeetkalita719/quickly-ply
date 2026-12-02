"""Application lifecycle: owns each Application's status and history.

Every status change goes through `Tracker.move`, which checks it against the spec's transition table and
records it with a timestamp.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from quickly_ply.fill_plan import FillPlan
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

    @property
    def title(self) -> str:
        """How the user recognises the Application in chat: "Company: Role", or its Apply URL until a Fill Plan
        has named them."""
        if self.company is None or self.role is None:
            return self.apply_url
        return f"{self.company}: {self.role}"


@dataclass(frozen=True)
class RoleChoice:
    """One role a careers listing offered the user, kept until they pick it. `link` is the role's link as the
    listing gave it, and `post_text` is the text pasted with the listing."""

    id: int
    listing_url: str
    title: str
    link: str
    post_text: str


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
    listing_url TEXT NOT NULL,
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
"""


class Tracker:
    """Every Application, its status history and its Fill Plan versions, in SQLite on the data volume. It also
    keeps the roles each careers listing offered, since a listing never becomes an Application itself."""

    def __init__(self, data_dir: Path, clock: Clock) -> None:
        self._files = data_dir / "files"
        self._files.mkdir(parents=True, exist_ok=True)
        self._clock = clock
        self._db = sqlite3.connect(data_dir / "tracker.sqlite3")
        self._db.executescript(_SCHEMA)
        columns = {row[1] for row in self._db.execute("PRAGMA table_info(applications)")}
        if "post_text" not in columns:  # A tracker created before ticket 05.
            self._db.execute("ALTER TABLE applications ADD COLUMN post_text TEXT NOT NULL DEFAULT ''")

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

    def offer_roles(self, listing_url: str, post_text: str, roles: list[tuple[str, str]]) -> list[RoleChoice]:
        """Keep the (title, link) roles a listing offered, so the user can pick them later."""
        with self._db:
            ids = [self._db.execute(
                "INSERT INTO role_choices (listing_url, title, link, post_text) VALUES (?, ?, ?, ?)",
                (listing_url, title, link, post_text),
            ).lastrowid for title, link in roles]
        return [self.role_choice(i) for i in ids if i is not None]

    def role_choice(self, choice_id: int) -> RoleChoice:
        listing_url, title, link, post_text = self._db.execute(
            "SELECT listing_url, title, link, post_text FROM role_choices WHERE id = ?", (choice_id,)
        ).fetchone()
        return RoleChoice(choice_id, listing_url, title, link, post_text)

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

    def record_fill_plan(self, application_id: int, company: str, role: str, plan: FillPlan,
                         screenshot: bytes) -> None:
        """Keep a new Fill Plan version, with the screenshot of the form it was filled into."""
        (version,) = self._db.execute(
            "SELECT COALESCE(MAX(version), 0) + 1 FROM fill_plans WHERE application_id = ?", (application_id,)
        ).fetchone()
        screenshot_file = f"application-{application_id}-plan-{version}.png"
        (self._files / screenshot_file).write_bytes(screenshot)
        with self._db:
            self._db.execute("UPDATE applications SET company = ?, role = ? WHERE id = ?",
                             (company, role, application_id))
            self._db.execute("INSERT INTO fill_plans VALUES (?, ?, ?, ?)",
                             (application_id, version, plan.model_dump_json(), screenshot_file))

    def screenshot(self, application_id: int) -> bytes:
        """The screenshot taken with the latest Fill Plan."""
        (screenshot_file,) = self._db.execute(
            "SELECT screenshot_file FROM fill_plans WHERE application_id = ? ORDER BY version DESC LIMIT 1",
            (application_id,),
        ).fetchone()
        return (self._files / str(screenshot_file)).read_bytes()

    def next_queued(self) -> Application | None:
        row = self._db.execute(
            "SELECT id FROM applications WHERE status = ? ORDER BY id LIMIT 1", (Status.QUEUED,)
        ).fetchone()
        return self.get(row[0]) if row else None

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
            "SELECT plan FROM fill_plans WHERE application_id = ? ORDER BY version DESC LIMIT 1",
            (application_id,),
        ).fetchone()
        fill_plan = FillPlan.model_validate_json(plan_row[0]) if plan_row else None
        return Application(application_id, apply_url, post_text, Status(status), company, role, history, fill_plan,
                           ConfirmedBy(confirmed_by) if confirmed_by else None)

    def _record(self, application_id: int, status: Status) -> None:
        self._db.execute(
            "INSERT INTO transitions VALUES (?, (SELECT COUNT(*) FROM transitions WHERE application_id = ?), ?, ?)",
            (application_id, application_id, status, self._clock.now().isoformat()),
        )


def _allowed(application: Application, to: Status) -> bool:
    if (application.status, to) not in ALLOWED:
        return False
    if application.status is Status.AWAITING_INPUT:
        # Awaiting Input returns to whichever status it paused from.
        return application.history[-2].status is to
    return True
