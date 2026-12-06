"""A local stand-in for Telegram's Bot API, for testing the real Telegram transport offline.

It holds pending updates the way Telegram does: `getUpdates` returns those at or after its `offset`, and asking
with a higher offset confirms (forgets) the earlier ones. A file a user sent is downloaded the way Telegram's are:
`getFile` gives its path, and a GET of `/file/bot<token>/<path>` gives its content. Every other method call is
recorded.
"""

from __future__ import annotations

import email.parser
import email.policy
import itertools
import json
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

TOKEN = "123:test-token"


@dataclass(frozen=True)
class Call:
    method: str
    params: dict[str, Any]
    files: dict[str, bytes]
    filenames: dict[str, str]


class FakeBotApi:
    def __init__(self) -> None:
        self._pending: list[dict[str, Any]] = []
        self.calls: list[Call] = []
        self.offsets: list[int | None] = []
        self._update_ids = itertools.count(500)
        self._message_ids = itertools.count(1)
        self._files: dict[str, bytes] = {}  # By file path.
        self.reject_photos = False
        self.reject_answers = False
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                content = fake._files.get(self.path.removeprefix(f"/file/bot{TOKEN}/"))
                if content is None:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def do_POST(self) -> None:
                prefix = f"/bot{TOKEN}/"
                if not self.path.startswith(prefix):
                    self.send_error(404)
                    return
                method = self.path.removeprefix(prefix)
                body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
                params, files, filenames = _parse(self.headers.get("Content-Type", ""), body)
                status, reply = fake._handle(method, params, files, filenames)
                payload = json.dumps(reply).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()

    @property
    def base_url(self) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host!s}:{port}"

    # ---- what users do

    def user_sends(self, user_id: int, text: str) -> None:
        self._pending.append({"update_id": next(self._update_ids), "message": {
            "message_id": next(self._message_ids), "from": {"id": user_id, "is_bot": False},
            "chat": {"id": user_id, "type": "private"}, "text": text}})

    def user_sends_file(self, user_id: int, name: str, content: bytes, *, too_big: bool = False) -> None:
        """A document, as Telegram delivers a file sent from its desktop app. A file `too_big` for a bot to
        download is refused by `getFile`, as Telegram refuses one over 20 MB."""
        file_id = f"file-{next(self._message_ids)}"
        if not too_big:
            self._files[f"documents/{file_id}"] = content
        self._pending.append({"update_id": next(self._update_ids), "message": {
            "message_id": next(self._message_ids), "from": {"id": user_id, "is_bot": False},
            "chat": {"id": user_id, "type": "private"},
            "document": {"file_id": file_id, "file_unique_id": f"u-{file_id}", "file_name": name,
                         "file_size": len(content)}}})

    def channel_posts(self, text: str) -> None:
        """A message with no `from`, as when an anonymous group admin or a channel writes."""
        self._pending.append({"update_id": next(self._update_ids), "message": {
            "message_id": next(self._message_ids), "sender_chat": {"id": -100, "type": "channel"},
            "chat": {"id": -100, "type": "channel"}, "text": text}})

    def user_taps(self, user_id: int, data: str) -> None:
        self._pending.append({"update_id": next(self._update_ids), "callback_query": {
            "id": f"cb-{next(self._message_ids)}", "from": {"id": user_id, "is_bot": False}, "data": data}})

    def calls_to(self, method: str) -> list[Call]:
        return [c for c in self.calls if c.method == method]

    # ---- the API

    def _handle(self, method: str, params: dict[str, Any], files: dict[str, bytes],
                filenames: dict[str, str]) -> tuple[int, dict[str, Any]]:
        if method == "getUpdates":
            offset = params.get("offset")
            self.offsets.append(offset)
            if offset is not None:
                self._pending = [u for u in self._pending if u["update_id"] >= offset]
            return 200, {"ok": True, "result": list(self._pending)}
        self.calls.append(Call(method, params, files, filenames))
        if method == "getFile":
            path = f"documents/{params['file_id']}"
            if path not in self._files:
                return 400, {"ok": False, "error_code": 400, "description": "Bad Request: file is too big"}
            return 200, {"ok": True, "result": {"file_id": params["file_id"], "file_path": path}}
        if method == "answerCallbackQuery" and self.reject_answers:
            return 400, {"ok": False, "error_code": 400, "description": "Bad Request: query is too old"}
        refused_album = method == "sendMediaGroup" and any(m["type"] == "photo" for m in params["media"])
        if (method == "sendPhoto" or refused_album) and self.reject_photos:
            return 400, {"ok": False, "error_code": 400, "description": "Bad Request: PHOTO_INVALID_DIMENSIONS"}
        return 200, {"ok": True, "result": {"message_id": next(self._message_ids)}}

    def close(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


def _parse(content_type: str, body: bytes) -> tuple[dict[str, Any], dict[str, bytes], dict[str, str]]:
    if content_type.startswith("application/json"):
        return json.loads(body or b"{}"), {}, {}
    if content_type.startswith("multipart/form-data"):
        message = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
            f"Content-Type: {content_type}\r\n\r\n".encode() + body)
        params: dict[str, Any] = {}
        files: dict[str, bytes] = {}
        filenames: dict[str, str] = {}
        for part in message.iter_parts():
            name = part.get_param("name", header="content-disposition")
            content = part.get_payload(decode=True)
            assert isinstance(name, str) and isinstance(content, bytes)
            if filename := part.get_filename():
                files[name] = content
                filenames[name] = filename
            else:
                value = content.decode()
                params[name] = json.loads(value) if name in ("reply_markup", "caption_entities", "media") else value
        return params, files, filenames
    return {}, {}, {}
