"""
Linear undo/redo history over full DesignDocument snapshots.

Implements FR-026 Undo and Redo.

A whole-document-snapshot model is used here instead of a
per-operation command/inverse-command pattern: DesignDocument.to_dict()
is already how the design tree is persisted (project save, autosave --
see core/project.py), so it's cheap and already exercised on every
save; NFR-002's 500-widget budget makes a full-tree snapshot trivially
small next to that. Every existing mutation path (canvas drag/resize/
nudge, reparent, duplicate/paste, layout mode change, AI-generated
batches, Property Inspector edits) already funnels through one of
DesignCanvasPanel's document_changed/geometry_committed signals or
PropertyInspectorPanel.node_changed -- a snapshot model lets the UI
layer integrate at just those existing signals rather than
instrumenting every mutation call site with its own inverse operation.

No PySide6 dependency (same convention as the rest of design/), so this
is unit-testable without a display.
"""

from __future__ import annotations

from typing import Any


class UndoStack:
    """
    Holds a linear sequence of DesignDocument.to_dict() snapshots with a
    cursor into the current one.

    reset() establishes a fresh baseline (project load, or an undo/redo
    restore should NOT itself be recorded -- callers must not push()
    after restoring a snapshot returned by undo()/redo()). push()
    records a newly committed edit, discarding any redo tail -- same
    "a new edit invalidates the old future" semantics as standard
    editor undo/redo.
    """

    def __init__(self, max_depth: int = 100) -> None:
        if max_depth < 1:
            raise ValueError("max_depth must be at least 1.")
        self._max_depth = max_depth
        self._snapshots: list[dict[str, Any]] = []
        self._index: int = -1

    def reset(self, snapshot: dict[str, Any]) -> None:
        """Discards all history and makes `snapshot` the sole baseline state."""
        self._snapshots = [snapshot]
        self._index = 0

    def push(self, snapshot: dict[str, Any]) -> None:
        """Records `snapshot` as the new current state, discarding any redo tail."""
        del self._snapshots[self._index + 1:]
        self._snapshots.append(snapshot)
        self._index += 1
        if len(self._snapshots) > self._max_depth:
            overflow = len(self._snapshots) - self._max_depth
            del self._snapshots[:overflow]
            self._index -= overflow

    @property
    def can_undo(self) -> bool:
        return self._index > 0

    @property
    def can_redo(self) -> bool:
        return self._index < len(self._snapshots) - 1

    def undo(self) -> dict[str, Any] | None:
        """Moves the cursor one state back and returns it, or None if can_undo is False."""
        if not self.can_undo:
            return None
        self._index -= 1
        return self._snapshots[self._index]

    def redo(self) -> dict[str, Any] | None:
        """Moves the cursor one state forward and returns it, or None if can_redo is False."""
        if not self.can_redo:
            return None
        self._index += 1
        return self._snapshots[self._index]
