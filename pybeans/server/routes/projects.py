"""Project lifecycle routes -- thin wrappers over ProjectSession, which
itself wraps core/project.py's ProjectManager 1:1 (same methods the
desktop MainWindow calls)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ...core.project import Project

router = APIRouter()


class CreateProjectRequest(BaseModel):
    name: str
    parent_directory: str
    description: str = ""
    author: str = ""


class OpenProjectRequest(BaseModel):
    path: str


class SetDefaultLocationRequest(BaseModel):
    path: str


def _session(request: Request):
    return request.app.state.session


def _project_summary(project: Project) -> dict[str, Any]:
    return {
        "project_id": project.project_id,
        "name": project.name,
        "root_path": str(project.root_path),
    }


@router.post("")
def create_project(body: CreateProjectRequest, request: Request) -> dict[str, Any]:
    project = _session(request).create_project(
        body.name, body.parent_directory, body.description, body.author,
    )
    return _project_summary(project)


@router.post("/open")
def open_project(body: OpenProjectRequest, request: Request) -> dict[str, Any]:
    project = _session(request).open_project(body.path)
    return _project_summary(project)


@router.post("/save")
def save_project(request: Request) -> dict[str, bool]:
    _session(request).save_project()
    return {"ok": True}


@router.post("/close")
def close_project(request: Request) -> dict[str, bool]:
    _session(request).close_project()
    return {"ok": True}


@router.get("")
def get_active_project(request: Request) -> dict[str, Any] | None:
    project = _session(request).project
    return _project_summary(project) if project is not None else None


@router.get("/recent")
def get_recent_projects(request: Request) -> list[dict[str, Any]]:
    return _session(request).list_recent_projects()


@router.get("/default-location")
def get_default_location(request: Request) -> dict[str, str | None]:
    return {"path": _session(request).get_default_location()}


@router.patch("/default-location")
def set_default_location(body: SetDefaultLocationRequest, request: Request) -> dict[str, bool]:
    _session(request).set_default_location(body.path)
    return {"ok": True}
