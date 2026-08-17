"""
Tests for design/layout_engine.py's stack_below_existing (FR-013):
positions AI-generated widgets below whatever's already in a
container without moving pre-existing children. Pure Python -- run
directly: python tests/test_layout_engine_stacking.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.design.layout_engine import DEFAULT_MARGIN, stack_below_existing
from pybeans.design.model import WidgetNode


def make_container(width=400, height=300, children=None) -> WidgetNode:
    return WidgetNode(
        node_id="container", widget_type="QFrame", object_name="container",
        x=0, y=0, width=width, height=height, children=children or [],
    )


def make_child(node_id, x=0, y=0, width=100, height=30) -> WidgetNode:
    return WidgetNode(node_id=node_id, widget_type="QLabel", object_name=node_id, x=x, y=y, width=width, height=height)


class StackBelowExisting(unittest.TestCase):
    def test_empty_container_places_at_margin(self) -> None:
        container = make_container()
        new_children = [make_child("a"), make_child("b")]
        container.children = list(new_children)
        stack_below_existing(container, new_children)
        self.assertEqual(new_children[0].y, DEFAULT_MARGIN)

    def test_non_empty_container_places_below_existing_bottom(self) -> None:
        existing = make_child("existing", x=10, y=10, width=100, height=40)
        container = make_container(children=[existing])
        new_children = [make_child("a"), make_child("b")]
        container.children.extend(new_children)

        stack_below_existing(container, new_children)

        existing_bottom = existing.y + existing.height
        self.assertGreaterEqual(new_children[0].y, existing_bottom)
        self.assertEqual(new_children[0].y, existing_bottom + DEFAULT_MARGIN)

    def test_pre_existing_children_untouched(self) -> None:
        existing = make_child("existing", x=15, y=20, width=100, height=40)
        container = make_container(children=[existing])
        new_children = [make_child("a")]
        container.children.extend(new_children)

        stack_below_existing(container, new_children)

        self.assertEqual(existing.x, 15)
        self.assertEqual(existing.y, 20)
        self.assertEqual(existing.width, 100)
        self.assertEqual(existing.height, 40)

    def test_container_layout_mode_untouched(self) -> None:
        container = make_container()
        self.assertIsNone(container.layout_mode)
        new_children = [make_child("a")]
        container.children = list(new_children)
        stack_below_existing(container, new_children, mode="vertical")
        self.assertIsNone(container.layout_mode)

    def test_new_children_do_not_overlap_vertically(self) -> None:
        container = make_container()
        new_children = [make_child("a", height=30), make_child("b", height=30), make_child("c", height=30)]
        container.children = list(new_children)
        stack_below_existing(container, new_children, mode="vertical")
        for first, second in zip(new_children, new_children[1:]):
            self.assertGreaterEqual(second.y, first.y + first.height)

    def test_empty_new_children_is_a_noop(self) -> None:
        container = make_container()
        stack_below_existing(container, [])  # must not raise
        self.assertEqual(container.height, 300)

    def test_grows_container_height_when_stack_extends_past_it(self) -> None:
        container = make_container(height=50)
        new_children = [make_child("a", height=40), make_child("b", height=40)]
        container.children = list(new_children)
        stack_below_existing(container, new_children, mode="vertical")
        self.assertGreater(container.height, 50)


if __name__ == "__main__":
    unittest.main()
