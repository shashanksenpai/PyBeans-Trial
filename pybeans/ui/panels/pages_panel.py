"""
Pages panel (Phase 8 multi-page scope extension -- core/pages.py):
lists a project's pages, lets the user switch between them, and
exposes add/rename/delete/set-start-page as signals.

Passive view, same contract as database_panel.py: every mutation is
actually carried out by MainWindow (which owns ProjectManager/the
per-page undo stacks), then reflected back here via set_pages() --
this panel never edits project.data itself.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QMenu, QPushButton, QVBoxLayout, QWidget,
)

_PAGE_ID_ROLE = Qt.ItemDataRole.UserRole


class PagesPanel(QWidget):
    page_activated = Signal(str)          # page_id -- selection changed to this page
    page_add_requested = Signal()
    page_delete_requested = Signal(str)   # page_id
    page_renamed = Signal(str, str)       # page_id, new_name
    set_start_page_requested = Signal(str)  # page_id

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._updating = False  # suppresses itemChanged/currentItemChanged while set_pages() rebuilds the list

        self._empty_label = QLabel("No project open.")
        self._empty_label.setStyleSheet("color: gray; font-style: italic; padding: 12px;")
        self._empty_label.setWordWrap(True)

        self._list = QListWidget(self)
        self._list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._list.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self._list.currentItemChanged.connect(self._on_current_item_changed)
        self._list.itemChanged.connect(self._on_item_changed)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._on_context_menu_requested)

        add_btn = QPushButton("+ Add Page", self)
        add_btn.clicked.connect(self.page_add_requested)
        self._delete_btn = QPushButton("Delete", self)
        self._delete_btn.clicked.connect(self._on_delete_clicked)
        self._delete_btn.setEnabled(False)

        button_row = QHBoxLayout()
        button_row.addWidget(add_btn)
        button_row.addWidget(self._delete_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._empty_label)
        layout.addWidget(self._list)
        layout.addLayout(button_row)
        self._set_content_visible(False)

    def _set_content_visible(self, visible: bool) -> None:
        self._empty_label.setVisible(not visible)
        self._list.setVisible(visible)

    # ------------------------------------------------------------------
    def set_pages(self, pages: dict[str, str], start_page_id: str | None, active_page_id: str | None) -> None:
        """`pages` is {page_id: name} -- MainWindow passes just the
        display names, not full PageEntry objects, since that's all
        this view needs to render."""
        if not pages:
            self._set_content_visible(False)
            self._list.clear()
            return
        self._set_content_visible(True)

        self._updating = True
        try:
            self._list.clear()
            for page_id, name in pages.items():
                label = f"★ {name}" if page_id == start_page_id else name
                item = QListWidgetItem(label)
                item.setData(_PAGE_ID_ROLE, page_id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                self._list.addItem(item)
                if page_id == active_page_id:
                    self._list.setCurrentItem(item)
        finally:
            self._updating = False
        self._delete_btn.setEnabled(len(pages) > 1 and self._list.currentItem() is not None)

    # ------------------------------------------------------------------
    def _on_current_item_changed(self, current: QListWidgetItem | None, _previous) -> None:
        self._delete_btn.setEnabled(current is not None and self._list.count() > 1)
        if self._updating or current is None:
            return
        self.page_activated.emit(current.data(_PAGE_ID_ROLE))

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        if self._updating:
            return
        page_id = item.data(_PAGE_ID_ROLE)
        new_name = item.text().lstrip("★").strip()
        if new_name:
            self.page_renamed.emit(page_id, new_name)

    def _on_delete_clicked(self) -> None:
        item = self._list.currentItem()
        if item is not None:
            self.page_delete_requested.emit(item.data(_PAGE_ID_ROLE))

    def _on_context_menu_requested(self, pos) -> None:
        item = self._list.itemAt(pos)
        if item is None:
            return
        page_id = item.data(_PAGE_ID_ROLE)
        menu = QMenu(self)
        rename_action = menu.addAction("Rename")
        start_action = menu.addAction("Set as Start Page")
        menu.addSeparator()
        delete_action = menu.addAction("Delete")
        delete_action.setEnabled(self._list.count() > 1)

        chosen = menu.exec(self._list.viewport().mapToGlobal(pos))
        if chosen is rename_action:
            self._list.editItem(item)
        elif chosen is start_action:
            self.set_start_page_requested.emit(page_id)
        elif chosen is delete_action:
            self.page_delete_requested.emit(page_id)
