"""Server-backed directory browsing for the browser app's "Browse..."
picker. The browser's own File System Access API deliberately never
exposes a real OS path string to JS, so a native picker can't hand the
FastAPI backend (same machine, single local user, 127.0.0.1-only, no
auth) a path it can use -- this endpoint lists directories instead,
and the frontend re-queries it as the user navigates."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Request

from ...core.constants import PROJECT_FILE_NAME

router = APIRouter()


def _session(request: Request):
    return request.app.state.session


@router.get("/browse")
def browse(request: Request, path: str | None = None) -> dict[str, Any]:
    current = Path(path).expanduser() if path else None
    if current is None or not current.is_dir():
        default_location = _session(request).get_default_location()
        current = Path(default_location) if default_location else Path.home()
    if not current.is_dir():
        current = Path.home()
    current = current.resolve()

    parent = current.parent
    parent_path = str(parent) if parent != current else None

    directories: list[dict[str, Any]] = []
    try:
        entries = sorted(current.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        entries = []
    for entry in entries:
        try:
            if not entry.is_dir():
                continue
            is_project = (entry / PROJECT_FILE_NAME).is_file()
        except OSError:
            continue
        directories.append({"name": entry.name, "path": str(entry), "is_project": is_project})

    return {"current_path": str(current), "parent_path": parent_path, "directories": directories}
