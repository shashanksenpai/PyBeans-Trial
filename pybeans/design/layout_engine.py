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

SUPPORTED_MODES = ("horizontal", "vertical", "grid", "form")
DEFAULT_SPACING = 8
DEFAULT_MARGIN = 12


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

    children = [c for c in container.children if c.visible]
    if not children:
        return

    if mode == "vertical":
        _apply_vertical(container, children, spacing, margin)
    elif mode == "horizontal":
        _apply_horizontal(container, children, spacing, margin)
    elif mode == "grid":
        _apply_grid(container, children, spacing, margin)
    elif mode == "form":
        _apply_form(container, children, spacing, margin)


def _apply_vertical(container: WidgetNode, children: list[WidgetNode], spacing: int, margin: int) -> None:
    y = margin
    for child in children:
        child.x = margin
        child.y = y
        child.width = max(child.width, container.width - 2 * margin)
        y += child.height + spacing
    required_height = y - spacing + margin
    if required_height > container.height:
        container.height = required_height


def _apply_horizontal(container: WidgetNode, children: list[WidgetNode], spacing: int, margin: int) -> None:
    x = margin
    for child in children:
        child.x = x
        child.y = margin
        child.height = max(child.height, container.height - 2 * margin)
        x += child.width + spacing
    required_width = x - spacing + margin
    if required_width > container.width:
        container.width = required_width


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
            label.width = label_column_width
            field.x = margin + label_column_width + spacing
            field.y = y
            field.width = max(field.width, container.width - field.x - margin)
        else:
            only = row_children[0]
            only.x = margin
            only.y = y
            only.width = max(only.width, container.width - 2 * margin)

        y += row_height + spacing
        i += 2

    required_height = y - spacing + margin
    if required_height > container.height:
        container.height = required_height
