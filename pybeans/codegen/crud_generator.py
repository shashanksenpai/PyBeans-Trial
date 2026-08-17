"""
CRUD source generation (FR-023): turns a database.models.TableSchema
into a standalone data-access module. Pure function of `table` in ->
source string out -- zero PySide6, zero disk I/O, mirroring
python_generator.py's conventions.

Only ever called on tables that pass database.models.is_crud_eligible,
so every name here is already a guaranteed-safe Python identifier --
no sanitizer or collision-dedup logic is needed (unlike
python_generator.py's _safe_identifier, which solves the different
problem of many sibling widgets needing unique names within one
generated module).
"""

from __future__ import annotations

from dataclasses import dataclass

from ..database.models import ColumnSchema, TableSchema

_PYTHON_TYPE = {
    "INTEGER": "int",
    "TEXT": "str",
    "REAL": "float",
    "BLOB": "bytes",
    "NUMERIC": "float",
}


@dataclass
class GeneratedCrudModule:
    source: str


def generate_crud_module(table: TableSchema, db_filename: str) -> GeneratedCrudModule:
    """FR-023: generates create_/get_/list_/update_/delete_<table> functions
    using plain parameterized SQL (not an ORM -- SRS 9.2 defers that)."""
    pk_column, data_columns = _split_columns(table.columns)
    lines: list[str] = []

    lines.append('"""')
    lines.append(f"Generated CRUD operations for the '{table.name}' table (FR-023).")
    lines.append("")
    lines.append("Written once by PyBeans and never regenerated over -- like")
    lines.append("logic/<name>.py, add validation or extra queries here freely.")
    lines.append("")
    lines.append("Not an ORM (SRS 9.2: ORM support is a future enhancement) -- plain")
    lines.append("parameterized SQL, mirroring pybeans/core/app_database.py's style.")
    lines.append('"""')
    lines.append("from __future__ import annotations")
    lines.append("")
    lines.append("import sqlite3")
    lines.append("from contextlib import closing")
    lines.append("from pathlib import Path")
    lines.append("from typing import Any")
    lines.append("")
    lines.append(f'DB_PATH = Path(__file__).resolve().parent.parent / "database" / {db_filename!r}')
    lines.append("")
    lines.append("")
    lines.append("def _connect() -> sqlite3.Connection:")
    lines.append("    conn = sqlite3.connect(DB_PATH)")
    lines.append("    conn.row_factory = sqlite3.Row")
    lines.append('    conn.execute("PRAGMA foreign_keys = ON")')
    lines.append("    return conn")
    lines.append("")
    lines.append("")

    lines.extend(_emit_create(table.name, pk_column, data_columns))
    lines.append("")
    lines.extend(_emit_get(table.name, pk_column))
    lines.append("")
    lines.extend(_emit_list(table.name))
    lines.append("")
    lines.extend(_emit_update(table.name, pk_column, data_columns))
    lines.append("")
    lines.extend(_emit_delete(table.name, pk_column))

    return GeneratedCrudModule(source="\n".join(lines) + "\n")


def _split_columns(columns: tuple[ColumnSchema, ...]) -> tuple[ColumnSchema, str]:
    pk = next(c for c in columns if c.primary_key)  # exactly one, enforced by validate_table_schema
    data_columns = [c for c in columns if not c.primary_key]
    return pk, data_columns


def _signature_params(columns: list[ColumnSchema]) -> str:
    """Required (non-nullable) columns first, then nullable columns
    with `= None` defaults -- independent of the schema's declared
    column order (which the SQL column list/value tuple still
    follows), since Python doesn't allow a non-default parameter after
    a defaulted one."""
    required = [c for c in columns if not c.nullable]
    optional = [c for c in columns if c.nullable]
    parts = [f"{c.name}: {_PYTHON_TYPE[c.sql_type]}" for c in required]
    parts += [f"{c.name}: {_PYTHON_TYPE[c.sql_type]} | None = None" for c in optional]
    return ", ".join(parts)


