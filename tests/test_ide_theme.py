"""
Tests for pybeans/ui/ide_theme.py's Phase 8 IDE chrome light/dark
theme. Needs PySide6 + a QApplication -- run headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_ide_theme`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QMenuBar, QStatusBar, QToolBar, QWidget

from pybeans.ui.ide_theme import apply_ide_theme, apply_landing_chrome, clear_landing_chrome

_app = QApplication.instance() or QApplication([])


class ApplyIdeTheme(unittest.TestCase):
    def tearDown(self) -> None:
        _app.setStyleSheet("")  # don't leak state across tests

    def test_light_drops_dark_specific_rules_but_keeps_the_brand_accent(self) -> None:
        # Phase 8 branding pass: "light" is no longer an empty
        # stylesheet (it carries the blue/yellow accent touch too),
        # but switching away from dark must still drop dark's own
        # base background/text rules.
        apply_ide_theme(_app, "dark")
        self.assertIn("#2b2b2b", _app.styleSheet())  # dark's base background
        apply_ide_theme(_app, "light")
        self.assertNotIn("#2b2b2b", _app.styleSheet())
        self.assertIn("#306998", _app.styleSheet())  # Python-blue accent, present in both themes

    def test_dark_sets_a_nonempty_stylesheet(self) -> None:
        apply_ide_theme(_app, "dark")
        self.assertNotEqual(_app.styleSheet(), "")
        self.assertIn("QMainWindow", _app.styleSheet())

    def test_both_themes_carry_the_python_brand_accent(self) -> None:
        apply_ide_theme(_app, "light")
        self.assertIn("#306998", _app.styleSheet())  # Python blue
        self.assertIn("#FFD43B", _app.styleSheet())  # Python yellow
        apply_ide_theme(_app, "dark")
        self.assertIn("#306998", _app.styleSheet())
        self.assertIn("#FFD43B", _app.styleSheet())

    def test_unknown_theme_raises(self) -> None:
        with self.assertRaises(ValueError):
            apply_ide_theme(_app, "solarized")

    def test_forces_fusion_style_for_both_themes(self) -> None:
        # Real bug found only on an actual Windows window (not
        # QT_QPA_PLATFORM=offscreen, whose default style is already
        # Fusion -- see CLAUDE.md's Testing section for why that made
        # the original bug invisible to headless tests): Qt's native
        # Windows style silently ignores most QSS color rules on
        # complex controls. Fusion is the style Qt itself recommends
        # for stylesheet-driven apps -- confirm it's forced for BOTH
        # themes, not just dark, since Unit 1's per-widget
        # background_color/text_color styling has the same blind spot.
        #
        # Qt wraps whatever the "real" style is in an internal
        # QStyleSheetStyle proxy the moment a *non-empty* stylesheet is
        # active -- and since the Phase 8 branding pass gave "light" a
        # real (accent-only) stylesheet too, both themes now report
        # that proxy class rather than "QFusionStyle" directly; the
        # underlying style is still Fusion either way (that's the
        # whole point of setStyle("Fusion") above), this just confirms
        # apply_ide_theme() doesn't raise or silently no-op for either.
        apply_ide_theme(_app, "light")
        self.assertEqual(_app.style().metaObject().className(), "QStyleSheetStyle")
        apply_ide_theme(_app, "dark")
        self.assertEqual(_app.style().metaObject().className(), "QStyleSheetStyle")

    def test_repolishes_widgets_that_already_existed_before_the_switch(self) -> None:
        # Regression test for a real bug found in manual testing (not
        # by any headless test, which structurally can't see this):
        # app.setStyleSheet("") alone did not visually revert an
        # already-rendered widget from dark back to light -- Qt's
        # per-widget style cache needed an explicit unpolish/polish
        # cycle. Confirm apply_ide_theme() actually forces that on a
        # widget that existed *before* the theme switch, not just on
        # widgets created afterward (which would pick up the new
        # stylesheet automatically and mask this bug).
        existing_widget = QWidget()
        self.addCleanup(existing_widget.deleteLater)
        style_cls = type(existing_widget.style())

        with patch.object(style_cls, "unpolish") as mock_unpolish, \
             patch.object(style_cls, "polish") as mock_polish:
            apply_ide_theme(_app, "dark")

        unpolished = [call.args[0] for call in mock_unpolish.call_args_list]
        polished = [call.args[0] for call in mock_polish.call_args_list]
        self.assertIn(existing_widget, unpolished)
        self.assertIn(existing_widget, polished)


class LandingChrome(unittest.TestCase):
    def setUp(self) -> None:
        self.menu_bar = QMenuBar()
        self.toolbar = QToolBar()
        self.status_bar = QStatusBar()
        self.addCleanup(self.menu_bar.deleteLater)
        self.addCleanup(self.toolbar.deleteLater)
        self.addCleanup(self.status_bar.deleteLater)

    def test_apply_sets_a_matching_dark_stylesheet_on_all_three(self) -> None:
        apply_landing_chrome(self.menu_bar, self.toolbar, self.status_bar)
        for widget in (self.menu_bar, self.toolbar, self.status_bar):
            self.assertIn("#08080f", widget.styleSheet())

    def test_clear_reverts_all_three_to_empty(self) -> None:
        apply_landing_chrome(self.menu_bar, self.toolbar, self.status_bar)
        clear_landing_chrome(self.menu_bar, self.toolbar, self.status_bar)
        for widget in (self.menu_bar, self.toolbar, self.status_bar):
            self.assertEqual(widget.styleSheet(), "")


if __name__ == "__main__":
    unittest.main()
