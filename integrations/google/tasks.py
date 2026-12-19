"""Google Tasks API integration for JARVIS: lists, tasks, complete/delete.

Ported from the Automation Hub's ``auto/tasks/tasks_client.py``.
"""

from __future__ import annotations

from typing import Optional

from googleapiclient.errors import HttpError

from .auth import get_service


def _tasks():
    return get_service("tasks", "tasks", "v1")


def list_tasklists() -> list:
    return _tasks().tasklists().list().execute().get("items", [])


def get_default_tasklist_id() -> str:
    lists = list_tasklists()
    if not lists:
        raise RuntimeError("No task lists found for this account.")
    return lists[0]["id"]


def list_tasks(tasklist_id: Optional[str] = None, show_completed: bool = False, max_results: int = 100) -> list:
    service = _tasks()
    tl = tasklist_id or get_default_tasklist_id()
    resp = (
        service.tasks()
        .list(tasklist=tl, showCompleted=show_completed, showHidden=show_completed, maxResults=max_results)
        .execute()
    )
    return resp.get("items", [])


def add_task(title: str, due: Optional[str] = None, notes: Optional[str] = None,
             tasklist_id: Optional[str] = None) -> dict:
    """Add a task. `due` is an RFC 3339 timestamp; Tasks keeps date only."""
    service = _tasks()
    tl = tasklist_id or get_default_tasklist_id()
    body: dict = {"title": title}
    if notes:
        body["notes"] = notes
    if due:
        body["due"] = due if "T" in due else f"{due}T00:00:00.000Z"
    return service.tasks().insert(tasklist=tl, body=body).execute()


def complete_task(task_id: str, tasklist_id: Optional[str] = None) -> dict:
    service = _tasks()
    tl = tasklist_id or get_default_tasklist_id()
    return service.tasks().patch(tasklist=tl, task=task_id, body={"status": "completed"}).execute()


def delete_task(task_id: str, tasklist_id: Optional[str] = None) -> None:
    service = _tasks()
    tl = tasklist_id or get_default_tasklist_id()
    service.tasks().delete(tasklist=tl, task=task_id).execute()