"""
Tests for codegen/crud_generator.py (FR-023): pure string generation
of CRUD modules from a TableSchema. Pure Python, no PySide6 -- run
directly: python tests/test_crud_generator.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.codegen.crud_generator import generate_crud_module
from pybeans.database.models import ColumnSchema, TableSchema


def _exec_module(source: str) -> dict:
    """Bare exec() doesn't populate __file__ the way real module import
    does; the generated code's DB_PATH line needs it, so inject a
    stand-in before running."""
    namespace: dict = {"__file__": str(Path(__file__).parent / "data" / "generated.py")}
    exec(compile(source, "<generated>", "exec"), namespace)
    return namespace


def make_table(**overrides) -> TableSchema:
    defaults = dict(
        name="products",
        columns=(
            ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
            ColumnSchema(name="name", sql_type="TEXT", nullable=False),
            ColumnSchema(name="price", sql_type="REAL", nullable=True),
        ),
    )
    defaults.update(overrides)
    return TableSchema(**defaults)


class GenerateCrudModule(unittest.TestCase):
    def test_output_compiles(self) -> None:
        source = generate_crud_module(make_table(), db_filename="app.db").source
        compile(source, "<generated>", "exec")  # must not raise

    def test_all_five_functions_present_with_correct_names(self) -> None:
        source = generate_crud_module(make_table(), db_filename="app.db").source
        for prefix in ("create_", "get_", "list_", "update_", "delete_"):
            self.assertIn(f"def {prefix}products(", source)

    def test_values_are_parameterized_not_interpolated(self) -> None:
        source = generate_crud_module(make_table(), db_filename="app.db").source
        # every INSERT/UPDATE/SELECT/DELETE statement uses ? placeholders
        self.assertIn("VALUES (?, ?)", source)
        self.assertIn('SET "name" = ?, "price" = ?', source)
        # no raw column values are ever string-formatted into SQL
        self.assertNotIn("f'SELECT", source)
        self.assertNotIn('f"SELECT', source)

    def test_primary_key_excluded_from_create_and_update_signatures(self) -> None:
        source = generate_crud_module(make_table(), db_filename="app.db").source
        namespace = _exec_module(source)
        import inspect
        create_params = list(inspect.signature(namespace["create_products"]).parameters)
        update_params = list(inspect.signature(namespace["update_products"]).parameters)
        self.assertNotIn("id", create_params)
        self.assertEqual(update_params[0], "row_id")
        self.assertNotIn("id", update_params)

    def test_required_before_optional_parameter_ordering(self) -> None:
        # schema declares a required column (sku) AFTER a nullable one
        # (price) -- the generator must still emit valid Python syntax
        # by reordering the *signature* while keeping SQL column order.
        table = make_table(columns=(
            ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
            ColumnSchema(name="price", sql_type="REAL", nullable=True),
            ColumnSchema(name="sku", sql_type="TEXT", nullable=False),
        ))
        source = generate_crud_module(table, db_filename="app.db").source
        compile(source, "<generated>", "exec")  # would raise SyntaxError if misordered

        namespace = _exec_module(source)
        import inspect
        params = list(inspect.signature(namespace["create_products"]).parameters.values())
        # required (sku) must precede optional (price) regardless of schema order
        self.assertEqual(params[0].name, "sku")
        self.assertTrue(params[0].default is inspect.Parameter.empty)
        self.assertEqual(params[1].name, "price")
        self.assertIsNone(params[1].default)

        # the INSERT statement's SQL column list still follows schema order
        self.assertIn('("price", "sku")', source)

    def test_db_path_uses_project_relative_filename(self) -> None:
        source = generate_crud_module(make_table(), db_filename="my_app.db").source
        self.assertIn(repr("my_app.db"), source)
        self.assertIn("Path(__file__).resolve().parent.parent", source)

    def test_pk_only_table_generates_valid_syntax(self) -> None:
        table = make_table(columns=(
            ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
        ))
        source = generate_crud_module(table, db_filename="app.db").source
        compile(source, "<generated>", "exec")  # DEFAULT VALUES / self-assignment fallback paths
        self.assertIn("DEFAULT VALUES", source)


if __name__ == "__main__":
    unittest.main()
