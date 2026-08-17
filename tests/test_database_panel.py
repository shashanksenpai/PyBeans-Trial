"""
Tests for ui/panels/database_panel.py and ui/dialogs/new_table_dialog.py
(FR-022, FR-023). Needs PySide6 + a QApplication. Run with a real
display, or headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_database_panel`
(see CLAUDE.md's Testing section).
"""
from __future__ import annotations

import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from pybeans.database.manager import DatabaseManager
from pybeans.database.models import ColumnSchema, TableSchema
from pybeans.ui.dialogs.new_table_dialog import NewTableDialog
from pybeans.ui.panels.database_panel import DatabasePanel

_app = QApplication.instance() or QApplication([])


class DatabasePanelTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_dbpanel_test_")
        self.root = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.manager = DatabaseManager()

    def test_empty_state_with_no_project(self) -> None:
        panel = DatabasePanel()
        self.assertFalse(panel._empty_label.isHidden())
        self.assertIsNone(panel.selected_database_path())
        self.assertEqual(panel.selected_table_names(), [])

    def test_lists_real_databases_and_tables(self) -> None:
        db_path = self.manager.create_database(self.root, "app")
        table = TableSchema(
            name="products",
            columns=(
                ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
                ColumnSchema(name="name", sql_type="TEXT"),
            ),
        )
        self.manager.create_table(db_path, table)

        panel = DatabasePanel()
        panel.set_project_root(self.root)
        self.assertTrue(panel._empty_label.isHidden())
        self.assertEqual(panel._db_list.count(), 1)
        self.assertEqual(panel._db_list.item(0).text(), "app.db")

        panel._db_list.setCurrentItem(panel._db_list.item(0))
        self.assertEqual(panel.selected_database_path(), db_path)
        self.assertEqual(panel._table_list.count(), 1)
        self.assertEqual(panel.selected_table_names(), [])  # nothing selected yet

        panel._table_list.item(0).setSelected(True)
        self.assertEqual(panel.selected_table_names(), ["products"])

    def test_ineligible_table_shown_disabled(self) -> None:
        db_path = self.manager.create_database(self.root, "app")
        conn = sqlite3.connect(db_path)
        conn.execute('CREATE TABLE "order items" ("id" INTEGER PRIMARY KEY)')
        conn.commit()
        conn.close()

        panel = DatabasePanel()
        panel.set_project_root(self.root)
        panel._db_list.setCurrentItem(panel._db_list.item(0))

        item = panel._table_list.item(0)
        self.assertFalse(bool(item.flags() & Qt.ItemFlag.ItemIsEnabled))
        self.assertIn("valid Python identifiers", item.toolTip())

    def test_set_project_root_none_clears_state(self) -> None:
        self.manager.create_database(self.root, "app")
        panel = DatabasePanel()
        panel.set_project_root(self.root)
        self.assertEqual(panel._db_list.count(), 1)

        panel.set_project_root(None)
        self.assertFalse(panel._empty_label.isHidden())
        self.assertEqual(panel._db_list.count(), 0)


class NewTableDialogTests(unittest.TestCase):
    def test_seeded_with_one_id_row_by_default(self) -> None:
        dialog = NewTableDialog()
        values = dialog.result_values
        self.assertEqual(len(values["columns"]), 1)
        col = values["columns"][0]
        self.assertEqual(col["name"], "id")
        self.assertEqual(col["sql_type"], "INTEGER")
        self.assertTrue(col["primary_key"])
        self.assertFalse(col["nullable"])

    def test_result_values_reflects_edits(self) -> None:
        dialog = NewTableDialog()
        dialog.name_edit.setText("products")
        dialog._add_column_row(name="price", sql_type="REAL", nullable=True)
        values = dialog.result_values
        self.assertEqual(values["name"], "products")
        self.assertEqual([c["name"] for c in values["columns"]], ["id", "price"])

    def test_add_and_remove_column_row(self) -> None:
        dialog = NewTableDialog()
        dialog._add_column_row(name="price", sql_type="REAL")
        self.assertEqual(dialog.column_table.rowCount(), 2)
        dialog.column_table.selectRow(1)
        dialog._remove_selected_rows()
        self.assertEqual(dialog.column_table.rowCount(), 1)

    def test_show_error_displays_message_without_losing_input(self) -> None:
        dialog = NewTableDialog()
        dialog.name_edit.setText("class")  # a Python-keyword table name
        self.assertTrue(dialog.error_label.isHidden())

        dialog.show_error("Table name 'class' is a reserved Python keyword.")

        self.assertFalse(dialog.error_label.isHidden())
        self.assertIn("reserved Python keyword", dialog.error_label.text())
        # retry-on-error: user's already-entered input is preserved
        self.assertEqual(dialog.name_edit.text(), "class")


if __name__ == "__main__":
    unittest.main()
