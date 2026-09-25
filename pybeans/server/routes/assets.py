"""Project asset upload/list/serve -- lets the browser's image widget
actually put a file into <project>/resources/ and render it, which
ProjectManager.add_asset/list_assets (core/project.py, FR-006) have
never had any UI wiring for, on either the desktop or browser app,
until now."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse

from ..session import SessionError

router = APIRouter()


def _session(request: Request):
    return request.app.state.session


@router.post("/assets")
async def upload_asset(request: Request, file: UploadFile = File(...)) -> dict[str, str]:
    data = await file.read()
    relative_path = _session(request).add_asset(file.filename, data)
    return {"path": relative_path}


@router.get("/assets")
def list_assets(request: Request) -> list[str]:
    return _session(request).list_assets()


@router.get("/assets/{path:path}")
def get_asset(path: str, request: Request) -> FileResponse:
    # A missing/escaping path reads as "not found", not the generic
    # 400 SessionError normally maps to (app.py's _session_error_handler) --
    # and resolving+checking here, not just handing FileResponse an
    # unchecked path, avoids it raising a bare RuntimeError at send
    # time instead of a clean 404.
    try:
        candidate = _session(request).resolve_asset_path(path)
    except SessionError as exc:
        raise HTTPException(404, str(exc)) from exc
    return FileResponse(candidate)
