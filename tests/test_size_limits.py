"""
Phase 13 Unit 4: per-widget min/max width-height -- the pure-Python layer.

Covers design/size_limits.py itself, the four WidgetNode fields'
serialization, DesignDocument.resize_widget's clamp, and
layout_engine.apply_layout()'s handling (children clamped before they
are measured; "stretch" growth capped at the child's max). Codegen,
the server and real-Qt parity have their own test files.
Pure Python -- run directly: python tests/test_size_limits.py
"""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.design.layout_engine import apply_layout
from pybeans.design.model import DesignDocument, WidgetNode
from pybeans.design.size_limits import (
    SizeLimits,
    clamp_dimension,
    clamp_size,
    resolve_limits,
    validate_limits,
)


def node(width=100, height=30, **limits) -> WidgetNode:
    return WidgetNode(
        node_id="n", widget_type="QPushButton", object_name="n",
        x=0, y=0, width=width, height=height, **limits,
    )


def container(mode="vertical", width=400, height=300, children=None, **fields) -> WidgetNode:
    return WidgetNode(
        node_id="c", widget_type="QFrame", object_name="c", x=0, y=0, width=width, height=height,
        layout_mode=mode, children=children or [], **fields,
    )


class ResolveLimits(unittest.TestCase):
    def test_a_node_without_limits_is_unconstrained(self) -> None:
        self.assertEqual(resolve_limits(node()), SizeLimits(None, None, None, None))

    def test_valid_limits_pass_through_as_floats(self) -> None:
        got = resolve_limits(node(min_width=50, max_width=200, min_height=10, max_height=80))
        self.assertEqual(got, SizeLimits(50.0, 200.0, 10.0, 80.0))

    def test_unusable_stored_values_degrade_to_unconstrained(self) -> None:
        # A hand-edited project file must never crash resize/layout/codegen.
        for bad in (0, -5, True, "wide", math.nan, math.inf, [1]):
            with self.subTest(bad=bad):
                self.assertEqual(resolve_limits(node(min_width=bad, max_height=bad)), SizeLimits())

    def test_min_greater_than_max_resolves_with_the_minimum_winning(self) -> None:
        got = resolve_limits(node(min_width=200, max_width=100))
        self.assertEqual((got.min_width, got.max_width), (200.0, 200.0))


class ValidateLimits(unittest.TestCase):
    def test_accepts_none_and_ordered_values(self) -> None:
        validate_limits(None, None, None, None)
        validate_limits(10, 10, 5, 50)  # min == max is allowed (a fixed size)
        validate_limits(None, 100, 20, None)

    def test_rejects_non_positive_and_non_numeric(self) -> None:
        for bad in (0, -1, True, "5", math.nan, math.inf):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_limits(bad, None, None, None)

    def test_rejects_min_greater_than_max_on_either_axis(self) -> None:
        with self.assertRaises(ValueError):
            validate_limits(200, 100, None, None)
        with self.assertRaises(ValueError):
            validate_limits(None, None, 80, 40)


class Clamping(unittest.TestCase):
    def test_clamp_dimension(self) -> None:
        self.assertEqual(clamp_dimension(50, 60, 100), 60)
        self.assertEqual(clamp_dimension(150, 60, 100), 100)
        self.assertEqual(clamp_dimension(80, 60, 100), 80)
        self.assertEqual(clamp_dimension(150, None, None), 150)

    def test_an_unconstrained_value_is_returned_untouched_and_keeps_its_type(self) -> None:
        self.assertIsInstance(clamp_dimension(150, None, None), int)

    def test_clamp_size_applies_each_axis_independently(self) -> None:
        n = node(max_width=120, min_height=40)
        self.assertEqual(clamp_size(n, 500, 10), (120.0, 40.0))
        self.assertEqual(clamp_size(node(), 500, 10), (500, 10))


class Serialization(unittest.TestCase):
    def test_round_trip_preserves_all_four(self) -> None:
        original = node(min_width=10, max_width=20, min_height=30, max_height=40)
        restored = WidgetNode.from_dict(original.to_dict())
        self.assertEqual(
            (restored.min_width, restored.max_width, restored.min_height, restored.max_height),
            (10, 20, 30, 40),
        )

    def test_an_old_payload_without_the_keys_loads_as_unconstrained(self) -> None:
        payload = node().to_dict()
        for key in ("min_width", "max_width", "min_height", "max_height"):
            del payload[key]
        restored = WidgetNode.from_dict(payload)
        self.assertEqual(resolve_limits(restored), SizeLimits())


