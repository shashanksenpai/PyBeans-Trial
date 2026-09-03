"""
Cyberpunk hover glow: every QPushButton in PyBeans' own UI gets a soft
yellow glow on hover (Phase 8 scope extension, requested after the
initial subtle Python-brand accent pass was judged too flat -- "give
it a cyberpunk vibe... glow slightly yellow when hovered over").

QSS alone cannot do a blurred glow -- Qt Style Sheets have no
box-shadow equivalent. A real glow needs a `QGraphicsDropShadowEffect`
(blur + color + zero offset reads as a glow, not a shadow), applied
per-widget. Rather than wiring that into every dialog/panel that
creates a QPushButton (`new_project_dialog.py`, `new_table_dialog.py`,
`settings_dialog.py`, `welcome_screen.py`, ...), one `HoverGlowFilter`
installed application-wide on `QApplication` catches Enter/Leave for
every QPushButton, present and future, with zero changes to any of
those files.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QGraphicsDropShadowEffect, QPushButton, QWidget

_GLOW_COLOR = QColor("#FFE600")  # cyberpunk neon yellow
_GLOW_BLUR_RADIUS = 24.0


class HoverGlowFilter(QObject):
    """Install once via `app.installEventFilter(...)`. Keep a reference
    alive for the app's lifetime -- an event filter with no living
    Python reference gets garbage-collected and silently stops firing."""

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if isinstance(watched, QPushButton):
            if event.type() == QEvent.Type.Enter:
                self._apply_glow(watched)
            elif event.type() == QEvent.Type.Leave:
                self._clear_glow(watched)
        return super().eventFilter(watched, event)

    @staticmethod
    def _apply_glow(button: QWidget) -> None:
        if not button.isEnabled():
            return  # a disabled button glowing on hover would be misleading
        effect = QGraphicsDropShadowEffect(button)
        effect.setColor(_GLOW_COLOR)
        effect.setBlurRadius(_GLOW_BLUR_RADIUS)
        effect.setOffset(0, 0)
        button.setGraphicsEffect(effect)

    @staticmethod
    def _clear_glow(button: QWidget) -> None:
        button.setGraphicsEffect(None)


_installed_filter: HoverGlowFilter | None = None


def install(app) -> None:
    """Idempotent: calling this more than once (e.g. a test re-running
    app.py's startup sequence) does not stack duplicate filters."""
    global _installed_filter
    if _installed_filter is not None:
        return
    _installed_filter = HoverGlowFilter(app)
    app.installEventFilter(_installed_filter)
