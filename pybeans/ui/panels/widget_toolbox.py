"""
Widget Toolbox panel (FR-008 source side): lists the 12 MVP widget
types (M-016..M-027), grouped by category, and starts a drag carrying
the widget type_id for the Design Canvas to accept on drop.

FR-008/UI-003: a search field above the list filters widgets by name in
real time, collapsing categories with no matches and auto-expanding
categories that do match.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, QMimeData, QByteArray, Signal
from PySide6.QtGui import QDrag, QKeyEvent
from PySide6.QtWidgets import QWidget, QVBoxLayout, QTreeWidget, QTreeWidgetItem, QLineEdit

from ...design.widget_registry import WIDGET_REGISTRY, CATEGORIES, specs_by_category

WIDGET_TYPE_MIME = "application/x-pybeans-widget-type"


class _DraggableWidgetList(QTreeWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self._populate()

    def _populate(self) -> None:
        for category in CATEGORIES:
            category_item = QTreeWidgetItem([category])
            category_item.setFlags(Qt.ItemFlag.ItemIsEnabled)
            self.addTopLevelItem(category_item)
            for spec in specs_by_category(category):
                child = QTreeWidgetItem([spec.display_name])
                child.setData(0, Qt.ItemDataRole.UserRole, spec.type_id)
                child.setFlags(
                    Qt.ItemFlag.ItemIsEnabled
                    | Qt.ItemFlag.ItemIsSelectable
                    | Qt.ItemFlag.ItemIsDragEnabled
                )
                category_item.addChild(child)
            category_item.setExpanded(True)

    def startDrag(self, supportedActions) -> None:
        item = self.currentItem()
        if item is None:
            return
        type_id = item.data(0, Qt.ItemDataRole.UserRole)
        if not type_id:
            return  # a category header, not a widget

        mime = QMimeData()
        mime.setData(WIDGET_TYPE_MIME, QByteArray(type_id.encode("utf-8")))
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.DropAction.CopyAction)

    def filter_items(self, query: str) -> None:
        """FR-008/UI-003: case-insensitive substring match on widget
        display name. A category collapses/hides entirely when it has no
        matches, and auto-expands when it does; clearing the query
        restores every category to its default expanded, all-visible
        state."""
        query = query.strip().lower()
        for i in range(self.topLevelItemCount()):
            category_item = self.topLevelItem(i)
            any_match = False
            for j in range(category_item.childCount()):
                child = category_item.child(j)
                matches = query in child.text(0).lower()
                child.setHidden(bool(query) and not matches)
                any_match = any_match or matches
            category_item.setHidden(bool(query) and not any_match)
            category_item.setExpanded(any_match if query else True)


class _SearchLineEdit(QLineEdit):
    """Esc clears the field and hands focus back to the widget list,
    rather than the default Qt behavior of doing nothing / losing focus
    to whatever's next in the tab order."""

    focus_list_requested = Signal()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.clear()
            self.focus_list_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)


class WidgetToolboxPanel(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)

        self._search_edit = _SearchLineEdit(self)
        self._search_edit.setPlaceholderText("\U0001F50D Search widgets...")
        self._search_edit.setClearButtonEnabled(True)  # built-in Qt "x" clear button, shown only when non-empty
        layout.addWidget(self._search_edit)

        self._list = _DraggableWidgetList(self)
        layout.addWidget(self._list)

        self._search_edit.textChanged.connect(self._list.filter_items)
        self._search_edit.focus_list_requested.connect(self._list.setFocus)
