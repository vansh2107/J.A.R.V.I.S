"""Google Drive + Sheets API integration for JARVIS.

Ported from the Automation Hub's ``auto/drive-sheets/drive_client.py`` and
``sheets_client.py``. Both share one OAuth token (drive + spreadsheets scopes).
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from googleapiclient.errors import HttpError
from googleapiclient.http import MediaFileUpload, MediaIoBaseDownload

from .auth import get_service


def _drive():
    return get_service("drive", "drive", "v3")


def _sheets():
    return get_service("drive", "sheets", "v4")


# ── Drive ──────────────────────────────────────────────────────────────────────

def find_file(name: str, exact: bool = True) -> list:
    """Return files matching `name` (case-insensitive contains unless `exact`)."""
    service = _drive()
    safe = name.replace("'", "\\'")
    q = f"name = '{safe}'" if exact else f"name contains '{safe}'"
    resp = (
        service.files()
        .list(q=q + " and trashed = false", fields="files(id, name, mimeType, webViewLink)", pageSize=20)
        .execute()
    )
    return resp.get("files", [])


def create_folder(name: str, parent_id: Optional[str] = None) -> dict:
    service = _drive()
    body = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
    if parent_id:
        body["parents"] = [parent_id]
    return service.files().create(body=body, fields="id, name, webViewLink").execute()


def upload_file(path: str, folder_id: Optional[str] = None, name: Optional[str] = None) -> dict:
    service = _drive()
    file_path = Path(path)
    if not file_path.is_file():
        raise FileNotFoundError(f"No such file: {path}")
    body = {"name": name or file_path.name}
    if folder_id:
        body["parents"] = [folder_id]
    media = MediaFileUpload(str(file_path), resumable=True)
    return service.files().create(body=body, media_body=media, fields="id, name, webViewLink").execute()


def download_file(file_id: str, dest: str) -> str:
    service = _drive()
    dest_path = Path(dest)
    request = service.files().get_media(fileId=file_id)
    with open(dest_path, "wb") as fh:
        downloader = MediaIoBaseDownload(fh, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
    return str(dest_path)


# ── Sheets ─────────────────────────────────────────────────────────────────────

def create_spreadsheet(title: str) -> dict:
    """Create a new spreadsheet. Returns {spreadsheetId, spreadsheetUrl}."""
    resp = _sheets().spreadsheets().create(body={"properties": {"title": title}}).execute()
    return {"spreadsheetId": resp.get("spreadsheetId"), "spreadsheetUrl": resp.get("spreadsheetUrl")}


def read_range(spreadsheet_id: str, range_a1: str) -> list:
    """Read a range, e.g. 'Sheet1!A1:D10'. Returns rows (possibly ragged)."""
    resp = _sheets().spreadsheets().values().get(spreadsheetId=spreadsheet_id, range=range_a1).execute()
    return resp.get("values", [])


def append_row(spreadsheet_id: str, range_a1: str, values: List) -> dict:
    """Append a single row (list of cell values) after the last row in `range_a1`."""
    body = {"values": [values]}
    return (
        _sheets()
        .spreadsheets()
        .values()
        .append(spreadsheetId=spreadsheet_id, range=range_a1, valueInputOption="USER_ENTERED", body=body)
        .execute()
    )


def update_range(spreadsheet_id: str, range_a1: str, values: List[List]) -> dict:
    """Overwrite a range with a 2D list of rows."""
    body = {"values": values}
    return (
        _sheets()
        .spreadsheets()
        .values()
        .update(spreadsheetId=spreadsheet_id, range=range_a1, valueInputOption="USER_ENTERED", body=body)
        .execute()
    )