"""
ProjectSession: the Phase 9 browser backend's non-UI counterpart to
MainWindow's project/page/undo lifecycle (pybeans/ui/main_window.py).

A parallel implementation, not a shared one -- the desktop app's own
wiring is never touched by this module. Holds exactly one active
project (single local user, no multi-tenancy -- see
docs/PROJECT_CONTEXT.md's Phase 9 entry) and, per page, one live
DesignDocument + one UndoStack, mutated in place across requests --
the same "server holds live state, one HTTP request = one committed
edit" model the plan settled on instead of a stateless
send-the-whole-tree-every-time design.

No `_restoring_document`-style reentrancy guard is needed here (unlike
MainWindow's): that guard exists specifically to stop Qt's own UI
signals from re-recording an undo/redo restore as a new edit. A plain
request/response API has no such signal-feedback loop -- a mutation
only ever happens because a route explicitly called one of the methods
below.
"""

from __future__ import annotations

import uuid
from typing import Any

from pathlib import Path

from ..ai.provider import AIManager, CredentialStore
from ..core.app_database import AppDatabase
from ..core.pages import PageEntry, pages_from_data
from ..core.project import Project, ProjectError, ProjectManager, ProjectSettings
from ..core.settings import AppSettings
from ..database.manager import DatabaseManager
from ..design.layout_engine import ALIGN_VALUES, ALIGNABLE_MODES, JUSTIFY_VALUES, apply_layout
from ..design.model import DesignDocument, DesignError, WidgetNode
from ..design.size_limits import clamp_size, validate_limits
from ..design.undo_stack import UndoStack
from ..design.widget_registry import get_spec


class SessionError(Exception):
    """Session-state problems the routes layer maps to HTTP errors --
    no active project, no active page, no such page id, etc. Kept
    distinct from DesignError/ProjectError so route handlers can map
    each to the right status code without inspecting message text."""


