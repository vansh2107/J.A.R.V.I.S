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

import logging
import os
from pathlib import Path
from typing import Dict, List

from google.auth.exceptions import RefreshError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

log = logging.getLogger("jarvis.google_auth")


class GoogleAuthError(RuntimeError):
    """Raised when a Google API token cannot be obtained or refreshed.

    Carries a user-actionable ``reason`` so the spoken reply and the dashboard
    can say WHAT is wrong (expired consent, missing credentials file, ...) and
    not just "couldn't reach Gmail".
    """

    def __init__(self, api: str, reason: str, needs_user_action: bool = True):
        self.api = api
        self.reason = reason
        self.needs_user_action = needs_user_action
        super().__init__(f"Google {api} authentication failed: {reason}")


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
    """Return valid, refreshed Credentials for the given API's scope set.

    Raises GoogleAuthError with a specific reason when the stored consent can
    no longer be used, instead of letting a raw RefreshError bubble up as a
    generic "couldn't reach" message.
    """
    if scope_key not in SCOPES:
        raise KeyError(f"Unknown Google API scope key: {scope_key!r}")
    scopes = SCOPES[scope_key]
    token_path = _token_path(scope_key)

    creds: Credentials | None = None
    if token_path.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(token_path), scopes)
        except (ValueError, OSError) as exc:
            log.warning("Google %s token file unreadable: %s", scope_key, exc)
            creds = None

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except RefreshError as exc:
            # invalid_grant = the refresh token was revoked or expired
            # (password change, long idle period, access removed, or the
            # OAuth client was deleted). Only a fresh consent fixes it.
            if not _interactive_allowed():
                raise GoogleAuthError(
                    scope_key,
                    "the saved Google permission has expired or was revoked; "
                    "run 'python -m integrations.google.auth --reauth "
                    f"{scope_key}' to sign in again",
                ) from exc
            log.info("Google %s consent is dead; starting a fresh sign-in.", scope_key)
            creds = _run_consent_flow(scopes)
    else:
        if not CREDENTIALS_PATH.exists():
            raise GoogleAuthError(
                scope_key,
                f"missing OAuth client file {CREDENTIALS_PATH.name} in the Google secrets folder",
            )
        creds = _run_consent_flow(scopes)

    # Persist (writes refreshed tokens back so the next run is silent).
    TOKENS_DIR.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds


def _interactive_allowed() -> bool:
    """Consent needs a browser and a human; never pop one up unasked from a
    background thread, a scheduled task, or a briefing. Opt in explicitly
    with GOOGLE_INTERACTIVE_AUTH=1 (or the --reauth CLI below)."""
    return os.environ.get("GOOGLE_INTERACTIVE_AUTH", "").strip().lower() in ("1", "true", "yes")


def _run_consent_flow(scopes: List[str]) -> Credentials:
    if not CREDENTIALS_PATH.exists():
        raise GoogleAuthError(
            "oauth",
            f"missing OAuth client file {CREDENTIALS_PATH.name} in the Google secrets folder",
        )
    flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), scopes)
    return flow.run_local_server(port=0)


def get_service(scope_key: str, api: str, version: str = "v1"):
    """Build an authenticated Google API service object for `scope_key`."""
    return build(api, version, credentials=get_credentials(scope_key), cache_discovery=False)


if __name__ == "__main__":
    # Manual re-authorization:
    #   python -m integrations.google.auth --reauth gmail
    #   python -m integrations.google.auth --reauth calendar
    # (or a comma-separated list, or --reauth all)
    import argparse

    parser = argparse.ArgumentParser(description="Re-authorize JARVIS Google API tokens.")
    parser.add_argument("--reauth", default="all",
                        help="API key(s) to re-authorize: gmail, calendar, ... or 'all'")
    args = parser.parse_args()

    keys = list(SCOPES) if args.reauth == "all" else [k.strip() for k in args.reauth.split(",") if k.strip()]
    logging.basicConfig(level=logging.INFO)
    for key in keys:
        if key not in SCOPES:
            print(f"Unknown API key: {key!r} (known: {', '.join(SCOPES)})")
            continue
        path = _token_path(key)
        if path.exists():
            path.unlink()
            print(f"Removed stale token for {key}.")
        creds = get_credentials(key)
        print(f"{key}: authorized ({len(creds.scopes or [])} scopes).")