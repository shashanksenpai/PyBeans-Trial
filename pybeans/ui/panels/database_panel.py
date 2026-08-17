"""
Database panel (FR-022): lists the SQLite databases in the active
project's database/ directory and the tables inside a selected one.

Passive view -- mutating operations (new database/table, generate
CRUD) are triggered from MainWindow's &Database menu and call
DatabaseManager directly, then call refresh() here, matching how
action_generate_code/action_run_application already work off canvas
state rather than delegating to a panel.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QLabel, QListWidget, QListWidgetItem, QVBoxLayout, QWidget,
)

from ...database.manager import DatabaseError, DatabaseManager
from ...database.models import is_crud_eligible

logger = logging.getLogger("pybeans.ui.database_panel")

_INELIGIBLE_TOOLTIP = (
    "Table or column names aren't valid Python identifiers -- "
    "rename them to generate CRUD code."
)


class DatabasePanel(QWidget):
    database_selected = Signal()  # the current .db file selection changed

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._manager = DatabaseManager()
        self._project_root: Path | None = None

        self._empty_label = QLabel("No project open.\nCreate or open a project to manage its databases.")
        self._empty_label.setStyleSheet("color: gray; font-style: italic; padding: 12px;")
        self._empty_label.setWordWrap(True)

        self._db_label = QLabel("Databases:")
        self._db_list = QListWidget(self)
        self._db_list.currentItemChanged.connect(self._on_database_changed)

        self._table_label = QLabel("Tables:")
        self._table_list = QListWidget(self)
        self._table_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._empty_label)
        layout.addWidget(self._db_label)
        layout.addWidget(self._db_list)
        layout.addWidget(self._table_label)
        layout.addWidget(self._table_list)
        self._set_content_visible(False)

    def _set_content_visible(self, visible: bool) -> None:
        self._empty_label.setVisible(not visible)
        for widget in (self._db_label, self._db_list, self._table_label, self._table_list):
            widget.setVisible(visible)

    def set_project_root(self, root_path: Path | None) -> None:
        self._project_root = Path(root_path) if root_path else None
        self._db_list.clear()
        self._table_list.clear()
        if self._project_root is None:
            self._set_content_visible(False)
            return
        self._set_content_visible(True)
        self.refresh()

    def refresh(self) -> None:
        if self._project_root is None:
            return
        previously_selected = self.selected_database_path()
        self._db_list.clear()
        for db_path in self._manager.list_databases(self._project_root):
            item = QListWidgetItem(db_path.name)
            item.setData(Qt.ItemDataRole.UserRole, str(db_path))
            self._db_list.addItem(item)
            if previously_selected is not None and db_path == previously_selected:
                self._db_list.setCurrentItem(item)
        self._refresh_tables()

    def _on_database_changed(self, current: QListWidgetItem | None = None, previous: QListWidgetItem | None = None) -> None:
        self._refresh_tables()
        self.database_selected.emit()

    def _refresh_tables(self) -> None:
        self._table_list.clear()
        db_path = self.selected_database_path()
        if db_path is None:
            return
        data_dir = self._project_root / "data" if self._project_root else None
        try:
            tables = self._manager.list_tables(db_path)
        except DatabaseError as exc:
            logger.warning("Could not list tables for '%s': %s", db_path, exc)
            return
        for table in tables:
            item = QListWidgetItem(table.name)
            item.setData(Qt.ItemDataRole.UserRole, table.name)
            if not is_crud_eligible(table):
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable & ~Qt.ItemFlag.ItemIsEnabled)
                item.setToolTip(_INELIGIBLE_TOOLTIP)
            elif data_dir is not None and (data_dir / f"{table.name}.py").exists():
                item.setText(f"{table.name}  ✓ CRUD generated")
            self._table_list.addItem(item)

    def selected_database_path(self) -> Path | None:
        item = self._db_list.currentItem()
        if item is None:
            return None
        return Path(item.data(Qt.ItemDataRole.UserRole))

    def selected_table_names(self) -> list[str]:
        return [item.data(Qt.ItemDataRole.UserRole) for item in self._table_list.selectedItems()]
