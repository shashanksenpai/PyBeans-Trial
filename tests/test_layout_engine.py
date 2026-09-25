"""
Tests for design/layout_engine.py's apply_layout() (FR-010) itself --
a real, pre-existing gap found while building Phase 13 Unit 2 (per-
container spacing/margin): grepping the whole tests/ tree turned up
zero direct pure-Python coverage of apply_layout()'s own per-mode
arrangement math before this file (only test_layout_engine_stacking.py
for the separate stack_below_existing(), plus indirect coverage via
tests/test_server_api.py). Pure Python -- run directly:
python tests/test_layout_engine.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.design.layout_engine import (
    DEFAULT_MARGIN,
    DEFAULT_SPACING,
    apply_layout,
    resolve_margin,
    resolve_spacing,
)
from pybeans.design.model import WidgetNode


def make_container(width=400, height=300, layout_mode="vertical", spacing=None, margin=None, children=None) -> WidgetNode:
    return WidgetNode(
        node_id="container", widget_type="QFrame", object_name="container",
        x=0, y=0, width=width, height=height,
        layout_mode=layout_mode, layout_spacing=spacing, layout_margin=margin,
        children=children or [],
    )


def make_child(node_id, x=0, y=0, width=100, height=30) -> WidgetNode:
    return WidgetNode(node_id=node_id, widget_type="QLabel", object_name=node_id, x=x, y=y, width=width, height=height)


class ResolveSpacingMargin(unittest.TestCase):
    def test_falls_back_to_module_defaults_when_unset(self) -> None:
        container = make_container(spacing=None, margin=None)
        self.assertEqual(resolve_spacing(container), DEFAULT_SPACING)
        self.assertEqual(resolve_margin(container), DEFAULT_MARGIN)

    def test_uses_the_container_s_own_value_when_set(self) -> None:
        container = make_container(spacing=20, margin=30)
        self.assertEqual(resolve_spacing(container), 20)
        self.assertEqual(resolve_margin(container), 30)

    def test_zero_is_a_real_value_not_treated_as_unset(self) -> None:
        # A naive `container.layout_spacing or DEFAULT_SPACING` would
        # wrongly fall back to the default here -- confirms the real
        # implementation checks `is not None`, not truthiness.
        container = make_container(spacing=0, margin=0)
        self.assertEqual(resolve_spacing(container), 0)
        self.assertEqual(resolve_margin(container), 0)


class ApplyLayoutDefaults(unittest.TestCase):
    """Default (unset spacing/margin) arrangement, one case per mode --
    confirms apply_layout()'s own baseline behavior, independent of
    Phase 13 Unit 2's new override machinery."""

    def test_vertical_stacks_children_at_the_default_margin_and_spacing(self) -> None:
        a, b = make_child("a", height=30), make_child("b", height=30)
        container = make_container(layout_mode="vertical", children=[a, b])
        apply_layout(container)
        self.assertEqual(a.x, DEFAULT_MARGIN)
        self.assertEqual(a.y, DEFAULT_MARGIN)
        self.assertEqual(b.y, DEFAULT_MARGIN + 30 + DEFAULT_SPACING)

    def test_horizontal_places_children_side_by_side(self) -> None:
        a, b = make_child("a", width=50), make_child("b", width=50)
        container = make_container(layout_mode="horizontal", children=[a, b])
        apply_layout(container)
        self.assertEqual(a.x, DEFAULT_MARGIN)
        self.assertEqual(b.x, DEFAULT_MARGIN + 50 + DEFAULT_SPACING)
        self.assertEqual(a.y, DEFAULT_MARGIN)

    def test_grid_wraps_into_columns_based_on_container_width(self) -> None:
        children = [make_child(str(i), width=50, height=20) for i in range(4)]
        container = make_container(width=120, layout_mode="grid", children=children)
        apply_layout(container)
        # available width ~120-2*12=96, cell 50+8 spacing -> 1 column fits with room, 2 doesn't quite
        self.assertEqual(children[0].x, children[1].x)  # same column -> stacked vertically
        self.assertNotEqual(children[0].y, children[1].y)

    def test_form_pairs_children_into_label_field_rows(self) -> None:
        label, field = make_child("label", height=20), make_child("field", height=24)
        container = make_container(layout_mode="form", children=[label, field])
        apply_layout(container)
        self.assertEqual(label.y, field.y)  # same row
        self.assertLess(label.x, field.x)  # label column, then field column

    def test_none_mode_is_a_no_op(self) -> None:
        a = make_child("a", x=5, y=5)
        container = make_container(layout_mode=None, children=[a])
        apply_layout(container)
        self.assertEqual((a.x, a.y), (5, 5))

    def test_unsupported_mode_raises(self) -> None:
        container = make_container(layout_mode="diagonal", children=[make_child("a")])
        with self.assertRaises(ValueError):
            apply_layout(container)


class ApplyLayoutWithCustomSpacingMargin(unittest.TestCase):
    """Phase 13 Unit 2: a container's own layout_spacing/layout_margin
    actually change the real arrangement math, not just get stored."""

    def test_custom_margin_shifts_the_first_child(self) -> None:
        a = make_child("a")
        container = make_container(layout_mode="vertical", margin=40, children=[a])
        apply_layout(container)
        self.assertEqual(a.x, 40)
        self.assertEqual(a.y, 40)

    def test_custom_spacing_changes_the_gap_between_children(self) -> None:
        a, b = make_child("a", height=30), make_child("b", height=30)
        container = make_container(layout_mode="vertical", spacing=50, children=[a, b])
        apply_layout(container)
        self.assertEqual(b.y - (a.y + a.height), 50)

    def test_explicit_call_site_arguments_still_override_the_container_s_own_fields(self) -> None:
        # stack_below_existing's internal shim relies on this: passing
        # explicit ints always wins over whatever's stored on the node.
        a = make_child("a")
        container = make_container(layout_mode="vertical", margin=40, children=[a])
        apply_layout(container, spacing=1, margin=99)
        self.assertEqual(a.x, 99)


if __name__ == "__main__":
    unittest.main()