class ResizeWidgetClamps(unittest.TestCase):
    @staticmethod
    def _add(doc, limits):
        child = doc.add_widget("QPushButton", x=0, y=0, width=100, height=30)
        for key, value in limits.items():
            setattr(child, key, value)
        return child

    def test_resize_above_max_is_clamped(self) -> None:
        doc = DesignDocument()
        child = self._add(doc, {"max_width": 150, "max_height": 60})
        doc.resize_widget(child.node_id, 400, 400)
        self.assertEqual((child.width, child.height), (150.0, 60.0))

    def test_resize_below_min_is_clamped(self) -> None:
        doc = DesignDocument()
        child = self._add(doc, {"min_width": 80, "min_height": 25})
        doc.resize_widget(child.node_id, 20, 10)
        self.assertEqual((child.width, child.height), (80.0, 25.0))

    def test_without_limits_behavior_is_unchanged(self) -> None:
        doc = DesignDocument()
        child = self._add(doc, {})
        doc.resize_widget(child.node_id, 321, 4)
        self.assertEqual((child.width, child.height), (321, 8.0))  # the existing 8px floor

    def test_a_max_below_the_8px_floor_is_honored(self) -> None:
        doc = DesignDocument()
        child = self._add(doc, {"max_height": 5})
        doc.resize_widget(child.node_id, 100, 100)
        self.assertEqual(child.height, 5.0)


class EngineClampsChildren(unittest.TestCase):
    def test_vertical_stretch_is_capped_at_max_width_and_stays_at_the_margin(self) -> None:
        capped = node(width=100, height=30, max_width=150)
        plain = node(width=100, height=30)
        plain.node_id = "p"
        apply_layout(container("vertical", width=400, children=[capped, plain]))
        self.assertEqual((capped.x, capped.width), (12, 150.0))
        self.assertEqual((plain.x, plain.width), (12, 376))  # untouched sibling still fills

    def test_stretch_is_floored_at_min_width(self) -> None:
        wide_min = node(width=100, min_width=500)
        apply_layout(container("vertical", width=400, children=[wide_min]))
        self.assertEqual(wide_min.width, 500.0)

    def test_horizontal_stretch_is_capped_at_max_height(self) -> None:
        capped = node(width=100, height=30, max_height=50)
        apply_layout(container("horizontal", height=300, children=[capped]))
        self.assertEqual((capped.y, capped.height), (12, 50.0))

    def test_an_out_of_range_child_is_clamped_before_main_axis_positions_are_computed(self) -> None:
        # 300px tall but max 40: the stack must be laid out with 40, so the
        # second child starts at 12 + 40 + 8, not 12 + 300 + 8.
        tall = node(width=100, height=300, max_height=40)
        second = node(width=100, height=30)
        second.node_id = "s"
        apply_layout(container("vertical", height=400, children=[tall, second]))
        self.assertEqual(tall.height, 40.0)
        self.assertEqual(second.y, 12 + 40 + 8)

    def test_container_grows_using_the_clamped_sizes(self) -> None:
        kids = []
        for i in range(3):
            k = node(width=100, height=200, max_height=30)
            k.node_id = f"k{i}"
            kids.append(k)
        c = container("vertical", height=50, children=kids)
        apply_layout(c)
        self.assertEqual(c.height, 12 * 2 + 3 * 30 + 2 * 8)

    def test_alignment_uses_the_clamped_size(self) -> None:
        capped = node(width=300, max_width=100)
        apply_layout(container("vertical", width=400, children=[capped], layout_align="center"))
        self.assertEqual(capped.width, 100.0)
        self.assertEqual(capped.x, 12 + round((376 - 100) / 2))

    def test_grid_cell_size_comes_from_the_clamped_children(self) -> None:
        # Unclamped, the 300px child makes cells 300 wide -> 1 column; clamped
        # to 100 the three children fit side by side in a 400px container.
        kids = []
        for i in range(3):
            k = node(width=300 if i == 0 else 100, height=30, max_width=100)
            k.node_id = f"g{i}"
            kids.append(k)
        apply_layout(container("grid", width=400, children=kids))
        self.assertEqual([k.y for k in kids], [12, 12, 12])

    def test_form_field_width_is_capped(self) -> None:
        label, field = node(width=80), node(width=100, max_width=140)
        field.node_id = "f"
        apply_layout(container("form", width=500, children=[label, field]))
        self.assertEqual(field.width, 140.0)
        self.assertEqual(label.width, 120)

    def test_no_limits_leaves_engine_output_unchanged(self) -> None:
        a, b = node(width=100, height=30), node(width=100, height=30)
        b.node_id = "b"
        apply_layout(container("vertical", width=400, children=[a, b]))
        self.assertEqual([(a.x, a.y, a.width, a.height), (b.x, b.y, b.width, b.height)],
                         [(12, 12, 376, 30), (12, 50, 376, 30)])


if __name__ == "__main__":
    unittest.main()
