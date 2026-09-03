"""
DesignWidgetItem: the on-canvas representation of a WidgetNode.

Wraps a *real* QWidget instance (via widget_factory) inside a
QGraphicsProxyWidget, so what you see on the canvas is genuinely the
target widget rendering itself -- not a schematic stand-in. The inner
widget is made transparent to mouse events so clicks/drags are handled
by this item (select/move/resize) instead of activating the widget
itself (we don't want "Design Mode" to actually click your QPushButton).

Implements the interactive side of:
  FR-008 Widget Placement     FR-009 Widget Manipulation
  M-011 Multi-select          M-012 Alignment guides
  M-013 Snap to grid
"""

from __future__ import annotations

import time
from typing import Callable

from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPen, QBrush, QCursor, QPainterPath
from PySide6.QtWidgets import (
    QGraphicsProxyWidget, QGraphicsItem, QWidget, QStyleOptionGraphicsItem, QToolTip,
)

from ..design.model import WidgetNode
from ..design.alignment import snap_to_grid
from . import canvas_theme

HANDLE_SIZE = 8.0        # visual size of the drawn handle square
HANDLE_HIT_SIZE = 16.0   # larger hit-test tolerance -- 8px was too small a target for a
                         # real mouse (reported: cursor only became a resize arrow at an
                         # "extremely small" pin-point region); matches boundingRect()'s
                         # existing HANDLE_SIZE margin exactly, so no boundingRect change
                         # is needed for the bigger hit region to actually receive events.
MIN_WIDGET_SIZE = 16.0
TOOLTIP_UPDATE_INTERVAL = 1.0 / 30  # cap live resize-dimension tooltip updates to ~30fps

_HANDLES = ("top_left", "top", "top_right", "right", "bottom_right", "bottom", "bottom_left", "left")
_CORNER_HANDLES = ("top_left", "top_right", "bottom_right", "bottom_left")
_CURSOR_FOR_HANDLE = {
    "top_left": Qt.CursorShape.SizeFDiagCursor, "bottom_right": Qt.CursorShape.SizeFDiagCursor,
    "top_right": Qt.CursorShape.SizeBDiagCursor, "bottom_left": Qt.CursorShape.SizeBDiagCursor,
    "top": Qt.CursorShape.SizeVerCursor, "bottom": Qt.CursorShape.SizeVerCursor,
    "left": Qt.CursorShape.SizeHorCursor, "right": Qt.CursorShape.SizeHorCursor,
}


# --------------------------------------------------------------------
# Handle geometry: shared between DesignWidgetItem (single-item resize)
# and GroupBoundingBoxItem (multi-select group resize) so both draw and
# hit-test their 8 corner/edge handles identically. Drawing uses the
# small HANDLE_SIZE squares; hit-testing uses the larger HANDLE_HIT_SIZE
# region centered on the same points, so the visual handle stays a
# precise little square while the clickable/hoverable area around it is
# comfortably bigger.
# --------------------------------------------------------------------
def handle_rects_for_size(width: float, height: float, size: float = HANDLE_SIZE) -> dict[str, QRectF]:
    half = size / 2
    centers = {
        "top_left": (0, 0), "top": (width / 2, 0), "top_right": (width, 0),
        "right": (width, height / 2), "bottom_right": (width, height), "bottom": (width / 2, height),
        "bottom_left": (0, height), "left": (0, height / 2),
    }
    return {name: QRectF(cx - half, cy - half, size, size) for name, (cx, cy) in centers.items()}


def handle_at_for_size(item_pos: QPointF, width: float, height: float) -> str | None:
    for name, rect in handle_rects_for_size(width, height, size=HANDLE_HIT_SIZE).items():
        if rect.contains(item_pos):
            return name
    return None


def show_resize_tooltip_throttled(last_time: float, width: float, height: float) -> float:
    """
    Live W x H resize-dimension tooltip, throttled to ~30fps. Real mouse
    hardware can deliver far more move events per second than a scripted
    QTest drag does; showing/repositioning an OS-level tooltip window
    (a real top-level window, not just an in-app paint) on every single
    tick is expensive enough to visibly stall the UI during a fast real
    drag -- found after a user report of unresponsive resizing that
    didn't reproduce under synthetic testing. Returns the timestamp to
    store back on the caller (unchanged if this call was throttled).
    """
    now = time.monotonic()
    if now - last_time < TOOLTIP_UPDATE_INTERVAL:
        return last_time
    QToolTip.showText(QCursor.pos(), f"{round(width)} x {round(height)}")
    return now


