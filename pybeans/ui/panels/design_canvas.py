"""
Design Canvas panel (FR-007): the main drag-and-drop design surface.

Alignment guides (M-012) compare the moving widget against every other
visible widget in the document (not just top-level siblings), using
live QGraphicsItem scene-mapping so nested widgets participate too --
see `_on_scene_mouse_move`.
"""

from __future__ import annotations

import logging
import time

from PySide6.QtCore import Qt, QRectF, QPointF, Signal
from PySide6.QtGui import (
    QPainter, QPen, QBrush, QDragEnterEvent, QDragMoveEvent, QDropEvent,
    QDragLeaveEvent, QKeyEvent,
)
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QGraphicsScene, QGraphicsView, QGraphicsLineItem,
    QGraphicsRectItem, QToolBar, QComboBox, QLabel, QMenu,
)
from PySide6.QtGui import QAction

from ...design.model import DesignDocument, WidgetNode
from ...design.widget_registry import get_spec, CONTAINER_TYPES
from ...design.alignment import compute_alignment_snap, Rect, snap_to_grid
from ...design.layout_engine import apply_layout, SUPPORTED_MODES
from ..widget_factory import create_widget_instance, apply_properties
from ..canvas_items import DesignWidgetItem, GroupBoundingBoxItem
from .. import canvas_theme

logger = logging.getLogger("pybeans.ui.design_canvas")

WIDGET_TYPE_MIME = "application/x-pybeans-widget-type"
GUIDE_DEBOUNCE_INTERVAL = 1.0 / 60  # cap alignment-guide recompute to ~60fps


class _CanvasScene(QGraphicsScene):
    """Adds a grid background and forwards mouse move/release for alignment guides."""

    def __init__(self, panel: "DesignCanvasPanel") -> None:
        super().__init__(panel)
        self._panel = panel
        self.grid_size = 10
        self.show_grid = True
        self.drag_active = False  # more visible dotted grid while dragging/resizing

    def drawBackground(self, painter: QPainter, rect: QRectF) -> None:
        palette = canvas_theme.current()
        painter.fillRect(rect, palette.CANVAS_BACKGROUND_COLOR)
        form_rect = QRectF(0, 0, self._panel.document.root.width, self._panel.document.root.height) if self._panel.document else QRectF()
        painter.fillRect(form_rect, palette.FORM_BACKGROUND_COLOR)
        painter.setPen(QPen(palette.FORM_BORDER_COLOR))
        painter.drawRect(form_rect)

        if self.show_grid and self.grid_size > 0:
            if self.drag_active:
                painter.setPen(QPen(canvas_theme.grid_color_active(), 1, Qt.PenStyle.DotLine))
            else:
                painter.setPen(QPen(canvas_theme.grid_color()))
            left = int(rect.left()) - (int(rect.left()) % self.grid_size)
            top = int(rect.top()) - (int(rect.top()) % self.grid_size)
            x = left
            while x < rect.right():
                painter.drawLine(x, rect.top(), x, rect.bottom())
                x += self.grid_size
            y = top
            while y < rect.bottom():
                painter.drawLine(rect.left(), y, rect.right(), y)
                y += self.grid_size

    def mousePressEvent(self, event) -> None:
        super().mousePressEvent(event)
        self._panel._on_scene_mouse_press(event)

    def mouseMoveEvent(self, event) -> None:
        super().mouseMoveEvent(event)
        self._panel._on_scene_mouse_move(event)

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        self._panel._on_scene_mouse_release(event)


