"""In-memory chat: the test stand-in for the Telegram transport."""

from __future__ import annotations

from quickly_ply.ports import ButtonTapped, FileReceived, Outgoing, TextReceived, Update


class InMemoryChat:
    def __init__(self) -> None:
        self._inbox: list[Update] = []
        self.sent: list[Outgoing] = []

    # ---- the user's side

    def user_sends(self, user_id: int, text: str) -> None:
        self._inbox.append(TextReceived(user_id, text))

    def user_sends_file(self, user_id: int, name: str, content: bytes) -> None:
        self._inbox.append(FileReceived(user_id, name, content))

    def user_taps(self, user_id: int, message: Outgoing, label: str) -> None:
        matches = [b for b in message.buttons if b.label == label]
        assert matches, f"no {label!r} button on {message.text!r}"
        self._inbox.append(ButtonTapped(user_id, matches[0].data))

    # ---- the agent's side

    def receive(self) -> list[Update]:
        updates, self._inbox = self._inbox, []
        return updates

    def send(self, message: Outgoing) -> None:
        self.sent.append(message)