class DesignWidgetItem(QGraphicsProxyWidget):
    """
    Canvas-space geometry (pos/size of this QGraphicsItem) is the
    source of truth while the user is interacting; `sync_to_node()` /
    `sync_from_node()` move data between this item and its WidgetNode
    at the boundaries (after a drag ends, or when properties change
    externally via the Property Inspector).
    """

    def __init__(
        self,
        node: WidgetNode,
        inner_widget: QWidget,
        grid_size_provider: Callable[[], int],
        snap_enabled_provider: Callable[[], bool],
    ) -> None:
        super().__init__()
        self.node = node
        self._grid_size_provider = grid_size_provider
        self._snap_enabled_provider = snap_enabled_provider
        self._active_handle: str | None = None
        self._resize_start_scene_pos: QPointF | None = None
        self._resize_start_rect: QRectF | None = None
        self._suppress_position_snap = False
        self._last_tooltip_time = 0.0
        self._move_start_scene_pos: QPointF | None = None
        self._move_start_item_pos: QPointF | None = None

        inner_widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setWidget(inner_widget)
        # Phase 8 Unit 3: QGraphicsProxyWidget.resize()/setGeometry()
        # clamps up to effectiveSizeHint(Qt::MinimumSize), which for a
        # wrapped widget falls back to the widget's own
        # minimumSizeHint() -- e.g. a themed QPushButton's QSS padding
        # can push that hint above a small explicit width, silently
        # growing the widget past the geometry the user/WidgetNode
        # actually asked for (found via a real regression: a 100x30
        # button became 110x30 on canvas once QPushButton got QSS
        # padding). Setting the *proxy's own* minimum size to zero --
        # a QGraphicsWidget-level property, distinct from (and NOT the
        # same no-op as) the wrapped QWidget's own minimumSize() --
        # is what actually removes the floor: this tool's core WYSIWYG
        # guarantee is that the exact geometry set on a WidgetNode is
        # always what the canvas shows, regardless of what a theme's
        # QSS does to the wrapped widget's own size hint.
        self.setMinimumSize(0, 0)
        # ItemIsMovable/ItemIsSelectable are still set (harmless, and other
        # code queries flags()), but their *default* click-to-select and
        # drag-to-move behavior never actually fires: QGraphicsProxyWidget
        # overrides mousePressEvent/mouseMoveEvent to forward to the
        # embedded widget hierarchy and does not chain up to
        # QGraphicsItem's own implementation, even when that widget is
        # fully mouse-transparent. Confirmed by tracing real click/drag
        # events through the actual view pipeline: the item received the
        # events and accepted them, but never got selected or moved.
        # Selection and move are implemented explicitly below instead.
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsSelectable, True)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setAcceptHoverEvents(True)

        # Perf (profiled -- see benchmark in the M3 commit): the dominant
        # per-tick cost during a drag is Qt re-rendering every visible
        # item's embedded real QWidget on each scene repaint, not our own
        # alignment-guide logic (which profiles at under 1ms even at 150+
        # widgets). ItemCoordinateCache caches each item's rendering to a
        # pixmap that's reused across repaints triggered by a *different*
        # item moving nearby, and Qt automatically invalidates/resizes it
        # when this item's own bounding rect or embedded widget repaints.
        self.setCacheMode(QGraphicsItem.CacheMode.ItemCoordinateCache)

        self.setPos(node.x, node.y)
        self.resize(node.width, node.height)

    # ------------------------------------------------------------------
    # Resize state (M-013 / FR-009): lets the canvas tell a resize-drag
    # apart from a plain move, since alignment-guide snapping must never
    # run while a resize handle is active -- it fights over setPos/resize.
    # ------------------------------------------------------------------
    @property
    def is_resizing(self) -> bool:
        return self._active_handle is not None

    # ------------------------------------------------------------------
    # Node <-> item sync
    # ------------------------------------------------------------------
    def sync_to_node(self) -> None:
        self.node.x = self.pos().x()
        self.node.y = self.pos().y()
        self.node.width = self.size().width()
        self.node.height = self.size().height()

    def sync_from_node(self) -> None:
        self.setPos(self.node.x, self.node.y)
        self.resize(self.node.width, self.node.height)

    # ------------------------------------------------------------------
    # Unified geometry writes (FR-009): the single place that changes this
    # item's pos/size programmatically. Resize, alignment-guide snapping,
    # keyboard nudge, and group-select scaling all funnel through here so
    # there is exactly one setPos()/resize() sequence to reason about,
    # instead of three call sites each doing their own -- which previously
    # let itemChange()'s grid-snap silently re-snap a guide-computed or
    # nudge-computed position out from under the caller (e.g. a 1px arrow
    # nudge was a no-op whenever grid-snap was on, since itemChange()
    # can't tell "1px nudge" apart from "raw drag" and re-snapped it back
    # to the nearest grid line).
    # ------------------------------------------------------------------
    def apply_geometry(
        self,
        *,
        x: float | None = None,
        y: float | None = None,
        width: float | None = None,
        height: float | None = None,
        snap: bool = False,
    ) -> None:
        """
        Omitted axes are left unchanged. `snap=True` grid-snaps x/y/width/
        height (gated on the snap-enabled provider) and floor-clamps
        width/height to MIN_WIDGET_SIZE -- used by resize. `snap=False`
        applies values verbatim -- used by alignment-guide snapping
        (already computed the exact target) and keyboard nudge (must move
        by the exact pixel delta regardless of grid size).
        """
        grid = self._grid_size_provider() if (snap and self._snap_enabled_provider()) else 0
        new_x = snap_to_grid(x, grid) if x is not None else self.pos().x()
        new_y = snap_to_grid(y, grid) if y is not None else self.pos().y()
        resizing = width is not None or height is not None
        new_w = max(MIN_WIDGET_SIZE, snap_to_grid(width, grid)) if width is not None else self.size().width()
        new_h = max(MIN_WIDGET_SIZE, snap_to_grid(height, grid)) if height is not None else self.size().height()

        if resizing:
            self.prepareGeometryChange()
        self._suppress_position_snap = True
        try:
            self.setPos(new_x, new_y)
        finally:
            self._suppress_position_snap = False
        if resizing:
            self.resize(new_w, new_h)
        self.sync_to_node()

    # ------------------------------------------------------------------
    # Painting: selection outline + resize handles
    # ------------------------------------------------------------------
    def boundingRect(self) -> QRectF:
        base = super().boundingRect()
        m = HANDLE_SIZE
        return base.adjusted(-m, -m, m, m)

    def shape(self) -> QPainterPath:
        """
        Without this override, QGraphicsProxyWidget.shape() returns just
        the embedded widget's native rect -- NOT the padded boundingRect()
        that includes room for the resize handles. Qt's scene-level hit
        testing (click/press delivery, itemAt()) uses shape(), not
        boundingRect(), so any click landing in that handle-margin region
        was silently never delivered to this item at all: only the sliver
        of each handle overlapping the widget's exact edge was actually
        clickable. Found via a user report that resize handles only
        activated at an "extremely small pin-point" position -- expanding
        HANDLE_HIT_SIZE alone (see mousePressEvent) couldn't fix this,
        since the enlarged region was still outside the clickable shape.
        """
        path = QPainterPath()
        path.addRect(self.boundingRect())
        return path

    def paint(self, painter, option: QStyleOptionGraphicsItem, widget=None) -> None:
        super().paint(painter, option, widget)
        rect = QRectF(0, 0, self.size().width(), self.size().height())
        palette = canvas_theme.current()

        if self.isSelected():
            pen = QPen(palette.SELECTION_COLOR, 1.5, Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)

            # FR-009/M-011: a multi-selection shows one group bounding box
            # (see GroupBoundingBoxItem) instead of each item's own handles,
            # so a lone selected item keeps its handles but a group member
            # doesn't draw a second, redundant set.
            scene = self.scene()
            if scene is None or len(scene.selectedItems()) <= 1:
                painter.setPen(QPen(palette.SELECTION_COLOR))
                painter.setBrush(QBrush(palette.HANDLE_FILL_COLOR))
                for handle_rect in self._handle_rects().values():
                    painter.drawRect(handle_rect)
        elif self.parentItem() is not None:
            # FR-012: subtle outline so nested widgets read as "contained"
            # without having to open the Object Hierarchy panel.
            painter.setPen(QPen(palette.NESTING_INDICATOR_COLOR, 1, Qt.PenStyle.DotLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRect(rect)

    def _handle_rects(self) -> dict[str, QRectF]:
        return handle_rects_for_size(self.size().width(), self.size().height())

    def _handle_at(self, item_pos: QPointF) -> str | None:
        return handle_at_for_size(item_pos, self.size().width(), self.size().height())

    # ------------------------------------------------------------------
    # Mouse interaction
    # ------------------------------------------------------------------
    def hoverMoveEvent(self, event) -> None:
        handle = self._handle_at(event.pos()) if self.isSelected() else None
        if handle:
            self.setCursor(QCursor(_CURSOR_FOR_HANDLE[handle]))
        else:
            # "grab" for a plain drag-move of the widget body, matching
            # Figma/Qt Designer's cursor convention.
            self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        handle = self._handle_at(event.pos()) if self.isSelected() else None
        if handle:
            self._active_handle = handle
            self._resize_start_scene_pos = event.scenePos()
            self._resize_start_rect = QRectF(self.pos(), self.size())
            self._last_tooltip_time = 0.0  # always show immediately on the first tick of a new resize
            # Perf: ItemCoordinateCache only pays off for items whose
            # bounding rect ISN'T changing -- this item's rect changes
            # every tick during an active resize, so the cache would
            # invalidate and rebuild every tick for zero benefit. Drop it
            # for the duration of the resize; other, non-resizing items
            # still get the caching win.
            self.setCacheMode(QGraphicsItem.CacheMode.NoCache)
            event.accept()
            return

        self._active_handle = None
        self._move_start_scene_pos = event.scenePos()
        self._move_start_item_pos = self.pos()

        # Select-on-click, implemented explicitly (see the __init__
        # comment on why relying on QGraphicsProxyWidget/QGraphicsItem's
        # own ItemIsSelectable default doesn't work here). Standard
        # click-selection semantics: plain click on an unselected item
        # clears the rest of the selection first; Ctrl/Shift-click adds
        # to it. Clicking an already-selected item leaves the selection
        # alone (so a drag can start immediately without re-selecting).
        scene = self.scene()
        if scene is not None and not self.isSelected():
            if not (event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)):
                scene.clearSelection()
            self.setSelected(True)

        self.setCursor(QCursor(Qt.CursorShape.ClosedHandCursor))  # "grabbing"
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._active_handle:
            self._perform_resize(event.scenePos(), event.modifiers())
            event.accept()
            return
        if (event.buttons() & Qt.MouseButton.LeftButton) and self._move_start_scene_pos is not None:
            # Move-on-drag, implemented explicitly for the same reason as
            # select-on-click above -- grid-snap still applies (snap=True
            # pre-snaps x/y the same way resize does; itemChange()'s own
            # interception is bypassed via _suppress_position_snap inside
            # apply_geometry() regardless, so this is the only place that
            # actually applies it for a plain move now).
            delta = event.scenePos() - self._move_start_scene_pos
            self.apply_geometry(
                x=self._move_start_item_pos.x() + delta.x(),
                y=self._move_start_item_pos.y() + delta.y(),
                snap=True,
            )
            event.accept()
            return
        event.ignore()

    def mouseReleaseEvent(self, event) -> None:
        if self._active_handle:
            self._active_handle = None
            self.sync_to_node()
            self.setCacheMode(QGraphicsItem.CacheMode.ItemCoordinateCache)
            QToolTip.hideText()
            event.accept()
            return
        self._move_start_scene_pos = None
        self._move_start_item_pos = None
        self.sync_to_node()
        self.setCursor(QCursor(Qt.CursorShape.OpenHandCursor))
        event.accept()

    def _perform_resize(self, scene_pos: QPointF, modifiers: Qt.KeyboardModifier = Qt.KeyboardModifier.NoModifier) -> None:
        assert self._resize_start_rect is not None and self._resize_start_scene_pos is not None
        dx = scene_pos.x() - self._resize_start_scene_pos.x()
        dy = scene_pos.y() - self._resize_start_scene_pos.y()
        start = self._resize_start_rect
        rect = QRectF(start)

        handle = self._active_handle
        if "left" in handle:
            rect.setLeft(rect.left() + dx)
        if "right" in handle:
            rect.setRight(rect.right() + dx)
        if "top" in handle:
            rect.setTop(rect.top() + dy)
        if "bottom" in handle:
            rect.setBottom(rect.bottom() + dy)

        # Shift+drag on a corner handle locks the aspect ratio captured at
        # drag-start, keeping the opposite (anchored) corner exactly fixed.
        # Edge handles (top/bottom/left/right) only have one natural degree
        # of freedom, so aspect-lock is deliberately not applied there --
        # matches how most editors scope this feature to corner handles.
        if (
            handle in _CORNER_HANDLES
            and (modifiers & Qt.KeyboardModifier.ShiftModifier)
            and start.width() > 0 and start.height() > 0
        ):
            aspect = start.width() / start.height()
            target_w, target_h = rect.width(), rect.height()
            if abs(target_w - start.width()) >= abs(target_h - start.height()) * aspect:
                target_h = target_w / aspect
            else:
                target_w = target_h * aspect
            if "left" in handle:
                rect.setLeft(rect.right() - target_w)
            else:
                rect.setRight(rect.left() + target_w)
            if "top" in handle:
                rect.setTop(rect.bottom() - target_h)
            else:
                rect.setBottom(rect.top() + target_h)

        self.apply_geometry(x=rect.x(), y=rect.y(), width=rect.width(), height=rect.height(), snap=True)
        self._last_tooltip_time = show_resize_tooltip_throttled(
            self._last_tooltip_time, self.size().width(), self.size().height(),
        )

    # ------------------------------------------------------------------
    # Snap-to-grid while dragging (position, not resize)
    # ------------------------------------------------------------------
    def itemChange(self, change, value):
        if (
            change == QGraphicsItem.GraphicsItemChange.ItemPositionChange
            and self._snap_enabled_provider()
            and not self._suppress_position_snap
        ):
            grid = self._grid_size_provider()
            point: QPointF = value
            return QPointF(snap_to_grid(point.x(), grid), snap_to_grid(point.y(), grid))
        return super().itemChange(change, value)


class GroupBoundingBoxItem(QGraphicsItem):
    """
    FR-009/M-011: the single resize affordance shown for a multi-widget
    selection, instead of each member drawing its own handles. Scoped to
    same-parent selections only (DesignCanvasPanel is responsible for that
    check before constructing/showing one) -- scaling a container mid-drag
    would otherwise change the coordinate frame its own selected descendant
    is expressed in, a real feedback-loop hazard, not just extra code.

    Positioned/sized in *scene* coordinates always (not parented onto any
    member), since a same-parent group's shared parent could itself be
    nested arbitrarily deep -- members' own geometry writes convert back
    into their (shared) parent-local frame individually in
    `_perform_group_resize`.

    Deliberately not movable/selectable itself: a plain (non-handle) press
    is ignored so it falls through to whichever DesignWidgetItem is
    underneath, letting Qt's native multi-select "drag any member to move
    the whole group" keep working unmodified. Only handle-driven resize is
    this item's own responsibility.
    """

    def __init__(self, scene_rect: QRectF, members: list[DesignWidgetItem]) -> None:
        super().__init__()
        self._rect = QRectF(0, 0, scene_rect.width(), scene_rect.height())
        self.setPos(scene_rect.topLeft())
        self.setAcceptHoverEvents(True)
        self.setZValue(500)  # above members, below guide lines (z=1000)
        self._members: list[DesignWidgetItem] = members
        self._active_handle: str | None = None
        self._resize_start_scene_pos: QPointF | None = None
        self._resize_start_rect: QRectF | None = None
        self._member_starts: dict[str, tuple[float, float, float, float]] = {}
        self._last_tooltip_time = 0.0

    def set_members(self, members: list[DesignWidgetItem]) -> None:
        self._members = members

    def set_rect(self, scene_rect: QRectF) -> None:
        self.prepareGeometryChange()
        self._rect = QRectF(0, 0, scene_rect.width(), scene_rect.height())
        self.setPos(scene_rect.topLeft())

    def boundingRect(self) -> QRectF:
        m = HANDLE_SIZE
        return self._rect.adjusted(-m, -m, m, m)

    def paint(self, painter, option: QStyleOptionGraphicsItem, widget=None) -> None:
        palette = canvas_theme.current()
        pen = QPen(palette.SELECTION_COLOR, 1.5, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(self._rect)

        painter.setPen(QPen(palette.SELECTION_COLOR))
        painter.setBrush(QBrush(palette.HANDLE_FILL_COLOR))
        for handle_rect in handle_rects_for_size(self._rect.width(), self._rect.height()).values():
            painter.drawRect(handle_rect)

    def hoverMoveEvent(self, event) -> None:
        handle = handle_at_for_size(event.pos(), self._rect.width(), self._rect.height())
        if handle:
            self.setCursor(QCursor(_CURSOR_FOR_HANDLE[handle]))
        else:
            self.unsetCursor()
        super().hoverMoveEvent(event)

    def mousePressEvent(self, event) -> None:
        handle = handle_at_for_size(event.pos(), self._rect.width(), self._rect.height())
        if handle is None:
            event.ignore()  # let it fall through to the member item underneath
            return
        self._active_handle = handle
        self._resize_start_scene_pos = event.scenePos()
        self._resize_start_rect = QRectF(self.pos(), self._rect.size())
        self._last_tooltip_time = 0.0
        self._member_starts = {}
        for m in self._members:
            origin = m.mapToScene(QPointF(0, 0))
            self._member_starts[m.node.node_id] = (origin.x(), origin.y(), m.size().width(), m.size().height())
            m.setCacheMode(QGraphicsItem.CacheMode.NoCache)  # see DesignWidgetItem.mousePressEvent
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._active_handle is None:
            event.ignore()
            return
        self._perform_group_resize(event.scenePos())
        event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if self._active_handle is None:
            event.ignore()
            return
        self._active_handle = None
        for m in self._members:
            m.setCacheMode(QGraphicsItem.CacheMode.ItemCoordinateCache)
        QToolTip.hideText()
        event.accept()

    def _perform_group_resize(self, scene_pos: QPointF) -> None:
        assert self._resize_start_rect is not None and self._resize_start_scene_pos is not None
        dx = scene_pos.x() - self._resize_start_scene_pos.x()
        dy = scene_pos.y() - self._resize_start_scene_pos.y()
        rect = QRectF(self._resize_start_rect)

        handle = self._active_handle
        if "left" in handle:
            rect.setLeft(rect.left() + dx)
        if "right" in handle:
            rect.setRight(rect.right() + dx)
        if "top" in handle:
            rect.setTop(rect.top() + dy)
        if "bottom" in handle:
            rect.setBottom(rect.bottom() + dy)

        start = self._resize_start_rect
        scale_x = rect.width() / start.width() if start.width() else 1.0
        scale_y = rect.height() / start.height() if start.height() else 1.0

        for m in self._members:
            sx, sy, sw, sh = self._member_starts[m.node.node_id]
            new_scene_x = rect.x() + (sx - start.x()) * scale_x
            new_scene_y = rect.y() + (sy - start.y()) * scale_y
            new_w = sw * scale_x
            new_h = sh * scale_y
            parent = m.parentItem()
            target = parent.mapFromScene(QPointF(new_scene_x, new_scene_y)) if parent is not None else QPointF(new_scene_x, new_scene_y)
            m.apply_geometry(x=target.x(), y=target.y(), width=new_w, height=new_h, snap=True)

        self.set_rect(rect)
        self._last_tooltip_time = show_resize_tooltip_throttled(self._last_tooltip_time, rect.width(), rect.height())
