"""
Tests for database/manager.py (FR-022): create/connect SQLite
databases, create/introspect tables. Pure Python, no PySide6 -- run
directly: python tests/test_database_manager.py
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.database.manager import (
    DatabaseAlreadyExistsError, DatabaseConnectionError, DatabaseManager,
    TableAlreadyExistsError,
)
from pybeans.database.models import ColumnSchema, InvalidColumnTypeError, TableSchema


def make_table(name: str = "products") -> TableSchema:
    return TableSchema(
        name=name,
        columns=(
            ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
            ColumnSchema(name="name", sql_type="TEXT", nullable=False),
            ColumnSchema(name="price", sql_type="REAL", nullable=True),
        ),
    )


class DatabaseManagerTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_dbmanager_test_")
        self.root = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.manager = DatabaseManager()

    def test_create_database_creates_file_and_parent_dir(self) -> None:
        db_path = self.manager.create_database(self.root, "app")
        self.assertTrue(db_path.is_file())
        self.assertEqual(db_path.name, "app.db")
        self.assertEqual(db_path.parent, self.root / "database")

    def test_create_database_collision_raises(self) -> None:
        self.manager.create_database(self.root, "app")
        with self.assertRaises(DatabaseAlreadyExistsError):
            self.manager.create_database(self.root, "app")

    def test_list_databases_enumerates_db_files(self) -> None:
        self.assertEqual(self.manager.list_databases(self.root), [])
        self.manager.create_database(self.root, "app")
        self.manager.create_database(self.root, "logs")
        names = sorted(p.name for p in self.manager.list_databases(self.root))
        self.assertEqual(names, ["app.db", "logs.db"])

    def test_create_table_roundtrips_through_list_tables(self) -> None:
        db_path = self.manager.create_database(self.root, "app")
        self.manager.create_table(db_path, make_table())

        tables = self.manager.list_tables(db_path)
        self.assertEqual([t.name for t in tables], ["products"])
        columns = {c.name: c for c in tables[0].columns}
        self.assertEqual(columns["id"].sql_type, "INTEGER")
        self.assertTrue(columns["id"].primary_key)
        self.assertFalse(columns["id"].nullable)
        self.assertEqual(columns["name"].sql_type, "TEXT")
        self.assertFalse(columns["name"].nullable)
        self.assertEqual(columns["price"].sql_type, "REAL")
        self.assertTrue(columns["price"].nullable)

    def test_create_table_collision_raises(self) -> None:
        db_path = self.manager.create_database(self.root, "app")
        self.manager.create_table(db_path, make_table())
        with self.assertRaises(TableAlreadyExistsError):
            self.manager.create_table(db_path, make_table())

    def test_create_table_rejects_invalid_schema(self) -> None:
        db_path = self.manager.create_database(self.root, "app")
        bad_table = TableSchema(
            name="widgets",
            columns=(
                ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
                ColumnSchema(name="size", sql_type="VARCHAR"),
            ),
        )
        with self.assertRaises(InvalidColumnTypeError):
            self.manager.create_table(db_path, bad_table)
        # rejected before any DDL executes -- no partial table left behind
        self.assertEqual(self.manager.list_tables(db_path), [])

    def test_connect_existing_missing_path_raises_informative_error(self) -> None:
        missing = self.root / "database" / "nope.db"
        with self.assertRaises(DatabaseConnectionError) as ctx:
            self.manager.list_tables(missing)
        self.assertIn(str(missing), str(ctx.exception))

    def test_connect_existing_invalid_file_raises_informative_error(self) -> None:
        db_dir = self.root / "database"
        db_dir.mkdir(parents=True, exist_ok=True)
        garbage_path = db_dir / "garbage.db"
        garbage_path.write_bytes(b"not a db")

        with self.assertRaises(DatabaseConnectionError) as ctx:
            self.manager.list_tables(garbage_path)
        self.assertIn("not a valid SQLite database", str(ctx.exception))

    def test_list_tables_excludes_internal_sqlite_tables(self) -> None:
        db_path = self.manager.create_database(self.root, "app")
        table = TableSchema(
            name="items",
            columns=(
                ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
            ),
        )
        self.manager.create_table(db_path, table)
        # force an sqlite_sequence internal table into existence
        import sqlite3
        conn = sqlite3.connect(db_path)
        conn.execute('CREATE TABLE "counters" ("id" INTEGER PRIMARY KEY AUTOINCREMENT)')
        conn.execute('INSERT INTO "counters" DEFAULT VALUES')
        conn.commit()
        conn.close()

        names = [t.name for t in self.manager.list_tables(db_path)]
        self.assertIn("items", names)
        self.assertIn("counters", names)
        self.assertNotIn("sqlite_sequence", names)


if __name__ == "__main__":
    unittest.main()
