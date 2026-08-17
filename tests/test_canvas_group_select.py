"""
Regression tests for M2 (FR-009/M-011 multi-select group bounding box +
proportional resize). Needs PySide6 + a QApplication -- run with a real
display, or headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_canvas_group_select`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from pybeans.design.model import DesignDocument
from pybeans.ui.canvas_items import GroupBoundingBoxItem
from pybeans.ui.panels.design_canvas import DesignCanvasPanel

_app = QApplication.instance() or QApplication([])


def make_panel() -> tuple[DesignCanvasPanel, DesignDocument]:
    panel = DesignCanvasPanel(grid_size=1, snap_enabled=False)  # grid_size=1/snap off -> exact math, no rounding
    doc = DesignDocument(form_width=400, form_height=300)
    panel.load_document(doc)
    return panel, doc


def create_item(panel, node, parent_node):
    """Like panel._create_item(), but with the embedded QPushButton's own
    style-driven minimumSizeHint (~92x21) neutralized -- otherwise
    QGraphicsProxyWidget.resize() silently clamps to it, defeating exact
    geometry assertions (same issue documented in test_canvas_geometry.py)."""
    item = panel._create_item(node, parent_node)
    item.widget().setMinimumSize(1, 1)
    item.resize(node.width, node.height)
    return item


class GroupBoxAppearsOnlyForSameParentMultiSelect(unittest.TestCase):
    def test_two_top_level_items_selected_shows_group_box(self) -> None:
        panel, doc = make_panel()
        a = doc.add_widget("QPushButton", x=0, y=0, width=50, height=20)
        b = doc.add_widget("QPushButton", x=100, y=0, width=50, height=20)
        item_a, item_b = create_item(panel, a, doc.root), create_item(panel, b, doc.root)

        item_a.setSelected(True)
        item_b.setSelected(True)
        self.assertIsInstance(panel._group_box, GroupBoundingBoxItem)

    def test_mixed_parent_selection_shows_no_group_box(self) -> None:
        panel, doc = make_panel()
        container = doc.add_widget("QGroupBox", x=0, y=0, width=200, height=200)
        create_item(panel, container, doc.root)
        top_level = doc.add_widget("QPushButton", x=250, y=0, width=50, height=20)
        nested = doc.add_widget("QLabel", x=10, y=10, width=40, height=20, parent_id=container.node_id)
        item_top, item_nested = create_item(panel, top_level, doc.root), create_item(panel, nested, container)

        item_top.setSelected(True)
        item_nested.setSelected(True)
        self.assertIsNone(panel._group_box)

    def test_deselecting_back_to_one_removes_group_box(self) -> None:
        panel, doc = make_panel()
        a = doc.add_widget("QPushButton", x=0, y=0, width=50, height=20)
        b = doc.add_widget("QPushButton", x=100, y=0, width=50, height=20)
        item_a, item_b = create_item(panel, a, doc.root), create_item(panel, b, doc.root)
        item_a.setSelected(True)
        item_b.setSelected(True)
        self.assertIsNotNone(panel._group_box)

        panel.scene.clearSelection()
        item_a.setSelected(True)
        self.assertIsNone(panel._group_box)

    def test_group_box_union_rect_matches_members(self) -> None:
        panel, doc = make_panel()
        a = doc.add_widget("QPushButton", x=0, y=0, width=50, height=20)
        b = doc.add_widget("QPushButton", x=100, y=30, width=50, height=20)
        item_a, item_b = create_item(panel, a, doc.root), create_item(panel, b, doc.root)
        item_a.setSelected(True)
        item_b.setSelected(True)

        rect = panel._group_box.mapRectToScene(panel._group_box.boundingRect())
        # union of (0,0,50,20) and (100,30,50,20) -> (0,0) to (150,50)
        self.assertAlmostEqual(panel._group_box.pos().x(), 0.0)
        self.assertAlmostEqual(panel._group_box.pos().y(), 0.0)
        self.assertAlmostEqual(panel._group_box._rect.width(), 150.0)
        self.assertAlmostEqual(panel._group_box._rect.height(), 50.0)


class GroupResizeScalesMembersProportionally(unittest.TestCase):
    """Pure-math check on the group-resize transform: dragging the
    bottom_right handle to double the group's width/height must scale
    each member's position and size by the same factor, relative to the
    group's own origin -- not just uniformly shift them."""

    def test_doubling_group_size_doubles_each_members_offset_and_size(self) -> None:
        panel, doc = make_panel()
        a = doc.add_widget("QPushButton", x=0, y=0, width=50, height=20)
        b = doc.add_widget("QPushButton", x=100, y=30, width=50, height=20)
        item_a, item_b = create_item(panel, a, doc.root), create_item(panel, b, doc.root)
        item_a.setSelected(True)
        item_b.setSelected(True)

        box = panel._group_box
        # simulate pressing the bottom_right handle and dragging it to
        # exactly double the group's (150, 50) box to (300, 100)
        box._active_handle = "bottom_right"
        box._resize_start_scene_pos = QPointF(150, 50)
        box._resize_start_rect = box.mapRectToScene(box.boundingRect().adjusted(8, 8, -8, -8))
        box._member_starts = {
            a.node_id: (0.0, 0.0, 50.0, 20.0),
            b.node_id: (100.0, 30.0, 50.0, 20.0),
        }
        box._members = [item_a, item_b]

        box._perform_group_resize(QPointF(300, 100))  # drag handle to (300,100) -> 2x scale

        self.assertAlmostEqual(item_a.pos().x(), 0.0)
        self.assertAlmostEqual(item_a.pos().y(), 0.0)
        self.assertAlmostEqual(item_a.size().width(), 100.0)
        self.assertAlmostEqual(item_a.size().height(), 40.0)

        self.assertAlmostEqual(item_b.pos().x(), 200.0)
        self.assertAlmostEqual(item_b.pos().y(), 60.0)
        self.assertAlmostEqual(item_b.size().width(), 100.0)
        self.assertAlmostEqual(item_b.size().height(), 40.0)


class NudgeAndDragKeepGroupBoxInSync(unittest.TestCase):
    def test_nudge_selected_repositions_group_box(self) -> None:
        panel, doc = make_panel()
        a = doc.add_widget("QPushButton", x=0, y=0, width=50, height=20)
        b = doc.add_widget("QPushButton", x=100, y=0, width=50, height=20)
        item_a, item_b = create_item(panel, a, doc.root), create_item(panel, b, doc.root)
        item_a.setSelected(True)
        item_b.setSelected(True)

        from PySide6.QtCore import Qt
        panel.nudge_selected(Qt.Key.Key_Right, large_step=False)
        self.assertAlmostEqual(panel._group_box.pos().x(), 1.0)


if __name__ == "__main__":
    unittest.main()
