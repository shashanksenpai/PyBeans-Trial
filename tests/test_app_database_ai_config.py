"""
Tests for core/app_database.py's ai_configuration table (SRS 9.4) --
fully built since before Phase 6 but never exercised by any test
(nor called anywhere in the app) until this phase wired it up. Pure
Python -- run directly: python tests/test_app_database_ai_config.py
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.core.app_database import AppDatabase


class AiConfigurationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_appdb_ai_test_")
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.db = AppDatabase(db_path=Path(self._tmp) / "app.db")

    def test_upsert_then_get_default(self) -> None:
        self.db.upsert_ai_provider_config("anthropic", "Anthropic (Claude)", is_default=True)
        default = self.db.get_default_ai_provider()
        self.assertIsNotNone(default)
        self.assertEqual(default["provider_id"], "anthropic")
        self.assertTrue(default["is_default"])

    def test_get_default_returns_none_when_unset(self) -> None:
        self.assertIsNone(self.db.get_default_ai_provider())

    def test_setting_new_default_clears_previous(self) -> None:
        self.db.upsert_ai_provider_config("anthropic", "Anthropic (Claude)", is_default=True)
        self.db.upsert_ai_provider_config("openai", "OpenAI", is_default=True)

        default = self.db.get_default_ai_provider()
        self.assertEqual(default["provider_id"], "openai")

        configs = {c["provider_id"]: c for c in self.db.get_ai_provider_configs()}
        self.assertFalse(configs["anthropic"]["is_default"])
        self.assertTrue(configs["openai"]["is_default"])

    def test_upsert_updates_existing_row(self) -> None:
        self.db.upsert_ai_provider_config("anthropic", "Anthropic (Claude)", is_default=True)
        self.db.upsert_ai_provider_config("anthropic", "Anthropic (Claude) Updated", is_default=True)
        configs = self.db.get_ai_provider_configs()
        self.assertEqual(len(configs), 1)
        self.assertEqual(configs[0]["display_name"], "Anthropic (Claude) Updated")


if __name__ == "__main__":
    unittest.main()
