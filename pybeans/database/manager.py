"""
DatabaseManager (FR-022): create/connect SQLite databases that live in
a project's database/ subdirectory, and create/introspect tables in
them. Named to match the SRS's class-diagram entry.

Unlike pybeans/core/app_database.py's AppDatabase (which owns exactly
one IDE-global file), a single project can have several .db files
(FR-022's acceptance criteria are explicitly plural -- "databases"),
so every method here takes the target path as an explicit argument
rather than binding one in __init__.
"""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from .models import ColumnSchema, TableSchema, validate_table_schema


class DatabaseError(Exception):
    """Base class for database-management failures (FR-022)."""


class DatabaseConnectionError(DatabaseError):
    """FR-022 AC: "Connection failures shall generate informative messages."""


class DatabaseAlreadyExistsError(DatabaseError):
    """A .db file with the requested name already exists."""


class TableAlreadyExistsError(DatabaseError):
    """A table with the requested name already exists in the database."""


class DatabaseManager:
    """Thin, dependency-free wrapper around sqlite3 -- not an ORM by
    design (SRS 9.2: ORM support is a future enhancement)."""

    @staticmethod
    def _database_dir(project_root: Path) -> Path:
        return project_root / "database"

    def create_database(self, project_root: Path, name: str) -> Path:
        db_path = self._database_dir(project_root) / f"{name}.db"
        if db_path.exists():
            raise DatabaseAlreadyExistsError(f"A database named '{name}' already exists.")
        with closing(self._connect_new(db_path)):
            pass  # connecting is what creates the file
        return db_path

    def list_databases(self, project_root: Path) -> list[Path]:
        db_dir = self._database_dir(project_root)
        if not db_dir.is_dir():
            return []
        return sorted(db_dir.glob("*.db"))

    def create_table(self, db_path: Path, table: TableSchema) -> None:
        """Raises a database.models.SchemaError subclass if the schema
        is invalid, or TableAlreadyExistsError on a name collision."""
        validate_table_schema(table)

        with closing(self._connect_existing(db_path)) as conn:
            existing = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table.name,)
            ).fetchone()
            if existing is not None:
                raise TableAlreadyExistsError(f"Table '{table.name}' already exists.")

        column_defs = [self._column_ddl(column) for column in table.columns]
        ddl = f'CREATE TABLE "{table.name}" ({", ".join(column_defs)})'
        with closing(self._connect_existing(db_path)) as conn, conn:
            conn.execute(ddl)

    @staticmethod
    def _column_ddl(column: ColumnSchema) -> str:
        if column.primary_key:
            # NOT NULL is explicit here (not just implied by PRIMARY KEY)
            # so that introspection (list_tables' PRAGMA table_info read)
            # round-trips nullable=False -- SQLite's `notnull` metadata
            # only reflects an explicit constraint, not the fact that an
            # INTEGER PRIMARY KEY conceptually can never hold NULL. This
            # doesn't affect the auto-rowid-assignment behaviour the
            # generated create_<table>() relies on: omitting the column
            # from an INSERT is not the same as assigning it NULL.
            return f'"{column.name}" {column.sql_type} PRIMARY KEY NOT NULL'
        suffix = "" if column.nullable else " NOT NULL"
        return f'"{column.name}" {column.sql_type}{suffix}'

    def list_tables(self, db_path: Path) -> list[TableSchema]:
        with closing(self._connect_existing(db_path)) as conn:
            table_names = [
                row["name"] for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\'"
                ).fetchall()
            ]
            tables = []
            for name in table_names:
                rows = conn.execute(
                    "SELECT name, type, \"notnull\", pk FROM pragma_table_info(?)", (name,)
                ).fetchall()
                columns = tuple(
                    ColumnSchema(
                        name=row["name"],
                        sql_type=(row["type"] or "").upper(),
                        primary_key=bool(row["pk"]),
                        nullable=not bool(row["notnull"]),
                    )
                    for row in rows
                )
                tables.append(TableSchema(name=name, columns=columns))
        return tables

    # ------------------------------------------------------------------
    # Connection handling. sqlite3.connect() does NOT fail for a
    # nonexistent path -- it silently creates an empty, valid file --
    # so "connect to an existing database" and "create a new database"
    # need genuinely different failure semantics, not one ambiguous
    # connect().
    # ------------------------------------------------------------------
    @staticmethod
    def _connect_new(db_path: Path) -> sqlite3.Connection:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _connect_existing(db_path: Path) -> sqlite3.Connection:
        if not db_path.is_file():
            raise DatabaseConnectionError(f"No database file found at '{db_path}'.")
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            # SQLite otherwise validates the file header lazily on the
            # first real statement, so without this probe an invalid
            # file would surface its error late, misattributed to
            # whatever query happened to trigger it.
            conn.execute("PRAGMA schema_version")
        except sqlite3.DatabaseError as exc:
            conn.close()
            raise DatabaseConnectionError(
                f"'{db_path.name}' is not a valid SQLite database: {exc}"
            ) from exc
        return conn
