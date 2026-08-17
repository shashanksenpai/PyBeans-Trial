"""
Object Hierarchy panel (FR-012): shows the widget tree, supports
reordering/reparenting via drag-and-drop, and syncs selection with
the Design Canvas.
"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QTreeWidget, QTreeWidgetItem, QLabel

from ...design.model import DesignDocument, WidgetNode, DesignError

NODE_ID_ROLE = Qt.ItemDataRole.UserRole


class _HierarchyTree(QTreeWidget):
    """
    Qt's built-in InternalMove drag-drop reorders items in the widget
    tree for us; we just need to read back the resulting parent/order
    after a drop and apply the same change to the DesignDocument.
    """

    reparented = Signal(str, str, int)  # node_id, new_parent_id, new_index

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setDragDropMode(QTreeWidget.DragDropMode.InternalMove)
        self.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)

    def dropEvent(self, event) -> None:
        dragged_items = self.selectedItems()
        super().dropEvent(event)
        # After Qt's own reordering, read back each dragged item's new
        # parent/index and tell the document.
        for item in dragged_items:
            node_id = item.data(0, NODE_ID_ROLE)
            if not node_id:
                continue
            parent_item = item.parent()
            new_parent_id = parent_item.data(0, NODE_ID_ROLE) if parent_item else "root"
            new_index = (parent_item or self.invisibleRootItem()).indexOfChild(item)
            self.reparented.emit(node_id, new_parent_id, new_index)


class ObjectHierarchyPanel(QWidget):
    node_selected = Signal(list)  # list[str] node_ids, emitted when the user selects in the tree
    reparented = Signal(str, str)  # node_id, new_parent_id -- emitted after the document is updated

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._document: DesignDocument | None = None
        self._syncing = False  # guards against feedback loops with canvas selection

        self._empty_label = QLabel("No project open.")
        self._empty_label.setStyleSheet("color: gray; font-style: italic; padding: 12px;")

        self._tree = _HierarchyTree(self)
        self._tree.itemSelectionChanged.connect(self._on_tree_selection_changed)
        self._tree.reparented.connect(self._on_reparented)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._empty_label)
        layout.addWidget(self._tree)
        self._tree.hide()

        self._on_document_reparent_error: str | None = None  # last error, for status bar reporting

    # ------------------------------------------------------------------
    def set_document(self, document: DesignDocument | None) -> None:
        self._document = document
        if document is None:
            self._tree.hide()
            self._empty_label.show()
            return
        self._empty_label.hide()
        self._tree.show()
        self.refresh()

    def refresh(self) -> None:
        if self._document is None:
            return
        self._syncing = True
        try:
            self._tree.clear()
            self._add_children(self._document.root, None)
            self._tree.expandAll()
        finally:
            self._syncing = False

    def _add_children(self, node: WidgetNode, parent_item: QTreeWidgetItem | None) -> None:
        for child in node.children:
            item = QTreeWidgetItem([f"{child.object_name}  ({child.widget_type})"])
            item.setData(0, NODE_ID_ROLE, child.node_id)
            if parent_item is None:
                self._tree.addTopLevelItem(item)
            else:
                parent_item.addChild(item)
            self._add_children(child, item)

    # ------------------------------------------------------------------
    def select_nodes(self, node_ids: list[str]) -> None:
        """Called externally (from canvas selection) to sync the tree's selection."""
        self._syncing = True
        try:
            self._tree.clearSelection()
            for item in self._iter_items():
                if item.data(0, NODE_ID_ROLE) in node_ids:
                    item.setSelected(True)
        finally:
            self._syncing = False

    def _iter_items(self):
        def _walk(item: QTreeWidgetItem):
            yield item
            for i in range(item.childCount()):
                yield from _walk(item.child(i))
        for i in range(self._tree.topLevelItemCount()):
            yield from _walk(self._tree.topLevelItem(i))

    def _on_tree_selection_changed(self) -> None:
        if self._syncing:
            return
        node_ids = [item.data(0, NODE_ID_ROLE) for item in self._tree.selectedItems()]
        self.node_selected.emit(node_ids)

    def _on_reparented(self, node_id: str, new_parent_id: str, new_index: int) -> None:
        if self._document is None:
            return
        try:
            self._document.reparent_widget(node_id, new_parent_id, new_index)
        except DesignError:
            self.refresh()  # revert the tree's visual state to match the (unchanged) document
        else:
            self.reparented.emit(node_id, new_parent_id)
