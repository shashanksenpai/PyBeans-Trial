"""
Phase 13 Unit 4 (post-MVP scope extension, FR-010 area): per-widget
min/max width and height.

One shared definition of "what are this widget's size limits" used by
every consumer -- DesignDocument.resize_widget, layout_engine.apply_layout,
codegen/python_generator.py and server/session.py -- so they can never
disagree (same "one helper, many consumers" shape as
layout_engine.resolve_spacing()/resolve_align()).

`None` on any of the four WidgetNode fields means "unconstrained".

Pure Python / zero PySide6 imports, like the rest of design/. It must
NOT import model.py at runtime: model.py imports this module (for
resize_widget), so the WidgetNode import below is type-checking only and
every function is duck-typed on the four attribute names.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # pragma: no cover - typing only, see module docstring
    from .model import WidgetNode


@dataclass(frozen=True)
class SizeLimits:
    """A node's sanitized limits; each field is a positive float or None."""
    min_width: float | None = None
    max_width: float | None = None
    min_height: float | None = None
    max_height: float | None = None


def _positive(value: object) -> float | None:
    """A usable limit is a finite number > 0. Anything else (None, 0, a
    negative, a bool, a string from a hand-edited project file) degrades
    to "unconstrained" rather than raising, since the callers are deep in
    resize/layout/codegen paths that must never crash on a bad file."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if not math.isfinite(value) or value <= 0:
        return None
    return float(value)


def _ordered(minimum: float | None, maximum: float | None) -> tuple[float | None, float | None]:
    """A hand-edited file could hold min > max. Resolve it the same way
    everywhere: the minimum wins and the maximum is raised to meet it."""
    if minimum is not None and maximum is not None and minimum > maximum:
        return minimum, minimum
    return minimum, maximum


def resolve_limits(node: "WidgetNode") -> SizeLimits:
    """The node's limits, sanitized (see _positive/_ordered). Shared by
    clamp_size() and codegen so a corrupt value resolves identically in
    both."""
    min_w, max_w = _ordered(_positive(node.min_width), _positive(node.max_width))
    min_h, max_h = _ordered(_positive(node.min_height), _positive(node.max_height))
    return SizeLimits(min_w, max_w, min_h, max_h)


def validate_limits(
    min_width: float | None, max_width: float | None, min_height: float | None, max_height: float | None,
) -> None:
    """Strict validation for NEW values coming from the API: each given
    limit must be a finite number > 0, and on each axis min <= max.
    Raises ValueError (callers re-raise as their own user-facing error
    BEFORE mutating anything). Unlike resolve_limits() this does not
    forgive bad input -- forgiving is only for values already on disk."""
    for label, value in (
        ("min_width", min_width), ("max_width", max_width),
        ("min_height", min_height), ("max_height", max_height),
    ):
        if value is not None and _positive(value) is None:
            raise ValueError(f"{label} must be a number greater than 0, or null for no limit (got {value!r}).")
    if min_width is not None and max_width is not None and min_width > max_width:
        raise ValueError(f"min_width ({min_width}) cannot be greater than max_width ({max_width}).")
    if min_height is not None and max_height is not None and min_height > max_height:
        raise ValueError(f"min_height ({min_height}) cannot be greater than max_height ({max_height}).")


def clamp_dimension(value: float, minimum: float | None, maximum: float | None) -> float:
    """Bounds `value` to [minimum, maximum]; a None bound is skipped, and
    an unconstrained value is returned untouched (same object/type), so
    nodes without limits keep byte-identical geometry."""
    if maximum is not None and value > maximum:
        value = maximum
    if minimum is not None and value < minimum:
        value = minimum
    return value


def clamp_size(node: "WidgetNode", width: float, height: float) -> tuple[float, float]:
    """(width, height) bounded by the node's resolved limits."""
    limits = resolve_limits(node)
    return (
        clamp_dimension(width, limits.min_width, limits.max_width),
        clamp_dimension(height, limits.min_height, limits.max_height),
    )
