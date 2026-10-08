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
    DEFAULT_ALIGN,
    DEFAULT_JUSTIFY,
    DEFAULT_MARGIN,
    DEFAULT_SPACING,
    apply_layout,
    resolve_align,
    resolve_justify,
    resolve_margin,
    resolve_spacing,
    stack_below_existing,
)
from pybeans.design.model import WidgetNode


def make_container(
    width=400, height=300, layout_mode="vertical", spacing=None, margin=None, children=None,
    align=None, justify=None,
) -> WidgetNode:
    return WidgetNode(
        node_id="container", widget_type="QFrame", object_name="container",
        x=0, y=0, width=width, height=height,
        layout_mode=layout_mode, layout_spacing=spacing, layout_margin=margin,
        layout_align=align, layout_justify=justify,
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


def _legacy_linear(container: WidgetNode, vertical: bool, spacing: int = DEFAULT_SPACING, margin: int = DEFAULT_MARGIN) -> None:
    """The pre-Phase-13-Unit-3 vertical/horizontal arrangement,
    transcribed verbatim, as an independent oracle: Unit 3 folded both
    into one shared function, and this is what proves the default
    (stretch/start) path didn't move a single pixel for existing
    projects."""
    children = [c for c in container.children if c.visible]
    if vertical:
        y = margin
        for child in children:
            child.x = margin
            child.y = y
            child.width = max(child.width, container.width - 2 * margin)
            y += child.height + spacing
        required = y - spacing + margin
        if required > container.height:
            container.height = required
    else:
        x = margin
        for child in children:
            child.x = x
            child.y = margin
            child.height = max(child.height, container.height - 2 * margin)
            x += child.width + spacing
        required = x - spacing + margin
        if required > container.width:
            container.width = required


def _geometry(container: WidgetNode) -> list[tuple[float, float, float, float]]:
    return [(container.width, container.height, 0, 0)] + [c.rect() for c in container.children]


class ResolveAlignJustify(unittest.TestCase):
    def test_unset_falls_back_to_the_defaults(self) -> None:
        container = make_container()
        self.assertEqual(resolve_align(container), DEFAULT_ALIGN)
        self.assertEqual(resolve_justify(container), DEFAULT_JUSTIFY)
        self.assertEqual((DEFAULT_ALIGN, DEFAULT_JUSTIFY), ("stretch", "start"))

    def test_uses_the_container_s_own_value_when_set(self) -> None:
        container = make_container(align="center", justify="space_between")
        self.assertEqual(resolve_align(container), "center")
        self.assertEqual(resolve_justify(container), "space_between")


class DefaultsAreUnchangedByUnit3(unittest.TestCase):
    """Phase 13 Unit 3 regression guard: unset align/justify (and the
    explicit equivalents, stretch/start) must match the old engine
    exactly -- including fractional sizes and an overflowing container."""

    CONFIGS = [
        dict(width=400, height=300, sizes=[(100, 30), (60, 24), (80, 40)]),
        dict(width=200, height=60, sizes=[(100, 30), (60, 24), (80, 40)]),   # overflows -> grows
        dict(width=320, height=480, sizes=[(150.5, 24.5), (90, 31.25)]),      # fractional
        dict(width=500, height=100, sizes=[(700, 20)]),                       # wider than container
    ]

    def _check(self, vertical: bool, **fields) -> None:
        mode = "vertical" if vertical else "horizontal"
        for config in self.CONFIGS:
            def build() -> WidgetNode:
                kids = [make_child(f"c{i}", width=w, height=h) for i, (w, h) in enumerate(config["sizes"])]
                return make_container(width=config["width"], height=config["height"], layout_mode=mode, children=kids, **fields)
            actual, expected = build(), build()
            apply_layout(actual)
            _legacy_linear(expected, vertical)
            self.assertEqual(_geometry(actual), _geometry(expected), config)

    def test_vertical_default_matches_the_legacy_arrangement(self) -> None:
        self._check(vertical=True)

    def test_horizontal_default_matches_the_legacy_arrangement(self) -> None:
        self._check(vertical=False)

    def test_explicit_stretch_and_start_match_the_legacy_arrangement(self) -> None:
        self._check(vertical=True, align="stretch", justify="start")
        self._check(vertical=False, align="stretch", justify="start")


def _three(width=100, height=30) -> list[WidgetNode]:
    return [make_child(name, width=width, height=height) for name in ("a", "b", "c")]


class JustifyVertical(unittest.TestCase):
    """400x300 container, 12 margin, 8 spacing, three 30px-tall children:
    content = 90 + 16 = 106, available = 276, free space = 170."""

    def _ys(self, justify, kids=None, **container) -> list[float]:
        kids = kids if kids is not None else _three()
        apply_layout(make_container(layout_mode="vertical", justify=justify, children=kids, **container))
        return [k.y for k in kids]

    def test_start_packs_at_the_top(self) -> None:
        self.assertEqual(self._ys("start"), [12, 50, 88])

    def test_center_splits_the_free_space_above_and_below(self) -> None:
        self.assertEqual(self._ys("center"), [97, 135, 173])  # 12 + 85 lead; bottom gap is also 85

    def test_end_packs_the_last_child_flush_to_the_bottom_margin(self) -> None:
        kids = _three()
        self.assertEqual(self._ys("end", kids), [182, 220, 258])
        self.assertEqual(kids[-1].y + kids[-1].height, 300 - 12)

    def test_space_between_puts_first_and_last_flush_with_equal_gaps(self) -> None:
        kids = _three()
        self.assertEqual(self._ys("space_between", kids), [12, 135, 258])
        gaps = [kids[1].y - (kids[0].y + 30), kids[2].y - (kids[1].y + 30)]
        self.assertEqual(gaps, [93, 93])
        self.assertEqual(kids[-1].y + kids[-1].height, 300 - 12)

    def test_space_between_with_two_children(self) -> None:
        self.assertEqual(self._ys("space_between", _three()[:2]), [12, 258])

    def test_space_between_with_one_child_falls_back_to_start(self) -> None:
        self.assertEqual(self._ys("space_between", _three()[:1]), [12])

    def test_a_container_too_small_grows_and_behaves_as_start(self) -> None:
        kids = _three()
        container = make_container(height=100, layout_mode="vertical", justify="center", children=kids)
        apply_layout(container)
        self.assertEqual(container.height, 130)  # 106 content + 2*12 margin
        self.assertEqual([k.y for k in kids], [12, 50, 88])

    def test_justify_honors_custom_spacing_and_margin(self) -> None:
        # margin 20, spacing 10, three 30px: content = 110, available = 260, free = 150
        kids = _three()
        apply_layout(make_container(layout_mode="vertical", spacing=10, margin=20, justify="end", children=kids))
        self.assertEqual(kids[-1].y + kids[-1].height, 300 - 20)
        self.assertEqual(kids[1].y - (kids[0].y + 30), 10)

    def test_hidden_children_do_not_take_part(self) -> None:
        kids = _three()
        kids[1].visible = False
        self.assertEqual(self._ys("end", kids)[0], 300 - 12 - 68)  # a + 8 + c = 68 tall


class JustifyHorizontal(unittest.TestCase):
    """Same container, three 50px-wide children: content = 150 + 16 = 166,
    available = 376, free space = 210."""

    def _xs(self, justify) -> list[float]:
        kids = _three(width=50)
        apply_layout(make_container(layout_mode="horizontal", justify=justify, children=kids))
        return [k.x for k in kids]

    def test_start_center_end_and_space_between(self) -> None:
        self.assertEqual(self._xs("start"), [12, 70, 128])
        self.assertEqual(self._xs("center"), [117, 175, 233])
        self.assertEqual(self._xs("end"), [222, 280, 338])  # last child's right edge = 388 = 400 - 12
        self.assertEqual(self._xs("space_between"), [12, 175, 338])


class AlignVertical(unittest.TestCase):
    """Cross axis of a vertical container is x/width. One 100px-wide child
    in a 400px container: available = 376, slack = 276."""

    def _place(self, align, width=100):
        kid = make_child("a", width=width)
        apply_layout(make_container(layout_mode="vertical", align=align, children=[kid]))
        return kid.x, kid.width

    def test_stretch_fills_the_available_width(self) -> None:
        self.assertEqual(self._place("stretch"), (12, 376))

    def test_start_keeps_the_child_width_at_the_left_margin(self) -> None:
        self.assertEqual(self._place("start"), (12, 100))

    def test_center(self) -> None:
        self.assertEqual(self._place("center"), (150, 100))

    def test_end_is_flush_to_the_right_margin(self) -> None:
        x, width = self._place("end")
        self.assertEqual((x, width), (288, 100))
        self.assertEqual(x + width, 400 - 12)

    def test_a_child_wider_than_the_container_hugs_the_margin(self) -> None:
        self.assertEqual(self._place("center", width=500), (12, 500))
        self.assertEqual(self._place("end", width=500), (12, 500))


class AlignHorizontal(unittest.TestCase):
    """Cross axis of a horizontal container is y/height. One 30px-tall child
    in a 300px container: available = 276, slack = 246."""

    def _place(self, align):
        kid = make_child("a", height=30)
        apply_layout(make_container(layout_mode="horizontal", align=align, children=[kid]))
        return kid.y, kid.height

    def test_each_alignment(self) -> None:
        self.assertEqual(self._place("stretch"), (12, 276))
        self.assertEqual(self._place("start"), (12, 30))
        self.assertEqual(self._place("center"), (135, 30))
        self.assertEqual(self._place("end"), (258, 30))


class AlignAndJustifyTogether(unittest.TestCase):
    def test_center_aligned_space_between_distribution(self) -> None:
        kids = _three()
        apply_layout(make_container(layout_mode="vertical", align="center", justify="space_between", children=kids))
        self.assertEqual([k.x for k in kids], [150, 150, 150])
        self.assertEqual([k.y for k in kids], [12, 135, 258])


class OnlyLinearModesUseAlignment(unittest.TestCase):
    def test_grid_and_form_ignore_the_fields(self) -> None:
        for mode in ("grid", "form"):
            def build(**fields):
                kids = [make_child(str(i), width=50, height=20) for i in range(4)]
                return make_container(layout_mode=mode, children=kids, **fields)
            plain, aligned = build(), build(align="center", justify="end")
            apply_layout(plain)
            apply_layout(aligned)
            self.assertEqual(_geometry(plain), _geometry(aligned), mode)

    def test_stack_below_existing_never_picks_up_the_container_s_own_fields(self) -> None:
        # FR-013's AI batch placement must not be rearranged by whatever
        # alignment a user happened to set on the container.
        def run(**fields):
            existing = make_child("existing", y=12, height=40)
            fresh = [make_child("n1", height=30), make_child("n2", height=30)]
            container = make_container(layout_mode=None, children=[existing, *fresh], **fields)
            stack_below_existing(container, fresh)
            return [c.rect() for c in container.children]
        self.assertEqual(run(), run(align="center", justify="end"))


class InvalidValuesAreRejected(unittest.TestCase):
    def test_unsupported_align_or_justify_raises_for_linear_modes(self) -> None:
        kid = make_child("a")
        with self.assertRaises(ValueError):
            apply_layout(make_container(layout_mode="vertical", align="diagonal", children=[kid]))
        with self.assertRaises(ValueError):
            apply_layout(make_container(layout_mode="horizontal", justify="spread", children=[kid]))

    def test_grid_does_not_validate_values_it_ignores(self) -> None:
        apply_layout(make_container(layout_mode="grid", align="diagonal", children=[make_child("a")]))


if __name__ == "__main__":
    unittest.main()
