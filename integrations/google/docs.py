"""Google Docs API integration for JARVIS: create, read, append text.

Ported from the Automation Hub's ``auto/docs/docs_client.py``.
"""

from __future__ import annotations

from googleapiclient.errors import HttpError

from .auth import get_service


def _docs():
    return get_service("docs", "docs", "v1")


def create_doc(title: str) -> dict:
    return _docs().documents().create(body={"title": title}).execute()


def get_doc(document_id: str) -> dict:
    return _docs().documents().get(documentId=document_id).execute()


def read_text(document_id: str) -> str:
    """Return the plain text of the document."""
    doc = get_doc(document_id)
    chunks: list = []
    for element in doc.get("body", {}).get("content", []):
        para = element.get("paragraph")
        if not para:
            continue
        for run in para.get("elements", []):
            text_run = run.get("textRun")
            if text_run and text_run.get("content"):
                chunks.append(text_run["content"])
    return "".join(chunks)


def append_text(document_id: str, text: str) -> dict:
    """Append plain text at the end of the document."""
    service = _docs()
    doc = get_doc(document_id)
    end_index = doc.get("body", {}).get("content", [{}])[-1].get("endIndex", 1)
    requests = [
        {"insertText": {"location": {"index": max(1, end_index - 1)}, "text": text}}
    ]
    return service.documents().batchUpdate(documentId=document_id, body={"requests": requests}).execute()