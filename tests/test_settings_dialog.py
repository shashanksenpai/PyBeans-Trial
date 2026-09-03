"""
Tests for ui/dialogs/settings_dialog.py -- previously untested. Needs
PySide6 + a QApplication. Run headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_settings_dialog`.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from pybeans.core.app_database import AppDatabase
from pybeans.core.settings import AppSettings, EditorPreferences
from pybeans.ui.dialogs.settings_dialog import SettingsDialog

_app = QApplication.instance() or QApplication([])


class _RecordingCredentialStore:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def set_api_key(self, provider_id: str, api_key: str) -> None:
        self.calls.append((provider_id, api_key))


class SettingsDialogTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_settings_test_")
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.app_db = AppDatabase(db_path=Path(self._tmp) / "app.db")
        self.app_settings = AppSettings(self.app_db)
        self.credential_store = _RecordingCredentialStore()

    def test_accept_with_key_saves_key_and_default_provider(self) -> None:
        dialog = SettingsDialog(self.app_settings, self.credential_store, self.app_db)
        dialog.provider_combo.setCurrentText("anthropic")
        dialog.api_key_edit.setText("sk-fake-key")

        dialog._on_accept()

        self.assertEqual(self.credential_store.calls, [("anthropic", "sk-fake-key")])
        default = self.app_db.get_default_ai_provider()
        self.assertIsNotNone(default)
        self.assertEqual(default["provider_id"], "anthropic")

    def test_accept_with_empty_key_saves_neither(self) -> None:
        dialog = SettingsDialog(self.app_settings, self.credential_store, self.app_db)
        dialog.api_key_edit.setText("")

        dialog._on_accept()

        self.assertEqual(self.credential_store.calls, [])
        self.assertIsNone(self.app_db.get_default_ai_provider())

    def test_accept_with_dark_theme_persists_to_app_settings(self) -> None:
        # Phase 8: AppSettings.theme was write-only from here until
        # ui/ide_theme.py + ui/canvas_theme.py gave it a real reader --
        # confirm the write side still works.
        dialog = SettingsDialog(self.app_settings, self.credential_store, self.app_db)
        dialog.theme_combo.setCurrentText("dark")

        dialog._on_accept()

        self.assertEqual(self.app_settings.theme, "dark")

    def test_accept_with_a_grid_color_preset_persists_its_hex(self) -> None:
        dialog = SettingsDialog(self.app_settings, self.credential_store, self.app_db)
        dialog.grid_color_combo.setCurrentText("Ocean Blue")

        dialog._on_accept()

        self.assertEqual(self.app_settings.editor_preferences.grid_color, "#2f6fed")

    def test_accept_with_theme_default_persists_empty_string(self) -> None:
        dialog = SettingsDialog(self.app_settings, self.credential_store, self.app_db)
        dialog.grid_color_combo.setCurrentText("Ocean Blue")
        dialog.grid_color_combo.setCurrentText("Theme Default")

        dialog._on_accept()

        self.assertEqual(self.app_settings.editor_preferences.grid_color, "")

    def test_reopening_with_a_saved_custom_color_preselects_custom(self) -> None:
        self.app_settings.editor_preferences = EditorPreferences(grid_color="#123456")
        dialog = SettingsDialog(self.app_settings, self.credential_store, self.app_db)

        self.assertEqual(dialog.grid_color_combo.currentText(), "Custom…")
        self.assertEqual(dialog._custom_grid_color, "#123456")


if __name__ == "__main__":
    unittest.main()
