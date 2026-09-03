"""
Tests for pybeans/ui/widget_factory.py's Phase 8 contrast-aware text
color fix (mirrors pybeans/codegen/python_generator.py's equivalent --
see tests/test_python_generator.py's TextReadability class). Needs
PySide6 + a QApplication -- run headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_widget_factory`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QPushButton

from pybeans.design import theme
from pybeans.design.widget_registry import get_spec
from pybeans.ui.widget_factory import apply_properties, create_widget_instance

_app = QApplication.instance() or QApplication([])


class TextReadability(unittest.TestCase):
    def _make(self, overrides: dict) -> QPushButton:
        props = get_spec("QPushButton").default_properties()
        props.update(overrides)
        return create_widget_instance("QPushButton", props)

    def test_no_override_gets_exactly_the_themed_base_look(self) -> None:
        # Phase 8 Unit 3: a widget with no background_color/customized
        # text_color still gets the theme's default QPushButton QSS
        # (no longer an empty stylesheet) -- but nothing beyond it.
        widget = self._make({})  # default text_color, no background_color
        self.assertEqual(widget.styleSheet(), theme.qss_for("QPushButton"))

    def test_dark_background_with_default_text_gets_white_text(self) -> None:
        widget = self._make({"background_color": "#222222"})
        self.assertIn("color: #ffffff", widget.styleSheet())
        self.assertIn("background-color: #222222", widget.styleSheet())

    def test_light_background_with_default_text_gets_black_text(self) -> None:
        widget = self._make({"background_color": "#f0f0f0"})
        self.assertIn("color: #000000", widget.styleSheet())

    def test_explicit_text_color_respected_even_on_dark_background(self) -> None:
        widget = self._make({"background_color": "#111111", "text_color": "#ff00ff"})
        self.assertIn("color: #ff00ff", widget.styleSheet())
        self.assertIn("background-color: #111111", widget.styleSheet())

    def test_explicit_text_color_with_no_background_still_applies(self) -> None:
        widget = self._make({"text_color": "#ff00ff"})
        self.assertIn("color: #ff00ff", widget.styleSheet())
        # The theme's own QPushButton QSS legitimately sets
        # background-color (hover/pressed/disabled states) -- what
        # this guards is that the OVERRIDE block itself adds no
        # additional one when only text_color was customized.
        base_bg_count = theme.qss_for("QPushButton").count("background-color")
        self.assertEqual(widget.styleSheet().count("background-color"), base_bg_count)

    def test_reapplying_properties_updates_stylesheet(self) -> None:
        # Property Inspector edits call apply_properties() again on the
        # same live widget, not create_widget_instance() -- confirm the
        # fix works on that path too, not just at construction time.
        widget = self._make({})
        self.assertEqual(widget.styleSheet(), theme.qss_for("QPushButton"))
        apply_properties(widget, "QPushButton", {"background_color": "#000000", "text_color": "#000000"})
        self.assertIn("color: #ffffff", widget.styleSheet())

    def test_untouched_widget_type_still_gets_no_stylesheet_when_no_override(self) -> None:
        # QLabel has no theme entry (see theme.py's WIDGET_QSS comment)
        # -- confirm a type with nothing to theme still ends up with a
        # genuinely empty stylesheet, not e.g. a stray newline.
        props = get_spec("QLabel").default_properties()
        widget = create_widget_instance("QLabel", props)
        self.assertEqual(widget.styleSheet(), "")


if __name__ == "__main__":
    unittest.main()
