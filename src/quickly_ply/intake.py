"""Intake: turns a Batch into Leads.

Ticket 02 only finds bare links. Splitting WhatsApp posts, resolving Apply URLs and dedup arrive with
ticket 05.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_LINK = re.compile(r"https?://[^\s<>\"']+")


@dataclass(frozen=True)
class Lead:
    apply_url: str


def read_batch(text: str) -> list[Lead]:
    return [Lead(url.rstrip(".,;:!?)")) for url in _LINK.findall(text)]
