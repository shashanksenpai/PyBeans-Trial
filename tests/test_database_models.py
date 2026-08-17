"""
Tests for database/models.py (FR-022, FR-023): identifier validation,
schema validation, and CRUD-eligibility rules. Pure Python, no
PySide6 -- run directly: python tests/test_database_models.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.database.models import (
    ColumnSchema, DuplicateColumnNameError, InvalidColumnTypeError,
    InvalidIdentifierError, InvalidPrimaryKeyTypeError, MissingPrimaryKeyError,
    TableSchema, is_crud_eligible, validate_identifier, validate_table_schema,
)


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


class ValidateIdentifier(unittest.TestCase):
    def test_valid_names_pass(self) -> None:
        for name in ("products", "_private", "order_items", "a" * 64):
            validate_identifier(name, "Table")  # must not raise

    def test_rejects_empty_and_too_long(self) -> None:
        with self.assertRaises(InvalidIdentifierError):
            validate_identifier("", "Table")
        with self.assertRaises(InvalidIdentifierError):
            validate_identifier("a" * 65, "Table")

    def test_rejects_starting_with_digit(self) -> None:
        with self.assertRaises(InvalidIdentifierError):
            validate_identifier("1table", "Table")

    def test_rejects_special_characters(self) -> None:
        for name in ("order items", "order-items", "orders;drop", 'orders"'):
            with self.assertRaises(InvalidIdentifierError):
                validate_identifier(name, "Table")

    def test_rejects_sql_reserved_words(self) -> None:
        for name in ("select", "SELECT", "Table", "Where"):
            with self.assertRaises(InvalidIdentifierError):
                validate_identifier(name, "Table")

    def test_rejects_python_keywords(self) -> None:
        for name in ("class", "def", "import", "return"):
            with self.assertRaises(InvalidIdentifierError):
                validate_identifier(name, "Table")

    def test_rejects_sqlite_internal_prefix(self) -> None:
        with self.assertRaises(InvalidIdentifierError):
            validate_identifier("sqlite_stat1", "Table")
        with self.assertRaises(InvalidIdentifierError):
            validate_identifier("SQLite_Foo", "Table")


class ValidateTableSchema(unittest.TestCase):
    def test_valid_table_passes(self) -> None:
        validate_table_schema(make_table())  # must not raise

    def test_bad_table_name_raises(self) -> None:
        with self.assertRaises(InvalidIdentifierError):
            validate_table_schema(make_table(name="class"))

    def test_bad_column_type_raises(self) -> None:
        table = make_table(columns=(
            ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
            ColumnSchema(name="data", sql_type="VARCHAR", nullable=True),
        ))
        with self.assertRaises(InvalidColumnTypeError):
            validate_table_schema(table)

    def test_duplicate_column_names_raise(self) -> None:
        table = make_table(columns=(
            ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
            ColumnSchema(name="name", sql_type="TEXT"),
            ColumnSchema(name="name", sql_type="TEXT"),
        ))
        with self.assertRaises(DuplicateColumnNameError):
            validate_table_schema(table)

    def test_zero_primary_keys_raises(self) -> None:
        table = make_table(columns=(
            ColumnSchema(name="name", sql_type="TEXT"),
        ))
        with self.assertRaises(MissingPrimaryKeyError):
            validate_table_schema(table)

    def test_multiple_primary_keys_raises(self) -> None:
        table = make_table(columns=(
            ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
            ColumnSchema(name="uuid", sql_type="TEXT", primary_key=True, nullable=False),
        ))
        with self.assertRaises(MissingPrimaryKeyError):
            validate_table_schema(table)

    def test_non_integer_primary_key_raises(self) -> None:
        table = make_table(columns=(
            ColumnSchema(name="id", sql_type="TEXT", primary_key=True, nullable=False),
        ))
        with self.assertRaises(InvalidPrimaryKeyTypeError):
            validate_table_schema(table)


class CrudEligibility(unittest.TestCase):
    def test_normal_table_is_eligible(self) -> None:
        self.assertTrue(is_crud_eligible(make_table()))

    def test_bad_table_name_is_ineligible(self) -> None:
        self.assertFalse(is_crud_eligible(make_table(name="order items")))

    def test_bad_column_name_is_ineligible(self) -> None:
        table = make_table(columns=(
            ColumnSchema(name="id", sql_type="INTEGER", primary_key=True, nullable=False),
            ColumnSchema(name="order date", sql_type="TEXT"),
        ))
        self.assertFalse(is_crud_eligible(table))


if __name__ == "__main__":
    unittest.main()
