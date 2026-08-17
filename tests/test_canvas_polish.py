"""
Regression tests for M5 (polish pass): grid toggle, cursor-anchored zoom,
space+drag pan, and the right-click context menu's actions (bring to
front/back, reset size). Needs PySide6 + a QApplication -- run with a
real display, or headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_canvas_polish`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QEvent
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QApplication, QGraphicsView

from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec
from pybeans.ui.panels.design_canvas import DesignCanvasPanel

_app = QApplication.instance() or QApplication([])


def make_panel_with_widget(width=100, height=30):
    panel = DesignCanvasPanel(grid_size=10, snap_enabled=False)
    doc = DesignDocument(form_width=400, form_height=300)
    panel.load_document(doc)
    node = doc.add_widget(
        "QPushButton", x=50, y=50, width=width, height=height,
        properties=get_spec("QPushButton").default_properties(),
    )
    item = panel._create_item(node, doc.root)
    item.widget().setMinimumSize(1, 1)
    return panel, doc, item


class ZoomAnchoredUnderCursor(unittest.TestCase):
    def test_transformation_anchor_is_under_mouse(self) -> None:
        panel, _, _ = make_panel_with_widget()
        self.assertEqual(
            panel.view.transformationAnchor(),
            QGraphicsView.ViewportAnchor.AnchorUnderMouse,
        )


class GridToggle(unittest.TestCase):
    def test_toggling_action_flips_scene_show_grid(self) -> None:
        panel, _, _ = make_panel_with_widget()
        self.assertTrue(panel.scene.show_grid)
        panel.grid_toggle_action.setChecked(False)
        self.assertFalse(panel.scene.show_grid)
        panel.grid_toggle_action.setChecked(True)
        self.assertTrue(panel.scene.show_grid)

    def test_grid_drawn_dotted_while_drag_active(self) -> None:
        panel, _, _ = make_panel_with_widget()
        self.assertFalse(panel.scene.drag_active)

        class FakeEvent:
            def button(self):
                return Qt.MouseButton.LeftButton

        panel._on_scene_mouse_press(FakeEvent())
        self.assertTrue(panel.scene.drag_active)

        class FakeReleaseEvent:
            pass

        panel._on_scene_mouse_release(FakeReleaseEvent())
        self.assertFalse(panel.scene.drag_active)


class SpaceDragPans(unittest.TestCase):
    def test_space_press_switches_to_scroll_hand_drag(self) -> None:
        panel, _, _ = make_panel_with_widget()
        self.assertEqual(panel.view.dragMode(), QGraphicsView.DragMode.RubberBandDrag)

        press = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)
        panel.view.keyPressEvent(press)
        self.assertEqual(panel.view.dragMode(), QGraphicsView.DragMode.ScrollHandDrag)

        release = QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier)
        panel.view.keyReleaseEvent(release)
        self.assertEqual(panel.view.dragMode(), QGraphicsView.DragMode.RubberBandDrag)

    def test_autorepeat_space_does_not_toggle_again(self) -> None:
        panel, _, _ = make_panel_with_widget()
        press = QKeyEvent(QEvent.Type.KeyPress, Qt.Key.Key_Space, Qt.KeyboardModifier.NoModifier, autorep=True)
        panel.view.keyPressEvent(press)
        # autorepeat presses must be ignored -- dragMode stays unchanged
        self.assertEqual(panel.view.dragMode(), QGraphicsView.DragMode.RubberBandDrag)


class ContextMenuActions(unittest.TestCase):
    def test_bring_to_front_raises_above_all_siblings(self) -> None:
        panel, doc, item_a = make_panel_with_widget()
        node_b = doc.add_widget("QPushButton", x=200, y=50, width=100, height=30, properties=get_spec("QPushButton").default_properties())
        item_b = panel._create_item(node_b, doc.root)
        item_b.setZValue(5.0)

        panel._bring_to_front([item_a])
        self.assertGreater(item_a.zValue(), item_b.zValue())

    def test_send_to_back_lowers_below_all_siblings(self) -> None:
        panel, doc, item_a = make_panel_with_widget()
        node_b = doc.add_widget("QPushButton", x=200, y=50, width=100, height=30, properties=get_spec("QPushButton").default_properties())
        item_b = panel._create_item(node_b, doc.root)
        item_b.setZValue(-3.0)

        panel._send_to_back([item_a])
        self.assertLess(item_a.zValue(), item_b.zValue())

    def test_z_order_scoped_to_siblings_sharing_the_same_parent(self) -> None:
        panel, doc, top_level_item = make_panel_with_widget()
        container = doc.add_widget("QGroupBox", x=0, y=100, width=200, height=150, properties=get_spec("QGroupBox").default_properties())
        container_item = panel._create_item(container, doc.root)
        nested_node = doc.add_widget("QLabel", x=10, y=10, width=50, height=20, parent_id=container.node_id, properties=get_spec("QLabel").default_properties())
        nested_item = panel._create_item(nested_node, container)

        top_level_item.setZValue(100.0)  # deliberately high, must not affect the nested-only computation
        panel._bring_to_front([nested_item])
        # nested_item has no siblings under the same parent -> max(default=0.0) + 1
        self.assertEqual(nested_item.zValue(), 1.0)

    def test_reset_size_restores_widget_type_default(self) -> None:
        panel, doc, item = make_panel_with_widget(width=500, height=500)
        default_w, default_h = get_spec("QPushButton").default_size

        panel._reset_size([item])

        self.assertEqual(item.size().width(), default_w)
        self.assertEqual(item.size().height(), default_h)
        self.assertEqual(item.node.width, default_w)
        self.assertEqual(item.node.height, default_h)


if __name__ == "__main__":
    unittest.main()
