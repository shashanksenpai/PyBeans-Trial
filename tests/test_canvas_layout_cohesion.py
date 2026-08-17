"""
Regression tests for M1 (FR-010 layout cohesion on drop, FR-012 recursive
alignment guides, drop-zone hover highlighting). Needs PySide6 + a
QApplication -- run with a real display, or headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_canvas_layout_cohesion`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt, QPointF
from PySide6.QtWidgets import QApplication

from pybeans.design.layout_engine import DEFAULT_MARGIN
from pybeans.design.model import DesignDocument
from pybeans.ui.panels.design_canvas import DesignCanvasPanel

_app = QApplication.instance() or QApplication([])


class _FakeLeftButtonMoveEvent:
    """Duck-typed stand-in for a QGraphicsSceneMouseEvent -- _on_scene_mouse_move
    only ever calls .buttons() on it."""

    def buttons(self) -> Qt.MouseButton:
        return Qt.MouseButton.LeftButton


def make_panel() -> tuple[DesignCanvasPanel, DesignDocument]:
    panel = DesignCanvasPanel(grid_size=10, snap_enabled=True)
    doc = DesignDocument(form_width=400, form_height=300)
    panel.load_document(doc)
    return panel, doc


class DropIntoActiveLayoutPositionsImmediately(unittest.TestCase):
    def test_widget_dropped_into_vertical_layout_container_is_positioned_by_layout(self) -> None:
        panel, doc = make_panel()
        container = doc.add_widget("QGroupBox", x=0, y=0, width=300, height=200)
        panel._create_item(container, doc.root)
        container.layout_mode = "vertical"

        # click deep inside the container, nowhere near where a vertical
        # layout's first child would actually land (margin, margin)
        node = panel.add_widget_at("QPushButton", QPointF(150, 150))

        self.assertIsNotNone(node)
        self.assertEqual(doc.parent_of(node.node_id).node_id, container.node_id)
        # layout_engine._apply_vertical places the first child at (margin, margin)
        self.assertEqual((node.x, node.y), (DEFAULT_MARGIN, DEFAULT_MARGIN))

    def test_widget_dropped_into_container_without_layout_keeps_raw_drop_position(self) -> None:
        panel, doc = make_panel()
        container = doc.add_widget("QGroupBox", x=0, y=0, width=300, height=200)
        panel._create_item(container, doc.root)
        # layout_mode intentionally left None

        node = panel.add_widget_at("QPushButton", QPointF(150, 150))
        self.assertEqual((node.x, node.y), (150.0, 150.0))


class RecursiveAlignmentGuides(unittest.TestCase):
    def test_nested_widget_snaps_to_nested_siblings_top_edge(self) -> None:
        panel, doc = make_panel()
        container = doc.add_widget("QGroupBox", x=0, y=0, width=300, height=300)
        panel._create_item(container, doc.root)

        anchor = doc.add_widget("QLabel", x=10, y=10, width=50, height=20, parent_id=container.node_id)
        panel._create_item(anchor, container)
        moving = doc.add_widget("QLabel", x=60, y=13, width=50, height=20, parent_id=container.node_id)
        moving_item = panel._create_item(moving, container)

        panel.scene.clearSelection()
        moving_item.setSelected(True)
        panel._on_scene_mouse_move(_FakeLeftButtonMoveEvent())

        # anchor's top edge is at scene y=10 (container is top-level at 0,0);
        # moving's y=13 is within the 6px threshold -> should snap to 10
        self.assertEqual(moving_item.pos().y(), 10.0)
        self.assertTrue(len(panel._guide_items) > 0)

    def test_moving_item_not_compared_against_its_own_descendant(self) -> None:
        panel, doc = make_panel()
        container = doc.add_widget("QGroupBox", x=0, y=0, width=300, height=300)
        container_item = panel._create_item(container, doc.root)
        child = doc.add_widget("QLabel", x=1, y=1, width=20, height=20, parent_id=container.node_id)
        panel._create_item(child, container)

        panel.scene.clearSelection()
        container_item.setSelected(True)
        # container starts at (0,0); its own child sits at local (1,1) i.e.
        # scene (1,1) too -- without the descendant exclusion this would
        # produce a spurious near-zero-distance guide match against itself
        panel._on_scene_mouse_move(_FakeLeftButtonMoveEvent())
        self.assertEqual(len(panel._guide_items), 0)


class DropZoneHoverHighlight(unittest.TestCase):
    def test_hovering_over_container_sets_it_as_target_and_shows_highlight(self) -> None:
        panel, doc = make_panel()
        container = doc.add_widget("QGroupBox", x=0, y=0, width=300, height=200)
        panel._create_item(container, doc.root)

        panel._on_drag_move(QPointF(150, 100))
        self.assertEqual(panel._drop_target_node_id, container.node_id)
        self.assertIsNotNone(panel._drop_highlight)
        self.assertTrue(panel._drop_highlight.isVisible())

    def test_hovering_outside_any_container_targets_root(self) -> None:
        panel, doc = make_panel()
        container = doc.add_widget("QGroupBox", x=0, y=0, width=100, height=100)
        panel._create_item(container, doc.root)

        panel._on_drag_move(QPointF(350, 250))  # outside the container, inside the form
        self.assertEqual(panel._drop_target_node_id, "root")

    def test_clear_drop_highlight_hides_it(self) -> None:
        panel, doc = make_panel()
        container = doc.add_widget("QGroupBox", x=0, y=0, width=300, height=200)
        panel._create_item(container, doc.root)
        panel._on_drag_move(QPointF(150, 100))

        panel._clear_drop_highlight()
        self.assertIsNone(panel._drop_target_node_id)
        self.assertFalse(panel._drop_highlight.isVisible())

    def test_same_target_does_not_recreate_highlight_item(self) -> None:
        panel, doc = make_panel()
        container = doc.add_widget("QGroupBox", x=0, y=0, width=300, height=200)
        panel._create_item(container, doc.root)

        panel._on_drag_move(QPointF(120, 90))
        first_highlight = panel._drop_highlight
        panel._on_drag_move(QPointF(140, 110))  # still inside the same container
        self.assertIs(panel._drop_highlight, first_highlight)


if __name__ == "__main__":
    unittest.main()