class _CanvasView(QGraphicsView):
    """Handles drop-from-toolbox, zoom, and keyboard shortcuts."""

    def __init__(self, scene: _CanvasScene, panel: "DesignCanvasPanel") -> None:
        super().__init__(scene)
        self._panel = panel
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setAcceptDrops(True)
        self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        # Ctrl+scroll zoom should stay centered on the cursor, not the
        # viewport center -- only setResizeAnchor was set before, which
        # only affects window-resize, not scale().
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasFormat(WIDGET_TYPE_MIME):
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if event.mimeData().hasFormat(WIDGET_TYPE_MIME):
            event.acceptProposedAction()
            self._panel._on_drag_move(self.mapToScene(event.position().toPoint()))
        else:
            super().dragMoveEvent(event)

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        self._panel._clear_drop_highlight()
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasFormat(WIDGET_TYPE_MIME):
            type_id = bytes(event.mimeData().data(WIDGET_TYPE_MIME)).decode("utf-8")
            scene_pos = self.mapToScene(event.position().toPoint())
            self._panel.add_widget_at(type_id, scene_pos)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)
        self._panel._clear_drop_highlight()

    def wheelEvent(self, event) -> None:
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
            self._panel.zoom_by(factor)
        else:
            super().wheelEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            # Space+drag = pan, like Figma/Photoshop -- ScrollHandDrag turns
            # a plain left-drag into a pan instead of rubber-band selection
            # or moving whatever's under the cursor.
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
            event.accept()
        elif event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self._panel.delete_selected()
        elif event.key() == Qt.Key.Key_D and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self._panel.duplicate_selected()
        elif event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            self._panel.nudge_selected(event.key(), bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
            event.accept()
        else:
            super().keyReleaseEvent(event)

    def contextMenuEvent(self, event) -> None:
        scene_pos = self.mapToScene(event.pos())
        target = next((it for it in self.scene().items(scene_pos) if isinstance(it, DesignWidgetItem)), None)
        if target is None:
            super().contextMenuEvent(event)
            return
        if not target.isSelected():
            self.scene().clearSelection()
            target.setSelected(True)
        self._panel._show_context_menu(event.globalPos())


class DesignCanvasPanel(QWidget):
    selection_changed = Signal(list)   # list[str] of node_ids
    document_changed = Signal()        # structural change: add/remove/reparent/layout
    geometry_committed = Signal()      # drag-move/resize/nudge committed to the model (Phase 4 preview auto-refresh)

    def __init__(self, grid_size: int = 10, snap_enabled: bool = True, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.document: DesignDocument | None = None
        self._node_items: dict[str, DesignWidgetItem] = {}
        self._guide_items: list[QGraphicsLineItem] = []
        self._grid_size = grid_size
        self._snap_enabled = snap_enabled
        self._clipboard_node_id: str | None = None
        self._drop_highlight: QGraphicsRectItem | None = None
        self._drop_target_node_id: str | None = None
        self._group_box: GroupBoundingBoxItem | None = None
        self._last_guide_calc_time = 0.0
        self._press_scene_pos: QPointF | None = None

        self.scene = _CanvasScene(self)
        self.scene.grid_size = grid_size
        self.scene.selectionChanged.connect(self._on_selection_changed)
        self.view = _CanvasView(self.scene, self)

        toolbar = QToolBar(self)
        zoom_in_action = QAction("Zoom In", self)
        zoom_in_action.triggered.connect(lambda: self.zoom_by(1.2))
        toolbar.addAction(zoom_in_action)

        zoom_out_action = QAction("Zoom Out", self)
        zoom_out_action.triggered.connect(lambda: self.zoom_by(1 / 1.2))
        toolbar.addAction(zoom_out_action)

        reset_zoom_action = QAction("Reset Zoom", self)
        reset_zoom_action.triggered.connect(self.zoom_reset)
        toolbar.addAction(reset_zoom_action)
        toolbar.addSeparator()

        self.grid_toggle_action = QAction("Grid", self)
        self.grid_toggle_action.setCheckable(True)
        self.grid_toggle_action.setChecked(self.scene.show_grid)
        self.grid_toggle_action.toggled.connect(self._on_grid_toggle_changed)
        toolbar.addAction(self.grid_toggle_action)
        toolbar.addSeparator()
        toolbar.addWidget(QLabel(" Layout: "))
        self.layout_combo = QComboBox(self)
        self.layout_combo.addItems(["None", *SUPPORTED_MODES])
        self.layout_combo.currentTextChanged.connect(self._on_layout_combo_changed)
        toolbar.addWidget(self.layout_combo)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(toolbar)
        layout.addWidget(self.view)

    # ------------------------------------------------------------------
    # Settings (grid/snap) — pushed in from AppSettings by MainWindow
    # ------------------------------------------------------------------
    def set_grid_size(self, size: int) -> None:
        self._grid_size = max(1, size)
        self.scene.grid_size = self._grid_size
        self.scene.update()

    def set_snap_enabled(self, enabled: bool) -> None:
        self._snap_enabled = enabled

    def _grid_size_provider(self) -> int:
        return self._grid_size

    def _snap_enabled_provider(self) -> bool:
        return self._snap_enabled

    # ------------------------------------------------------------------
    # Document load / rebuild
    # ------------------------------------------------------------------
    def load_document(self, document: DesignDocument) -> None:
        self.scene.clear()
        self._node_items.clear()
        self._guide_items.clear()
        self._drop_highlight = None  # destroyed by scene.clear(); drop the stale reference
        self._drop_target_node_id = None
        self._group_box = None
        self.document = document
        self.scene.setSceneRect(-40, -40, document.root.width + 400, document.root.height + 400)
        self._build_items(document.root)
        self.document_changed.emit()

    def _build_items(self, container: WidgetNode) -> None:
        for child in container.children:
            self._create_item(child, container)
            self._build_items(child)

    def _create_item(self, node: WidgetNode, parent_node: WidgetNode) -> DesignWidgetItem:
        inner_widget = create_widget_instance(node.widget_type, node.properties)
        item = DesignWidgetItem(node, inner_widget, self._grid_size_provider, self._snap_enabled_provider)
        if parent_node.node_id != "root":
            parent_item = self._node_items.get(parent_node.node_id)
            if parent_item is not None:
                item.setParentItem(parent_item)
        else:
            self.scene.addItem(item)
        self._node_items[node.node_id] = item
        return item

    # ------------------------------------------------------------------
    # FR-008 Widget Placement
    # ------------------------------------------------------------------
    def add_widget_at(self, type_id: str, scene_pos: QPointF) -> WidgetNode | None:
        if self.document is None:
            return None
        spec = get_spec(type_id)

        parent_item, parent_node = self._container_at(scene_pos)
        local_pos = parent_item.mapFromScene(scene_pos) if parent_item else scene_pos

        x = snap_to_grid(local_pos.x(), self._grid_size) if self._snap_enabled else local_pos.x()
        y = snap_to_grid(local_pos.y(), self._grid_size) if self._snap_enabled else local_pos.y()
        w, h = spec.default_size

        node = self.document.add_widget(
            type_id, x=x, y=y, width=w, height=h,
            parent_id=parent_node.node_id, properties=spec.default_properties(),
        )
        item = self._create_item(node, parent_node)

        # FR-010: a widget dropped into a container that already has a
        # layout_mode active must be positioned by that layout immediately,
        # not left at raw drop coordinates until the user nudges it.
        if parent_node.layout_mode is not None:
            apply_layout(parent_node)
            self._resync_subtree(parent_node)

        self.scene.clearSelection()
        item.setSelected(True)
        self.document_changed.emit()
        return node

    def _container_at(self, scene_pos: QPointF) -> tuple[DesignWidgetItem | None, WidgetNode]:
        """Finds the deepest container item under scene_pos to parent a new/dropped widget into."""
        assert self.document is not None
        for item in self.scene.items(scene_pos):
            if isinstance(item, DesignWidgetItem) and item.node.widget_type in CONTAINER_TYPES:
                return item, item.node
        return None, self.document.root

    # ------------------------------------------------------------------
    # FR-010/FR-008: hover-time drop-zone highlighting. Reuses
    # _container_at() -- the exact same lookup the real drop uses -- so
    # the highlighted target and the actual drop target can never drift
    # apart.
    # ------------------------------------------------------------------
    def _on_drag_move(self, scene_pos: QPointF) -> None:
        if self.document is None:
            return
        target_item, target_node = self._container_at(scene_pos)
        if target_node.node_id == self._drop_target_node_id:
            return
        self._drop_target_node_id = target_node.node_id

        rect = (
            target_item.mapRectToScene(QRectF(0, 0, target_item.size().width(), target_item.size().height()))
            if target_item is not None
            else QRectF(0, 0, self.document.root.width, self.document.root.height)
        )
        if self._drop_highlight is None:
            self._drop_highlight = QGraphicsRectItem()
            self._drop_highlight.setZValue(-1)  # below widget items, above the grid background
            self.scene.addItem(self._drop_highlight)
        # Re-applied every call (not just on first creation) so a live
        # theme switch doesn't leave a stale color baked into an
        # already-created highlight item -- cheap, this only runs on
        # drag-over events, not every paint.
        palette = canvas_theme.current()
        self._drop_highlight.setPen(QPen(palette.DROP_HIGHLIGHT_BORDER_COLOR, 2))
        self._drop_highlight.setBrush(QBrush(palette.DROP_HIGHLIGHT_FILL_COLOR))
        self._drop_highlight.setRect(rect)
        self._drop_highlight.setVisible(True)

    def _clear_drop_highlight(self) -> None:
        self._drop_target_node_id = None
        if self._drop_highlight is not None:
            self._drop_highlight.setVisible(False)

    # ------------------------------------------------------------------
    # FR-009 Widget Manipulation
    # ------------------------------------------------------------------
    def delete_selected(self) -> None:
        if self.document is None:
            return
        selected = [it for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]
        for item in selected:
            self._remove_item_and_descendants(item)
        if selected:
            self.document_changed.emit()

    def _remove_item_and_descendants(self, item: DesignWidgetItem) -> None:
        for child_item in list(self._node_items.values()):
            if child_item.parentItem() is item:
                self._remove_item_and_descendants(child_item)
        node_id = item.node.node_id
        self._node_items.pop(node_id, None)
        try:
            self.document.remove_widget(node_id)
        except Exception:
            logger.exception("Failed removing node %s from document", node_id)
        if item.scene() is not None:
            self.scene.removeItem(item)

    def duplicate_selected(self) -> None:
        if self.document is None:
            return
        selected = [it for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]
        self.scene.clearSelection()
        for item in selected:
            clone_node = self.document.duplicate_widget(item.node.node_id)
            parent_node = self.document.parent_of(clone_node.node_id) or self.document.root
            self._create_item_recursive(clone_node, parent_node)
        if selected:
            self.document_changed.emit()

    def _create_item_recursive(self, node: WidgetNode, parent_node: WidgetNode) -> None:
        item = self._create_item(node, parent_node)
        item.setSelected(True)
        for child in node.children:
            self._create_item_recursive(child, node)

    def copy_selected(self) -> None:
        selected = [it for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]
        if selected:
            self._clipboard_node_id = selected[0].node.node_id

    def paste_clipboard(self) -> None:
        if self._clipboard_node_id and self.document is not None:
            try:
                self.document.find(self._clipboard_node_id)
            except Exception:
                self._clipboard_node_id = None
                return
            self.scene.clearSelection()
            clone_node = self.document.duplicate_widget(self._clipboard_node_id)
            parent_node = self.document.parent_of(clone_node.node_id) or self.document.root
            self._create_item_recursive(clone_node, parent_node)
            self.document_changed.emit()

    def nudge_selected(self, key: Qt.Key, large_step: bool) -> None:
        dx = dy = 0
        step = self._grid_size if large_step else 1
        if key == Qt.Key.Key_Left: dx = -step
        elif key == Qt.Key.Key_Right: dx = step
        elif key == Qt.Key.Key_Up: dy = -step
        elif key == Qt.Key.Key_Down: dy = step
        nudged = False
        for item in self.scene.selectedItems():
            if isinstance(item, DesignWidgetItem):
                item.apply_geometry(x=item.pos().x() + dx, y=item.pos().y() + dy, snap=False)
                nudged = True
        self._reposition_group_box()
        if nudged:
            self.geometry_committed.emit()

    # ------------------------------------------------------------------
    # FR-009/M-011: multi-select group bounding box. Scoped to same-parent
    # selections only -- see GroupBoundingBoxItem's own docstring for why
    # mixed-parent group-resize is a real hazard, not just missing polish.
    # ------------------------------------------------------------------
    def _update_group_bounding_box(self) -> None:
        selected = [it for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]
        same_parent = len(selected) >= 2 and all(it.parentItem() is selected[0].parentItem() for it in selected)
        if not same_parent:
            if self._group_box is not None:
                if self._group_box.scene() is not None:
                    self.scene.removeItem(self._group_box)
                self._group_box = None
            return

        union_rect = self._group_union_rect(selected)
        if self._group_box is None:
            self._group_box = GroupBoundingBoxItem(union_rect, selected)
            self.scene.addItem(self._group_box)
        else:
            self._group_box.set_members(selected)
            self._group_box.set_rect(union_rect)

    def _reposition_group_box(self) -> None:
        """Keeps the group box glued to its members during a plain
        (non-handle) group move-drag or a multi-select nudge -- its own
        resize-handle drag repositions it itself via set_rect()."""
        if self._group_box is None:
            return
        selected = [it for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]
        if len(selected) < 2:
            return
        self._group_box.set_rect(self._group_union_rect(selected))

    @staticmethod
    def _group_union_rect(items: list[DesignWidgetItem]) -> QRectF:
        union_rect: QRectF | None = None
        for it in items:
            r = it.mapRectToScene(QRectF(0, 0, it.size().width(), it.size().height()))
            union_rect = r if union_rect is None else union_rect.united(r)
        return union_rect if union_rect is not None else QRectF()

    # ------------------------------------------------------------------
    # Perf (profiled -- see the M3 benchmark script/report): the dominant
    # per-tick drag cost is Qt repainting the viewport with antialiasing
    # on for real embedded QWidget content, not our own logic (measured
    # ~58% faster per tick with it off). Toggle it off for the duration
    # of any left-button press (covers plain move, resize, and group
    # resize alike) and back on at release.
    # ------------------------------------------------------------------
    def _on_scene_mouse_press(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.view.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            self.scene.drag_active = True
            self.scene.update()
            self._press_scene_pos = event.scenePos() if hasattr(event, "scenePos") else None

    # ------------------------------------------------------------------
    # M-012 Alignment guides: compared against every other visible widget
    # in the document (not just top-level siblings), using live
    # QGraphicsItem scene-mapping -- not DesignDocument.absolute_position(),
    # whose WidgetNode.x/y are only refreshed by sync_to_node() at drag-end
    # and would read stale mid-drag for the item actually being dragged.
    # ------------------------------------------------------------------
    def _on_scene_mouse_move(self, event) -> None:
        if not (event.buttons() & Qt.MouseButton.LeftButton) or self.document is None:
            return
        selected = [it for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]

        if len(selected) > 1:
            # A native Qt multi-select drag (any member's body dragged
            # moves the whole selection) -- no alignment guides for
            # groups, but the group box must track the move live.
            self._clear_guides()
            self._reposition_group_box()
            return
        if len(selected) != 1 or selected[0].is_resizing:
            self._clear_guides()
            return

        # Perf: cap the O(all visible widgets) guide recomputation to
        # ~60fps rather than running it on every raw mouse-move event,
        # which can fire far more often than the screen can even repaint.
        now = time.monotonic()
        if now - self._last_guide_calc_time < GUIDE_DEBOUNCE_INTERVAL:
            return
        self._last_guide_calc_time = now

        item = selected[0]
        moving_scene = item.mapRectToScene(QRectF(0, 0, item.size().width(), item.size().height()))
        moving_rect = Rect(moving_scene.x(), moving_scene.y(), moving_scene.width(), moving_scene.height())

        others: list[Rect] = []
        for sib in self._node_items.values():
            if sib is item or not sib.isVisible() or self._is_descendant_item(sib, item):
                continue
            r = sib.mapRectToScene(QRectF(0, 0, sib.size().width(), sib.size().height()))
            others.append(Rect(r.x(), r.y(), r.width(), r.height()))

        result = compute_alignment_snap(moving_rect, others, threshold=6.0)
        if result.guides:
            parent = item.parentItem()
            target = parent.mapFromScene(QPointF(result.x, result.y)) if parent is not None else QPointF(result.x, result.y)
            item.apply_geometry(x=target.x(), y=target.y(), snap=False)
        self._draw_guides(result.guides)

    @staticmethod
    def _is_descendant_item(candidate: DesignWidgetItem, ancestor: DesignWidgetItem) -> bool:
        """Excludes the moving item's own descendants from alignment-guide
        comparison -- their scene rect tracks the ancestor's live position
        during the drag, which would otherwise produce a spurious
        always-near-zero-distance guide match."""
        parent = candidate.parentItem()
        while parent is not None:
            if parent is ancestor:
                return True
            parent = parent.parentItem()
        return False

    def _on_scene_mouse_release(self, event) -> None:
        self.view.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.scene.drag_active = False
        self.scene.update()
        self._clear_guides()
        selected = [it for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]
        for item in selected:
            item.sync_to_node()
        self._reposition_group_box()

        moved = (
            self._press_scene_pos is not None
            and (event.scenePos() - self._press_scene_pos).manhattanLength() > 0
        )
        self._press_scene_pos = None
        if moved and selected:
            self.geometry_committed.emit()

    def _draw_guides(self, guides) -> None:
        self._clear_guides()
        if self.document is None:
            return
        guide_color = canvas_theme.current().GUIDE_COLOR
        for g in guides:
            if g.orientation == "vertical":
                line = QGraphicsLineItem(g.position, -40, g.position, self.document.root.height + 40)
            else:
                line = QGraphicsLineItem(-40, g.position, self.document.root.width + 40, g.position)
            line.setPen(QPen(guide_color, 1, Qt.PenStyle.DashLine))
            line.setZValue(1000)
            self.scene.addItem(line)
            self._guide_items.append(line)

    def _clear_guides(self) -> None:
        for line in self._guide_items:
            if line.scene() is not None:
                self.scene.removeItem(line)
        self._guide_items.clear()

    # ------------------------------------------------------------------
    # FR-010 Layout Management
    # ------------------------------------------------------------------
    def apply_layout_to(self, node_id: str, mode: str | None) -> None:
        if self.document is None:
            return
        node = self.document.find(node_id)
        if node.widget_type not in CONTAINER_TYPES and node_id != "root":
            return
        node.layout_mode = mode
        if mode is not None:
            apply_layout(node)
        self._resync_subtree(node)
        self.document_changed.emit()

    def _resync_subtree(self, node: WidgetNode) -> None:
        item = self._node_items.get(node.node_id)
        if item is not None:
            item.sync_from_node()
        for child in node.children:
            self._resync_subtree(child)

    def _on_layout_combo_changed(self, text: str) -> None:
        selected = [it for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]
        if len(selected) == 1 and selected[0].node.widget_type in CONTAINER_TYPES:
            self.apply_layout_to(selected[0].node.node_id, None if text == "None" else text)

    # ------------------------------------------------------------------
    # Grid overlay toggle
    # ------------------------------------------------------------------
    def _on_grid_toggle_changed(self, checked: bool) -> None:
        self.scene.show_grid = checked
        self.scene.update()

    # ------------------------------------------------------------------
    # Right-click context menu (FR-009): Delete/Duplicate/Bring to Front/
    # Send to Back/Reset Size, dispatched from _CanvasView.contextMenuEvent
    # once it's confirmed the right-click landed on a widget and fixed up
    # the selection.
    # ------------------------------------------------------------------
    def _show_context_menu(self, global_pos) -> None:
        selected = [it for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]
        if not selected:
            return
        menu = QMenu(self)
        delete_action = menu.addAction("Delete")
        duplicate_action = menu.addAction("Duplicate")
        menu.addSeparator()
        front_action = menu.addAction("Bring to Front")
        back_action = menu.addAction("Send to Back")
        menu.addSeparator()
        reset_action = menu.addAction("Reset Size")

        chosen = menu.exec(global_pos)
        if chosen is delete_action:
            self.delete_selected()
        elif chosen is duplicate_action:
            self.duplicate_selected()
        elif chosen is front_action:
            self._bring_to_front(selected)
        elif chosen is back_action:
            self._send_to_back(selected)
        elif chosen is reset_action:
            self._reset_size(selected)

    def _sibling_items(self, item: DesignWidgetItem) -> list[DesignWidgetItem]:
        return [
            it for it in self._node_items.values()
            if it is not item and it.parentItem() is item.parentItem()
        ]

    def _bring_to_front(self, items: list[DesignWidgetItem]) -> None:
        """Interactive z-order only (QGraphicsItem.setZValue) -- not
        persisted to the WidgetNode tree/serialization, since there's no
        z-order field on WidgetNode. A future pass could promote this to
        reordering the node within its parent's children list if z-order
        needs to survive save/reload."""
        for item in items:
            siblings = self._sibling_items(item)
            max_z = max((s.zValue() for s in siblings), default=0.0)
            item.setZValue(max_z + 1)

    def _send_to_back(self, items: list[DesignWidgetItem]) -> None:
        for item in items:
            siblings = self._sibling_items(item)
            min_z = min((s.zValue() for s in siblings), default=0.0)
            item.setZValue(min_z - 1)

    def _reset_size(self, items: list[DesignWidgetItem]) -> None:
        if self.document is None:
            return
        for item in items:
            width, height = get_spec(item.node.widget_type).default_size
            item.apply_geometry(width=width, height=height, snap=True)
        self.document_changed.emit()

    # ------------------------------------------------------------------
    # FR-012 Object Hierarchy: reparent driven from the hierarchy panel
    # ------------------------------------------------------------------
    def reparent_item(self, node_id: str, new_parent_id: str) -> None:
        """
        Keeps the QGraphicsItem scene graph in sync after a reparent that
        happened in the Object Hierarchy panel (which only updates the
        DesignDocument). Must run after DesignDocument.reparent_widget()
        so item.sync_from_node() picks up the already-corrected geometry.
        """
        item = self._node_items.get(node_id)
        if item is None:
            return
        new_parent_item = self._node_items.get(new_parent_id) if new_parent_id != "root" else None
        item.setParentItem(new_parent_item)
        item.sync_from_node()
        self.document_changed.emit()

    # ------------------------------------------------------------------
    # Selection sync (Object Hierarchy <-> Canvas, driven by MainWindow)
    # ------------------------------------------------------------------
    def _on_selection_changed(self) -> None:
        node_ids = [it.node.node_id for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]
        self.selection_changed.emit(node_ids)
        self._update_group_bounding_box()

    def selected_node_ids(self) -> list[str]:
        """FR-013: lets external code (the AI Assistant's UI-generation
        target-container lookup) reuse the same selection query
        _on_selection_changed already does, without reaching into
        .scene.selectedItems() directly."""
        return [it.node.node_id for it in self.scene.selectedItems() if isinstance(it, DesignWidgetItem)]

    def sync_new_nodes(self, nodes: list[WidgetNode], parent_node: WidgetNode | None = None) -> None:
        """FR-013: creates graphics items for nodes already added to the
        document directly (e.g. by the AI Assistant via
        DesignDocument.add_widget), bypassing add_widget_at's
        mouse-driven flow."""
        if self.document is None:
            return
        parent = parent_node or self.document.root
        self.scene.clearSelection()
        for node in nodes:
            self._create_item_recursive(node, parent)
        self.document_changed.emit()

    def select_node(self, node_id: str | None) -> None:
        """Called externally (e.g. from Object Hierarchy) to sync selection into the canvas."""
        self.scene.blockSignals(True)
        try:
            self.scene.clearSelection()
            item = self._node_items.get(node_id) if node_id else None
            if item is not None:
                item.setSelected(True)
        finally:
            self.scene.blockSignals(False)
        # blockSignals() above suppresses selectionChanged (avoids a
        # feedback loop with the Object Hierarchy panel), so the group box
        # won't self-correct via _on_selection_changed -- update it here
        # explicitly, otherwise a stale box from a previous multi-select
        # would linger after the hierarchy picks a single new item.
        self._update_group_bounding_box()
        self.scene.update()

    # ------------------------------------------------------------------
    # Zoom (FR-007: canvas shall support zooming)
    # ------------------------------------------------------------------
    def zoom_by(self, factor: float) -> None:
        self.view.scale(factor, factor)

    def zoom_reset(self) -> None:
        self.view.resetTransform()

    # ------------------------------------------------------------------
    # ------------------------------------------------------------------
    def sync_item_from_node(self, node_id: str) -> None:
        """Called after a Property Inspector geometry/visibility edit."""
        item = self._node_items.get(node_id)
        if item is not None:
            item.sync_from_node()
            item.setVisible(item.node.visible)

    def refresh_widget_appearance(self, node_id: str) -> None:
        """Called after a Property Inspector edit to re-render the inner widget."""
        item = self._node_items.get(node_id)
        if item is None or self.document is None:
            return
        node = self.document.find(node_id)
        apply_properties(item.widget(), node.widget_type, node.properties)
