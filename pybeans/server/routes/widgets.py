"""Widget registry + design-tree mutation routes -- the registry
endpoint is what lets the React frontend render a toolbox/property
inspector generically (zero per-widget-type frontend code, see
docs/PROJECT_CONTEXT.md's Phase 9 entry); the mutation endpoints are
thin wrappers over ProjectSession, which wraps DesignDocument's own
methods 1:1 (same methods design_canvas.py calls on the desktop side)."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel

from ...design.widget_registry import WIDGET_REGISTRY

router = APIRouter()


class AddWidgetRequest(BaseModel):
    widget_type: str
    x: float
    y: float
    width: float
    height: float
    parent_id: str = "root"
    object_name: str | None = None
    properties: dict[str, Any] = {}


class MoveWidgetRequest(BaseModel):
    x: float
    y: float


class NudgeMove(BaseModel):
    node_id: str
    x: float
    y: float


class ResizeWidgetRequest(BaseModel):
    width: float
    height: float


class ReparentWidgetRequest(BaseModel):
    new_parent_id: str
    index: int | None = None


class RenameWidgetRequest(BaseModel):
    object_name: str


class SetPropertiesRequest(BaseModel):
    properties: dict[str, Any]


class SetLockedRequest(BaseModel):
    locked: bool


class SetVisibleRequest(BaseModel):
    visible: bool


class SetLayoutModeRequest(BaseModel):
    mode: str | None


class SetLayoutSpacingRequest(BaseModel):
    spacing: int | None


class SetLayoutMarginRequest(BaseModel):
    margin: int | None


class SetLayoutAlignRequest(BaseModel):
    align: str | None


class SetLayoutJustifyRequest(BaseModel):
    justify: str | None


class SetSizeLimitsRequest(BaseModel):
    """Phase 13 Unit 4: all four limits, null = no limit. Full replace --
    a missing key is null, not "leave unchanged" (see
    ProjectSession.set_size_limits for why this is one request)."""
    min_width: float | None = None
    max_width: float | None = None
    min_height: float | None = None
    max_height: float | None = None


def _session(request: Request):
    return request.app.state.session


@router.get("/registry")
def get_widget_registry() -> list[dict[str, Any]]:
    """The entire widget catalog as JSON -- WidgetTypeSpec/PropertySpec
    are frozen dataclasses, so asdict() recurses through the nested
    property_specs tuple automatically, no hand-written schema."""
    return [asdict(spec) for spec in WIDGET_REGISTRY.values()]


@router.get("/document")
def get_document(request: Request) -> dict[str, Any]:
    return _session(request).document.to_dict()


@router.post("")
def add_widget(body: AddWidgetRequest, request: Request) -> dict[str, Any]:
    node = _session(request).add_widget(
        body.widget_type, body.x, body.y, body.width, body.height,
        parent_id=body.parent_id, object_name=body.object_name, properties=body.properties,
    )
    return node.to_dict()


@router.delete("/{node_id}")
def remove_widget(node_id: str, request: Request) -> dict[str, bool]:
    _session(request).remove_widget(node_id)
    return {"ok": True}


@router.patch("/{node_id}/position")
def move_widget(node_id: str, body: MoveWidgetRequest, request: Request) -> dict[str, bool]:
    _session(request).move_widget(node_id, body.x, body.y)
    return {"ok": True}


@router.post("/nudge")
def nudge_widgets(body: list[NudgeMove], request: Request) -> dict[str, Any]:
    """Phase 10: batched multi-select keyboard nudge -- one undo commit
    for the whole list, not one per widget (see
    ProjectSession.nudge_widgets's own docstring for why this needed a
    dedicated endpoint rather than looping the single-widget one
    client-side)."""
    document = _session(request).nudge_widgets([(m.node_id, m.x, m.y) for m in body])
    return document.to_dict()


@router.patch("/{node_id}/size")
def resize_widget(node_id: str, body: ResizeWidgetRequest, request: Request) -> dict[str, bool]:
    _session(request).resize_widget(node_id, body.width, body.height)
    return {"ok": True}


@router.post("/{node_id}/reparent")
def reparent_widget(node_id: str, body: ReparentWidgetRequest, request: Request) -> dict[str, bool]:
    _session(request).reparent_widget(node_id, body.new_parent_id, body.index)
    return {"ok": True}


@router.patch("/{node_id}/name")
def rename_widget(node_id: str, body: RenameWidgetRequest, request: Request) -> dict[str, bool]:
    _session(request).set_object_name(node_id, body.object_name)
    return {"ok": True}


@router.post("/{node_id}/duplicate")
def duplicate_widget(node_id: str, request: Request) -> dict[str, Any]:
    node = _session(request).duplicate_widget(node_id)
    return node.to_dict()


@router.patch("/{node_id}/properties")
def set_properties(node_id: str, body: SetPropertiesRequest, request: Request) -> dict[str, Any]:
    node = _session(request).set_properties(node_id, body.properties)
    return node.to_dict()


@router.patch("/{node_id}/locked")
def set_locked(node_id: str, body: SetLockedRequest, request: Request) -> dict[str, Any]:
    node = _session(request).set_locked(node_id, body.locked)
    return node.to_dict()


@router.patch("/{node_id}/visible")
def set_visible(node_id: str, body: SetVisibleRequest, request: Request) -> dict[str, Any]:
    node = _session(request).set_visible(node_id, body.visible)
    return node.to_dict()


@router.patch("/{node_id}/layout-mode")
def set_layout_mode(node_id: str, body: SetLayoutModeRequest, request: Request) -> dict[str, Any]:
    """Phase 13 Unit 1 (FR-010, previously desktop-only)."""
    node = _session(request).set_layout_mode(node_id, body.mode)
    return node.to_dict()


@router.patch("/{node_id}/layout-spacing")
def set_layout_spacing(node_id: str, body: SetLayoutSpacingRequest, request: Request) -> dict[str, Any]:
    """Phase 13 Unit 2."""
    node = _session(request).set_layout_spacing(node_id, body.spacing)
    return node.to_dict()


@router.patch("/{node_id}/layout-margin")
def set_layout_margin(node_id: str, body: SetLayoutMarginRequest, request: Request) -> dict[str, Any]:
    """Phase 13 Unit 2."""
    node = _session(request).set_layout_margin(node_id, body.margin)
    return node.to_dict()


@router.patch("/{node_id}/layout-align")
def set_layout_align(node_id: str, body: SetLayoutAlignRequest, request: Request) -> dict[str, Any]:
    """Phase 13 Unit 3."""
    node = _session(request).set_layout_align(node_id, body.align)
    return node.to_dict()


@router.patch("/{node_id}/layout-justify")
def set_layout_justify(node_id: str, body: SetLayoutJustifyRequest, request: Request) -> dict[str, Any]:
    """Phase 13 Unit 3."""
    node = _session(request).set_layout_justify(node_id, body.justify)
    return node.to_dict()


@router.patch("/{node_id}/size-limits")
def set_size_limits(node_id: str, body: SetSizeLimitsRequest, request: Request) -> dict[str, Any]:
    """Phase 13 Unit 4."""
    node = _session(request).set_size_limits(
        node_id, body.min_width, body.max_width, body.min_height, body.max_height,
    )
    return node.to_dict()


# ----------------------------------------------------------------------
# Phase 10 Round 2: multi-select copy/cut/paste/duplicate/delete/group.
# Bare `list[str]` request bodies (no wrapper object) for the batch
# endpoints -- same convention /nudge above already established.
# ----------------------------------------------------------------------
@router.post("/copy")
def copy_widgets(body: list[str], request: Request) -> dict[str, bool]:
    _session(request).copy_widgets(body)
    return {"ok": True}


@router.post("/cut")
def cut_widgets(body: list[str], request: Request) -> dict[str, Any]:
    document = _session(request).cut_widgets(body)
    return document.to_dict()


@router.post("/paste")
def paste_clipboard(request: Request) -> dict[str, Any]:
    document, new_node_ids = _session(request).paste_clipboard()
    return {"document": document.to_dict(), "new_node_ids": new_node_ids}


@router.post("/duplicate")
def duplicate_widgets(body: list[str], request: Request) -> dict[str, Any]:
    document, new_node_ids = _session(request).duplicate_widgets(body)
    return {"document": document.to_dict(), "new_node_ids": new_node_ids}


@router.post("/remove-many")
def remove_widgets(body: list[str], request: Request) -> dict[str, Any]:
    document = _session(request).remove_widgets(body)
    return document.to_dict()


@router.post("/group")
def group_widgets(body: list[str], request: Request) -> dict[str, Any]:
    document, new_node_ids = _session(request).group_widgets(body)
    return {"document": document.to_dict(), "new_node_ids": new_node_ids}


@router.post("/{node_id}/ungroup")
def ungroup_widget(node_id: str, request: Request) -> dict[str, Any]:
    document, new_node_ids = _session(request).ungroup_widget(node_id)
    return {"document": document.to_dict(), "new_node_ids": new_node_ids}
