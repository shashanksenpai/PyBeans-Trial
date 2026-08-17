"""
Recovery dialog: prompts the user to accept or discard auto-saved data
after abnormal termination (UC-016, FR-005).
"""

from __future__ import annotations

from PySide6.QtWidgets import QMessageBox, QWidget


def prompt_recover_project(project_name: str, snapshot_time_str: str, parent: QWidget | None = None) -> bool:
    """Returns True if the user chose to recover, False to discard."""
    box = QMessageBox(parent)
    box.setWindowTitle("Recover Project")
    box.setIcon(QMessageBox.Icon.Warning)
    box.setText(f"PyBeans found unsaved changes for project '{project_name}'.")
    box.setInformativeText(
        f"An auto-saved version from {snapshot_time_str} is newer than your last save.\n\n"
        f"Would you like to recover it?"
    )
    recover_btn = box.addButton("Recover", QMessageBox.ButtonRole.AcceptRole)
    box.addButton("Discard", QMessageBox.ButtonRole.DestructiveRole)
    box.setDefaultButton(recover_btn)
    box.exec()
    return box.clickedButton() is recover_btn
