"""Profile: loads and validates the Profile file the agent fills Applications from, and keeps the Saved Answers
the user gives in chat."""

from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator


class ProfileError(Exception):
    """The Profile file is missing, isn't UTF-8 JSON, or doesn't match the expected shape."""


class _Strict(BaseModel):
    # A misspelt key is an error, not a silently ignored field.
    model_config = ConfigDict(extra="forbid")


class Contact(_Strict):
    first_name: str = Field(min_length=1)
    last_name: str = Field(min_length=1)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str = Field(min_length=1)
    city: str | None = None
    state: str | None = None
    country: str | None = None
    linkedin: str | None = None
    github: str | None = None
    portfolio: str | None = None

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"


class Drafting(_Strict):
    min_words: int = Field(gt=0)
    max_words: int = Field(gt=0)
    cover_letter_max_words: int = Field(default=200, gt=0)
    banned_phrases: list[str] = []


class Bullet(_Strict):
    id: str
    text: str


class Experience(_Strict):
    id: str
    employer: str
    title: str
    start: str
    end: str
    location: str | None = None
    bullets: list[Bullet]


class Project(_Strict):
    id: str
    name: str
    text: str


class Education(_Strict):
    id: str
    institution: str
    degree: str
    start: str
    end: str
    grade: str | None = None


class MasterResume(_Strict):
    summary: str
    experience: list[Experience]
    projects: list[Project] = []
    education: list[Education] = []
    skills: list[str] = []

    def item_ids(self) -> list[str]:
        """The ID of every experience, bullet, project and education item."""
        ids = [e.id for e in self.experience] + [b.id for e in self.experience for b in e.bullets]
        return ids + [p.id for p in self.projects] + [e.id for e in self.education]

    @model_validator(mode="after")
    def _ids_are_unique(self) -> Self:
        ids = self.item_ids()
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        if duplicates:
            raise ValueError(f"item IDs must be unique; repeated: {', '.join(duplicates)}")
        return self


class Profile(_Strict):
    note: str | None = Field(default=None, alias="_note")
    contact: Contact
    standard_answers: dict[str, str] = {}
    diversity: dict[str, str] = {}
    drafting: Drafting
    master_resume: MasterResume

    def facts(self) -> dict[str, str]:
        """Every Profile value a form field can take as-is, keyed like `contact.email`."""
        facts = {f"contact.{k}": v for k, v in self.contact.model_dump().items() if v is not None}
        facts["contact.full_name"] = self.contact.full_name
        facts.update({f"standard_answers.{k}": v for k, v in self.standard_answers.items()})
        facts.update({f"diversity.{k}": v for k, v in self.diversity.items()})
        return facts


def fact_label(key: str) -> str:
    """A `facts()` key as the user would name it: `standard_answers.notice_period` is "Notice period"."""
    return key.partition(".")[2].replace("_", " ").capitalize()


@dataclass(frozen=True)
class SavedAnswer:
    """The user's reply to a Missing Answer. `key` names it to the LLM, like a Profile fact's key."""

    key: str
    question: str
    answer: str


class SavedAnswers:
    """Every Saved Answer, in SQLite on the data volume beside the tracker. They live apart from the Profile file
    so that sending an updated Profile file never loses them."""

    def __init__(self, data_dir: Path) -> None:
        self._db = sqlite3.connect(data_dir / "saved_answers.sqlite3")
        self._db.execute("CREATE TABLE IF NOT EXISTS saved_answers ("
                         "id INTEGER PRIMARY KEY, question TEXT NOT NULL UNIQUE, answer TEXT NOT NULL)")

    def save(self, question: str, answer: str) -> None:
        """Keep the answer to a question, replacing any earlier answer to the same wording."""
        with self._db:
            self._db.execute("INSERT INTO saved_answers (question, answer) VALUES (?, ?) "
                             "ON CONFLICT (question) DO UPDATE SET answer = excluded.answer", (question, answer))

    def all(self) -> list[SavedAnswer]:
        return [SavedAnswer(f"saved_answers.{i}", question, answer) for i, question, answer
                in self._db.execute("SELECT id, question, answer FROM saved_answers ORDER BY id")]


def load_profile(path: Path) -> Profile:
    try:
        content = path.read_bytes()
    except OSError as e:
        raise ProfileError(f"can't read the Profile file {path}: {e.strerror}") from e
    return parse_profile(content, f"the Profile file {path}")


def parse_profile(content: bytes, source: str) -> Profile:
    """A Profile file's content as a Profile. `source` names the file in the error, which names every problem."""
    try:
        text = content.decode("utf-8-sig")  # Notepad on Windows starts UTF-8 with a byte order mark.
    except UnicodeDecodeError as e:
        raise ProfileError(f"{source} isn't UTF-8 text") from e
    try:
        raw = json.loads(text)
    except json.JSONDecodeError as e:
        raise ProfileError(f"{source} isn't valid JSON: {e}") from e
    try:
        return Profile.model_validate(raw)
    except ValidationError as e:
        problems = "; ".join(f"{'.'.join(map(str, err['loc'])) or 'profile'}: {err['msg']}" for err in e.errors())
        raise ProfileError(f"{source} is invalid: {problems}") from e


def save_profile_file(path: Path, content: bytes) -> None:
    """Replace the Profile file with a validated one, all at once, so a crash midway never leaves half a file."""
    staged = path.with_name(f"{path.name}.new")
    staged.write_bytes(content)
    os.replace(staged, path)