class ProjectSession:
    def __init__(self, app_db: AppDatabase | None = None) -> None:
        self.project_manager = ProjectManager()
        self.ai_manager = AIManager(CredentialStore())
        self.database_manager = DatabaseManager()
        # Same on-disk pybeans.db the desktop app reads/writes (see
        # core/app_database.py) -- a project created in one app shows up
        # as "recent" in the other, deliberately, not by accident.
        # `app_db` is injectable specifically so tests never touch the
        # real per-user database (CLAUDE.md documents this exact mistake
        # happening to MainWindow smoke scripts in earlier phases --
        # not repeating it here).
        self.app_db = app_db if app_db is not None else AppDatabase()
        self.app_settings = AppSettings(self.app_db)
        self._documents: dict[str, DesignDocument] = {}
        self._undo_stacks: dict[str, UndoStack] = {}
        self._current_page_id: str | None = None
        # Phase 10 Round 2: app-internal copy/paste clipboard -- stored
        # WidgetNode.to_dict() snapshots (not live node references, so
        # paste still works after a cut deleted the original, or on a
        # different page than the copy happened on), session-lifetime
        # only like _current_page_id, never persisted to disk.
        self._clipboard: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Project lifecycle
    # ------------------------------------------------------------------
    @property
    def project(self) -> Project | None:
        return self.project_manager.active_project

    def _require_project(self) -> Project:
        project = self.project
        if project is None:
            raise SessionError("No active project.")
        return project

    def create_project(
        self, name: str, parent_directory: str, description: str = "", author: str = "",
    ) -> Project:
        settings = ProjectSettings(description=description, author=author)
        project = self.project_manager.create_project(name, parent_directory, settings)
        self._activate(project)
        return project

    def open_project(self, path: str) -> Project:
        project = self.project_manager.open_project(path)
        self._activate(project)
        return project

    def save_project(self) -> None:
        self._sync_current_page_design()
        try:
            self.project_manager.save_project()
        except ProjectError as exc:
            raise SessionError(str(exc)) from exc

    def close_project(self) -> None:
        self._documents.clear()
        self._undo_stacks.clear()
        self._current_page_id = None
        self._clipboard = []
        self.project_manager.close_project()

    def _activate(self, project: Project) -> None:
        self._clipboard = []
        self._documents.clear()
        self._undo_stacks.clear()
        self._current_page_id = None
        self._load_page(project.data["start_page_id"])
        # Mirrors desktop main_window.py's _on_project_activated -- the
        # one choke point every create/open flow funnels through.
        self.app_db.add_recent_project(project.root_path, project.name)

    # ------------------------------------------------------------------
    # Recent projects + default location (reuses the desktop app's own
    # AppDatabase/AppSettings store, see __init__).
    # ------------------------------------------------------------------
    def list_recent_projects(self) -> list[dict[str, Any]]:
        return [
            {
                "project_path": entry.project_path,
                "project_name": entry.project_name,
                "last_opened_at": entry.last_opened_at,
            }
            for entry in self.app_db.get_recent_projects()
        ]

    def get_default_location(self) -> str | None:
        return self.app_settings.default_project_location

    def set_default_location(self, path: str) -> None:
        self.app_settings.default_project_location = path

    # ------------------------------------------------------------------
    # Assets (FR-006, core/project.py's ProjectManager methods -- unused
    # by any UI until Phase 10's image-widget round).
    # ------------------------------------------------------------------
    def add_asset(self, filename: str, data: bytes) -> str:
        project = self._require_project()
        dest_path = self.project_manager.add_asset_bytes(project, filename, data)
        return str(dest_path.relative_to(project.root_path / "resources"))

    def list_assets(self) -> list[str]:
        project = self._require_project()
        return [
            str(p.relative_to(project.root_path / "resources"))
            for p in self.project_manager.list_assets(project)
        ]

    def resolve_asset_path(self, relative: str) -> Path:
        project = self._require_project()
        resources_dir = (project.root_path / "resources").resolve()
        candidate = (resources_dir / relative).resolve()
        if not candidate.is_relative_to(resources_dir) or not candidate.is_file():
            raise SessionError(f"Asset not found: '{relative}'.")
        return candidate

    # ------------------------------------------------------------------
    # Pages (Phase 8 core/pages.py -- reused as-is)
    # ------------------------------------------------------------------
    def list_pages(self) -> dict[str, Any]:
        project = self._require_project()
        pages = pages_from_data(project.data)
        return {
            "pages": {page_id: {"name": page.name} for page_id, page in pages.items()},
            "start_page_id": project.data.get("start_page_id"),
            "current_page_id": self._current_page_id,
        }

    def switch_page(self, page_id: str) -> DesignDocument:
        return self._load_page(page_id)

    def add_page(self, name: str) -> str:
        project = self._require_project()
        page_id = uuid.uuid4().hex[:12]
        project.data["pages"][page_id] = PageEntry(name=name, design=DesignDocument().to_dict()).to_dict()
        return page_id

    def delete_page(self, page_id: str) -> None:
        project = self._require_project()
        if page_id not in project.data["pages"]:
            raise SessionError(f"No page '{page_id}'.")
        if len(project.data["pages"]) <= 1:
            raise SessionError("A project must have at least one page.")
        del project.data["pages"][page_id]
        self._documents.pop(page_id, None)
        self._undo_stacks.pop(page_id, None)
        if project.data.get("start_page_id") == page_id:
            project.data["start_page_id"] = next(iter(project.data["pages"]))
        if self._current_page_id == page_id:
            self._current_page_id = None
            self._load_page(project.data["start_page_id"])

    def rename_page(self, page_id: str, new_name: str) -> None:
        project = self._require_project()
        if page_id not in project.data["pages"]:
            raise SessionError(f"No page '{page_id}'.")
        project.data["pages"][page_id]["name"] = new_name

    def set_start_page(self, page_id: str) -> None:
        project = self._require_project()
        if page_id not in project.data["pages"]:
            raise SessionError(f"No page '{page_id}'.")
        project.data["start_page_id"] = page_id

    def _load_page(self, page_id: str) -> DesignDocument:
        project = self._require_project()
        page_payload = project.data["pages"].get(page_id)
        if page_payload is None:
            raise SessionError(f"No page '{page_id}'.")
        self._sync_current_page_design()

        document = self._documents.get(page_id)
        if document is None:
            design_payload = page_payload.get("design")
            document = DesignDocument.from_dict(design_payload) if design_payload else DesignDocument()
            self._documents[page_id] = document
        if page_id not in self._undo_stacks:
            undo_stack = UndoStack()
            undo_stack.reset(document.to_dict())
            self._undo_stacks[page_id] = undo_stack

        self._current_page_id = page_id
        return document

    def _sync_current_page_design(self) -> None:
        """Writes the in-memory document for the CURRENTLY active page
        back into project.data -- mirrors MainWindow._sync_design_to_project(),
        called before switching pages/saving so project.data never goes
        stale relative to whichever page was just being edited."""
        project = self.project
        if project is None or self._current_page_id is None:
            return
        document = self._documents.get(self._current_page_id)
        if document is not None:
            project.data["pages"][self._current_page_id]["design"] = document.to_dict()

    # ------------------------------------------------------------------
    # Current page's document + undo
    # ------------------------------------------------------------------
    @property
    def document(self) -> DesignDocument:
        if self._current_page_id is None:
            raise SessionError("No active page.")
        return self._documents[self._current_page_id]

    @property
    def undo_stack(self) -> UndoStack:
        if self._current_page_id is None:
            raise SessionError("No active page.")
        return self._undo_stacks[self._current_page_id]

    def commit_undo_snapshot(self) -> None:
        self.undo_stack.push(self.document.to_dict())

    def undo(self) -> DesignDocument | None:
        payload = self.undo_stack.undo()
        if payload is None:
            return None
        document = DesignDocument.from_dict(payload)
        self._documents[self._current_page_id] = document
        return document

    def redo(self) -> DesignDocument | None:
        payload = self.undo_stack.redo()
        if payload is None:
            return None
        document = DesignDocument.from_dict(payload)
        self._documents[self._current_page_id] = document
        return document

    # ------------------------------------------------------------------
    # Widget mutations -- thin wrappers over DesignDocument's own
    # methods, each followed by one undo commit: per the plan, a
    # browser-side drag/resize/edit only ever reaches the network once
    # per *committed* gesture (react-rnd's onDragStop/onResizeStop, a
    # blurred text field, ...), so one successful API call here really
    # is one undo-worthy step -- no server-side debounce timer needed,
    # unlike MainWindow's Qt-signal-driven _schedule_undo_commit.
    # ------------------------------------------------------------------
    def add_widget(
        self, widget_type: str, x: float, y: float, width: float, height: float,
        parent_id: str = "root", object_name: str | None = None,
        properties: dict[str, Any] | None = None,
    ) -> WidgetNode:
        node = self.document.add_widget(
            widget_type, x=x, y=y, width=width, height=height,
            parent_id=parent_id, object_name=object_name, properties=properties,
        )
        self.commit_undo_snapshot()
        return node

    def remove_widget(self, node_id: str) -> None:
        self.document.remove_widget(node_id)
        self.commit_undo_snapshot()

    def move_widget(self, node_id: str, x: float, y: float) -> None:
        self.document.move_widget(node_id, x, y)
        self.commit_undo_snapshot()

    def nudge_widgets(self, moves: list[tuple[str, float, float]]) -> DesignDocument:
        """Phase 10: moves every (node_id, x, y) in `moves` and commits
        ONE undo snapshot for the whole batch -- not one per widget.
        Exists specifically for keyboard-arrow multi-select nudge:
        mirrors the desktop app's own nudge_selected()
        (design_canvas.py), which emits geometry_committed once per key
        event covering every selected widget, not once per widget --
        confirmed necessary by reading undo_stack.py's max_depth=100:
        without batching, nudging N widgets per key-repeat tick would
        burn through a large fraction of that budget in seconds."""
        if not moves:
            return self.document
        for node_id, x, y in moves:
            self.document.move_widget(node_id, x, y)
        self.commit_undo_snapshot()
        return self.document

    def resize_widget(self, node_id: str, width: float, height: float) -> None:
        self.document.resize_widget(node_id, width, height)
        self.commit_undo_snapshot()

    def reparent_widget(self, node_id: str, new_parent_id: str, index: int | None = None) -> None:
        self.document.reparent_widget(node_id, new_parent_id, index)
        self.commit_undo_snapshot()

    def set_object_name(self, node_id: str, new_name: str) -> None:
        self.document.set_object_name(node_id, new_name)
        self.commit_undo_snapshot()

    def duplicate_widget(self, node_id: str) -> WidgetNode:
        node = self.document.duplicate_widget(node_id)
        self.commit_undo_snapshot()
        return node

    def set_properties(self, node_id: str, properties: dict[str, Any]) -> WidgetNode:
        node = self.document.find(node_id)
        node.properties.update(properties)
        self.commit_undo_snapshot()
        return node

    def set_locked(self, node_id: str, locked: bool) -> WidgetNode:
        self.document.set_locked(node_id, locked)
        self.commit_undo_snapshot()
        return self.document.find(node_id)

    def set_visible(self, node_id: str, visible: bool) -> WidgetNode:
        self.document.set_visible(node_id, visible)
        self.commit_undo_snapshot()
        return self.document.find(node_id)

    def set_layout_mode(self, node_id: str, mode: str | None) -> WidgetNode:
        """Phase 13 Unit 1: exposes the already-built (desktop-only
        until now) FR-010 layout_engine.apply_layout() to the browser --
        mirrors design_canvas.py's own apply_layout_to() exactly (same
        container-only gate, same one-shot-not-live semantics; no root
        special case is needed here since the browser's "Page Root" row
        is a drop target only, never a selectable/inspectable node)."""
        node = self.document.find(node_id)
        if not get_spec(node.widget_type).is_container:
            raise SessionError(f"'{node.widget_type}' is not a container -- layout mode only applies to containers.")
        node.layout_mode = mode
        if mode is not None:
            try:
                apply_layout(node)
            except ValueError as exc:
                raise SessionError(str(exc)) from exc
        self.commit_undo_snapshot()
        return node

    def set_layout_spacing(self, node_id: str, spacing: int | None) -> WidgetNode:
        """Phase 13 Unit 2: stores a per-container spacing override
        (None reverts to layout_engine.DEFAULT_SPACING). Re-runs
        apply_layout() immediately if a layout_mode is already active,
        matching set_layout_mode's own "one-shot apply on set"
        semantics -- changing spacing while a layout is live should
        visibly rearrange children right away, not need a second
        trigger. A no-op rearrange (value stored only) when no layout
        mode is active yet, since there's nothing to rearrange."""
        node = self.document.find(node_id)
        if not get_spec(node.widget_type).is_container:
            raise SessionError(f"'{node.widget_type}' is not a container -- layout spacing only applies to containers.")
        node.layout_spacing = spacing
        if node.layout_mode is not None:
            apply_layout(node)
        self.commit_undo_snapshot()
        return node

    def set_layout_margin(self, node_id: str, margin: int | None) -> WidgetNode:
        """Same as set_layout_spacing but for layout_margin."""
        node = self.document.find(node_id)
        if not get_spec(node.widget_type).is_container:
            raise SessionError(f"'{node.widget_type}' is not a container -- layout margin only applies to containers.")
        node.layout_margin = margin
        if node.layout_mode is not None:
            apply_layout(node)
        self.commit_undo_snapshot()
        return node

    def set_layout_align(self, node_id: str, align: str | None) -> WidgetNode:
        """Phase 13 Unit 3: cross-axis alignment ("stretch" | "start" |
        "center" | "end"; None reverts to the default, stretch)."""
        return self._set_layout_alignment(node_id, "layout_align", align, ALIGN_VALUES, "layout align")

    def set_layout_justify(self, node_id: str, justify: str | None) -> WidgetNode:
        """Phase 13 Unit 3: main-axis distribution ("start" | "center" |
        "end" | "space_between"; None reverts to the default, start)."""
        return self._set_layout_alignment(node_id, "layout_justify", justify, JUSTIFY_VALUES, "layout justify")

    def _set_layout_alignment(
        self, node_id: str, attribute: str, value: str | None, allowed: tuple[str, ...], label: str,
    ) -> WidgetNode:
        """Shared body of set_layout_align/set_layout_justify, same shape
        as set_layout_spacing: container gate, validate (before mutating
        anything), store, then re-run apply_layout() right away if a mode
        that actually uses alignment is active -- grid/form store the
        value but ignore it, so nothing is rearranged for them."""
        node = self.document.find(node_id)
        if not get_spec(node.widget_type).is_container:
            raise SessionError(f"'{node.widget_type}' is not a container -- {label} only applies to containers.")
        if value is not None and value not in allowed:
            raise SessionError(f"Unsupported {label} '{value}'. Expected one of {allowed}.")
        setattr(node, attribute, value)
        if node.layout_mode in ALIGNABLE_MODES:
            apply_layout(node)
        self.commit_undo_snapshot()
        return node

    def set_size_limits(
        self, node_id: str,
        min_width: float | None, max_width: float | None, min_height: float | None, max_height: float | None,
    ) -> WidgetNode:
        """Phase 13 Unit 4: replaces all four of a widget's min/max
        width-height limits at once (None = no limit on that side).

        One request carries all four, unlike the one-field-per-setter
        convention of set_layout_spacing and friends, because min <= max
        is a cross-field rule: only a single atomic request can validate
        the pair before anything is mutated (a rejected request changes
        nothing -- asserted by a test). Applies to any widget type, not
        just containers.

        Side effects, mirroring set_layout_spacing's "visibly take
        effect right away": the widget's current size is re-clamped into
        the new limits, and if its parent has an active layout mode that
        layout is re-applied (the widget's size just changed, so its
        siblings' positions may need to). One undo snapshot for all of it."""
        node = self.document.find(node_id)
        try:
            validate_limits(min_width, max_width, min_height, max_height)
        except ValueError as exc:
            raise SessionError(str(exc)) from exc
        node.min_width, node.max_width = min_width, max_width
        node.min_height, node.max_height = min_height, max_height
        node.width, node.height = clamp_size(node, node.width, node.height)
        parent = self.document.parent_of(node_id)
        if parent is not None and parent.layout_mode is not None:
            apply_layout(parent)
        self.commit_undo_snapshot()
        return node

    # ------------------------------------------------------------------
    # Phase 10 Round 2: multi-select copy/cut/paste/duplicate/delete,
    # each batched into ONE undo commit for the whole selection -- same
    # reasoning as nudge_widgets above.
    # ------------------------------------------------------------------
    def _prune_descendants(self, node_ids: list[str]) -> list[str]:
        """Drops any id whose ancestor is also in the same batch.
        Without this, a selection containing both a container and one
        of its own (visibly nested, perfectly selectable) children
        would have remove_widget raise on the child once its ancestor's
        removal already deleted it -- *after* some widgets in the batch
        were already mutated out of the live document but *before*
        commit_undo_snapshot(), leaving the document silently desynced
        from the undo stack. Also avoids a redundant double-clone for
        duplicate/copy (cloning a parent already recursively clones its
        children)."""
        document = self.document
        id_set = set(node_ids)
        result = []
        for node_id in node_ids:
            ancestor_selected = False
            parent = document.parent_of(node_id)
            while parent is not None:
                if parent.node_id in id_set:
                    ancestor_selected = True
                    break
                parent = document.parent_of(parent.node_id)
            if not ancestor_selected:
                result.append(node_id)
        return result

    def copy_widgets(self, node_ids: list[str]) -> None:
        document = self.document
        node_ids = self._prune_descendants(node_ids)
        self._clipboard = [
            {
                "payload": document.find(node_id).to_dict(),
                "parent_id": (document.parent_of(node_id) or document.root).node_id,
            }
            for node_id in node_ids
        ]

    def cut_widgets(self, node_ids: list[str]) -> DesignDocument:
        node_ids = self._prune_descendants(node_ids)
        if not node_ids:
            return self.document
        self.copy_widgets(node_ids)
        document = self.document
        for node_id in node_ids:
            document.remove_widget(node_id)
        self.commit_undo_snapshot()
        return document

    def paste_clipboard(self) -> tuple[DesignDocument, list[str]]:
        if not self._clipboard:
            return self.document, []
        document = self.document
        new_ids = []
        for entry in self._clipboard:
            parent_id = entry["parent_id"]
            try:
                document.find(parent_id)
            except DesignError:
                parent_id = "root"
            clone = document.insert_clone(entry["payload"], parent_id)
            new_ids.append(clone.node_id)
        self.commit_undo_snapshot()
        return document, new_ids

    def duplicate_widgets(self, node_ids: list[str]) -> tuple[DesignDocument, list[str]]:
        node_ids = self._prune_descendants(node_ids)
        if not node_ids:
            return self.document, []
        document = self.document
        new_ids = [document.duplicate_widget(node_id).node_id for node_id in node_ids]
        self.commit_undo_snapshot()
        return document, new_ids

    def remove_widgets(self, node_ids: list[str]) -> DesignDocument:
        node_ids = self._prune_descendants(node_ids)
        if not node_ids:
            return self.document
        document = self.document
        for node_id in node_ids:
            document.remove_widget(node_id)
        self.commit_undo_snapshot()
        return document

    def group_widgets(self, node_ids: list[str]) -> tuple[DesignDocument, list[str]]:
        if len(node_ids) < 2:
            raise SessionError("Select at least two widgets to group.")
        document = self.document
        parent_ids = {(document.parent_of(nid) or document.root).node_id for nid in node_ids}
        if len(parent_ids) != 1:
            raise SessionError("Can only group widgets that share the same parent.")
        group = document.group_widgets(node_ids)
        self.commit_undo_snapshot()
        return document, [group.node_id]

    def ungroup_widget(self, node_id: str) -> tuple[DesignDocument, list[str]]:
        document = self.document
        node = document.find(node_id)
        if node.properties.get("is_group") is not True:
            raise SessionError("This widget isn't a group.")
        if not node.children:
            raise SessionError("This group has no children to ungroup.")
        new_ids = [child.node_id for child in node.children]
        document.ungroup_widget(node_id)
        self.commit_undo_snapshot()
        return document, new_ids
