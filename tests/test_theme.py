"""
Tests for pybeans/design/theme.py (Phase 8 Unit 3 default visual
theme). Pure Python, no PySide6 -- run directly:
python -m unittest tests.test_theme
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.design import theme
from pybeans.design.widget_registry import WIDGET_REGISTRY


class QssFor(unittest.TestCase):
    def test_themed_type_returns_a_non_empty_fragment(self) -> None:
        self.assertIn("QPushButton", theme.qss_for("QPushButton"))
        self.assertIn(theme.ACCENT, theme.qss_for("QPushButton"))

    def test_every_theme_entry_key_is_a_real_registry_type(self) -> None:
        for type_id in theme.WIDGET_QSS:
            self.assertIn(type_id, WIDGET_REGISTRY, f"{type_id!r} is not a real widget_registry type_id")

    def test_untouched_types_return_empty_string(self) -> None:
        for type_id in ("QLabel", "QLabel_Image", "QDial", "QCalendarWidget", "QSplitter"):
            self.assertEqual(theme.qss_for(type_id), "")

    def test_unknown_type_returns_empty_string_rather_than_raising(self) -> None:
        self.assertEqual(theme.qss_for("NotARealWidgetType"), "")

    def test_every_qss_fragment_has_balanced_braces(self) -> None:
        for type_id, qss in theme.WIDGET_QSS.items():
            with self.subTest(type_id=type_id):
                self.assertEqual(qss.count("{"), qss.count("}"))


class AppAndFormQss(unittest.TestCase):
    def test_app_qss_is_non_empty_and_balanced(self) -> None:
        self.assertTrue(theme.APP_QSS.strip())
        self.assertEqual(theme.APP_QSS.count("{"), theme.APP_QSS.count("}"))

    def test_form_qss_sets_a_background_color(self) -> None:
        self.assertIn("background-color", theme.FORM_QSS)


if __name__ == "__main__":
    unittest.main()
