"""Short links: the test stand-in for the link resolver. A link a test registered redirects to its target, the
way a link shortener does; every other link resolves to itself."""

from __future__ import annotations


class ShortLinks:
    def __init__(self) -> None:
        self._targets: dict[str, str] = {}

    def add(self, link: str, target: str) -> str:
        self._targets[link] = target
        return link

    def resolve(self, link: str) -> str:
        return self._targets.get(link, link)
