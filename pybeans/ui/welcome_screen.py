"""
Welcome/Home screen shown when no project is open (UC-001 precondition:
"The user is on the Home Screen or has selected File -> New Project").
"""

from __future__ import annotations

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QListWidget,
    QListWidgetItem, QFrame,
)

from ..core.app_database import RecentProjectEntry
from .. import __version__


class WelcomeScreen(QWidget):
    new_project_requested = Signal()
    open_project_requested = Signal()
    recent_project_selected = Signal(str)  # project_path

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        title = QLabel("PyBeans")
        title.setStyleSheet("font-size: 32px; font-weight: bold;")
        subtitle = QLabel("AI-Powered Low-Code Python GUI Builder")
        subtitle.setStyleSheet("color: gray; font-size: 14px;")
        version_label = QLabel(f"v{__version__}")
        version_label.setStyleSheet("color: gray; font-size: 11px;")

        new_btn = QPushButton("＋  New Project")
        new_btn.setMinimumHeight(40)
        new_btn.clicked.connect(self.new_project_requested)

        open_btn = QPushButton("📂  Open Project")
        open_btn.setMinimumHeight(40)
        open_btn.clicked.connect(self.open_project_requested)

        actions_col = QVBoxLayout()
        actions_col.addWidget(title)
        actions_col.addWidget(subtitle)
        actions_col.addSpacing(20)
        actions_col.addWidget(new_btn)
        actions_col.addWidget(open_btn)
        actions_col.addStretch()
        actions_col.addWidget(version_label)

        recent_label = QLabel("Recent Projects")
        recent_label.setStyleSheet("font-weight: bold;")
        self.recent_list = QListWidget()
        self.recent_list.itemDoubleClicked.connect(self._on_recent_double_clicked)

        recent_col = QVBoxLayout()
        recent_col.addWidget(recent_label)
        recent_col.addWidget(self.recent_list)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.VLine)
        divider.setFrameShadow(QFrame.Shadow.Sunken)

        main_row = QHBoxLayout(self)
        left_wrap = QWidget()
        left_wrap.setLayout(actions_col)
        left_wrap.setFixedWidth(260)
        main_row.addWidget(left_wrap)
        main_row.addWidget(divider)
        right_wrap = QWidget()
        right_wrap.setLayout(recent_col)
        main_row.addWidget(right_wrap)

    def set_recent_projects(self, entries: list[RecentProjectEntry]) -> None:
        self.recent_list.clear()
        if not entries:
            item = QListWidgetItem("No recent projects yet.")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.recent_list.addItem(item)
            return
        for entry in entries:
            item = QListWidgetItem(f"{entry.project_name}\n{entry.project_path}")
            item.setData(Qt.ItemDataRole.UserRole, entry.project_path)
            self.recent_list.addItem(item)

    def _on_recent_double_clicked(self, item: QListWidgetItem) -> None:
        path = item.data(Qt.ItemDataRole.UserRole)
        if path:
            self.recent_project_selected.emit(path)
