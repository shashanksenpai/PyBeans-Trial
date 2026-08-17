"""
Project Explorer panel: file-tree view of the active project's
directory, used for FR-006 (Manage Project Assets) and general project
navigation. This one is fully functional in Phase 1 -- it doesn't
depend on the Design Canvas existing.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QTreeView, QLabel

try:
    # PySide6 >= 6.6 or so: QFileSystemModel lives in QtGui
    from PySide6.QtGui import QFileSystemModel
except ImportError:
    # Older PySide6: QFileSystemModel lives in QtWidgets
    from PySide6.QtWidgets import QFileSystemModel


class ProjectExplorerPanel(QWidget):
    file_double_clicked = Signal(str)  # emits absolute path

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._model = QFileSystemModel(self)
        self._tree = QTreeView(self)
        self._tree.setModel(self._model)
        self._tree.setHeaderHidden(False)
        for col in (1, 2, 3):  # hide size/type/date-modified columns to save space
            self._tree.hideColumn(col)
        self._tree.doubleClicked.connect(self._on_double_clicked)

        self._empty_label = QLabel("No project open.\nCreate or open a project to browse its files.")
        self._empty_label.setStyleSheet("color: gray; font-style: italic; padding: 12px;")
        self._empty_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._empty_label)
        layout.addWidget(self._tree)
        self._tree.hide()

    def set_project_root(self, root_path: str | Path | None) -> None:
        if root_path is None:
            self._tree.hide()
            self._empty_label.show()
            return

        root_path = str(root_path)
        self._model.setRootPath(root_path)
        self._tree.setRootIndex(self._model.index(root_path))
        self._empty_label.hide()
        self._tree.show()

    def _on_double_clicked(self, index) -> None:
        path = self._model.filePath(index)
        if Path(path).is_file():
            self.file_double_clicked.emit(path)
