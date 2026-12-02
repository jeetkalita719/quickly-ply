"""Files kept in a folder on the machine's volume. The Google Drive folder replaces it in ticket 14."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from quickly_ply.ports import StoredFile


class FolderFileStore:
    def __init__(self, folder: Path) -> None:
        self._folder = folder
        folder.mkdir(parents=True, exist_ok=True)

    def put(self, name: str, content: bytes, content_type: str) -> StoredFile:
        file_id = f"{uuid.uuid4().hex}-{re.sub(r'[^A-Za-z0-9._-]', '_', name)}"
        path = self._folder / file_id
        path.write_bytes(content)
        return StoredFile(file_id, path.resolve().as_uri())

    def get(self, file_id: str) -> bytes:
        return (self._folder / Path(file_id).name).read_bytes()
