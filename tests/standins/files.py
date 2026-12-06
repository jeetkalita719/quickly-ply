"""In-memory file store: the test stand-in for the Google Drive folder."""

from __future__ import annotations

from quickly_ply.ports import StoredFile

_SHARE_PREFIX = "https://files.example/share/"


class InMemoryFileStore:
    def __init__(self) -> None:
        self._files: dict[str, tuple[str, bytes, str]] = {}
        self._shared: set[str] = set()
        self.unavailable = False  # While set, nothing can be put here, like Drive during an outage.

    def put(self, name: str, content: bytes, content_type: str) -> StoredFile:
        if self.unavailable:
            raise ConnectionError("the file store is unreachable")
        file_id = f"file-{len(self._files) + 1}"
        self._files[file_id] = (name, content, content_type)
        return StoredFile(file_id, f"memory://files/{file_id}/{name}")

    def get(self, file_id: str) -> bytes:
        return self._files[file_id][1]

    def share(self, file_id: str) -> str:
        assert file_id in self._files, f"there is no {file_id} to share"
        self._shared.add(file_id)
        return f"{_SHARE_PREFIX}{file_id}"

    def open_shared(self, link: str) -> bytes:
        """What anyone opening the link gets: the file, if the link is one this store shared."""
        file_id = link.removeprefix(_SHARE_PREFIX)
        assert link.startswith(_SHARE_PREFIX) and file_id in self._shared, f"{link!r} isn't a share link to a file"
        return self.get(file_id)

    def stored(self) -> list[tuple[str, bytes]]:
        """Every file put here, as its name and content, oldest first."""
        return [(name, content) for name, content, _ in self._files.values()]
