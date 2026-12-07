"""Files kept in a dedicated Google Drive folder, through the Drive REST API.

The bot acts as the user, with a refresh token from a one-time Google sign-in. It asks only for the `drive.file`
scope, so it can see and change only the files and folder it created itself, never the rest of the user's Drive.
Files stay private until shared, and only a Tailored Resume a form takes as a link is ever shared.

The one-time sign-in, which also creates the folder:

    uv run --env-file .env python -m quickly_ply.adapters.drive
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import sys
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from quickly_ply.ports import StoredFile

SCOPE = "https://www.googleapis.com/auth/drive.file"
FOLDER_NAME = "quickly-ply"

_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_URL = "https://oauth2.googleapis.com/token"
_FILES = "https://www.googleapis.com/drive/v3/files"
_UPLOAD = "https://www.googleapis.com/upload/drive/v3/files"
_TIMEOUT = httpx.Timeout(30.0)
# An access token is refreshed this long before Google says it expires, so a request never carries a stale one.
_EXPIRY_MARGIN_SECONDS = 60


class DriveError(Exception):
    """Drive or Google sign-in refused a request."""


class DriveFileStore:
    def __init__(self, *, client_id: str, client_secret: str, refresh_token: str, folder_id: str) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._refresh_token = refresh_token
        self._folder_id = folder_id
        self._http = httpx.Client(timeout=_TIMEOUT)
        self._access_token = ""
        self._expires_at = 0.0

    def put(self, name: str, content: bytes, content_type: str) -> StoredFile:
        boundary = uuid.uuid4().hex
        metadata = json.dumps({"name": name, "parents": [self._folder_id]})
        body = b"".join([
            f"--{boundary}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{metadata}\r\n".encode(),
            f"--{boundary}\r\nContent-Type: {content_type}\r\n\r\n".encode(), content,
            f"\r\n--{boundary}--".encode(),
        ])
        uploaded = self._request("POST", _UPLOAD, params={"uploadType": "multipart", "fields": "id,webViewLink"},
                                 content=body, headers={"Content-Type": f"multipart/related; boundary={boundary}"})
        found = uploaded.json()
        return StoredFile(found["id"], found["webViewLink"])

    def get(self, file_id: str) -> bytes:
        return self._request("GET", f"{_FILES}/{file_id}", params={"alt": "media"}).content

    def share(self, file_id: str) -> str:
        self._request("POST", f"{_FILES}/{file_id}/permissions", json={"type": "anyone", "role": "reader"})
        link: str = self._request("GET", f"{_FILES}/{file_id}", params={"fields": "webViewLink"}).json()["webViewLink"]
        return link

    def delete(self, file_id: str) -> None:
        """Remove a file for good. Not part of the file store: the smoke test cleans up with it."""
        self._request("DELETE", f"{_FILES}/{file_id}")

    def _request(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        if time.monotonic() >= self._expires_at:
            token = _token_request(self._http, {
                "grant_type": "refresh_token", "refresh_token": self._refresh_token,
                "client_id": self._client_id, "client_secret": self._client_secret})
            self._access_token = token["access_token"]
            self._expires_at = time.monotonic() + token["expires_in"] - _EXPIRY_MARGIN_SECONDS
        headers = {**kwargs.pop("headers", {}), "Authorization": f"Bearer {self._access_token}"}
        response = self._http.request(method, url, headers=headers, **kwargs)
        if response.is_error:
            raise DriveError(f"Drive answered {method} {urlparse(url).path} with {response.status_code}: "
                             f"{_reason(response)}")
        return response


def _token_request(http: httpx.Client, form: dict[str, str]) -> dict[str, Any]:
    response = http.post(_TOKEN_URL, data=form)
    if response.is_error:
        raise DriveError(f"Google sign-in answered {response.status_code}: {_reason(response)}. If the refresh "
                         "token was revoked or expired, sign in again (see docs/deploy.md)")
    token: dict[str, Any] = response.json()
    return token


def _reason(response: httpx.Response) -> str:
    """Google's own explanation of an error response, or its start if it isn't the usual JSON."""
    try:
        error = response.json()["error"]
    except (ValueError, KeyError, TypeError):
        return response.text[:200]
    if isinstance(error, dict):
        return str(error.get("message", error))
    return f"{error}: {response.json().get('error_description', '')}".rstrip(": ")


# ---------------------------------------------------------------- one-time sign-in


def sign_in(client_id: str, client_secret: str, folder_id: str | None) -> tuple[str, str]:
    """Sign in to Google in the browser and return a refresh token and the Drive folder's ID, creating the folder
    unless `folder_id` names one this app already made."""
    verifier = secrets.token_urlsafe(64)
    state = secrets.token_urlsafe(16)
    received: dict[str, str] = {}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            query = {key: values[0] for key, values in parse_qs(urlparse(self.path).query).items()}
            if "code" not in query and "error" not in query:
                self.send_error(404)  # Such as the browser asking for a favicon.
                return
            received.update(query)
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write("Signed in. You can close this tab and go back to the terminal.".encode())

        def log_message(self, format: str, *args: Any) -> None:
            pass

    # Google's sign-in for desktop apps sends the browser back to any port on the loopback address.
    server = HTTPServer(("127.0.0.1", 0), Handler)
    redirect_uri = f"http://127.0.0.1:{server.server_address[1]}"
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    url = f"{_AUTH_URL}?" + urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"})
    print(f"Sign in to Google in your browser. If it doesn't open, visit:\n{url}\n")
    webbrowser.open(url)
    while not received:
        server.handle_request()
    server.server_close()
    if received.get("state") != state:
        raise DriveError("the sign-in reply didn't match this sign-in; run it again")
    if "error" in received:
        raise DriveError(f"Google sign-in was refused: {received['error']}")

    with httpx.Client(timeout=_TIMEOUT) as http:
        token = _token_request(http, {
            "grant_type": "authorization_code", "code": received["code"], "redirect_uri": redirect_uri,
            "client_id": client_id, "client_secret": client_secret, "code_verifier": verifier})
        if "refresh_token" not in token:
            raise DriveError("Google gave no refresh token; remove quickly-ply's access at "
                             "https://myaccount.google.com/permissions and sign in again")
        if folder_id is None:
            folder = http.post(_FILES, params={"fields": "id"},
                               headers={"Authorization": f"Bearer {token['access_token']}"},
                               json={"name": FOLDER_NAME, "mimeType": "application/vnd.google-apps.folder"})
            if folder.is_error:
                raise DriveError(f"Drive wouldn't create the folder: {folder.status_code}: {_reason(folder)}")
            folder_id = str(folder.json()["id"])
    return str(token["refresh_token"]), folder_id


def main() -> None:
    missing = [name for name in ("GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET") if not os.environ.get(name)]
    if missing:
        sys.exit(f"Set {', '.join(missing)} first (see docs/deploy.md).")
    try:
        refresh_token, folder_id = sign_in(os.environ["GOOGLE_CLIENT_ID"], os.environ["GOOGLE_CLIENT_SECRET"],
                                           os.environ.get("GOOGLE_DRIVE_FOLDER_ID") or None)
    except DriveError as e:
        sys.exit(f"Sign-in failed: {e}")
    print("Signed in. Add these to .env, and set them as Fly secrets (docs/deploy.md):\n")
    print(f"GOOGLE_REFRESH_TOKEN={refresh_token}")
    print(f"GOOGLE_DRIVE_FOLDER_ID={folder_id}")


if __name__ == "__main__":
    main()
