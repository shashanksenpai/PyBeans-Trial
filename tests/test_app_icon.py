"""
Tests for pybeans/ui/app_icon.py's Phase 8 icon loading (graceful
no-crash-if-missing behavior; loading the real file once it exists is
exercised manually, not headlessly, since the repo doesn't ship binary
assets). Needs PySide6 + a QApplication -- run headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_app_icon`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from pybeans.ui import app_icon

_app = QApplication.instance() or QApplication([])


class IconPath(unittest.TestCase):
    def test_returns_none_when_file_missing(self) -> None:
        with patch.object(Path, "is_file", return_value=False):
            self.assertIsNone(app_icon.icon_path())

    def test_returns_path_when_file_present(self) -> None:
        with patch.object(Path, "is_file", return_value=True):
            path = app_icon.icon_path()
            self.assertIsNotNone(path)
            self.assertEqual(path.name, "app_icon.png")

    def test_checks_repo_root_relative_location_first(self) -> None:
        # This repo nests an importable "pybeans" package inside a
        # repo root also named "pybeans" -- a real point of confusion
        # (the user first tried the repo-root-relative path and it
        # wasn't found because only the package-relative one was
        # checked). Confirm that when both candidates would match, the
        # repo-root-relative one -- the more natural reading of "the
        # pybeans folder" for someone browsing the project, not the
        # Python import system -- wins.
        doubled_pybeans = str(Path("pybeans") / "pybeans" / "resources" / "app_icon.png")
        with patch.object(Path, "is_file", return_value=True):
            path = app_icon.icon_path()
        self.assertNotIn(doubled_pybeans, str(path))

    def test_falls_back_to_package_relative_location(self) -> None:
        package_relative_suffix = Path("pybeans") / "resources" / "app_icon.png"

        def fake_is_file(self: Path) -> bool:
            return str(self).endswith(str(package_relative_suffix))

        with patch.object(Path, "is_file", fake_is_file):
            path = app_icon.icon_path()
        self.assertIsNotNone(path)
        self.assertTrue(str(path).endswith(str(package_relative_suffix)))


class LoadIconAndPixmap(unittest.TestCase):
    def test_load_icon_returns_none_when_no_file(self) -> None:
        with patch.object(app_icon, "icon_path", return_value=None):
            self.assertIsNone(app_icon.load_icon())

    def test_load_pixmap_returns_none_when_no_file(self) -> None:
        with patch.object(app_icon, "icon_path", return_value=None):
            self.assertIsNone(app_icon.load_pixmap(64))

    def test_load_icon_returns_none_for_a_nonexistent_path_that_slipped_through(self) -> None:
        # Defensive: even if icon_path() somehow returned a path to a
        # file that isn't a valid image, load_icon() must not raise.
        fake_path = Path("definitely-not-a-real-icon-file.png")
        with patch.object(app_icon, "icon_path", return_value=fake_path):
            self.assertIsNone(app_icon.load_icon())
            self.assertIsNone(app_icon.load_pixmap(64))


if __name__ == "__main__":
    unittest.main()
