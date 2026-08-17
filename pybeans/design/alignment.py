"""
Grid snapping (M-013) and alignment guide detection (M-012).

Pure geometry -- no Qt types in or out -- so the algorithm can be unit
tested directly and the Qt canvas just calls into it during a drag.
"""

from __future__ import annotations

from dataclasses import dataclass


def snap_to_grid(value: float, grid_size: int) -> float:
    if grid_size <= 0:
        return value
    return round(value / grid_size) * grid_size


@dataclass(frozen=True)
class Rect:
    x: float
    y: float
    width: float
    height: float

    @property
    def left(self) -> float: return self.x
    @property
    def right(self) -> float: return self.x + self.width
    @property
    def top(self) -> float: return self.y
    @property
    def bottom(self) -> float: return self.y + self.height
    @property
    def center_x(self) -> float: return self.x + self.width / 2
    @property
    def center_y(self) -> float: return self.y + self.height / 2


@dataclass(frozen=True)
class GuideLine:
    orientation: str  # "vertical" | "horizontal"
    position: float   # x for vertical, y for horizontal


@dataclass(frozen=True)
class SnapResult:
    x: float
    y: float
    guides: tuple[GuideLine, ...]


def compute_alignment_snap(
    moving: Rect, others: list[Rect], threshold: float = 6.0,
) -> SnapResult:
    """
    Checks `moving`'s edges/centers against every rect in `others`.
    Returns an adjusted (x, y) that aligns with the nearest match
    within `threshold` px on each axis independently, plus the guide
    lines to draw for whichever alignments were used.

    Horizontal and vertical snapping are resolved independently, and
    only the single closest match per axis wins (mirrors the familiar
    Qt Designer / slide-editor alignment-guide behaviour).
    """
    best_dx: float | None = None
    best_dx_guide: GuideLine | None = None
    best_dy: float | None = None
    best_dy_guide: GuideLine | None = None

    moving_edges_x = {"left": moving.left, "center_x": moving.center_x, "right": moving.right}
    moving_edges_y = {"top": moving.top, "center_y": moving.center_y, "bottom": moving.bottom}

    for other in others:
        other_edges_x = {"left": other.left, "center_x": other.center_x, "right": other.right}
        other_edges_y = {"top": other.top, "center_y": other.center_y, "bottom": other.bottom}

        for m_val in moving_edges_x.values():
            for o_val in other_edges_x.values():
                dx = o_val - m_val
                if abs(dx) <= threshold and (best_dx is None or abs(dx) < abs(best_dx)):
                    best_dx = dx
                    best_dx_guide = GuideLine("vertical", o_val)

        for m_val in moving_edges_y.values():
            for o_val in other_edges_y.values():
                dy = o_val - m_val
                if abs(dy) <= threshold and (best_dy is None or abs(dy) < abs(best_dy)):
                    best_dy = dy
                    best_dy_guide = GuideLine("horizontal", o_val)

    new_x = moving.x + (best_dx or 0.0)
    new_y = moving.y + (best_dy or 0.0)
    guides = tuple(g for g in (best_dx_guide, best_dy_guide) if g is not None)
    return SnapResult(x=new_x, y=new_y, guides=guides)
