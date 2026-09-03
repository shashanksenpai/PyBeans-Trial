"""
Tests for pybeans/ui/hover_glow.py's Phase 8 cyberpunk button-hover
glow. Needs PySide6 + a QApplication -- run headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_hover_glow`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QGraphicsDropShadowEffect, QPushButton

from pybeans.ui.hover_glow import HoverGlowFilter, install

_app = QApplication.instance() or QApplication([])


class HoverGlowFilterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.button = QPushButton("Click Me")
        self.addCleanup(self.button.deleteLater)
        self.filter = HoverGlowFilter()

    def test_enter_applies_a_glow_effect(self) -> None:
        self.assertIsNone(self.button.graphicsEffect())
        self.filter.eventFilter(self.button, QEvent(QEvent.Type.Enter))
        effect = self.button.graphicsEffect()
        self.assertIsInstance(effect, QGraphicsDropShadowEffect)
        self.assertEqual(effect.color().name(), "#ffe600")

    def test_leave_clears_the_glow_effect(self) -> None:
        self.filter.eventFilter(self.button, QEvent(QEvent.Type.Enter))
        self.assertIsNotNone(self.button.graphicsEffect())
        self.filter.eventFilter(self.button, QEvent(QEvent.Type.Leave))
        self.assertIsNone(self.button.graphicsEffect())

    def test_disabled_button_does_not_glow(self) -> None:
        self.button.setEnabled(False)
        self.filter.eventFilter(self.button, QEvent(QEvent.Type.Enter))
        self.assertIsNone(self.button.graphicsEffect())

    def test_non_button_widgets_are_ignored(self) -> None:
        from PySide6.QtWidgets import QLabel
        label = QLabel("not a button")
        self.addCleanup(label.deleteLater)
        # Should not raise, and should not attach anything.
        self.filter.eventFilter(label, QEvent(QEvent.Type.Enter))
        self.assertIsNone(label.graphicsEffect())


class InstallIsIdempotent(unittest.TestCase):
    def test_calling_install_twice_does_not_raise(self) -> None:
        install(_app)
        install(_app)  # should be a no-op the second time, not a duplicate filter

    def test_real_hover_through_the_installed_app_filter(self) -> None:
        install(_app)
        button = QPushButton("Real Button")
        self.addCleanup(button.deleteLater)
        button.show()
        _app.processEvents()

        _app.sendEvent(button, QEvent(QEvent.Type.Enter))
        self.assertIsInstance(button.graphicsEffect(), QGraphicsDropShadowEffect)

        _app.sendEvent(button, QEvent(QEvent.Type.Leave))
        self.assertIsNone(button.graphicsEffect())


if __name__ == "__main__":
    unittest.main()
