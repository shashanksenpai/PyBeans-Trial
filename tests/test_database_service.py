"""
Tests for codegen/service.py's generate_table_source (FR-023): writes
generated CRUD modules to <project>/data/, once. Mirrors
test_codegen_service.py's structure. Pure Python, no PySide6 -- run
directly: python tests/test_database_service.py
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.codegen.service import generate_table_source
from pybeans.core.project import Project, ProjectSettings
from pybeans.database.manager import DatabaseManager
from pybeans.database.models import ColumnSchema, TableSchema


def make_project(root_path: Path) -> Project:
    now = datetime.now(timezone.utc).isoformat()
    return Project(
        project_id="test-project", name="TestProject", root_path=root_path,
        created_at=now, modified_at=now, settings=ProjectSettings(),
    )


def make_table() -> TableSchema:
    return TableSchema(
        name="products",
        columns=(
            ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
            ColumnSchema(name="name", sql_type="TEXT", nullable=False),
        ),
    )


class GenerateTableSource(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_dbservice_test_")
        self.root = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.project = make_project(self.root)
        self.manager = DatabaseManager()
        self.db_path = self.manager.create_database(self.root, "app")

    def test_first_generation_creates_module_and_init(self) -> None:
        result = generate_table_source(self.project, self.db_path, make_table())
        self.assertTrue(result.module_file.is_file())
        self.assertTrue(result.created)
        self.assertEqual(result.module_file, self.root / "data" / "products.py")
        self.assertTrue((self.root / "data" / "__init__.py").is_file())

    def test_regeneration_preserves_hand_edited_module(self) -> None:
        result = generate_table_source(self.project, self.db_path, make_table())
        custom_content = "# hand-added validation\ndef extra():\n    return 1\n"
        result.module_file.write_text(custom_content, encoding="utf-8")

        result2 = generate_table_source(self.project, self.db_path, make_table())
        self.assertFalse(result2.created)
        self.assertEqual(result2.module_file.read_text(encoding="utf-8"), custom_content)

    def test_no_tmp_files_left_behind(self) -> None:
        generate_table_source(self.project, self.db_path, make_table())
        leftovers = list((self.root / "data").rglob("*.tmp"))
        self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
