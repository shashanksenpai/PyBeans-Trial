"""
Layout Management (FR-010): auto-arranges a container's direct
children when a layout_mode is set on it.

This is a *design-time* convenience -- it recomputes x/y/width/height
for children once, immediately, rather than a live Qt layout manager
recalculating continuously. That matches how the SRS frames it as an
editor-time tool ("layout management tools for automatic arrangement
of widgets") rather than a runtime behaviour; the Code Generator
(future phase) is what will emit real QVBoxLayout/QGridLayout/etc.
source so the *generated app* re-flows live.

Pure Python / no Qt so it's directly unit-testable.
"""

from __future__ import annotations

from .model import WidgetNode
from .size_limits import clamp_dimension, clamp_size, resolve_limits

SUPPORTED_MODES = ("horizontal", "vertical", "grid", "form")
DEFAULT_SPACING = 8
DEFAULT_MARGIN = 12

# Phase 13 Unit 3: flexbox-style alignment, honored only by the two
# linear modes (a grid/form has no single main/cross axis). ALIGN_VALUES
# is the cross axis, JUSTIFY_VALUES the main axis; "start"/"end" are
# top/bottom in a vertical container and left/right in a horizontal one.
ALIGNABLE_MODES = ("vertical", "horizontal")
ALIGN_VALUES = ("stretch", "start", "center", "end")
JUSTIFY_VALUES = ("start", "center", "end", "space_between")
DEFAULT_ALIGN = "stretch"
DEFAULT_JUSTIFY = "start"


def resolve_spacing(container: WidgetNode) -> int:
    """Phase 13 Unit 2: a container's own layout_spacing if set, else
    DEFAULT_SPACING -- shared by apply_layout() and codegen
    (python_generator.py) so the live canvas rearrange and generated
    QVBoxLayout/etc. code can never disagree about what "the spacing"
    for a given container actually is."""
    return container.layout_spacing if container.layout_spacing is not None else DEFAULT_SPACING


def resolve_margin(container: WidgetNode) -> int:
    """Same as resolve_spacing() but for layout_margin/DEFAULT_MARGIN."""
    return container.layout_margin if container.layout_margin is not None else DEFAULT_MARGIN


def resolve_align(container: WidgetNode) -> str:
    """Phase 13 Unit 3: a container's own layout_align if set, else
    DEFAULT_ALIGN ("stretch" -- the only cross-axis behavior that
    existed before this unit). Shared by apply_layout() and codegen,
    same reasoning as resolve_spacing()."""
    return container.layout_align if container.layout_align is not None else DEFAULT_ALIGN


def resolve_justify(container: WidgetNode) -> str:
    """Same as resolve_align() but for layout_justify/DEFAULT_JUSTIFY."""
    return container.layout_justify if container.layout_justify is not None else DEFAULT_JUSTIFY


def apply_layout(container: WidgetNode, spacing: int | None = None, margin: int | None = None) -> None:
    """Mutates `container`'s direct children's x/y (and, for grid, width) in place.

    `spacing`/`margin` default to None, meaning "resolve from the
    container's own layout_spacing/layout_margin fields" (Phase 13
    Unit 2) -- passing an explicit int still overrides that, which is
    what stack_below_existing's internal shim node relies on below."""
    mode = container.layout_mode
    if mode is None:
        return
    if mode not in SUPPORTED_MODES:
        raise ValueError(f"Unsupported layout_mode '{mode}'. Expected one of {SUPPORTED_MODES}.")
    if spacing is None:
        spacing = resolve_spacing(container)
    if margin is None:
        margin = resolve_margin(container)
    if mode in ALIGNABLE_MODES:
        if resolve_align(container) not in ALIGN_VALUES:
            raise ValueError(f"Unsupported layout_align '{container.layout_align}'. Expected one of {ALIGN_VALUES}.")
        if resolve_justify(container) not in JUSTIFY_VALUES:
            raise ValueError(f"Unsupported layout_justify '{container.layout_justify}'. Expected one of {JUSTIFY_VALUES}.")

    children = [c for c in container.children if c.visible]
    if not children:
        return

    # Phase 13 Unit 4: bring every child inside its own min/max limits
    # BEFORE measuring anything, so the main-axis content math, the grid
    # cell size and the container's grow-to-fit below all see the sizes
    # the generated Qt layout will actually use. (A no-op for a child
    # without limits.) Stretch growth is capped separately, where it
    # happens, since it is computed from the container's size.
    for child in children:
        child.width, child.height = clamp_size(child, child.width, child.height)

    if mode == "vertical":
        _apply_vertical(container, children, spacing, margin)
    elif mode == "horizontal":
        _apply_horizontal(container, children, spacing, margin)
    elif mode == "grid":
        _apply_grid(container, children, spacing, margin)
    elif mode == "form":
        _apply_form(container, children, spacing, margin)


