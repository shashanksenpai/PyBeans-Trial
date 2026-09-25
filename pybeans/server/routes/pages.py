"""Page lifecycle routes -- thin wrappers over ProjectSession, which
wraps core/pages.py's PageEntry/pages_from_data (same data Phase 8's
desktop Pages panel reads/writes)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter()


class AddPageRequest(BaseModel):
    name: str


class RenamePageRequest(BaseModel):
    name: str


def _session(request: Request):
    return request.app.state.session


@router.get("")
def list_pages(request: Request) -> dict[str, Any]:
    return _session(request).list_pages()


@router.post("")
def add_page(body: AddPageRequest, request: Request) -> dict[str, str]:
    page_id = _session(request).add_page(body.name)
    return {"page_id": page_id}


@router.post("/{page_id}/switch")
def switch_page(page_id: str, request: Request) -> dict[str, Any]:
    document = _session(request).switch_page(page_id)
    return document.to_dict()


@router.delete("/{page_id}")
def delete_page(page_id: str, request: Request) -> dict[str, bool]:
    _session(request).delete_page(page_id)
    return {"ok": True}


@router.patch("/{page_id}")
def rename_page(page_id: str, body: RenamePageRequest, request: Request) -> dict[str, bool]:
    _session(request).rename_page(page_id, body.name)
    return {"ok": True}


@router.post("/{page_id}/set-start")
def set_start_page(page_id: str, request: Request) -> dict[str, bool]:
    _session(request).set_start_page(page_id)
    return {"ok": True}
