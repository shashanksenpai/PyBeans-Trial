"""
Regression tests for the unified DesignWidgetItem.apply_geometry() (FR-009):
fixes a real bug where itemChange()'s grid-snap-on-setPos() unconditionally
re-snapped ANY position write, including a keyboard nudge's exact 1px delta
(silently making 1px nudges a no-op whenever grid-snap was enabled) and an
alignment-guide's precise sibling-aligned position.

Needs PySide6 + a QApplication. Run with a real display, or headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_canvas_geometry`
(see CLAUDE.md's Testing section).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtWidgets import QApplication

from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec
from pybeans.ui.canvas_items import DesignWidgetItem, MIN_WIDGET_SIZE
from pybeans.ui.widget_factory import create_widget_instance

_app = QApplication.instance() or QApplication([])


def make_item(x=50, y=50, width=100, height=30, grid_size=10, snap_enabled=True) -> tuple[DesignWidgetItem, "DesignDocument.__class__"]:
    doc = DesignDocument(form_width=400, form_height=300)
    props = get_spec("QPushButton").default_properties()
    node = doc.add_widget("QPushButton", x=x, y=y, width=width, height=height, properties=props)
    inner = create_widget_instance("QPushButton", props)
    item = DesignWidgetItem(node, inner, lambda: grid_size, lambda: snap_enabled)
    return item, node


class NudgeSurvivesGridSnap(unittest.TestCase):
    """Regression test: DesignWidgetItem.itemChange() used to re-snap ANY
    setPos() to the grid, including a nudge's exact pixel delta -- so a
    1px arrow-key nudge on a grid-aligned widget was silently a no-op
    whenever grid-snap was enabled."""

    def test_single_1px_nudge_moves_by_exactly_1px(self) -> None:
        item, node = make_item(x=50, y=50, grid_size=10, snap_enabled=True)
        item.apply_geometry(x=item.pos().x() + 1, y=item.pos().y(), snap=False)
        self.assertEqual(item.pos().x(), 51.0)
        self.assertEqual(node.x, 51.0)

    def test_three_1px_nudges_accumulate_to_3px(self) -> None:
        item, node = make_item(x=50, y=50, grid_size=10, snap_enabled=True)
        for _ in range(3):
            item.apply_geometry(x=item.pos().x() + 1, y=item.pos().y(), snap=False)
        self.assertEqual(item.pos().x(), 53.0)
        self.assertEqual(node.x, 53.0)

    def test_10px_shift_nudge_also_survives(self) -> None:
        item, node = make_item(x=50, y=50, grid_size=10, snap_enabled=True)
        item.apply_geometry(x=item.pos().x() + 10, y=item.pos().y() + 10, snap=False)
        self.assertEqual((item.pos().x(), item.pos().y()), (60.0, 60.0))


class GuideSnapPositionNotRegridded(unittest.TestCase):
    """A guide-computed position (e.g. aligning to a sibling's edge at a
    non-grid-aligned coordinate) must land exactly where the alignment
    guide says, not get pulled back onto the grid."""

    def test_off_grid_guide_target_is_applied_exactly(self) -> None:
        item, node = make_item(x=50, y=50, grid_size=10, snap_enabled=True)
        # 53/77 are deliberately not multiples of 10
        item.apply_geometry(x=53.0, y=77.0, snap=False)
        self.assertEqual((item.pos().x(), item.pos().y()), (53.0, 77.0))
        self.assertEqual((node.x, node.y), (53.0, 77.0))


class ResizeStillSnapsAndClampsMinSize(unittest.TestCase):
    """apply_geometry(snap=True) is what resize uses -- must still grid-snap
    and enforce MIN_WIDGET_SIZE, matching pre-refactor _perform_resize
    behavior exactly."""

    def test_resize_grid_snaps(self) -> None:
        item, node = make_item(x=50, y=50, width=100, height=30, grid_size=10, snap_enabled=True)
        item.apply_geometry(x=53, y=57, width=147, height=33, snap=True)
        self.assertEqual((item.pos().x(), item.pos().y()), (50.0, 60.0))
        self.assertEqual((item.size().width(), item.size().height()), (150.0, 30.0))

    def test_resize_enforces_minimum_size(self) -> None:
        item, node = make_item(x=50, y=50, width=100, height=30, grid_size=10, snap_enabled=True)
        # QGraphicsProxyWidget.resize() also honors the embedded QPushButton's
        # own style-driven minimumSizeHint() (92x21 for "Button" text) unless
        # an explicit non-zero minimumSize() is set, which would otherwise
        # mask our MIN_WIDGET_SIZE clamp -- override it so this test isolates
        # apply_geometry()'s own floor logic (max(MIN_WIDGET_SIZE, ...)).
        item.widget().setMinimumSize(1, 1)
        item.apply_geometry(x=50, y=50, width=2, height=2, snap=True)
        self.assertEqual(item.size().width(), MIN_WIDGET_SIZE)
        self.assertEqual(item.size().height(), MIN_WIDGET_SIZE)

    def test_resize_without_snap_enabled_applies_raw_values(self) -> None:
        item, node = make_item(x=50, y=50, width=100, height=30, grid_size=10, snap_enabled=False)
        item.apply_geometry(x=51, y=52, width=123, height=45, snap=True)
        self.assertEqual((item.pos().x(), item.pos().y()), (51.0, 52.0))
        self.assertEqual((item.size().width(), item.size().height()), (123.0, 45.0))


class ShiftDragAspectRatioLock(unittest.TestCase):
    """_perform_resize's Shift+drag aspect-ratio lock. Driven via a direct
    call (not QTest.mouseMove) because QTest's mouseMove() has no modifiers
    parameter -- there is no way to simulate "Shift held during a mouse
    move" through that API, confirmed while testing this feature."""

    def test_corner_handle_shift_drag_preserves_start_aspect_ratio(self) -> None:
        item, node = make_item(x=50, y=50, width=100, height=50, grid_size=10, snap_enabled=False)
        item.widget().setMinimumSize(1, 1)
        item._active_handle = "bottom_right"
        item._resize_start_scene_pos = QPointF(150, 100)
        item._resize_start_rect = QRectF(50, 50, 100, 50)  # aspect ratio 2.0

        item._perform_resize(QPointF(250, 250), Qt.KeyboardModifier.ShiftModifier)

        self.assertAlmostEqual(node.width / node.height, 2.0)

    def test_edge_handle_ignores_shift_aspect_lock(self) -> None:
        item, node = make_item(x=50, y=50, width=100, height=50, grid_size=10, snap_enabled=False)
        item.widget().setMinimumSize(1, 1)
        item._active_handle = "right"
        item._resize_start_scene_pos = QPointF(150, 100)
        item._resize_start_rect = QRectF(50, 50, 100, 50)

        item._perform_resize(QPointF(250, 100), Qt.KeyboardModifier.ShiftModifier)

        # edge handles have one degree of freedom -- aspect lock is scoped
        # to corner handles only, height must stay untouched
        self.assertAlmostEqual(node.width, 200.0)
        self.assertAlmostEqual(node.height, 50.0)

    def test_without_shift_aspect_ratio_not_locked(self) -> None:
        item, node = make_item(x=50, y=50, width=100, height=50, grid_size=10, snap_enabled=False)
        item.widget().setMinimumSize(1, 1)
        item._active_handle = "bottom_right"
        item._resize_start_scene_pos = QPointF(150, 100)
        item._resize_start_rect = QRectF(50, 50, 100, 50)

        item._perform_resize(QPointF(250, 250))  # no modifiers

        self.assertAlmostEqual(node.width, 200.0)
        self.assertAlmostEqual(node.height, 200.0)


class ApplyGeometryLeavesOmittedAxesUnchanged(unittest.TestCase):
    def test_only_x_given_leaves_y_width_height(self) -> None:
        item, node = make_item(x=50, y=50, width=100, height=30, grid_size=10, snap_enabled=False)
        item.apply_geometry(x=80, snap=False)
        self.assertEqual(item.pos().x(), 80.0)
        self.assertEqual(item.pos().y(), 50.0)
        self.assertEqual((item.size().width(), item.size().height()), (100.0, 30.0))


if __name__ == "__main__":
    unittest.main()
