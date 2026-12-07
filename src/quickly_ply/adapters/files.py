"""Files kept in a folder on the machine's volume: the file store for a laptop, chosen with FILE_STORE=folder.

Nothing here is reachable from outside the machine, so a share link only opens on it. Deployed, the Google Drive
folder is used instead (`drive.py`).
"""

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

    def share(self, file_id: str) -> str:
        return (self._folder / Path(file_id).name).resolve().as_uri()
