"""
Framework-agnostic database module (FR-022, FR-023): schema dataclasses
and a thin SQLite wrapper for the databases a user's *generated
project* creates or connects to.

Deliberately unrelated to pybeans/core/app_database.py, which is
PyBeans' own IDE-level metadata store (SRS Section 9). Deliberately
has zero PySide6 imports, matching pybeans/design/'s convention, so it
is unit-testable without a display.
"""
