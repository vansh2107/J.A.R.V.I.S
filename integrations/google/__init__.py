"""Google API integrations for JARVIS.

Ports the Gmail / Calendar / Contacts / Docs / Drive+Sheets / Tasks / YouTube
automations from the standalone Automation Hub into a single package that
JARVIS can call. All OAuth material (the client secrets file and the
per-API tokens) lives under ``secrets/`` and is gitignored — never committed.

Typical use::

    from integrations.google import gmail
    gmail.list_unread()

Or via the facade for JARVIS-facing result formatting::

    from integrations.google.service import GoogleServices
"""

__all__ = ["gmail", "calendar_api", "contacts", "docs", "drive_sheets", "tasks", "youtube_api"]