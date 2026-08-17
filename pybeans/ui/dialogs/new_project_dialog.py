"""
Create Project dialog (UC-001, steps 2-7).

Collects name, location, target framework, and initial settings; the
actual validation/creation happens in ProjectManager (UC-001 steps
8-13) so this dialog stays a thin presentation layer.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QDialog, QFormLayout, QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox,
    QPushButton, QLabel, QFileDialog, QDialogButtonBox, QTextEdit,
)

from ...core.constants import DEFAULT_TARGET_FRAMEWORK


class NewProjectDialog(QDialog):
    """
    On accept(), read `.result_values` for the collected fields.
    Validation errors from ProjectManager are shown back on this dialog
    via show_error() so the user can correct and retry without losing
    their inputs (UC-001 A2/A3).
    """

    def __init__(self, default_location: str | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Create Project")
        self.setMinimumWidth(480)

        self.name_edit = QLineEdit(self)
        self.name_edit.setPlaceholderText("MyPyBeansApp")

        self.location_edit = QLineEdit(self)
        self.location_edit.setText(default_location or str(Path.home()))
        browse_btn = QPushButton("Browse…", self)
        browse_btn.clicked.connect(self._browse_location)
        location_row = QHBoxLayout()
        location_row.addWidget(self.location_edit)
        location_row.addWidget(browse_btn)

        self.framework_combo = QComboBox(self)
        self.framework_combo.addItem(DEFAULT_TARGET_FRAMEWORK)
        self.framework_combo.setEnabled(False)  # SRS 2.5: only PySide6 in v1

        self.description_edit = QTextEdit(self)
        self.description_edit.setMaximumHeight(70)
        self.description_edit.setPlaceholderText("Optional project description…")

        self.author_edit = QLineEdit(self)

        self.error_label = QLabel(self)
        self.error_label.setStyleSheet("color: #c0392b;")
        self.error_label.setWordWrap(True)
        self.error_label.hide()

        form = QFormLayout()
        form.addRow("Project name*:", self.name_edit)
        form.addRow("Location*:", location_row)
        form.addRow("Target framework:", self.framework_combo)
        form.addRow("Author:", self.author_edit)
        form.addRow("Description:", self.description_edit)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Cancel
        )
        self.create_button = buttons.addButton("Create", QDialogButtonBox.ButtonRole.AcceptRole)
        self.create_button.setDefault(True)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        self.create_button.clicked.connect(self.accept)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addWidget(buttons)

    def _browse_location(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Project Location", self.location_edit.text())
        if chosen:
            self.location_edit.setText(chosen)

    def show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()

    @property
    def result_values(self) -> dict:
        return {
            "name": self.name_edit.text().strip(),
            "location": self.location_edit.text().strip(),
            "framework": self.framework_combo.currentText(),
            "author": self.author_edit.text().strip(),
            "description": self.description_edit.toPlainText().strip(),
        }
