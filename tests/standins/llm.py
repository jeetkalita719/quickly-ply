"""Scripted fake LLM: returns the canned replies a test gives it, in order."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from quickly_ply.ports import Reply


@dataclass(frozen=True)
class Request:
    instructions: str
    data: str


class ScriptedLLM:
    def __init__(self, *replies: dict[str, Any]) -> None:
        self._replies = list(replies)
        self.requests: list[Request] = []

    def script(self, *replies: dict[str, Any]) -> None:
        self._replies.extend(replies)

    def complete(self, instructions: str, data: str, reply_shape: type[Reply]) -> Reply:
        self.requests.append(Request(instructions, data))
        assert self._replies, f"the scripted LLM was asked for a {reply_shape.__name__} but has no reply left"
        # Validating the canned JSON mirrors a real provider's structured output.
        return reply_shape.model_validate(self._replies.pop(0))