def _emit_create(table_name: str, pk: ColumnSchema, columns: list[ColumnSchema]) -> list[str]:
    params = _signature_params(columns)
    if not columns:
        # A PK-only table -- SQLite doesn't accept an empty column/value
        # list ("INSERT INTO t () VALUES ()" is a syntax error).
        return [
            f"def create_{table_name}() -> int:",
            '    """Inserts a new row; returns the new row\'s id."""',
            "    with closing(_connect()) as conn, conn:",
            f'        cursor = conn.execute(\'INSERT INTO "{table_name}" DEFAULT VALUES\')',
            "        return cursor.lastrowid",
        ]
    col_list = ", ".join(f'"{c.name}"' for c in columns)
    placeholders = ", ".join("?" for _ in columns)
    values = ", ".join(c.name for c in columns)
    return [
        f"def create_{table_name}({params}) -> int:",
        '    """Inserts a new row; returns the new row\'s id."""',
        "    with closing(_connect()) as conn, conn:",
        "        cursor = conn.execute(",
        f"            'INSERT INTO \"{table_name}\" ({col_list}) VALUES ({placeholders})',",
        f"            ({values}{',' if len(columns) == 1 else ''}),",
        "        )",
        "        return cursor.lastrowid",
    ]


def _emit_get(table_name: str, pk: ColumnSchema) -> list[str]:
    return [
        "def get_" + table_name + "(row_id: int) -> dict[str, Any] | None:",
        "    with closing(_connect()) as conn:",
        "        row = conn.execute(",
        f"            'SELECT * FROM \"{table_name}\" WHERE \"{pk.name}\" = ?', (row_id,)",
        "        ).fetchone()",
        "    return dict(row) if row else None",
    ]


def _emit_list(table_name: str) -> list[str]:
    return [
        f"def list_{table_name}() -> list[dict[str, Any]]:",
        "    with closing(_connect()) as conn:",
        f'        rows = conn.execute(\'SELECT * FROM "{table_name}"\').fetchall()',
        "    return [dict(row) for row in rows]",
    ]


def _emit_update(table_name: str, pk: ColumnSchema, columns: list[ColumnSchema]) -> list[str]:
    params = _signature_params(columns)
    if not columns:
        # A PK-only table has nothing to SET; a harmless self-assignment
        # keeps the statement valid while still reporting whether the
        # row existed via rowcount.
        return [
            f"def update_{table_name}(row_id: int) -> bool:",
            '    """Returns True if row_id exists, False otherwise."""',
            "    with closing(_connect()) as conn, conn:",
            "        cursor = conn.execute(",
            f"            'UPDATE \"{table_name}\" SET \"{pk.name}\" = \"{pk.name}\" WHERE \"{pk.name}\" = ?',",
            "            (row_id,),",
            "        )",
            "        return cursor.rowcount > 0",
        ]
    set_clause = ", ".join(f'"{c.name}" = ?' for c in columns)
    values = ", ".join(c.name for c in columns)
    return [
        f"def update_{table_name}(row_id: int, {params}) -> bool:",
        '    """Returns True if a row was updated, False if row_id didn\'t exist."""',
        "    with closing(_connect()) as conn, conn:",
        "        cursor = conn.execute(",
        f"            'UPDATE \"{table_name}\" SET {set_clause} WHERE \"{pk.name}\" = ?',",
        f"            ({values}, row_id),",
        "        )",
        "        return cursor.rowcount > 0",
    ]


def _emit_delete(table_name: str, pk: ColumnSchema) -> list[str]:
    return [
        f"def delete_{table_name}(row_id: int) -> bool:",
        "    with closing(_connect()) as conn, conn:",
        "        cursor = conn.execute(",
        f"            'DELETE FROM \"{table_name}\" WHERE \"{pk.name}\" = ?', (row_id,)",
        "        )",
        "        return cursor.rowcount > 0",
    ]
