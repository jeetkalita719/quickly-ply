"""Telegram transport: long polling the Bot API, answering only the configured user."""

from __future__ import annotations

import json
import logging
import mimetypes
from dataclasses import replace
from typing import Any

import httpx

from quickly_ply.ports import ButtonTapped, FileReceived, Outgoing, TextReceived, Update

log = logging.getLogger(__name__)

# Telegram's limits on a photo caption and on a message, in characters.
_CAPTION_LIMIT = 1024
_MESSAGE_LIMIT = 4096
# Telegram's limit on the photos in one album.
_ALBUM_LIMIT = 10


class TelegramError(Exception):
    """A Bot API request couldn't be made, or Telegram refused it."""


class TelegramChat:
    def __init__(self, token: str, *, allowed_user_id: int, api_base: str = "https://api.telegram.org",
                 poll_seconds: int = 25) -> None:
        self._allowed_user_id = allowed_user_id
        self._poll_seconds = poll_seconds
        self._http = httpx.Client(base_url=f"{api_base}/bot{token}/", timeout=poll_seconds + 30)
        self._file_base = f"{api_base}/file/bot{token}"
        self._offset: int | None = None

    def receive(self) -> list[Update]:
        updates: list[Update] = []
        for raw in self._call("getUpdates", {"offset": self._offset, "timeout": self._poll_seconds}):
            self._offset = raw["update_id"] + 1
            message = raw.get("message") or {}
            tap = raw.get("callback_query") or {}
            if "text" in message and self._from_allowed_user(message):
                updates.append(TextReceived(self._allowed_user_id, message["text"]))
            elif "document" in message and self._from_allowed_user(message):
                if (received := self._download(message["document"])) is not None:
                    updates.append(received)
            elif "data" in tap and self._from_allowed_user(tap):
                self._answer(tap["id"])
                updates.append(ButtonTapped(self._allowed_user_id, tap["data"]))
            # Anything else, and anything from another account or from no account, is dropped unanswered.
        return updates

    def _download(self, document: dict[str, Any]) -> FileReceived | None:
        """The sent file, or None if Telegram won't give it, as for a file over its 20 MB limit for bots. Such a
        file is dropped, so the updates around it still come through."""
        name = document.get("file_name") or "the file"
        try:
            path = self._call("getFile", {"file_id": document["file_id"]})["file_path"]
            response = self._http.get(f"{self._file_base}/{path}")
            response.raise_for_status()
        except (TelegramError, httpx.HTTPError) as e:
            log.warning("Couldn't download %s: %s", name, e)
            return None
        return FileReceived(self._allowed_user_id, name, response.content)

    def _from_allowed_user(self, update: dict[str, Any]) -> bool:
        return bool(update.get("from", {}).get("id") == self._allowed_user_id)

    def _answer(self, callback_query_id: str) -> None:
        """Stop the spinner on the tapped button. Telegram refuses this for an old tap, but the tap still counts."""
        try:
            self._call("answerCallbackQuery", {"callback_query_id": callback_query_id})
        except TelegramError:
            pass

    def send(self, message: Outgoing) -> None:
        if message.document is not None:
            # The document goes first, so the text and its buttons stay under what the user reads.
            document = message.document
            content_type = mimetypes.guess_type(document.name)[0] or "application/octet-stream"
            self._upload("sendDocument", {"chat_id": self._allowed_user_id}, "document",
                         (document.name, document.content, content_type))
        params: dict[str, Any] = {"chat_id": self._allowed_user_id}
        if message.buttons:
            params["reply_markup"] = _keyboard(message)
        if len(message.photos) == 1 and len(message.text) <= _CAPTION_LIMIT:
            entities = _code_entities(message)
            self._send_screenshot(
                {**params, "caption": message.text, **({"caption_entities": entities} if entities else {})},
                message.photos[0])
            return
        # The buttons go on the text, so they stay under what the user reads. Telegram can't put them on an album.
        for start in range(0, len(message.photos), _ALBUM_LIMIT):
            album = message.photos[start:start + _ALBUM_LIMIT]
            if len(album) == 1:  # An album needs at least two photos.
                self._send_screenshot({"chat_id": self._allowed_user_id}, album[0])
            else:
                self._send_album(album)
        *firsts, last = _split(message.text)
        for part in firsts:
            self._send_text({"chat_id": self._allowed_user_id}, replace(message, text=part))
        self._send_text(params, replace(message, text=last))

    def _send_text(self, params: dict[str, Any], message: Outgoing) -> None:
        entities = _code_entities(message)
        self._call("sendMessage", {**params, "text": message.text, **({"entities": entities} if entities else {})})

    def _send_screenshot(self, params: dict[str, Any], screenshot: bytes) -> None:
        file = ("screenshot.png", screenshot, "image/png")
        try:
            self._upload("sendPhoto", params, "photo", file)
        except TelegramError:
            # Telegram refuses photos that are too tall or too big; a document has no such limits.
            self._upload("sendDocument", params, "document", file)

    def _send_album(self, screenshots: tuple[bytes, ...]) -> None:
        files = {f"page{n}": (f"page-{n}.png", screenshot, "image/png") for n, screenshot in enumerate(screenshots, 1)}
        for kind in ("photo", "document"):
            media = [{"type": kind, "media": f"attach://{name}"} for name in files]
            try:
                _result(self._post("sendMediaGroup", data={"chat_id": str(self._allowed_user_id),
                                                           "media": json.dumps(media)}, files=files))
                return
            except TelegramError:
                if kind == "document":
                    raise
                # As with one screenshot, Telegram refuses photos too tall or too big, but takes documents.

    def _call(self, method: str, params: dict[str, Any]) -> Any:
        return _result(self._post(method, json=params))

    def _upload(self, method: str, params: dict[str, Any], field: str, file: tuple[str, bytes, str]) -> Any:
        """Send a file as `field`, given as its name, content and content type."""
        form = {k: json.dumps(v) if isinstance(v, dict | list) else str(v) for k, v in params.items()}
        return _result(self._post(method, data=form, files={field: file}))

    def _post(self, method: str, **request: Any) -> httpx.Response:
        try:
            return self._http.post(method, **request)
        except httpx.TransportError as e:
            raise TelegramError(f"couldn't reach Telegram: {type(e).__name__}") from e


