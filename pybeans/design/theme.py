"""
Default visual theme for the Design Canvas, Live Preview, and every
generated/exported/packaged app (Phase 8 Unit 3).

Confirmed with the user: ONE default theme, not a preset picker --
keeps this module's shape simple (a flat set of constants + QSS
strings) and forward-compatible if a picker is ever wanted later (a
`THEMES: dict[str, ...]` swap-in would be additive, not a rewrite).

Pure data + QSS template strings, zero PySide6 imports (same
convention as color_utils.py/alignment.py): both
ui/widget_factory.py (live Design Canvas + Live Preview rendering --
Preview execs the same generated ui module text, so styling it any
other way would silently diverge from what generated code emits) and
codegen/python_generator.py (generated source text) read from this
ONE place, so the canvas, Preview, and a real running generated app
can never visually diverge.

Deliberately does NOT touch pybeans/ui/canvas_theme.py's light/dark
palette or pybeans/ui/ide_theme.py's IDE chrome -- those are the
Design Canvas editing surface's and the IDE's own two other,
independent theming surfaces (see CLAUDE.md's Current status section).
This module is specifically the *generated app's own* look: the
Property Inspector's background_color/text_color overrides (see
color_utils.readable_text_color, applied first) still win over these
defaults wherever a user has actually set one -- see qss_for()'s
callers for the exact cascade.
"""

from __future__ import annotations

ACCENT = "#4B8BBE"          # Python's lighter logo blue -- same accent already used in ide_theme.py/canvas_theme.py
ACCENT_HOVER = "#5b9bd1"
ACCENT_PRESSED = "#306998"  # Python's darker logo blue
ACCENT_TEXT = "#ffffff"
RADIUS = 6
BORDER = "#c9ced6"
FIELD_BG = "#ffffff"
# Explicit dark text for every FIELD_BG-backed widget below. Without
# this, a widget styled with only `background-color` (no `color`) is
# considered "styled" by Qt's QSS engine and stops inheriting the
# application palette's *background* -- but it keeps inheriting the
# palette's *text* color, which on a dark-mode OS defaults to a light
# color. The result is invisible light-on-white text: real bug, found
# by actually running a generated app on a dark-mode Windows machine
# and grabbing a real screenshot (QWidget.grab()), not by reading the
# QSS and assuming it was fine -- see docs/PROJECT_CONTEXT.md.
FIELD_TEXT = "#1a1a1a"
DISABLED_BG = "#eef0f3"
DISABLED_TEXT = "#9aa2ad"

# Seeded once into generated main.py's app.setStyleSheet() call
# (write-once -- freely editable/removable). Only app-wide chrome that
# has no single owning widget lives here; everything widget-specific
# lives in WIDGET_QSS instead, so it also reaches Live Preview (which
# never runs main.py -- see preview.py's docstring).
APP_QSS = f"""
QToolTip {{
    background-color: #2b2b2b;
    color: #ffffff;
    border: 1px solid {BORDER};
    padding: 4px 8px;
    border-radius: 4px;
}}
""".strip()

# The top-level form/window's own background -- generate_ui_module()
# emits this as one form.setStyleSheet(...) line, which is also what
# makes it reach Live Preview automatically (preview.py execs that
# same generated setup_ui() text against a real form widget).
FORM_QSS = "background-color: #f5f6f8;"


def _field_qss(qt_class: str) -> str:
    """Shared "text/numeric input field" look -- QLineEdit, QTextEdit,
    QComboBox, and every QAbstractSpinBox/QDateTimeEdit-family type all
    read the same way to a user, so they share one template rather
    than each getting a hand-duplicated block."""
    return f"""
{qt_class} {{
    background-color: {FIELD_BG};
    color: {FIELD_TEXT};
    border: 1px solid {BORDER};
    border-radius: {RADIUS}px;
    padding: 4px 8px;
}}
{qt_class}:focus {{
    border: 1px solid {ACCENT};
}}
{qt_class}:disabled {{
    background-color: {DISABLED_BG};
    color: {DISABLED_TEXT};
}}
""".strip()


def _checkable_qss(qt_class: str) -> str:
    """Shared look for QCheckBox/QRadioButton -- just a themed
    indicator box/circle; Qt's own native label-text rendering next to
    it is left alone."""
    return f"""
{qt_class} {{
    spacing: 6px;
}}
{qt_class}::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {BORDER};
    border-radius: 3px;
}}
{qt_class}::indicator:checked {{
    background-color: {ACCENT};
    border: 1px solid {ACCENT_PRESSED};
}}
""".strip()


_BUTTON_QSS = f"""
QPushButton {{
    background-color: {ACCENT};
    color: {ACCENT_TEXT};
    border: none;
    border-radius: {RADIUS}px;
    padding: 6px 16px;
}}
QPushButton:hover {{
    background-color: {ACCENT_HOVER};
}}
QPushButton:pressed {{
    background-color: {ACCENT_PRESSED};
}}
QPushButton:disabled {{
    background-color: {DISABLED_BG};
    color: {DISABLED_TEXT};
}}
""".strip()