def _apply_vertical(container: WidgetNode, children: list[WidgetNode], spacing: int, margin: int) -> None:
    _apply_linear(container, children, spacing, margin, vertical=True)


def _apply_horizontal(container: WidgetNode, children: list[WidgetNode], spacing: int, margin: int) -> None:
    _apply_linear(container, children, spacing, margin, vertical=False)


def _place_on_cross_axis(align: str, margin: float, available: float, size: float) -> tuple[float, float]:
    """Returns (position, size) for one child on the axis perpendicular
    to the stacking direction. "stretch" is the pre-Unit-3 behavior
    (grow-only fill, never shrinks a wider child); the other three leave
    the child's own size alone and only choose where it sits, clamped so
    a child wider than the container hugs the margin instead of going
    negative."""
    if align == "stretch":
        return margin, max(size, available)
    if align == "start":
        return margin, size
    slack = max(0, available - size)
    if align == "center":
        return margin + round(slack / 2), size
    return margin + round(slack), size  # "end"


def _apply_linear(
    container: WidgetNode, children: list[WidgetNode], spacing: int, margin: int, vertical: bool,
) -> None:
    """Shared body of "vertical" (main axis y, cross axis x) and
    "horizontal" (main axis x, cross axis y) -- Phase 13 Unit 3 folded
    the two near-identical functions together so alignment/justification
    is implemented once.

    The container grows first if its content can't fit (exactly the
    pre-Unit-3 formula), so justification only ever distributes
    non-negative free space, and an overflowing container behaves as
    "start" regardless of the justify value. Justification offsets are
    rounded to whole pixels (geometry here is integer-pixel); the base
    arithmetic is untouched, so default (start/stretch) results are
    numerically identical to what this engine produced before."""
    align = resolve_align(container)
    justify = resolve_justify(container)
    count = len(children)

    main_sizes = [c.height if vertical else c.width for c in children]
    content = sum(main_sizes) + spacing * (count - 1)
    main_container = container.height if vertical else container.width
    required = content + 2 * margin
    if required > main_container:
        main_container = required
        if vertical:
            container.height = required
        else:
            container.width = required
    free = main_container - 2 * margin - content

    lead = 0
    if justify == "center":
        lead = round(free / 2)
    elif justify == "end":
        lead = round(free)
    cross_available = (container.width if vertical else container.height) - 2 * margin

    cursor = margin + lead
    for index, child in enumerate(children):
        # space_between spreads the free space over the (count - 1) gaps by
        # giving each child its cumulative share, which keeps the last child
        # exactly flush; a lone child falls back to "start", as in CSS.
        extra = round(free * index / (count - 1)) if justify == "space_between" and count > 1 else 0
        cross_size = child.width if vertical else child.height
        cross_pos, cross_size = _place_on_cross_axis(align, margin, cross_available, cross_size)
        # Phase 13 Unit 4: "stretch" grows a child to fill the container;
        # cap that at the child's own max (and floor it at its min). The
        # child keeps the position stretch chose (the margin) -- exactly
        # where Qt puts a size-capped widget that has no alignment flag.
        child_limits = resolve_limits(child)
        cross_size = clamp_dimension(
            cross_size,
            child_limits.min_width if vertical else child_limits.min_height,
            child_limits.max_width if vertical else child_limits.max_height,
        )
        if vertical:
            child.x, child.y, child.width = cross_pos, cursor + extra, cross_size
        else:
            child.y, child.x, child.height = cross_pos, cursor + extra, cross_size
        cursor += main_sizes[index] + spacing


