"""
Tests for pybeans/ui/canvas_theme.py's Phase 8 light/dark palette
switch. Needs PySide6 (QColor) + a QApplication -- run headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_canvas_theme`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from pybeans.ui import canvas_theme

_app = QApplication.instance() or QApplication([])


class SetThemeAndCurrent(unittest.TestCase):
    def tearDown(self) -> None:
        canvas_theme.set_theme("light")  # don't leak state across tests

    def test_defaults_to_light(self) -> None:
        canvas_theme.set_theme("light")
        self.assertEqual(canvas_theme.current().CANVAS_BACKGROUND_COLOR.name(), "#ffffff")

    def test_switching_to_dark_changes_every_color(self) -> None:
        light = canvas_theme.current()
        canvas_theme.set_theme("dark")
        dark = canvas_theme.current()
        for field_name in light.__dataclass_fields__:
            with self.subTest(field=field_name):
                self.assertNotEqual(
                    getattr(light, field_name).name(), getattr(dark, field_name).name(),
                )

    def test_current_reflects_live_switch_not_a_stale_binding(self) -> None:
        # Regression guard for the exact bug this module's docstring
        # warns about: a `from canvas_theme import X` binding wouldn't
        # see set_theme() reassign anything, but calling current() each
        # time must always reflect whichever theme is active right now.
        canvas_theme.set_theme("light")
        before = canvas_theme.current().SELECTION_COLOR.name()
        canvas_theme.set_theme("dark")
        after = canvas_theme.current().SELECTION_COLOR.name()
        self.assertNotEqual(before, after)

    def test_unknown_theme_raises(self) -> None:
        with self.assertRaises(ValueError):
            canvas_theme.set_theme("solarized")


class GridColorOverride(unittest.TestCase):
    def setUp(self) -> None:
        canvas_theme.set_theme("light")

    def tearDown(self) -> None:
        canvas_theme.set_grid_color_override(None)  # don't leak state across tests
        canvas_theme.set_theme("light")

    def test_no_override_falls_back_to_the_theme_default(self) -> None:
        self.assertEqual(canvas_theme.grid_color().name(), canvas_theme.current().GRID_COLOR.name())
        self.assertEqual(canvas_theme.grid_color_active().name(), canvas_theme.current().GRID_COLOR_ACTIVE.name())

    def test_override_replaces_the_static_grid_color(self) -> None:
        canvas_theme.set_grid_color_override("#2f6fed")
        self.assertEqual(canvas_theme.grid_color().name(), "#2f6fed")

    def test_override_lightens_for_the_active_drag_variant(self) -> None:
        canvas_theme.set_grid_color_override("#2f6fed")
        self.assertNotEqual(canvas_theme.grid_color_active().name(), "#2f6fed")

    def test_empty_string_clears_the_override(self) -> None:
        canvas_theme.set_grid_color_override("#2f6fed")
        canvas_theme.set_grid_color_override("")
        self.assertEqual(canvas_theme.grid_color().name(), canvas_theme.current().GRID_COLOR.name())

    def test_presets_include_theme_default_as_an_empty_string(self) -> None:
        self.assertEqual(canvas_theme.GRID_COLOR_PRESETS["Theme Default"], "")


if __name__ == "__main__":
    unittest.main()
