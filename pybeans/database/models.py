"""
Schema dataclasses for FR-022/FR-023: pure data, no sqlite3 I/O (that
lives in manager.py) so pybeans/codegen/crud_generator.py can depend on
shapes here without pulling in a live database connection.
"""

from __future__ import annotations

import keyword
import re
from dataclasses import dataclass

_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")

ALLOWED_COLUMN_TYPES = frozenset({"INTEGER", "TEXT", "REAL", "BLOB", "NUMERIC"})

# SQLite's reserved keywords (https://sqlite.org/lang_keywords.html).
SQLITE_RESERVED_WORDS = frozenset({
    "ABORT", "ACTION", "ADD", "AFTER", "ALL", "ALTER", "ALWAYS", "ANALYZE",
    "AND", "AS", "ASC", "ATTACH", "AUTOINCREMENT", "BEFORE", "BEGIN",
    "BETWEEN", "BY", "CASCADE", "CASE", "CAST", "CHECK", "COLLATE",
    "COLUMN", "COMMIT", "CONFLICT", "CONSTRAINT", "CREATE", "CROSS",
    "CURRENT", "CURRENT_DATE", "CURRENT_TIME", "CURRENT_TIMESTAMP",
    "DATABASE", "DEFAULT", "DEFERRABLE", "DEFERRED", "DELETE", "DESC",
    "DETACH", "DISTINCT", "DO", "DROP", "EACH", "ELSE", "END", "ESCAPE",
    "EXCEPT", "EXCLUDE", "EXCLUSIVE", "EXISTS", "EXPLAIN", "FAIL",
    "FILTER", "FIRST", "FOLLOWING", "FOR", "FOREIGN", "FROM", "FULL",
    "GENERATED", "GLOB", "GROUP", "GROUPS", "HAVING", "IF", "IGNORE",
    "IMMEDIATE", "IN", "INDEX", "INDEXED", "INITIALLY", "INNER", "INSERT",
    "INSTEAD", "INTERSECT", "INTO", "IS", "ISNULL", "JOIN", "KEY", "LAST",
    "LEFT", "LIKE", "LIMIT", "MATCH", "MATERIALIZED", "NATURAL", "NO",
    "NOT", "NOTHING", "NOTNULL", "NULL", "NULLS", "OF", "OFFSET", "ON",
    "OR", "ORDER", "OTHERS", "OUTER", "OVER", "PARTITION", "PLAN",
    "PRAGMA", "PRECEDING", "PRIMARY", "QUERY", "RAISE", "RANGE",
    "RECURSIVE", "REFERENCES", "REGEXP", "REINDEX", "RELEASE", "RENAME",
    "REPLACE", "RESTRICT", "RETURNING", "RIGHT", "ROLLBACK", "ROW",
    "ROWS", "SAVEPOINT", "SELECT", "SET", "TABLE", "TEMP", "TEMPORARY",
    "THEN", "TIES", "TO", "TRANSACTION", "TRIGGER", "UNBOUNDED", "UNION",
    "UNIQUE", "UPDATE", "USING", "VACUUM", "VALUES", "VIEW", "VIRTUAL",
    "WHEN", "WHERE", "WINDOW", "WITH", "WITHOUT",
})


class SchemaError(Exception):
    """Base class for table/column schema failures (FR-022, FR-023)."""


class InvalidIdentifierError(SchemaError):
    """A table/column name isn't a safe SQL + Python identifier."""


class InvalidColumnTypeError(SchemaError):
    """A column's sql_type isn't one of ALLOWED_COLUMN_TYPES."""


class DuplicateColumnNameError(SchemaError):
    """Two columns in the same table share a name."""


class MissingPrimaryKeyError(SchemaError):
    """A table has zero, or more than one, primary_key=True column."""


class InvalidPrimaryKeyTypeError(SchemaError):
    """The primary key column's sql_type isn't INTEGER."""


def validate_identifier(name: str, kind: str) -> None:
    """
    Raises InvalidIdentifierError unless `name` is safe to use both as a
    SQL identifier and as a Python identifier (it becomes a
    data/<name>.py filename and a create_<name>/get_<name>/etc.
    function-name suffix, so SQL-only validation isn't enough -- a
    table named "class" would generate a syntactically broken module).
    """
    if not _IDENTIFIER_RE.match(name):
        raise InvalidIdentifierError(
            f"{kind} name '{name}' must start with a letter or underscore and "
            f"contain only letters, digits, and underscores (max 64 characters)."
        )
    if name.upper() in SQLITE_RESERVED_WORDS:
        raise InvalidIdentifierError(f"{kind} name '{name}' is a reserved SQL keyword.")
    if keyword.iskeyword(name):
        raise InvalidIdentifierError(f"{kind} name '{name}' is a reserved Python keyword.")
    if name.lower().startswith("sqlite_"):
        raise InvalidIdentifierError(
            f"{kind} name '{name}' starts with 'sqlite_', a prefix SQLite reserves for internal use."
        )


@dataclass(frozen=True)
class ColumnSchema:
    name: str
    sql_type: str  # one of ALLOWED_COLUMN_TYPES
    primary_key: bool = False
    nullable: bool = True


@dataclass(frozen=True)
class TableSchema:
    name: str
    columns: tuple[ColumnSchema, ...]


def is_crud_eligible(table: TableSchema) -> bool:
    """
    True iff `table.name` and every column name are safe Python
    identifiers. Tables PyBeans itself creates always qualify (name/
    columns are validated up front by DatabaseManager.create_table);
    tables discovered by introspecting an existing, externally-created
    database might not (e.g. a column named "order date") -- rather
    than sanitizing such names into a separate Python-safe alias,
    CRUD generation is simply not offered for that one table.
    """
    try:
        validate_identifier(table.name, "Table")
        for column in table.columns:
            validate_identifier(column.name, "Column")
    except InvalidIdentifierError:
        return False
    return True


def validate_table_schema(table: TableSchema) -> None:
    """
    Full validation for a table PyBeans is about to CREATE (not for
    introspected/existing tables -- see is_crud_eligible for those).
    Raises the most specific applicable SchemaError subclass.
    """
    validate_identifier(table.name, "Table")

    seen_names: set[str] = set()
    primary_keys: list[ColumnSchema] = []
    for column in table.columns:
        validate_identifier(column.name, "Column")
        if column.name in seen_names:
            raise DuplicateColumnNameError(f"Column name '{column.name}' is used more than once.")
        seen_names.add(column.name)

        if column.sql_type not in ALLOWED_COLUMN_TYPES:
            raise InvalidColumnTypeError(
                f"Column '{column.name}' has type '{column.sql_type}', "
                f"expected one of {sorted(ALLOWED_COLUMN_TYPES)}."
            )
        if column.primary_key:
            primary_keys.append(column)

    if len(primary_keys) != 1:
        raise MissingPrimaryKeyError(
            f"Table '{table.name}' must have exactly one primary key column "
            f"(found {len(primary_keys)})."
        )
    if primary_keys[0].sql_type != "INTEGER":
        raise InvalidPrimaryKeyTypeError(
            f"Primary key column '{primary_keys[0].name}' must be of type INTEGER."
        )
