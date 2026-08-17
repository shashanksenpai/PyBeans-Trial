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
from pybeans.core.settings import AppSettings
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


if __name__ == "__main__":
    unittest.main()