def _keyboard(message: Outgoing) -> dict[str, Any]:
    """The message's buttons as inline keyboard buttons: one row if every label is short, else a row each, so a
    phone never cuts a long label short."""
    keys = [{"text": b.label, "callback_data": b.data} for b in message.buttons]
    if all(len(b.label) <= _SHORT_LABEL for b in message.buttons):
        return {"inline_keyboard": [keys]}
    return {"inline_keyboard": [[key] for key in keys]}


_SHORT_LABEL = 16


def _code_entities(message: Outgoing) -> list[dict[str, Any]]:
    """Each copyable value as a `code` entity, which Telegram copies with a tap. Each is looked for after the
    one before, and Telegram counts offsets in UTF-16 code units."""
    entities: list[dict[str, Any]] = []
    start = 0
    for value in message.copyable:
        at = message.text.find(value, start)
        if not value or at < 0:
            continue
        entities.append({"type": "code", "offset": _utf16_len(message.text[:at]), "length": _utf16_len(value)})
        start = at + len(value)
    return entities


def _split(text: str) -> list[str]:
    """The text in parts Telegram will take as messages, each cut at a line break where one fits."""
    parts: list[str] = []
    while _utf16_len(text) > _MESSAGE_LIMIT:
        fits = text[:_MESSAGE_LIMIT]
        while _utf16_len(fits) > _MESSAGE_LIMIT:  # Emoji count twice in UTF-16.
            fits = fits[:-1]
        cut = fits.rfind("\n")
        if cut <= 0:  # One line too long for a message: cut it where it must be cut.
            parts.append(fits)
            text = text[len(fits):]
        else:
            parts.append(text[:cut])
            text = text[cut + 1:]
    return [*parts, text]


def _utf16_len(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


def _result(response: httpx.Response) -> Any:
    try:
        reply = response.json()
    except ValueError:
        raise TelegramError(f"Telegram answered with HTTP {response.status_code} and no JSON") from None
    if not reply.get("ok"):
        raise TelegramError(f"Telegram refused the request: {reply.get('description', response.status_code)}")
    return reply["result"]
