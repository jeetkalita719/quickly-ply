"""In-memory file store: the test stand-in for the Google Drive folder."""

from __future__ import annotations

from quickly_ply.ports import StoredFile


class InMemoryFileStore:
    def __init__(self) -> None:
        self._files: dict[str, tuple[str, bytes, str]] = {}

    def put(self, name: str, content: bytes, content_type: str) -> StoredFile:
        file_id = f"file-{len(self._files) + 1}"
        self._files[file_id] = (name, content, content_type)
        return StoredFile(file_id, f"memory://files/{file_id}/{name}")

    def get(self, file_id: str) -> bytes:
        return self._files[file_id][1]
