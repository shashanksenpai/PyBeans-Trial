"""
Design Canvas color constants.

Centralized so canvas visuals have exactly one seam for a future real
light/dark theming pass to hook into. No such pass exists yet --
`AppSettings.theme` is stored but never applied anywhere in the app
(confirmed by inspection: pybeans/app.py's `run()` never reads it) --
so these are plain light-mode QColor constants for now, not a
light/dark pair. Building an app-wide theme system is a separate,
much larger initiative than the Design Canvas UX pass this module was
introduced for.
"""

from __future__ import annotations

from PySide6.QtGui import QColor

SELECTION_COLOR = QColor("#2d7ff9")
HANDLE_FILL_COLOR = QColor("#ffffff")
GUIDE_COLOR = QColor("#ff4d4f")
GRID_COLOR = QColor("#eeeeee")
GRID_COLOR_ACTIVE = QColor("#c9c9c9")  # more visible dotted grid shown while dragging/resizing
CANVAS_BACKGROUND_COLOR = QColor("#ffffff")
FORM_BACKGROUND_COLOR = QColor("#fbfbfb")
FORM_BORDER_COLOR = QColor("#e6e6e6")
DROP_HIGHLIGHT_BORDER_COLOR = QColor("#2d7ff9")
DROP_HIGHLIGHT_FILL_COLOR = QColor(45, 127, 249, 40)  # SELECTION_COLOR, translucent
NESTING_INDICATOR_COLOR = QColor("#b7b7b7")
