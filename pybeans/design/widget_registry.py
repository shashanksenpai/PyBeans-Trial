"""
Widget type registry (M-016 through M-027): the fixed catalogue of
widget types the Widget Toolbox offers in v1.0.

Framework-agnostic by design -- this module knows widget *names*,
default sizes, editable-property schema, and available signals, but
not how to draw or instantiate a Qt object. Qt instantiation lives in
pybeans/ui/widget_factory.py, which imports this registry rather than
duplicating the widget list.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class PropertySpec:
    """One editable property in the Property Inspector (FR-011)."""
    name: str
    kind: str  # "text" | "multiline_text" | "bool" | "int" | "choice" | "color" | "font"
    default: Any
    choices: tuple[str, ...] = ()  # only used when kind == "choice"


@dataclass(frozen=True)
class WidgetTypeSpec:
    type_id: str            # e.g. "QPushButton" -- matches the PySide6 class name
    display_name: str       # shown in the toolbox
    category: str           # toolbox grouping
    default_size: tuple[int, int]
    is_container: bool
    property_specs: tuple[PropertySpec, ...]
    signals: tuple[str, ...]

    def default_properties(self) -> dict[str, Any]:
        return {spec.name: spec.default for spec in self.property_specs}


_COMMON_TEXT_PROPS = (
    PropertySpec("text", "text", ""),
)
_COMMON_FONT_COLOR_PROPS = (
    PropertySpec("font_family", "font", "Sans Serif"),
    PropertySpec("font_size", "int", 10),
    PropertySpec("text_color", "color", "#000000"),
    PropertySpec("background_color", "color", ""),
)
_COMMON_COLOR_ONLY_PROPS = (
    PropertySpec("text_color", "color", "#000000"),
    PropertySpec("background_color", "color", ""),
)

WIDGET_REGISTRY: dict[str, WidgetTypeSpec] = {}


def _register(spec: WidgetTypeSpec) -> None:
    WIDGET_REGISTRY[spec.type_id] = spec


# M-016 Label
_register(WidgetTypeSpec(
    type_id="QLabel", display_name="Label", category="Display",
    default_size=(100, 24), is_container=False,
    property_specs=(
        PropertySpec("text", "text", "Label"),
        *_COMMON_FONT_COLOR_PROPS,
        PropertySpec("alignment", "choice", "left", ("left", "center", "right")),
    ),
    signals=(),
))

# M-017 Button
_register(WidgetTypeSpec(
    type_id="QPushButton", display_name="Button", category="Input",
    default_size=(100, 30), is_container=False,
    property_specs=(
        PropertySpec("text", "text", "Button"),
        *_COMMON_FONT_COLOR_PROPS,
        PropertySpec("enabled", "bool", True),
    ),
    signals=("clicked", "pressed", "released", "toggled"),
))

# M-018 Line Edit
_register(WidgetTypeSpec(
    type_id="QLineEdit", display_name="Line Edit", category="Input",
    default_size=(140, 26), is_container=False,
    property_specs=(
        PropertySpec("text", "text", ""),
        PropertySpec("placeholder_text", "text", ""),
        PropertySpec("read_only", "bool", False),
        PropertySpec("max_length", "int", 32767),
        *_COMMON_COLOR_ONLY_PROPS,
    ),
    signals=("textChanged", "textEdited", "returnPressed", "editingFinished"),
))

# M-019 Text Edit
_register(WidgetTypeSpec(
    type_id="QTextEdit", display_name="Text Edit", category="Input",
    default_size=(200, 100), is_container=False,
    property_specs=(
        PropertySpec("text", "multiline_text", ""),
        PropertySpec("read_only", "bool", False),
        *_COMMON_COLOR_ONLY_PROPS,
    ),
    signals=("textChanged",),
))

# M-020 Check Box
_register(WidgetTypeSpec(
    type_id="QCheckBox", display_name="Check Box", category="Input",
    default_size=(120, 24), is_container=False,
    property_specs=(
        PropertySpec("text", "text", "Check Box"),
        PropertySpec("checked", "bool", False),
        *_COMMON_FONT_COLOR_PROPS,
    ),
    signals=("stateChanged", "toggled"),
))

# M-021 Radio Button
_register(WidgetTypeSpec(
    type_id="QRadioButton", display_name="Radio Button", category="Input",
    default_size=(120, 24), is_container=False,
    property_specs=(
        PropertySpec("text", "text", "Radio Button"),
        PropertySpec("checked", "bool", False),
        *_COMMON_FONT_COLOR_PROPS,
    ),
    signals=("toggled",),
))

# M-022 Combo Box
_register(WidgetTypeSpec(
    type_id="QComboBox", display_name="Combo Box", category="Input",
    default_size=(140, 26), is_container=False,
    property_specs=(
        PropertySpec("items", "text", "Item 1,Item 2,Item 3"),  # comma-separated for v1
        PropertySpec("editable", "bool", False),
        *_COMMON_FONT_COLOR_PROPS,
    ),
    signals=("currentIndexChanged", "currentTextChanged"),
))

# M-023 List Widget
_register(WidgetTypeSpec(
    type_id="QListWidget", display_name="List Widget", category="Display",
    default_size=(160, 120), is_container=False,
    property_specs=(
        PropertySpec("items", "text", "Item 1,Item 2,Item 3"),
        *_COMMON_COLOR_ONLY_PROPS,
    ),
    signals=("currentRowChanged", "itemClicked", "itemDoubleClicked"),
))

# M-024 Table Widget
_register(WidgetTypeSpec(
    type_id="QTableWidget", display_name="Table Widget", category="Display",
    default_size=(240, 140), is_container=False,
    property_specs=(
        PropertySpec("rows", "int", 3),
        PropertySpec("columns", "int", 3),
        *_COMMON_COLOR_ONLY_PROPS,
    ),
    signals=("cellClicked", "cellChanged", "itemSelectionChanged"),
))

# M-025 Frame
_register(WidgetTypeSpec(
    type_id="QFrame", display_name="Frame", category="Container",
    default_size=(220, 160), is_container=True,
    property_specs=(
        PropertySpec("frame_shape", "choice", "box", ("box", "panel", "none")),
        *_COMMON_COLOR_ONLY_PROPS,
    ),
    signals=(),
))

# M-026 Group Box
_register(WidgetTypeSpec(
    type_id="QGroupBox", display_name="Group Box", category="Container",
    default_size=(240, 180), is_container=True,
    property_specs=(
        PropertySpec("text", "text", "Group Box"),
        PropertySpec("checkable", "bool", False),
        *_COMMON_FONT_COLOR_PROPS,
    ),
    signals=("toggled",),
))

# M-027 Image Widget (QLabel with a pixmap, a common Qt pattern -- not a distinct Qt class)
_register(WidgetTypeSpec(
    type_id="QLabel_Image", display_name="Image Widget", category="Display",
    default_size=(160, 120), is_container=False,
    property_specs=(
        PropertySpec("image_path", "text", ""),
        PropertySpec("scaled", "bool", True),
        PropertySpec("background_color", "color", ""),
    ),
    signals=(),
))

# ---------------------------------------------------------------------
# Extended widget types, beyond the MVP M-016..M-027 set above. These
# aren't in the SRS's M-series (no requirement ID to cite), added as a
# standalone toolbox-expansion feature. Same registry pattern throughout.
#
# Deliberately NOT included: QMenuBar, QStatusBar, or a menu/toolbar
# designer (SRS S-005/S-006/S-007). Those are singleton, window-level
# constructs that need a dedicated menu editor rather than a draggable
# canvas widget -- a bigger separate effort, so the gap is left
# documented here rather than silently missing.
# ---------------------------------------------------------------------

_register(WidgetTypeSpec(
    type_id="QSlider", display_name="Slider", category="Input",
    default_size=(150, 24), is_container=False,
    property_specs=(
        PropertySpec("orientation", "choice", "horizontal", ("horizontal", "vertical")),
        PropertySpec("minimum", "int", 0),
        PropertySpec("maximum", "int", 100),
        PropertySpec("value", "int", 50),
    ),
    signals=("valueChanged", "sliderMoved", "sliderPressed", "sliderReleased"),
))

_register(WidgetTypeSpec(
    type_id="QProgressBar", display_name="Progress Bar", category="Display",
    default_size=(180, 24), is_container=False,
    property_specs=(
        PropertySpec("minimum", "int", 0),
        PropertySpec("maximum", "int", 100),
        PropertySpec("value", "int", 0),
    ),
    signals=("valueChanged",),
))

_register(WidgetTypeSpec(
    type_id="QDial", display_name="Dial", category="Input",
    default_size=(100, 100), is_container=False,
    property_specs=(
        PropertySpec("minimum", "int", 0),
        PropertySpec("maximum", "int", 100),
        PropertySpec("value", "int", 50),
    ),
    signals=("valueChanged",),
))

_register(WidgetTypeSpec(
    type_id="QSpinBox", display_name="Spin Box", category="Input",
    default_size=(90, 26), is_container=False,
    property_specs=(
        PropertySpec("minimum", "int", 0),
        PropertySpec("maximum", "int", 99),
        PropertySpec("value", "int", 0),
        PropertySpec("step", "int", 1),
    ),
    signals=("valueChanged",),
))

# "float"-valued properties use kind="text" (parsed defensively in
# widget_factory.apply_properties) -- PropertySpec.kind has no numeric
# float variant, and adding one is a Property Inspector concern outside
# this pass's scope (registry + factory only).
_register(WidgetTypeSpec(
    type_id="QDoubleSpinBox", display_name="Double Spin Box", category="Input",
    default_size=(100, 26), is_container=False,
    property_specs=(
        PropertySpec("minimum", "text", "0.0"),
        PropertySpec("maximum", "text", "100.0"),
        PropertySpec("value", "text", "0.0"),
        PropertySpec("step", "text", "0.1"),
        PropertySpec("decimals", "int", 2),
    ),
    signals=("valueChanged",),
))

_register(WidgetTypeSpec(
    type_id="QDateEdit", display_name="Date Edit", category="Input",
    default_size=(120, 26), is_container=False,
    property_specs=(
        PropertySpec("date", "text", ""),  # ISO "yyyy-MM-dd"; empty = today
        PropertySpec("display_format", "text", "yyyy-MM-dd"),
    ),
    signals=("dateChanged",),
))

_register(WidgetTypeSpec(
    type_id="QTimeEdit", display_name="Time Edit", category="Input",
    default_size=(110, 26), is_container=False,  # Qt's own minimumSizeHint for "HH:mm:ss" is 109px
    property_specs=(
        PropertySpec("time", "text", ""),  # "HH:mm:ss"; empty = current time
        PropertySpec("display_format", "text", "HH:mm:ss"),
    ),
    signals=("timeChanged",),
))

_register(WidgetTypeSpec(
    type_id="QDateTimeEdit", display_name="Date/Time Edit", category="Input",
    default_size=(165, 26), is_container=False,  # Qt's own minimumSizeHint w/ calendar popup is 161px
    property_specs=(
        PropertySpec("datetime", "text", ""),  # "yyyy-MM-dd HH:mm:ss"; empty = now
        PropertySpec("display_format", "text", "yyyy-MM-dd HH:mm:ss"),
    ),
    signals=("dateTimeChanged",),
))

_register(WidgetTypeSpec(
    type_id="QCalendarWidget", display_name="Calendar", category="Display",
    default_size=(250, 200), is_container=False,
    property_specs=(
        PropertySpec("selected_date", "text", ""),  # ISO "yyyy-MM-dd"; empty = today
    ),
    signals=("selectionChanged", "clicked", "activated"),
))

# Tabs are a list property; for v1 there's a single implicit tab and all
# dropped children land in that one tab (canvas nesting is the same
# QGraphicsItem-level visual overlay every other container uses -- see
# design_canvas.py's _container_at). Real per-tab child assignment and a
# multi-tab canvas UI are a future enhancement, not attempted here.
_register(WidgetTypeSpec(
    type_id="QTabWidget", display_name="Tab Widget", category="Container",
    default_size=(300, 200), is_container=True,
    property_specs=(
        PropertySpec("tabs", "text", "Tab 1"),  # comma-separated, matches the "items" convention
    ),
    signals=("currentChanged", "tabCloseRequested"),
))

_register(WidgetTypeSpec(
    type_id="QSplitter", display_name="Splitter", category="Container",
    default_size=(300, 200), is_container=True,
    property_specs=(
        PropertySpec("orientation", "choice", "horizontal", ("horizontal", "vertical")),
    ),
    signals=("splitterMoved",),
))

_register(WidgetTypeSpec(
    type_id="QScrollArea", display_name="Scroll Area", category="Container",
    default_size=(240, 180), is_container=True,
    property_specs=(
        PropertySpec("h_scrollbar_policy", "choice", "auto", ("auto", "always_on", "always_off")),
        PropertySpec("v_scrollbar_policy", "choice", "auto", ("auto", "always_on", "always_off")),
    ),
    signals=(),
))


CONTAINER_TYPES = frozenset(t.type_id for t in WIDGET_REGISTRY.values() if t.is_container)
CATEGORIES = tuple(sorted({t.category for t in WIDGET_REGISTRY.values()}))


def get_spec(type_id: str) -> WidgetTypeSpec:
    try:
        return WIDGET_REGISTRY[type_id]
    except KeyError as exc:
        raise KeyError(f"Unknown widget type '{type_id}'.") from exc


def specs_by_category(category: str) -> list[WidgetTypeSpec]:
    return [t for t in WIDGET_REGISTRY.values() if t.category == category]
