"""
New Table dialog (FR-022): collects a table name and column
definitions.

Mirrors NewProjectDialog's shape -- catch-on-submit + show_error(), no
live/inline validation. Real validation happens in
DatabaseManager.create_table (single source of truth for the rules in
database/models.py), which the caller's retry loop invokes; this
dialog only exposes the raw collected values.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

from ...database.models import ALLOWED_COLUMN_TYPES

_COLUMN_HEADERS = ("Name", "Type", "Primary Key", "Nullable")
_TYPE_CHOICES = sorted(ALLOWED_COLUMN_TYPES)


class NewTableDialog(QDialog):
    """On accept(), read `.result_values` for the collected table name
    and raw column rows."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("New Table")
        self.setMinimumWidth(480)

        self.name_edit = QLineEdit(self)
        self.name_edit.setPlaceholderText("my_table")

        self.column_table = QTableWidget(0, len(_COLUMN_HEADERS), self)
        self.column_table.setHorizontalHeaderLabels(_COLUMN_HEADERS)
        self.column_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.column_table.verticalHeader().setVisible(False)

        add_row_btn = QPushButton("Add Column", self)
        add_row_btn.clicked.connect(lambda: self._add_column_row())
        remove_row_btn = QPushButton("Remove Column", self)
        remove_row_btn.clicked.connect(self._remove_selected_rows)
        row_buttons = QHBoxLayout()
        row_buttons.addWidget(add_row_btn)
        row_buttons.addWidget(remove_row_btn)
        row_buttons.addStretch()

        self.error_label = QLabel(self)
        self.error_label.setStyleSheet("color: #c0392b;")
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        form = QFormLayout()
        form.addRow("Table name*:", self.name_edit)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.create_button = buttons.addButton("Create", QDialogButtonBox.ButtonRole.AcceptRole)
        self.create_button.setDefault(True)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        self.create_button.clicked.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(QLabel("Columns:"))
        layout.addWidget(self.column_table)
        layout.addLayout(row_buttons)
        layout.addWidget(self.error_label)
        layout.addWidget(buttons)

        self._add_column_row(name="id", sql_type="INTEGER", primary_key=True, nullable=False)

    def _add_column_row(
        self, name: str = "", sql_type: str = "TEXT",
        primary_key: bool = False, nullable: bool = True,
    ) -> None:
        row = self.column_table.rowCount()
        self.column_table.insertRow(row)
        self.column_table.setItem(row, 0, QTableWidgetItem(name))

        type_combo = QComboBox(self)
        type_combo.addItems(_TYPE_CHOICES)
        type_combo.setCurrentText(sql_type)
        self.column_table.setCellWidget(row, 1, type_combo)

        self.column_table.setCellWidget(row, 2, _centered_checkbox(primary_key))
        self.column_table.setCellWidget(row, 3, _centered_checkbox(nullable))

    def _remove_selected_rows(self) -> None:
        rows = {index.row() for index in self.column_table.selectedIndexes()}
        for row in sorted(rows, reverse=True):
            self.column_table.removeRow(row)

    def show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()

    @property
    def result_values(self) -> dict:
        columns = []
        for row in range(self.column_table.rowCount()):
            name_item = self.column_table.item(row, 0)
            type_combo = self.column_table.cellWidget(row, 1)
            pk_check = _checkbox_in(self.column_table.cellWidget(row, 2))
            nullable_check = _checkbox_in(self.column_table.cellWidget(row, 3))
            columns.append({
                "name": name_item.text().strip() if name_item else "",
                "sql_type": type_combo.currentText() if type_combo else _TYPE_CHOICES[0],
                "primary_key": pk_check.isChecked() if pk_check else False,
                "nullable": nullable_check.isChecked() if nullable_check else True,
            })
        return {
            "name": self.name_edit.text().strip(),
            "columns": columns,
        }


def _centered_checkbox(checked: bool) -> QWidget:
    container = QWidget()
    checkbox = QCheckBox(container)
    checkbox.setChecked(checked)
    layout = QHBoxLayout(container)
    layout.addWidget(checkbox)
    layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.setContentsMargins(0, 0, 0, 0)
    return container


def _checkbox_in(container: QWidget | None) -> QCheckBox | None:
    return container.findChild(QCheckBox) if container is not None else None