def _apply_grid(container: WidgetNode, children: list[WidgetNode], spacing: int, margin: int) -> None:
    """Wraps children into columns based on the container's current width."""
    if not children:
        return
    cell_width = max((c.width for c in children), default=80)
    cell_height = max((c.height for c in children), default=24)
    available_width = max(container.width - 2 * margin, cell_width)
    columns = max(1, int((available_width + spacing) // (cell_width + spacing)))

    for i, child in enumerate(children):
        row, col = divmod(i, columns)
        child.x = margin + col * (cell_width + spacing)
        child.y = margin + row * (cell_height + spacing)

    rows = -(-len(children) // columns)  # ceil division
    required_height = margin * 2 + rows * cell_height + (rows - 1) * spacing
    if required_height > container.height:
        container.height = required_height


def stack_below_existing(
    container: WidgetNode, new_children: list[WidgetNode],
    mode: str = "vertical", spacing: int = DEFAULT_SPACING, margin: int = DEFAULT_MARGIN,
) -> None:
    """
    FR-013: positions `new_children` (already appended to
    container.children by the caller) as a fresh stack starting below
    whatever's already in `container`. Never moves a pre-existing
    child and never writes container.layout_mode -- AI-generated
    widgets must not silently rearrange the user's existing hand-placed
    layout.

    Reuses apply_layout's per-mode arrangement math via a throwaway
    shim node (rather than duplicating it) by running it against just
    the new children, then re-anchoring the whole batch below the
    container's existing content.
    """
    if mode not in SUPPORTED_MODES:
        raise ValueError(f"Unsupported layout_mode '{mode}'. Expected one of {SUPPORTED_MODES}.")
    if not new_children:
        return

    new_ids = {c.node_id for c in new_children}
    existing = [c for c in container.children if c.node_id not in new_ids and c.visible]
    existing_bottom = max((c.y + c.height for c in existing), default=0.0)
    start_y = existing_bottom + margin if existing else margin

    shim = WidgetNode(
        node_id="__stack_shim__", widget_type=container.widget_type, object_name="__shim__",
        x=0, y=0, width=container.width, height=0,
        layout_mode=mode, children=list(new_children),
    )
    apply_layout(shim, spacing=spacing, margin=margin)

    shift = start_y - margin
    for child in new_children:
        child.y += shift

    required_bottom = shim.height + shift
    if required_bottom > container.height:
        container.height = required_bottom


def _clamp_width(node: WidgetNode, width: float) -> float:
    """Phase 13 Unit 4: a width the form layout assigned (label column /
    stretched field), bounded by the node's own min/max width."""
    limits = resolve_limits(node)
    return clamp_dimension(width, limits.min_width, limits.max_width)


def _apply_form(container: WidgetNode, children: list[WidgetNode], spacing: int, margin: int) -> None:
    """
    Label/field pairs stacked vertically, two columns: children are
    consumed two at a time (label, field). An odd trailing child spans
    the full row.
    """
    label_column_width = 120
    y = margin
    i = 0
    while i < len(children):
        row_children = children[i:i + 2]
        row_height = max(c.height for c in row_children)

        if len(row_children) == 2:
            label, field = row_children
            label.x = margin
            label.y = y
            label.width = _clamp_width(label, label_column_width)
            field.x = margin + label_column_width + spacing
            field.y = y
            field.width = _clamp_width(field, max(field.width, container.width - field.x - margin))
        else:
            only = row_children[0]
            only.x = margin
            only.y = y
            only.width = _clamp_width(only, max(only.width, container.width - 2 * margin))

        y += row_height + spacing
        i += 2

    required_height = y - spacing + margin
    if required_height > container.height:
        container.height = required_height
