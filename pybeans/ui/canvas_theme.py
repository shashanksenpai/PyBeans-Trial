"""
Design Canvas color constants -- light/dark theme pair.

Phase 8 scope extension (not in docs/SRS.md): wires up the light/dark
theming seam this module's docstring used to say didn't exist yet.
`set_theme()`/`current()` is used instead of reassignable bare module
constants deliberately: `from .canvas_theme import SELECTION_COLOR`
(the old style, still how canvas_items.py/design_canvas.py imported
these) binds a name to whatever object it points to *at import time* --
a later `canvas_theme.SELECTION_COLOR = new_color` reassignment would
never be seen by that already-bound name, a well-known Python gotcha.
Consumers instead call `current()` fresh each time they need a color
(cheap -- canvas repaints happen constantly anyway) and read off the
returned CanvasPalette, which is always live.
"""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QColor


@dataclass(frozen=True)
class CanvasPalette:
    SELECTION_COLOR: QColor
    HANDLE_FILL_COLOR: QColor
    GUIDE_COLOR: QColor
    GRID_COLOR: QColor
    GRID_COLOR_ACTIVE: QColor
    CANVAS_BACKGROUND_COLOR: QColor
    FORM_BACKGROUND_COLOR: QColor
    FORM_BORDER_COLOR: QColor
    DROP_HIGHLIGHT_BORDER_COLOR: QColor
    DROP_HIGHLIGHT_FILL_COLOR: QColor
    NESTING_INDICATOR_COLOR: QColor


_LIGHT = CanvasPalette(
    # Python's own brand blue (python.org's darker logo blue) --
    # matches ui/ide_theme.py's _PY_BLUE, so selection reads the same
    # "built on Python" accent everywhere in the app, not just chrome.
    SELECTION_COLOR=QColor("#306998"),
    HANDLE_FILL_COLOR=QColor("#ffffff"),
    GUIDE_COLOR=QColor("#ff4d4f"),
    GRID_COLOR=QColor("#eeeeee"),
    GRID_COLOR_ACTIVE=QColor("#c9c9c9"),  # more visible dotted grid shown while dragging/resizing
    CANVAS_BACKGROUND_COLOR=QColor("#ffffff"),
    FORM_BACKGROUND_COLOR=QColor("#fbfbfb"),
    FORM_BORDER_COLOR=QColor("#e6e6e6"),
    DROP_HIGHLIGHT_BORDER_COLOR=QColor("#306998"),
    DROP_HIGHLIGHT_FILL_COLOR=QColor(48, 105, 152, 40),  # SELECTION_COLOR, translucent
    NESTING_INDICATOR_COLOR=QColor("#b7b7b7"),
)

_DARK = CanvasPalette(
    # Python's lighter logo blue -- better contrast than the darker
    # blue against a dark canvas background; matches ide_theme.py's
    # _PY_BLUE_LIGHT.
    SELECTION_COLOR=QColor("#4B8BBE"),
    HANDLE_FILL_COLOR=QColor("#454545"),
    GUIDE_COLOR=QColor("#ff6b6b"),
    GRID_COLOR=QColor("#3a3a3a"),
    GRID_COLOR_ACTIVE=QColor("#5a5a5a"),
    CANVAS_BACKGROUND_COLOR=QColor("#2b2b2b"),
    FORM_BACKGROUND_COLOR=QColor("#333333"),
    FORM_BORDER_COLOR=QColor("#4a4a4a"),
    DROP_HIGHLIGHT_BORDER_COLOR=QColor("#4B8BBE"),
    DROP_HIGHLIGHT_FILL_COLOR=QColor(75, 139, 190, 50),
    NESTING_INDICATOR_COLOR=QColor("#7a7a7a"),
)

_THEMES = {"light": _LIGHT, "dark": _DARK}
_active_theme = "light"


def set_theme(name: str) -> None:
    """Switches the active canvas palette. Raises ValueError for anything
    other than "light"/"dark" -- AppSettings.theme already validates
    this the same way, so an invalid name here means a bug, not bad
    user input."""
    global _active_theme
    if name not in _THEMES:
        raise ValueError(f"Unknown canvas theme '{name}'. Expected one of {sorted(_THEMES)}.")
    _active_theme = name


def current() -> CanvasPalette:
    """The active theme's palette. Defaults to "light" until set_theme()
    is called (e.g. before app.py's startup theme application runs, or
    in a test that never calls it)."""
    return _THEMES[_active_theme]


# Phase 8 (per direct feedback: "the colour of grid must be adjustible
# with a variable colour palette"): a small named palette the Settings
# dialog offers (plus a "Custom..." QColorDialog escape hatch), and a
# module-level override so the grid can diverge from the active
# light/dark theme's own GRID_COLOR without a new CanvasPalette field
# per preset. Empty/None means "no override -- use the theme default."
GRID_COLOR_PRESETS: dict[str, str] = {
    "Theme Default": "",
    "Slate": "#8a8f98",
    "Ocean Blue": "#2f6fed",
    "Emerald": "#2fa66a",
    "Amber": "#e0a52c",
    "Violet": "#7c5cff",
    "Crimson": "#e0525c",
}

_grid_color_override: QColor | None = None


def set_grid_color_override(color: QColor | str | None) -> None:
    """Sets (or, given None/"", clears) the user's custom grid color."""
    global _grid_color_override
    if not color:
        _grid_color_override = None
    else:
        _grid_color_override = color if isinstance(color, QColor) else QColor(color)


def grid_color() -> QColor:
    """The static (non-drag) grid line color: the user's override if
    set, else the active theme's GRID_COLOR."""
    return _grid_color_override if _grid_color_override is not None else current().GRID_COLOR


def grid_color_active() -> QColor:
    """The more-visible dotted grid color shown while dragging/resizing
    (design_canvas.py's `drag_active`): a lightened version of the
    override when one is set, so the "more visible while dragging"
    contrast still holds against a custom grid color -- else the active
    theme's own GRID_COLOR_ACTIVE."""
    if _grid_color_override is not None:
        return _grid_color_override.lighter(150)
    return current().GRID_COLOR_ACTIVE
