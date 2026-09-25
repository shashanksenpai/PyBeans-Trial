"""Undo/redo routes -- thin wrappers over ProjectSession, which wraps a
per-page design/undo_stack.py UndoStack (same one MainWindow uses on
the desktop side, one instance per page)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request

router = APIRouter()


def _session(request: Request):
    return request.app.state.session


@router.get("")
def get_undo_state(request: Request) -> dict[str, bool]:
    stack = _session(request).undo_stack
    return {"can_undo": stack.can_undo, "can_redo": stack.can_redo}


@router.post("/undo")
def undo(request: Request) -> dict[str, Any] | None:
    document = _session(request).undo()
    return document.to_dict() if document is not None else None


@router.post("/redo")
def redo(request: Request) -> dict[str, Any] | None:
    document = _session(request).redo()
    return document.to_dict() if document is not None else None
