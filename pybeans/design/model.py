"""
WidgetNode tree + DesignDocument.

Implements the data side of:
  FR-007 Design Canvas        FR-010 Layout Management
  FR-008 Widget Placement     FR-011 Property Inspector (data, not UI)
  FR-009 Widget Manipulation  FR-012 Object Hierarchy (data, not UI)

This module has no PySide6 dependency by design (SRS 2.1: "the
architecture shall be designed to accommodate additional GUI
frameworks" -- keeping the design tree framework-agnostic is what
makes that plausible later).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, asdict
from typing import Any, Iterator


class DesignError(Exception):
    """Raised for structurally invalid operations on the design tree."""


@dataclass
class WidgetNode:
    """
    One widget instance on the canvas (or a container's child).

    `properties` holds widget-type-specific values (text, font, color,
    etc.) -- see widget_registry.py for each type's defaults/schema.
    Geometry (x/y/width/height) is factored out as first-class fields
    since virtually every operation (move, resize, layout, snap) needs
    it directly.
    """
    node_id: str
    widget_type: str
    object_name: str
    x: float
    y: float
    width: float
    height: float
    visible: bool = True
    layout_mode: str | None = None  # None | "horizontal" | "vertical" | "grid" | "form"
    properties: dict[str, Any] = field(default_factory=dict)
    children: list["WidgetNode"] = field(default_factory=list)
    # Phase 8 multi-page scope extension: set via the Property
    # Inspector's nav-target combo (widget types whose signals include
    # "clicked" only -- see widget_registry.py). None on every node from
    # before this field existed, which from_dict()'s .get() already
    # handles with no migration needed. codegen/python_generator.py's
    # _property_statements() is what turns this into a real
    # self._navigate(...) call in generated code.
    nav_target_page_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "widget_type": self.widget_type,
            "object_name": self.object_name,
            "x": self.x, "y": self.y, "width": self.width, "height": self.height,
            "visible": self.visible,
            "layout_mode": self.layout_mode,
            "properties": dict(self.properties),
            "children": [c.to_dict() for c in self.children],
            "nav_target_page_id": self.nav_target_page_id,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "WidgetNode":
        node = cls(
            node_id=payload["node_id"],
            widget_type=payload["widget_type"],
            object_name=payload["object_name"],
            x=payload["x"], y=payload["y"],
            width=payload["width"], height=payload["height"],
            visible=payload.get("visible", True),
            layout_mode=payload.get("layout_mode"),
            properties=dict(payload.get("properties", {})),
            nav_target_page_id=payload.get("nav_target_page_id"),
        )
        node.children = [cls.from_dict(c) for c in payload.get("children", [])]
        return node

    def rect(self) -> tuple[float, float, float, float]:
        return (self.x, self.y, self.width, self.height)


def new_node_id() -> str:
    return uuid.uuid4().hex[:12]


class DesignDocument:
    """
    Owns the widget tree for one project's form. `root` is a synthetic
    container representing the main window/form surface itself (never
    shown in the Object Hierarchy as an editable widget, but everything
    else nests under it, which keeps container-vs-toplevel a single
    uniform case instead of two).
    """

    ROOT_TYPE = "Form"

    def __init__(self, form_width: int = 800, form_height: int = 600) -> None:
        self.root = WidgetNode(
            node_id="root", widget_type=self.ROOT_TYPE, object_name="MainWindow",
            x=0, y=0, width=form_width, height=form_height,
        )
        self._index: dict[str, WidgetNode] = {"root": self.root}
        self._parent_index: dict[str, str] = {}  # node_id -> parent_id

    # ---- lookup -----------------------------------------------------
    def find(self, node_id: str) -> WidgetNode:
        try:
            return self._index[node_id]
        except KeyError as exc:
            raise DesignError(f"No widget with id '{node_id}'.") from exc

    def parent_of(self, node_id: str) -> WidgetNode | None:
        parent_id = self._parent_index.get(node_id)
        return self._index.get(parent_id) if parent_id else None

    def all_nodes(self) -> Iterator[WidgetNode]:
        """Depth-first, excluding root."""
        def _walk(node: WidgetNode) -> Iterator[WidgetNode]:
            for child in node.children:
                yield child
                yield from _walk(child)
        yield from _walk(self.root)

    def object_names(self) -> set[str]:
        return {n.object_name for n in self.all_nodes()}

    # ---- mutation -----------------------------------------------------
    def add_widget(
        self, widget_type: str, x: float, y: float, width: float, height: float,
        parent_id: str = "root", object_name: str | None = None,
        properties: dict[str, Any] | None = None,
    ) -> WidgetNode:
        parent = self.find(parent_id)
        node_id = new_node_id()
        object_name = object_name or self._unique_object_name(widget_type)
        node = WidgetNode(
            node_id=node_id, widget_type=widget_type, object_name=object_name,
            x=x, y=y, width=width, height=height, properties=dict(properties or {}),
        )
        parent.children.append(node)
        self._index[node_id] = node
        self._parent_index[node_id] = parent_id
        return node

    def remove_widget(self, node_id: str) -> None:
        if node_id == "root":
            raise DesignError("Cannot remove the root form.")
        parent = self.parent_of(node_id)
        if parent is None:
            raise DesignError(f"No widget with id '{node_id}'.")
        node = self.find(node_id)
        self._remove_subtree(node)
        parent.children = [c for c in parent.children if c.node_id != node_id]

    def _remove_subtree(self, node: WidgetNode) -> None:
        for child in list(node.children):
            self._remove_subtree(child)
            del self._index[child.node_id]
            del self._parent_index[child.node_id]
        self._index.pop(node.node_id, None)
        self._parent_index.pop(node.node_id, None)

    def move_widget(self, node_id: str, new_x: float, new_y: float) -> None:
        node = self.find(node_id)
        node.x, node.y = new_x, new_y

    def resize_widget(self, node_id: str, new_width: float, new_height: float) -> None:
        node = self.find(node_id)
        MIN_SIZE = 8.0
        node.width = max(MIN_SIZE, new_width)
        node.height = max(MIN_SIZE, new_height)

    def reparent_widget(self, node_id: str, new_parent_id: str, index: int | None = None) -> None:
        """FR-012: widgets shall be reordered within the hierarchy (and may move between containers)."""
        if node_id == "root":
            raise DesignError("Cannot reparent the root form.")
        if node_id == new_parent_id or self._is_descendant(new_parent_id, node_id):
            raise DesignError("Cannot make a widget a child of itself or its own descendant.")

        old_parent_id = self._parent_index.get(node_id)
        old_parent = self.parent_of(node_id)
        node = self.find(node_id)
        new_parent = self.find(new_parent_id)

        if old_parent_id != new_parent_id:
            old_ox, old_oy = self.absolute_position(old_parent_id) if old_parent_id else (0.0, 0.0)
            new_ox, new_oy = self.absolute_position(new_parent_id)
            node.x = old_ox + node.x - new_ox
            node.y = old_oy + node.y - new_oy

        if old_parent is not None:
            old_parent.children = [c for c in old_parent.children if c.node_id != node_id]
        if index is None or index >= len(new_parent.children):
            new_parent.children.append(node)
        else:
            new_parent.children.insert(max(0, index), node)
        self._parent_index[node_id] = new_parent_id

    def absolute_position(self, node_id: str) -> tuple[float, float]:
        """FR-012: a container's position in root-relative ("scene") coordinates,
        found by summing x/y up the parent chain -- needed since geometry is
        parent-relative and containers can nest arbitrarily deep."""
        if node_id == "root":
            return 0.0, 0.0
        node = self.find(node_id)
        parent_id = self._parent_index.get(node_id)
        parent_x, parent_y = self.absolute_position(parent_id) if parent_id else (0.0, 0.0)
        return parent_x + node.x, parent_y + node.y

    def _is_descendant(self, candidate_id: str, ancestor_id: str) -> bool:
        node = self._index.get(candidate_id)
        if node is None:
            return False
        for child in self.find(ancestor_id).children:
            if child.node_id == candidate_id:
                return True
            if self._is_descendant(candidate_id, child.node_id):
                return True
        return False

    def set_object_name(self, node_id: str, new_name: str) -> None:
        if not new_name or not new_name.strip():
            raise DesignError("Object name cannot be empty.")
        new_name = new_name.strip()
        others = self.object_names() - {self.find(node_id).object_name}
        if new_name in others:
            raise DesignError(f"Object name '{new_name}' is already in use.")
        self.find(node_id).object_name = new_name

    def duplicate_widget(self, node_id: str, offset: float = 20.0) -> WidgetNode:
        """FR-009: widgets shall be copied/pasted. Deep-copies the subtree."""
        source = self.find(node_id)
        parent_id = self._parent_index.get(node_id, "root")
        clone_payload = source.to_dict()
        clone = self._instantiate_clone(clone_payload, offset)
        parent = self.find(parent_id)
        parent.children.append(clone)
        self._register_subtree(clone, parent_id)
        return clone

    def _instantiate_clone(self, payload: dict[str, Any], offset: float) -> WidgetNode:
        payload = dict(payload)
        payload["node_id"] = new_node_id()
        payload["x"] = payload["x"] + offset
        payload["y"] = payload["y"] + offset
        payload["object_name"] = self._unique_object_name(payload["widget_type"])
        payload["children"] = [
            self._instantiate_clone(c, offset=0.0) for c in payload.get("children", [])
        ]
        return WidgetNode.from_dict(payload)

    def _register_subtree(self, node: WidgetNode, parent_id: str | None = None) -> None:
        self._index[node.node_id] = node
        if parent_id:
            self._parent_index[node.node_id] = parent_id
        for child in node.children:
            self._register_subtree(child, node.node_id)

    def ensure_unique_object_name(self, proposed: str | None, widget_type: str) -> str:
        """
        Returns `proposed` unchanged if it's non-empty and not already in
        use; otherwise falls back to the same auto-generated-unique-name
        scheme add_widget uses when object_name=None.

        add_widget() itself only dedupes on that auto-generate path --
        an explicitly-passed object_name is used as-is even if it
        collides with an existing widget (two nodes silently sharing one
        name, one becoming unreachable via generated code's unconditional
        self.<name> assignment). Callers with an externally-suggested
        name (FR-013: AI-generated widgets) should run it through this
        first rather than passing it to add_widget directly.
        """
        proposed = (proposed or "").strip()
        if proposed and proposed not in self.object_names():
            return proposed
        return self._unique_object_name(widget_type)

    def _unique_object_name(self, widget_type: str) -> str:
        base = widget_type[1:] if widget_type.startswith("Q") else widget_type
        base = base[0].lower() + base[1:]
        existing = self.object_names()
        n = 1
        candidate = f"{base}{n}"
        while candidate in existing:
            n += 1
            candidate = f"{base}{n}"
        return candidate

    # ---- (de)serialisation --------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {"root": self.root.to_dict()}

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "DesignDocument":
        doc = cls.__new__(cls)
        doc.root = WidgetNode.from_dict(payload["root"])
        doc._index = {}
        doc._parent_index = {}
        doc._register_subtree(doc.root)
        return doc
