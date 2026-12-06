"""Google Drive: a file uploaded to the real folder reads back, stays private, and opens for anyone once shared."""

from __future__ import annotations

import uuid
from collections.abc import Iterator

import httpx
import pytest

from quickly_ply.adapters.drive import DriveFileStore
from quickly_ply.ports import StoredFile
from tests.smoke.conftest import require

pytestmark = pytest.mark.smoke

CONTENT = f"quickly-ply smoke test {uuid.uuid4()}".encode()


@pytest.fixture
def drive() -> DriveFileStore:
    env = require("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET", "GOOGLE_REFRESH_TOKEN", "GOOGLE_DRIVE_FOLDER_ID")
    return DriveFileStore(client_id=env["GOOGLE_CLIENT_ID"], client_secret=env["GOOGLE_CLIENT_SECRET"],
                          refresh_token=env["GOOGLE_REFRESH_TOKEN"], folder_id=env["GOOGLE_DRIVE_FOLDER_ID"])


@pytest.fixture
def stored(drive: DriveFileStore) -> Iterator[StoredFile]:
    stored = drive.put("quickly-ply-smoke-test.txt", CONTENT, "text/plain")
    yield stored
    drive.delete(stored.id)


def _opens_without_signing_in(link: str) -> bool:
    # A private file's link sends a stranger to Google's sign-in page instead of showing it.
    with httpx.Client(timeout=30.0) as stranger:
        return stranger.get(link, follow_redirects=False).status_code == 200


def test_a_file_put_in_the_drive_folder_reads_back_and_its_share_link_opens_for_anyone(
    drive: DriveFileStore, stored: StoredFile
) -> None:
    assert drive.get(stored.id) == CONTENT

    link = drive.share(stored.id)

    assert link.startswith("https://drive.google.com/")
    assert _opens_without_signing_in(link)


def test_a_file_put_in_the_drive_folder_is_private_until_shared(stored: StoredFile) -> None:
    assert not _opens_without_signing_in(stored.url)
