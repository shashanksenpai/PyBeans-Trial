"""
Property Inspector panel (FR-011): edits the selected widget's
object name, geometry, visibility, and type-specific properties
(text, font, color, etc., per widget_registry.PropertySpec).

Only single-selection editing is supported in this phase -- selecting
multiple widgets shows an informational message rather than attempting
simultaneous multi-edit, which the SRS's acceptance criteria don't
require.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QFormLayout, QLineEdit, QSpinBox, QCheckBox,
    QComboBox, QLabel, QPushButton, QColorDialog, QTextEdit, QListWidget,
    QScrollArea, QGroupBox,
)
from PySide6.QtGui import QColor

from ...design.model import DesignDocument, WidgetNode, DesignError
from ...design.widget_registry import get_spec, PropertySpec, WIDGET_REGISTRY


class PropertyInspectorPanel(QWidget):
    """
    node_changed(node_id, kind) is emitted after any edit:
      kind == "geometry"     -> caller should re-sync the canvas item's pos/size
      kind == "appearance"   -> caller should re-render the inner widget
      kind == "name"         -> caller should refresh the Object Hierarchy label
    """
    node_changed = Signal(str, str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._document: DesignDocument | None = None
        self._node: WidgetNode | None = None
        self._updating = False  # guards against feedback loops while populating fields

        self._empty_label = QLabel("No widget selected.")
        self._empty_label.setStyleSheet("color: gray; font-style: italic; padding: 12px;")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignTop)

        self._form_container = QWidget(self)
        self._form_layout = QVBoxLayout(self._form_container)
        self._form_layout.setContentsMargins(6, 6, 6, 6)

        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setWidget(self._form_container)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._empty_label)
        outer.addWidget(scroll)
        self._scroll = scroll
        self._scroll.hide()

        self._field_widgets: dict[str, QWidget] = {}

    # ------------------------------------------------------------------
    def set_selection(self, document: DesignDocument, node_ids: list[str]) -> None:
        self._document = document
        if len(node_ids) != 1:
            self._node = None
            self._show_empty(
                "No widget selected." if not node_ids else f"{len(node_ids)} widgets selected."
            )
            return
        self._node = document.find(node_ids[0])
        self._show_form()

    def _show_empty(self, message: str) -> None:
        self._empty_label.setText(message)
        self._empty_label.show()
        self._scroll.hide()

    def _show_form(self) -> None:
        self._empty_label.hide()
        self._scroll.show()
        self._rebuild_form()

    # ------------------------------------------------------------------
    def _rebuild_form(self) -> None:
        assert self._node is not None
        node = self._node

        # clear existing form
        while self._form_layout.count():
            child = self._form_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._field_widgets.clear()

        self._updating = True
        try:
            self._form_layout.addWidget(self._build_general_group(node))
            spec = get_spec(node.widget_type) if node.widget_type in WIDGET_REGISTRY else None
            if spec is not None and spec.property_specs:
                self._form_layout.addWidget(self._build_properties_group(node, spec.property_specs))
            if spec is not None and spec.signals:
                self._form_layout.addWidget(self._build_signals_group(spec.signals))
        finally:
            self._updating = False
        self._form_layout.addStretch()

    def _build_general_group(self, node: WidgetNode) -> QGroupBox:
        group = QGroupBox("General", self)
        form = QFormLayout(group)

        name_edit = QLineEdit(node.object_name)
        name_edit.editingFinished.connect(lambda: self._on_name_changed(name_edit))
        self._field_widgets["object_name"] = name_edit
        form.addRow("Object Name:", name_edit)

        x_spin, y_spin = self._make_int_spin(int(node.x)), self._make_int_spin(int(node.y))
        w_spin, h_spin = self._make_int_spin(int(node.width), minimum=8), self._make_int_spin(int(node.height), minimum=8)
        for key, spin in (("x", x_spin), ("y", y_spin), ("width", w_spin), ("height", h_spin)):
            spin.valueChanged.connect(lambda _v, k=key: self._on_geometry_changed(k))
            self._field_widgets[key] = spin
        form.addRow("X:", x_spin)
        form.addRow("Y:", y_spin)
        form.addRow("Width:", w_spin)
        form.addRow("Height:", h_spin)

        visible_check = QCheckBox("Visible")
        visible_check.setChecked(node.visible)
        visible_check.toggled.connect(self._on_visibility_changed)
        self._field_widgets["visible"] = visible_check
        form.addRow(visible_check)

        return group

    def _build_properties_group(self, node: WidgetNode, specs: tuple[PropertySpec, ...]) -> QGroupBox:
        group = QGroupBox("Properties", self)
        form = QFormLayout(group)
        for spec in specs:
            value = node.properties.get(spec.name, spec.default)
            field = self._make_property_field(spec, value)
            self._field_widgets[f"prop:{spec.name}"] = field
            form.addRow(f"{spec.name.replace('_', ' ').title()}:", field)
        return group

    def _build_signals_group(self, signals: tuple[str, ...]) -> QGroupBox:
        group = QGroupBox("Available Signals / Events", self)
        layout = QVBoxLayout(group)
        listw = QListWidget(group)
        listw.addItems(signals)
        listw.setEnabled(False)  # informational in this phase; wired to handlers by the AI/CodeGen phase
        listw.setMaximumHeight(100)
        layout.addWidget(listw)
        note = QLabel("Event handler generation arrives with the AI Assistant / Code Generation phase.")
        note.setWordWrap(True)
        note.setStyleSheet("color: gray; font-size: 11px;")
        layout.addWidget(note)
        return group

    # ---- field construction --------------------------------------------
    def _make_int_spin(self, value: int, minimum: int = -100000, maximum: int = 100000) -> QSpinBox:
        spin = QSpinBox(self)
        spin.setRange(minimum, maximum)
        spin.setValue(value)
        # NFR-003: QSpinBox's default keyboardTracking=True fires
        # valueChanged on every digit typed (e.g. typing "150" fires for
        # 1, 15, 150 in turn), each triggering a canvas re-sync -- disabled
        # so it only fires on Enter/focus-loss/spinner-arrow-click, like a
        # property inspector field should.
        spin.setKeyboardTracking(False)
        return spin

    def _make_property_field(self, spec: PropertySpec, value) -> QWidget:
        if spec.kind == "text":
            field = QLineEdit(str(value))
            field.editingFinished.connect(lambda: self._on_property_changed(spec.name, field.text()))
            return field
        if spec.kind == "multiline_text":
            field = QTextEdit(str(value))
            field.setMaximumHeight(80)
            field.textChanged.connect(lambda: self._on_property_changed(spec.name, field.toPlainText()))
            return field
        if spec.kind == "bool":
            field = QCheckBox(self)
            field.setChecked(bool(value))
            field.toggled.connect(lambda checked: self._on_property_changed(spec.name, checked))
            return field
        if spec.kind == "int":
            field = self._make_int_spin(int(value), minimum=0, maximum=100000)
            field.valueChanged.connect(lambda v: self._on_property_changed(spec.name, v))
            return field
        if spec.kind == "choice":
            field = QComboBox(self)
            field.addItems(list(spec.choices))
            if str(value) in spec.choices:
                field.setCurrentText(str(value))
            field.currentTextChanged.connect(lambda text: self._on_property_changed(spec.name, text))
            return field
        if spec.kind == "color":
            field = QPushButton(str(value) or "Choose…", self)
            field.clicked.connect(lambda: self._on_color_picker(spec.name, field))
            return field
        if spec.kind == "font":
            field = QLineEdit(str(value))
            field.editingFinished.connect(lambda: self._on_property_changed(spec.name, field.text()))
            return field
        # fallback
        field = QLineEdit(str(value))
        field.editingFinished.connect(lambda: self._on_property_changed(spec.name, field.text()))
        return field

    # ---- handlers ---------------------------------------------------------
    def _on_name_changed(self, field: QLineEdit) -> None:
        if self._updating or self._node is None or self._document is None:
            return
        try:
            self._document.set_object_name(self._node.node_id, field.text())
        except DesignError:
            field.setText(self._node.object_name)  # revert on invalid/duplicate name
            return
        self.node_changed.emit(self._node.node_id, "name")

    def _on_geometry_changed(self, key: str) -> None:
        if self._updating or self._node is None:
            return
        spin: QSpinBox = self._field_widgets[key]  # type: ignore[assignment]
        setattr(self._node, key, float(spin.value()))
        self.node_changed.emit(self._node.node_id, "geometry")

    def _on_visibility_changed(self, checked: bool) -> None:
        if self._updating or self._node is None:
            return
        self._node.visible = checked
        self.node_changed.emit(self._node.node_id, "appearance")

    def _on_property_changed(self, name: str, value) -> None:
        if self._updating or self._node is None:
            return
        self._node.properties[name] = value
        self.node_changed.emit(self._node.node_id, "appearance")

    def _on_color_picker(self, prop_name: str, button: QPushButton) -> None:
        if self._node is None:
            return
        current = self._node.properties.get(prop_name, "#000000")
        color = QColorDialog.getColor(QColor(current) if current else QColor("#000000"), self)
        if color.isValid():
            hex_value = color.name()
            button.setText(hex_value)
            self._on_property_changed(prop_name, hex_value)
