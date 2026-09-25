"""
Tests for pybeans/design/theme.py (Phase 8 Unit 3 default visual
theme). Pure Python, no PySide6 -- run directly:
python -m unittest tests.test_theme
"""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.design import theme
from pybeans.design.widget_registry import WIDGET_REGISTRY


def _rule_body(qss: str, selector: str) -> str:
    """The `{ ... }` body of one named rule within a multi-rule QSS
    string (e.g. "QLineEdit" out of a fragment that also has
    "QLineEdit:focus"/"QLineEdit:disabled" rules)."""
    match = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", qss)
    assert match is not None, f"no {selector!r} rule found in:\n{qss}"
    return match.group(1)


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

    def test_text_bearing_widgets_set_an_explicit_color_alongside_their_background(self) -> None:
        """Regression test for a real bug: a base rule that sets an
        explicit background-color without also setting color leaves
        the widget's own text at whatever the ambient app palette
        says -- on a dark-mode OS that's a light color, rendered
        invisibly against the explicit white/light background. Found
        by actually running a generated app on a dark-mode Windows
        machine and grabbing a real QWidget.grab() screenshot (a
        QLineEdit's typed text was completely invisible), not by
        reading the QSS and assuming a background-color implied a
        matching color. `:hover`/`:pressed`/`:focus` pseudo-state
        overlays are exempt -- they only ever tweak background/border
        and rely on the un-pseudo-classed base rule's color via normal
        QSS cascade, which is fine."""
        text_bearing = {
            "QLineEdit": "QLineEdit", "QTextEdit": "QTextEdit", "QComboBox": "QComboBox",
            "QSpinBox": "QSpinBox", "QDoubleSpinBox": "QDoubleSpinBox", "QDateEdit": "QDateEdit",
            "QTimeEdit": "QTimeEdit", "QDateTimeEdit": "QDateTimeEdit",
            "QListWidget": "QListWidget", "QTableWidget": "QTableWidget", "QProgressBar": "QProgressBar",
        }
        for type_id, selector in text_bearing.items():
            body = _rule_body(theme.WIDGET_QSS[type_id], selector)
            with self.subTest(type_id=type_id):
                self.assertIn("background-color:", body)
                self.assertIn("color:", body.replace("background-color:", "").replace("gridline-color:", ""))

        # QTabBar::tab (unselected) and QHeaderView::section render
        # their own text too and aren't a standalone WIDGET_QSS entry.
        tab_body = _rule_body(theme.WIDGET_QSS["QTabWidget"], "QTabBar::tab")
        self.assertIn("color:", tab_body)
        header_body = _rule_body(theme.WIDGET_QSS["QTableWidget"], "QHeaderView::section")
        self.assertIn("color:", header_body)


class AppAndFormQss(unittest.TestCase):
    def test_app_qss_is_non_empty_and_balanced(self) -> None:
        self.assertTrue(theme.APP_QSS.strip())
        self.assertEqual(theme.APP_QSS.count("{"), theme.APP_QSS.count("}"))

    def test_form_qss_sets_a_background_color(self) -> None:
        self.assertIn("background-color", theme.FORM_QSS)


if __name__ == "__main__":
    unittest.main()
