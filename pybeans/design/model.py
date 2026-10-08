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

from .size_limits import clamp_size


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
    # Phase 13 Unit 2: None means "use layout_engine.py's module
    # default" (DEFAULT_SPACING/DEFAULT_MARGIN) -- resolved via
    # layout_engine.resolve_spacing()/resolve_margin(), shared by both
    # apply_layout() and codegen so the two can never disagree.
    layout_spacing: int | None = None
    layout_margin: int | None = None
    # Phase 13 Unit 3: flexbox-style alignment for "vertical"/"horizontal"
    # containers. layout_align is the cross axis ("stretch" | "start" |
    # "center" | "end"), layout_justify the main axis ("start" |
    # "center" | "end" | "space_between"). None means the default
    # (stretch / start), resolved via layout_engine.resolve_align()/
    # resolve_justify() -- shared by apply_layout() and codegen.
    layout_align: str | None = None
    layout_justify: str | None = None
    # Phase 13 Unit 4: optional per-widget size limits, None = no limit.
    # Always read through size_limits.resolve_limits()/clamp_size() --
    # shared by resize_widget(), apply_layout() and codegen so every
    # consumer resolves a missing/corrupt value identically.
    min_width: float | None = None
    max_width: float | None = None
    min_height: float | None = None
    max_height: float | None = None
    # Phase 10 Round 2: browser-only canvas lock (prevents drag/resize,
    # still selectable/toggleable). No desktop equivalent exists to
    # mirror -- this is a new concept, not a port.
    locked: bool = False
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
            "layout_spacing": self.layout_spacing,
            "layout_margin": self.layout_margin,
            "layout_align": self.layout_align,
            "layout_justify": self.layout_justify,
            "min_width": self.min_width,
            "max_width": self.max_width,
            "min_height": self.min_height,
            "max_height": self.max_height,
            "locked": self.locked,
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
            layout_spacing=payload.get("layout_spacing"),
            layout_margin=payload.get("layout_margin"),
            layout_align=payload.get("layout_align"),
            layout_justify=payload.get("layout_justify"),
            min_width=payload.get("min_width"),
            max_width=payload.get("max_width"),
            min_height=payload.get("min_height"),
            max_height=payload.get("max_height"),
            locked=payload.get("locked", False),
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
        """Phase 10 Round 2 found a real pre-existing bug here: the old
        body did `del self._index[child.node_id]` right after
        `self._remove_subtree(child)` -- but that recursive call's own
        base case already pops `child`'s entry (via
        `self._index.pop(node.node_id, None)` below), so the explicit
        `del` right after it always raised KeyError. Never caught
        before because every existing caller only ever removed leaf
        widgets (no children -> the loop body, and so this bug, never
        ran); Round 2's own multi-select delete/group work is what
        first exercised removing a container that still has a child."""
        for child in list(node.children):
            self._remove_subtree(child)
        self._index.pop(node.node_id, None)
        self._parent_index.pop(node.node_id, None)

    def move_widget(self, node_id: str, new_x: float, new_y: float) -> None:
        node = self.find(node_id)
        node.x, node.y = new_x, new_y

    def resize_widget(self, node_id: str, new_width: float, new_height: float) -> None:
        node = self.find(node_id)
        MIN_SIZE = 8.0
        # Phase 13 Unit 4: the node's own min/max limits are applied
        # after the 8px backstop floor (and win over it, so a max below
        # 8 is honored rather than silently ignored).
        node.width, node.height = clamp_size(node, max(MIN_SIZE, new_width), max(MIN_SIZE, new_height))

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

    def set_locked(self, node_id: str, locked: bool) -> None:
        self.find(node_id).locked = locked

    def set_visible(self, node_id: str, visible: bool) -> None:
        self.find(node_id).visible = visible

    def duplicate_widget(self, node_id: str, offset: float = 20.0) -> WidgetNode:
        """FR-009: widgets shall be copied/pasted. Deep-copies the subtree."""
        source = self.find(node_id)
        parent_id = self._parent_index.get(node_id, "root")
        return self.insert_clone(source.to_dict(), parent_id, offset)

    def insert_clone(self, payload: dict[str, Any], parent_id: str, offset: float = 20.0) -> WidgetNode:
        """Deep-clones `payload` (a WidgetNode.to_dict()-shaped subtree --
        either a live node's, or a stored clipboard snapshot from
        ProjectSession's copy/paste) into `parent_id` with fresh ids and
        object names. The shared machinery behind duplicate_widget() and
        the server's paste_clipboard(), which needs to clone from a
        *stored* payload rather than a live node lookup since the
        original may have been cut (deleted) or belong to a different
        page by the time paste happens."""
        clone = self._instantiate_clone(payload, offset)
        parent = self.find(parent_id)
        parent.children.append(clone)
        self._register_subtree(clone, parent_id)
        return clone

    def group_widgets(self, node_ids: list[str], widget_type: str = "QFrame") -> WidgetNode:
        """Phase 10 Round 2: wraps the given widgets in a new container,
        preserving both their relative layout (via reparent_widget's
        existing absolute-position-preserving coordinate transform) and
        their z-order relative to untouched siblings.

        Callers (ProjectSession.group_widgets) are responsible for
        validating len(node_ids) >= 2 and that every id shares the same
        current parent -- those are request-shape/business-rule checks,
        not tree-structure ones, so they belong at the session boundary,
        not here.
        """
        nodes = [self.find(nid) for nid in node_ids]
        parent_id = self._parent_index.get(node_ids[0], "root")
        parent = self.find(parent_id)

        # Where the group should land among parent.children once the
        # selected members leave it: the position the *topmost*
        # (highest z, i.e. last-in-array) selected member held among
        # the untouched siblings, not wherever add_widget happens to
        # append the group -- otherwise the group always ends up
        # painted over every sibling, even ones that used to sit above
        # part of the selection.
        original_order = [c.node_id for c in parent.children]
        selected_set = set(node_ids)
        topmost_index = max(original_order.index(nid) for nid in node_ids)
        insertion_index = sum(
            1 for i, nid in enumerate(original_order)
            if i <= topmost_index and nid not in selected_set
        )

        min_x = min(n.x for n in nodes)
        min_y = min(n.y for n in nodes)
        max_x = max(n.x + n.width for n in nodes)
        max_y = max(n.y + n.height for n in nodes)

        group = self.add_widget(
            widget_type, x=min_x, y=min_y, width=max_x - min_x, height=max_y - min_y,
            parent_id=parent_id, properties={"is_group": True},
        )
        for node in nodes:
            self.reparent_widget(node.node_id, group.node_id)

        # add_widget appended `group` last; move it to where the
        # topmost grouped member used to sit relative to what's left.
        parent.children = [c for c in parent.children if c.node_id != group.node_id]
        parent.children.insert(min(insertion_index, len(parent.children)), group)
        return group

    def ungroup_widget(self, node_id: str) -> None:
        """Phase 10 Round 2: dissolves a container, restoring its
        children to the container's own former parent at the
        container's own former slot (not appended at the end), so
        ungrouping restores z-order instead of dumping everything on
        top. Generic over any container with children -- callers
        (ProjectSession.ungroup_widget) restrict *which* nodes this is
        reachable on (only ones tagged properties["is_group"], so a
        hand-nested QFrame/QGroupBox the user built on purpose is never
        silently dissolved).
        """
        node = self.find(node_id)
        parent_id = self._parent_index.get(node_id, "root")
        parent = self.find(parent_id)
        insertion_index = next(i for i, c in enumerate(parent.children) if c.node_id == node_id)
        children = list(node.children)
        for child in children:
            self.reparent_widget(child.node_id, parent_id, index=insertion_index)
            insertion_index += 1
        self.remove_widget(node_id)

    def _instantiate_clone(self, payload: dict[str, Any], offset: float) -> WidgetNode:
        """Phase 10 Round 2 found another real pre-existing bug here:
        the recursive call below builds a list of WidgetNode *objects*
        (its own return value), but WidgetNode.from_dict() -- called on
        the assembled payload at the end -- expects payload["children"]
        to be plain dicts (it does cls.from_dict(c) per entry, which
        subscripts c). Never caught before because every existing
        caller only ever cloned a leaf widget (no children -> the
        recursive branch never ran); Round 2's own duplicate/paste of a
        container that actually has children is what first exercised
        this path. Fixed by converting each recursive clone back to a
        dict via .to_dict() before it's embedded in the parent payload."""
        payload = dict(payload)
        payload["node_id"] = new_node_id()
        payload["x"] = payload["x"] + offset
        payload["y"] = payload["y"] + offset
        payload["object_name"] = self._unique_object_name(payload["widget_type"])
        payload["children"] = [
            self._instantiate_clone(c, offset=0.0).to_dict() for c in payload.get("children", [])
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
