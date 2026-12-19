"""Shared OAuth 2.0 authentication for the JARVIS Google integrations.

Every API in this package reuses ONE Google Cloud OAuth client
(``secrets/credentials.json``, a Desktop-app client) but each has its own
scopes and its own cached token file (``secrets/tokens/<key>.json``). This
module centralises that so each API module only names its scope key.

Flow (identical to the source Automation Hub):
  * If a valid token exists for the key -> reuse it.
  * If it exists but is expired and has a refresh token -> refresh silently.
  * Otherwise -> open a browser for one-time consent (only if no token was
    copied in; the copied tokens make this unnecessary in the normal case).

The resulting Credentials are written back to the token file so a refreshed
token persists across runs.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

BASE_DIR = Path(__file__).resolve().parent
SECRETS_DIR = Path(os.environ.get("GOOGLE_SECRETS_DIR", BASE_DIR / "secrets"))
CREDENTIALS_PATH = Path(os.environ.get("GOOGLE_CREDENTIALS", SECRETS_DIR / "credentials.json"))
TOKENS_DIR = Path(os.environ.get("GOOGLE_TOKENS_DIR", SECRETS_DIR / "tokens"))

# Scope sets keyed by API. Copied verbatim from the source project's auth.py
# files so the pre-consented tokens (which list these exact scopes) validate.
SCOPES: Dict[str, List[str]] = {
    "gmail": [
        "https://www.googleapis.com/auth/gmail.modify",
        "https://www.googleapis.com/auth/gmail.settings.basic",
    ],
    "calendar": ["https://www.googleapis.com/auth/calendar"],
    "contacts": [
        "https://www.googleapis.com/auth/contacts",
        "https://www.googleapis.com/auth/contacts.readonly",
    ],
    "docs": ["https://www.googleapis.com/auth/documents"],
    "tasks": ["https://www.googleapis.com/auth/tasks"],
    "drive": [
        "https://www.googleapis.com/auth/drive.file",
        "https://www.googleapis.com/auth/spreadsheets",
    ],
    "youtube": [
        "https://www.googleapis.com/auth/youtube.readonly",
        "https://www.googleapis.com/auth/youtube.upload",
    ],
}


def _token_path(scope_key: str) -> Path:
    return TOKENS_DIR / f"{scope_key}.json"


def get_credentials(scope_key: str) -> Credentials:
    """Return valid, refreshed Credentials for the given API's scope set."""
    if scope_key not in SCOPES:
        raise KeyError(f"Unknown Google API scope key: {scope_key!r}")
    scopes = SCOPES[scope_key]
    token_path = _token_path(scope_key)

    creds: Credentials | None = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), scopes)

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
    else:
        if not CREDENTIALS_PATH.exists():
            raise FileNotFoundError(
                f"Missing {CREDENTIALS_PATH}. Place the Google Desktop-app OAuth "
                f"client secrets file there (see integrations/google/README)."
            )
        flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), scopes)
        creds = flow.run_local_server(port=0)

    # Persist (writes refreshed tokens back so the next run is silent).
    TOKENS_DIR.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds


def get_service(scope_key: str, api: str, version: str = "v1"):
    """Build an authenticated Google API service object for `scope_key`."""
    return build(api, version, credentials=get_credentials(scope_key), cache_discovery=False)