_GROUPBOX_QSS = f"""
QGroupBox {{
    border: 1px solid {BORDER};
    border-radius: {RADIUS}px;
    margin-top: 10px;
    padding-top: 10px;
    font-weight: 600;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
    color: {ACCENT_PRESSED};
}}
""".strip()

_FRAME_QSS = f"""
QFrame {{
    border: 1px solid {BORDER};
    border-radius: {RADIUS}px;
}}
""".strip()

_TABWIDGET_QSS = f"""
QTabWidget::pane {{
    border: 1px solid {BORDER};
    border-radius: {RADIUS}px;
    top: -1px;
}}
QTabBar::tab {{
    background-color: {DISABLED_BG};
    color: {FIELD_TEXT};
    border: 1px solid {BORDER};
    border-bottom: none;
    border-top-left-radius: {RADIUS}px;
    border-top-right-radius: {RADIUS}px;
    padding: 6px 14px;
    margin-right: 2px;
}}
QTabBar::tab:selected {{
    background-color: {FIELD_BG};
    color: {ACCENT_PRESSED};
    font-weight: 600;
}}
""".strip()

_PROGRESSBAR_QSS = f"""
QProgressBar {{
    border: 1px solid {BORDER};
    border-radius: {RADIUS}px;
    text-align: center;
    background-color: {DISABLED_BG};
    color: {FIELD_TEXT};
}}
QProgressBar::chunk {{
    background-color: {ACCENT};
    border-radius: {RADIUS}px;
}}
""".strip()

_SLIDER_QSS = f"""
QSlider::groove:horizontal {{
    height: 4px;
    background: {BORDER};
    border-radius: 2px;
}}
QSlider::handle:horizontal {{
    background: {ACCENT};
    width: 14px;
    height: 14px;
    margin: -6px 0;
    border-radius: 7px;
}}
QSlider::groove:vertical {{
    width: 4px;
    background: {BORDER};
    border-radius: 2px;
}}
QSlider::handle:vertical {{
    background: {ACCENT};
    width: 14px;
    height: 14px;
    margin: 0 -6px;
    border-radius: 7px;
}}
""".strip()

_LISTWIDGET_QSS = f"""
QListWidget {{
    border: 1px solid {BORDER};
    border-radius: {RADIUS}px;
    background-color: {FIELD_BG};
    color: {FIELD_TEXT};
}}
QListWidget::item:selected {{
    background-color: {ACCENT};
    color: {ACCENT_TEXT};
}}
""".strip()

_TABLEWIDGET_QSS = f"""
QTableWidget {{
    border: 1px solid {BORDER};
    border-radius: {RADIUS}px;
    background-color: {FIELD_BG};
    color: {FIELD_TEXT};
    gridline-color: {BORDER};
}}
QTableWidget::item:selected {{
    background-color: {ACCENT};
    color: {ACCENT_TEXT};
}}
QHeaderView::section {{
    background-color: {DISABLED_BG};
    color: {FIELD_TEXT};
    border: none;
    border-bottom: 1px solid {BORDER};
    padding: 4px;
}}
""".strip()

_SCROLLAREA_QSS = f"""
QScrollArea {{
    border: 1px solid {BORDER};
    border-radius: {RADIUS}px;
}}
""".strip()

# Keyed by widget_registry.py type_id (not always the same as the real
# Qt class -- e.g. QLabel_Image constructs a real QLabel -- callers
# resolve the real Qt class name themselves for the selector text; see
# qss_for()'s callers in widget_factory.py/python_generator.py).
# QLabel, QLabel_Image, QDial, QCalendarWidget, and QSplitter are
# deliberately left native (no entry -- qss_for() returns "" for them):
# QLabel's look is already fully governed by Unit 1's color logic, and
# a good QSS-only treatment for the other four isn't worth the risk
# without real visual verification of anything more elaborate.
WIDGET_QSS: dict[str, str] = {
    "QPushButton": _BUTTON_QSS,
    "QLineEdit": _field_qss("QLineEdit"),
    "QTextEdit": _field_qss("QTextEdit"),
    "QComboBox": _field_qss("QComboBox"),
    "QSpinBox": _field_qss("QSpinBox"),
    "QDoubleSpinBox": _field_qss("QDoubleSpinBox"),
    "QDateEdit": _field_qss("QDateEdit"),
    "QTimeEdit": _field_qss("QTimeEdit"),
    "QDateTimeEdit": _field_qss("QDateTimeEdit"),
    "QCheckBox": _checkable_qss("QCheckBox"),
    "QRadioButton": _checkable_qss("QRadioButton"),
    "QGroupBox": _GROUPBOX_QSS,
    "QFrame": _FRAME_QSS,
    "QTabWidget": _TABWIDGET_QSS,
    "QProgressBar": _PROGRESSBAR_QSS,
    "QSlider": _SLIDER_QSS,
    "QListWidget": _LISTWIDGET_QSS,
    "QTableWidget": _TABLEWIDGET_QSS,
    "QScrollArea": _SCROLLAREA_QSS,
}


def qss_for(widget_type: str) -> str:
    """The theme's base QSS fragment for a registry widget type_id, or
    "" if this type is left native (see WIDGET_QSS's comment)."""
    return WIDGET_QSS.get(widget_type, "")
