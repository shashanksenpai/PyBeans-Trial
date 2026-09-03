"""
Pure color math for contrast-safe text rendering.

Phase 8 scope extension (not in docs/SRS.md, which specifies neither
a theming system nor contrast requirements): fixes a real readability
bug where widget text_color defaulted to "#000000" and was applied
unconditionally regardless of background_color, so a user-chosen dark
background paired with the untouched default text color rendered
invisible text. Used by both pybeans/ui/widget_factory.py (the Qt
canvas/preview rendering) and pybeans/codegen/python_generator.py (the
generated source text) -- see those files for how each applies it.

Framework-agnostic, same convention as design/alignment.py: no PySide6
import, pure math, unit-testable without a display.
"""

from __future__ import annotations

# WCAG's actual break-even point: the relative luminance at which pure
# black and pure white text contrast equally against the background,
# per the WCAG 2.x contrast-ratio formula ((L + 0.05) / (L2 + 0.05)).
# Simpler than it looks: this is just where that ratio crosses 1 when
# comparing against white (L2=1) vs. black (L2=0).
_CONTRAST_BREAKEVEN_LUMINANCE = 0.179


def _srgb_channel_to_linear(channel: float) -> float:
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_color: str) -> float:
    """
    WCAG relative luminance of a "#rgb" or "#rrggbb" color, in [0, 1].
    Raises ValueError for anything else (caller decides the fallback).
    """
    hex_color = hex_color.strip().lstrip("#")
    if len(hex_color) == 3:
        hex_color = "".join(ch * 2 for ch in hex_color)
    if len(hex_color) != 6:
        raise ValueError(f"Expected a 3- or 6-digit hex color, got {hex_color!r}.")
    try:
        r, g, b = (int(hex_color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except ValueError as exc:
        raise ValueError(f"Invalid hex color: {hex_color!r}.") from exc
    r, g, b = (_srgb_channel_to_linear(c) for c in (r, g, b))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def readable_text_color(background_hex: str, light: str = "#ffffff", dark: str = "#000000") -> str:
    """
    Picks whichever of `light`/`dark` contrasts more with
    `background_hex`, using WCAG's break-even luminance rather than a
    naive 0.5 midpoint. Falls back to `dark` (today's prior behavior)
    for a malformed color, rather than raising -- this is called from
    property-application code paths that must never crash on bad
    user/AI-supplied input.
    """
    try:
        luminance = relative_luminance(background_hex)
    except ValueError:
        return dark
    return dark if luminance > _CONTRAST_BREAKEVEN_LUMINANCE else light
