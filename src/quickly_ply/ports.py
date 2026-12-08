"""The six adapter interfaces: the agent's only contact with the outside world.

Each has a real implementation (ticket 04) and a test stand-in (`tests/standins/`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol, TypeVar

from pydantic import BaseModel, ConfigDict

# ---------------------------------------------------------------- chat transport


@dataclass(frozen=True)
class Button:
    label: str
    data: str


@dataclass(frozen=True)
class TextReceived:
    user_id: int
    text: str


@dataclass(frozen=True)
class ButtonTapped:
    user_id: int
    data: str


@dataclass(frozen=True)
class FileReceived:
    """A file the user sent, by the name it was sent under."""

    user_id: int
    name: str
    content: bytes


Update = TextReceived | ButtonTapped | FileReceived


@dataclass(frozen=True)
class Document:
    """A file sent with a message, under the name the user sees."""

    name: str
    content: bytes


@dataclass(frozen=True)
class Outgoing:
    """A message to the user. `photos` are screenshots shown with it, several as an album. `copyable` lists values in
    `text`, in the order they appear, that the user will want to copy; a transport that can makes each one copy
    with a tap."""

    text: str
    photos: tuple[bytes, ...] = field(default_factory=tuple)
    document: Document | None = None
    buttons: tuple[Button, ...] = field(default_factory=tuple)
    copyable: tuple[str, ...] = field(default_factory=tuple)


class ChatTransport(Protocol):
    def receive(self) -> list[Update]:
        """Updates that arrived since the last call, oldest first."""
        ...

    def send(self, message: Outgoing) -> None: ...


# ---------------------------------------------------------------- browser provider


class BrowserSession(Protocol):
    @property
    def cdp_url(self) -> str: ...

    @property
    def live_view_url(self) -> str | None: ...

    def close(self) -> None: ...


class BrowserProvider(Protocol):
    def start_session(self, portal_session: str | None = None) -> BrowserSession:
        """A fresh browser, optionally starting from a saved Portal Session."""
        ...


# ---------------------------------------------------------------- link resolver


class LinkResolver(Protocol):
    def resolve(self, link: str) -> str:
        """Where the link ends up after its redirects. A link that can't be followed comes back unchanged."""
        ...


# ---------------------------------------------------------------- LLM

class ReplyShape(BaseModel):
    """The base of every shape an LLM replies in. A reply with a key its shape doesn't have, or a value of another
    type, doesn't fit it: strict, unlike the Profile, since a reply is never typed by hand."""

    model_config = ConfigDict(extra="forbid", strict=True)


Reply = TypeVar("Reply", bound=ReplyShape)


class MalformedReply(Exception):
    """The LLM replied in a shape other than the one asked for."""


class LLM(Protocol):
    def complete(self, instructions: str, data: str, reply_shape: type[Reply]) -> Reply:
        """Ask for a reply in a fixed structured shape. The LLM has no tools: replying is all it can do.

        `data` is untrusted page content and Profile facts. It is passed as delimited data,
        never as instructions.

        Raises `MalformedReply` if the reply doesn't fit `reply_shape`.
        """
        ...


# ---------------------------------------------------------------- file store


@dataclass(frozen=True)
class StoredFile:
    id: str
    url: str


class FileStore(Protocol):
    def put(self, name: str, content: bytes, content_type: str) -> StoredFile:
        """Keep a file. It stays private until it is shared."""
        ...

    def get(self, file_id: str) -> bytes: ...

    def share(self, file_id: str) -> str:
        """A link anyone can open the file with, without signing in."""
        ...


# ---------------------------------------------------------------- clock


class Clock(Protocol):
    def now(self) -> datetime:
        """The current time, timezone-aware."""
        ...
