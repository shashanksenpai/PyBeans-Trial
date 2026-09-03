"""
Widget factory: builds a real QWidget instance for a given registry
type_id + property dict, and applies property changes to an existing
instance. Kept separate from design/widget_registry.py so that module
stays importable without PySide6.

This is also the single place that knows "type_id X maps to Qt class
Y with property Z" -- the Code Generator (future phase) will want the
same mapping and can reuse WIDGET_REGISTRY, but the *live instantiation*
here is specific to the canvas preview and won't be reused verbatim by
codegen (which emits source text, not objects).
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QDate, QTime, QDateTime
from PySide6.QtGui import QFont, QColor, QPixmap
from PySide6.QtWidgets import (
    QWidget, QLabel, QPushButton, QLineEdit, QTextEdit, QCheckBox,
    QRadioButton, QComboBox, QListWidget, QTableWidget, QFrame, QGroupBox,
    QSlider, QProgressBar, QDial, QSpinBox, QDoubleSpinBox, QDateEdit,
    QTimeEdit, QDateTimeEdit, QCalendarWidget, QTabWidget, QSplitter,
    QScrollArea,
)

from ..design import theme
from ..design.color_utils import readable_text_color
from ..design.widget_registry import get_spec

_ALIGNMENT_MAP = {
    "left": Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
    "center": Qt.AlignmentFlag.AlignCenter,
    "right": Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
}
_FRAME_SHAPE_MAP = {
    "box": QFrame.Shape.Box,
    "panel": QFrame.Shape.Panel,
    "none": QFrame.Shape.NoFrame,
}
_ORIENTATION_MAP = {
    "horizontal": Qt.Orientation.Horizontal,
    "vertical": Qt.Orientation.Vertical,
}
_SCROLLBAR_POLICY_MAP = {
    "auto": Qt.ScrollBarPolicy.ScrollBarAsNeeded,
    "always_on": Qt.ScrollBarPolicy.ScrollBarAlwaysOn,
    "always_off": Qt.ScrollBarPolicy.ScrollBarAlwaysOff,
}
_MIN_MAX_VALUE_WIDGETS = (QSlider, QProgressBar, QDial, QSpinBox)


def create_widget_instance(type_id: str, properties: dict[str, Any]) -> QWidget:
    """Creates a fresh QWidget for `type_id`, with `properties` applied."""
    widget: QWidget

    if type_id == "QLabel":
        widget = QLabel(properties.get("text", "Label"))
    elif type_id == "QLabel_Image":
        widget = QLabel()
        widget.setFrameShape(QFrame.Shape.Box)
        widget.setAlignment(Qt.AlignmentFlag.AlignCenter)
        widget.setText("[Image]")
    elif type_id == "QPushButton":
        widget = QPushButton(properties.get("text", "Button"))
    elif type_id == "QLineEdit":
        widget = QLineEdit(properties.get("text", ""))
    elif type_id == "QTextEdit":
        widget = QTextEdit(properties.get("text", ""))
    elif type_id == "QCheckBox":
        widget = QCheckBox(properties.get("text", "Check Box"))
    elif type_id == "QRadioButton":
        widget = QRadioButton(properties.get("text", "Radio Button"))
    elif type_id == "QComboBox":
        widget = QComboBox()
    elif type_id == "QListWidget":
        widget = QListWidget()
    elif type_id == "QTableWidget":
        widget = QTableWidget()
    elif type_id == "QFrame":
        widget = QFrame()
        widget.setFrameShape(QFrame.Shape.Box)
    elif type_id == "QGroupBox":
        widget = QGroupBox(properties.get("text", "Group Box"))
    elif type_id == "QSlider":
        widget = QSlider(_ORIENTATION_MAP.get(properties.get("orientation", "horizontal"), Qt.Orientation.Horizontal))
    elif type_id == "QProgressBar":
        widget = QProgressBar()
    elif type_id == "QDial":
        widget = QDial()
    elif type_id == "QSpinBox":
        widget = QSpinBox()
    elif type_id == "QDoubleSpinBox":
        widget = QDoubleSpinBox()
    elif type_id == "QDateEdit":
        widget = QDateEdit()
        widget.setCalendarPopup(True)
    elif type_id == "QTimeEdit":
        widget = QTimeEdit()
    elif type_id == "QDateTimeEdit":
        widget = QDateTimeEdit()
        widget.setCalendarPopup(True)
    elif type_id == "QCalendarWidget":
        widget = QCalendarWidget()
    elif type_id == "QTabWidget":
        widget = QTabWidget()
    elif type_id == "QSplitter":
        widget = QSplitter(_ORIENTATION_MAP.get(properties.get("orientation", "horizontal"), Qt.Orientation.Horizontal))
    elif type_id == "QScrollArea":
        widget = QScrollArea()
        widget.setWidgetResizable(True)
    else:
        raise ValueError(f"Unknown widget type '{type_id}'.")

    apply_properties(widget, type_id, properties)
    return widget


def apply_properties(widget: QWidget, type_id: str, properties: dict[str, Any]) -> None:
    """Applies (or re-applies, after a Property Inspector edit) `properties` to `widget`."""
    spec = get_spec(type_id)

    if "text" in properties and hasattr(widget, "setText"):
        widget.setText(properties["text"])
    if "placeholder_text" in properties and hasattr(widget, "setPlaceholderText"):
        widget.setPlaceholderText(properties["placeholder_text"])
    if "read_only" in properties and hasattr(widget, "setReadOnly"):
        widget.setReadOnly(bool(properties["read_only"]))
    if "checked" in properties and hasattr(widget, "setChecked"):
        widget.setChecked(bool(properties["checked"]))
    if "checkable" in properties and hasattr(widget, "setCheckable"):
        widget.setCheckable(bool(properties["checkable"]))
    if "editable" in properties and isinstance(widget, QComboBox):
        widget.setEditable(bool(properties["editable"]))
    if "enabled" in properties:
        widget.setEnabled(bool(properties["enabled"]))
    if "max_length" in properties and isinstance(widget, QLineEdit):
        widget.setMaxLength(int(properties["max_length"]))
    if "alignment" in properties and isinstance(widget, QLabel):
        widget.setAlignment(_ALIGNMENT_MAP.get(properties["alignment"], Qt.AlignmentFlag.AlignLeft))
    if "frame_shape" in properties and isinstance(widget, QFrame):
        widget.setFrameShape(_FRAME_SHAPE_MAP.get(properties["frame_shape"], QFrame.Shape.Box))
    if "orientation" in properties and hasattr(widget, "setOrientation"):
        widget.setOrientation(_ORIENTATION_MAP.get(properties["orientation"], Qt.Orientation.Horizontal))

    if isinstance(widget, QDoubleSpinBox):
        if "minimum" in properties:
            try:
                widget.setMinimum(float(properties["minimum"]))
            except (TypeError, ValueError):
                pass
        if "maximum" in properties:
            try:
                widget.setMaximum(float(properties["maximum"]))
            except (TypeError, ValueError):
                pass
        if "decimals" in properties:
            widget.setDecimals(int(properties["decimals"]))
        if "step" in properties:
            try:
                widget.setSingleStep(float(properties["step"]))
            except (TypeError, ValueError):
                pass
        if "value" in properties:
            try:
                widget.setValue(float(properties["value"]))
            except (TypeError, ValueError):
                pass
    elif isinstance(widget, _MIN_MAX_VALUE_WIDGETS):
        if "minimum" in properties:
            widget.setMinimum(int(properties["minimum"]))
        if "maximum" in properties:
            widget.setMaximum(int(properties["maximum"]))
        if "value" in properties:
            widget.setValue(int(properties["value"]))
        if "step" in properties and isinstance(widget, QSpinBox):
            widget.setSingleStep(int(properties["step"]))

    if "date" in properties and hasattr(widget, "setDate"):
        date_str = properties["date"]
        qdate = QDate.fromString(date_str, Qt.DateFormat.ISODate) if date_str else QDate.currentDate()
        widget.setDate(qdate if qdate.isValid() else QDate.currentDate())
    if "time" in properties and hasattr(widget, "setTime"):
        time_str = properties["time"]
        qtime = QTime.fromString(time_str, "HH:mm:ss") if time_str else QTime.currentTime()
        widget.setTime(qtime if qtime.isValid() else QTime.currentTime())
    if "datetime" in properties and hasattr(widget, "setDateTime"):
        dt_str = properties["datetime"]
        qdt = QDateTime.fromString(dt_str, "yyyy-MM-dd HH:mm:ss") if dt_str else QDateTime.currentDateTime()
        widget.setDateTime(qdt if qdt.isValid() else QDateTime.currentDateTime())
    if properties.get("display_format") and hasattr(widget, "setDisplayFormat"):
        widget.setDisplayFormat(properties["display_format"])
    if "selected_date" in properties and isinstance(widget, QCalendarWidget):
        date_str = properties["selected_date"]
        qdate = QDate.fromString(date_str, Qt.DateFormat.ISODate) if date_str else QDate.currentDate()
        widget.setSelectedDate(qdate if qdate.isValid() else QDate.currentDate())

    if "tabs" in properties and isinstance(widget, QTabWidget):
        # v1: single implicit tab only -- see widget_registry.py comment
        # on QTabWidget (multi-tab child assignment is a future pass).
        titles = [s.strip() for s in str(properties["tabs"]).split(",") if s.strip()]
        while widget.count():
            widget.removeTab(0)
        widget.addTab(QWidget(), titles[0] if titles else "Tab 1")

    if isinstance(widget, QScrollArea):
        if "h_scrollbar_policy" in properties:
            widget.setHorizontalScrollBarPolicy(
                _SCROLLBAR_POLICY_MAP.get(properties["h_scrollbar_policy"], Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            )
        if "v_scrollbar_policy" in properties:
            widget.setVerticalScrollBarPolicy(
                _SCROLLBAR_POLICY_MAP.get(properties["v_scrollbar_policy"], Qt.ScrollBarPolicy.ScrollBarAsNeeded)
            )

    if "items" in properties and isinstance(widget, (QComboBox, QListWidget)):
        items = [s.strip() for s in str(properties["items"]).split(",") if s.strip()]
        widget.clear()
        widget.addItems(items)

    if isinstance(widget, QTableWidget):
        if "rows" in properties:
            widget.setRowCount(int(properties["rows"]))
        if "columns" in properties:
            widget.setColumnCount(int(properties["columns"]))

    font = widget.font()
    if "font_family" in properties and properties["font_family"]:
        font.setFamily(properties["font_family"])
    if "font_size" in properties and properties["font_size"]:
        font.setPointSize(int(properties["font_size"]))
    widget.setFont(font)

    # Phase 8 readability fix: text_color used to be force-applied
    # whenever truthy, which is nearly always (its registry default is
    # "#000000", not empty) -- so a dark background_color paired with
    # the untouched default rendered invisible black-on-black text.
    # Now: an explicitly-customized text_color always wins; otherwise,
    # if a background_color is set, pick a contrast-safe color for it;
    # otherwise leave styling alone entirely (native/theme styling
    # flows through, instead of always forcing black).
    background_color = properties.get("background_color")
    text_color = properties.get("text_color")
    default_text_color = spec.default_properties().get("text_color")
    customized = bool(text_color) and text_color != default_text_color

    override_parts = []
    if background_color:
        effective_text_color = text_color if customized else readable_text_color(background_color)
        override_parts.append(f"color: {effective_text_color};")
        override_parts.append(f"background-color: {background_color};")
    elif customized:
        override_parts.append(f"color: {text_color};")

    # Phase 8 Unit 3: the theme's base look for this widget type is
    # applied first; an explicit background_color/text_color override
    # from the Property Inspector is appended after it, scoped to the
    # widget's own real Qt class (type(widget).__name__, not `type_id`
    # -- QLabel_Image constructs a real QLabel) so it wins the standard
    # CSS cascade (same selector, later declaration wins) for just
    # `color`/`background-color` while every other themed property
    # (border, radius, padding, ...) is left alone, and so it can never
    # bleed into a differently-typed child widget the way an unscoped
    # bare declaration or a `*` selector could.
    theme_qss = theme.qss_for(type_id)
    override_qss = f"{type(widget).__name__} {{ {' '.join(override_parts)} }}" if override_parts else ""
    combined = f"{theme_qss}\n{override_qss}".strip()
    if combined:
        widget.setStyleSheet(combined)

    widget.setVisible(properties.get("_visible", True))
