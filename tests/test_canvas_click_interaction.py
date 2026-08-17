"""
Regression tests for a real interaction bug reported after the M0-M5
canvas UX pass: plain click-to-select and click-drag-to-move never
worked at all through actual mouse events (only resize did, and only
programmatic item.setSelected() calls used in earlier tests masked it).

Root cause: QGraphicsProxyWidget overrides mousePressEvent/mouseMoveEvent
to forward events to the embedded widget hierarchy and does NOT chain up
to QGraphicsItem's own ItemIsSelectable/ItemIsMovable default behavior --
even when the inner widget is fully mouse-transparent. Confirmed by
tracing real QTest-driven events through the actual view pipeline (see
PROJECT_CONTEXT.md). Fixed by implementing select-on-click and
move-on-drag explicitly in DesignWidgetItem instead of relying on
super().mousePressEvent()/mouseMoveEvent().

Also covers the resize-handle hit-test tolerance widening (HANDLE_SIZE
8px was too small a target for a real mouse; HANDLE_HIT_SIZE is 16px).

Needs PySide6 + a QApplication and drives real mouse events through the
actual view/viewport (not just programmatic item.setSelected() calls,
which would not have caught this bug) -- run with a real display, or
headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_canvas_click_interaction`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec
from pybeans.ui.canvas_items import HANDLE_SIZE, HANDLE_HIT_SIZE
from pybeans.ui.panels.design_canvas import DesignCanvasPanel

_app = QApplication.instance() or QApplication([])


def make_shown_panel(grid_size=10, snap_enabled=False):
    panel = DesignCanvasPanel(grid_size=grid_size, snap_enabled=snap_enabled)
    doc = DesignDocument(form_width=400, form_height=300)
    panel.load_document(doc)
    panel.resize(700, 600)
    panel.show()
    QTest.qWaitForWindowExposed(panel)
    _app.processEvents()
    return panel, doc


def add_button(doc, panel, x, y, width=100, height=30, object_name=None):
    node = doc.add_widget(
        "QPushButton", x=x, y=y, width=width, height=height,
        object_name=object_name, properties=get_spec("QPushButton").default_properties(),
    )
    item = panel._create_item(node, doc.root)
    item.widget().setMinimumSize(1, 1)
    return node, item


def body_viewport_pos(panel, node):
    center_scene = QPointF(node.x + node.width / 2, node.y + node.height / 2)
    return panel.view.mapFromScene(center_scene)


class PlainClickSelects(unittest.TestCase):
    def test_click_on_unselected_widget_selects_it(self) -> None:
        panel, doc = make_shown_panel()
        node, item = add_button(doc, panel, 50, 50)
        pos = body_viewport_pos(panel, node)

        self.assertFalse(item.isSelected())
        QTest.mousePress(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
        _app.processEvents()
        QTest.mouseRelease(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
        _app.processEvents()
        self.assertTrue(item.isSelected())

    def test_click_on_a_different_widget_deselects_the_first(self) -> None:
        panel, doc = make_shown_panel()
        node_a, item_a = add_button(doc, panel, 50, 50)
        node_b, item_b = add_button(doc, panel, 250, 50)
        item_a.setSelected(True)

        pos_b = body_viewport_pos(panel, node_b)
        QTest.mousePress(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos_b)
        _app.processEvents()
        QTest.mouseRelease(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos_b)
        _app.processEvents()

        self.assertFalse(item_a.isSelected())
        self.assertTrue(item_b.isSelected())

    def test_ctrl_click_adds_to_selection_without_clearing(self) -> None:
        panel, doc = make_shown_panel()
        node_a, item_a = add_button(doc, panel, 50, 50)
        node_b, item_b = add_button(doc, panel, 250, 50)
        item_a.setSelected(True)

        pos_b = body_viewport_pos(panel, node_b)
        QTest.mousePress(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, pos_b)
        _app.processEvents()
        QTest.mouseRelease(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ControlModifier, pos_b)
        _app.processEvents()

        self.assertTrue(item_a.isSelected())
        self.assertTrue(item_b.isSelected())

    def test_clicking_an_already_selected_widget_keeps_it_selected(self) -> None:
        panel, doc = make_shown_panel()
        node, item = add_button(doc, panel, 50, 50)
        item.setSelected(True)
        pos = body_viewport_pos(panel, node)

        QTest.mousePress(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
        _app.processEvents()
        self.assertTrue(item.isSelected())
        QTest.mouseRelease(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
        _app.processEvents()


class ClickDragMoves(unittest.TestCase):
    def test_drag_moves_widget_by_the_dragged_delta(self) -> None:
        panel, doc = make_shown_panel(snap_enabled=False)
        node, item = add_button(doc, panel, 50, 50)
        start_vp = body_viewport_pos(panel, node)

        QTest.mousePress(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start_vp)
        _app.processEvents()
        target_scene = QPointF(node.x + node.width / 2 + 40, node.y + node.height / 2 + 20)
        target_vp = panel.view.mapFromScene(target_scene)
        for frac in (0.25, 0.5, 0.75, 1.0):
            mid = start_vp + (target_vp - start_vp) * frac
            QTest.mouseMove(panel.view.viewport(), mid)
            _app.processEvents()
        QTest.mouseRelease(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target_vp)
        _app.processEvents()

        self.assertAlmostEqual(item.pos().x(), 90.0, delta=1.0)
        self.assertAlmostEqual(item.pos().y(), 70.0, delta=1.0)
        self.assertAlmostEqual(node.x, 90.0, delta=1.0)
        self.assertAlmostEqual(node.y, 70.0, delta=1.0)

    def test_drag_respects_grid_snap_when_enabled(self) -> None:
        panel, doc = make_shown_panel(grid_size=10, snap_enabled=True)
        node, item = add_button(doc, panel, 50, 50)
        start_vp = body_viewport_pos(panel, node)

        QTest.mousePress(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start_vp)
        _app.processEvents()
        # drag by an off-grid amount (+43, +17) -- should land on a multiple of 10
        target_scene = QPointF(node.x + node.width / 2 + 43, node.y + node.height / 2 + 17)
        target_vp = panel.view.mapFromScene(target_scene)
        QTest.mouseMove(panel.view.viewport(), target_vp)
        _app.processEvents()
        QTest.mouseRelease(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target_vp)
        _app.processEvents()

        self.assertEqual(node.x % 10, 0)
        self.assertEqual(node.y % 10, 0)


class ResizeHandleHitTolerance(unittest.TestCase):
    def test_hit_size_is_wider_than_visual_size(self) -> None:
        self.assertGreater(HANDLE_HIT_SIZE, HANDLE_SIZE)

    def test_click_near_but_not_exactly_on_corner_still_triggers_resize(self) -> None:
        panel, doc = make_shown_panel(snap_enabled=False)
        node, item = add_button(doc, panel, 50, 50, width=100, height=30)
        panel.scene.clearSelection()
        item.setSelected(True)
        _app.processEvents()

        # 5px off the exact bottom-right corner (100,30 in local coords) --
        # old HANDLE_SIZE=8 (half=4) hit-tolerance would have missed this;
        # HANDLE_HIT_SIZE=16 (half=8) should catch it.
        near_corner_scene = QPointF(node.x + node.width + 5, node.y + node.height + 5)
        near_corner_vp = panel.view.mapFromScene(near_corner_scene)

        QTest.mousePress(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, near_corner_vp)
        _app.processEvents()
        self.assertEqual(item._active_handle, "bottom_right")
        QTest.mouseRelease(panel.view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, near_corner_vp)
        _app.processEvents()


if __name__ == "__main__":
    unittest.main()
