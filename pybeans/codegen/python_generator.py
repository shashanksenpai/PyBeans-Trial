"""
Python source generation from a DesignDocument (FR-017, FR-018, FR-019).

Emits *text*, not live Qt objects -- pybeans/ui/widget_factory.py is the
live-instantiation equivalent (canvas preview) and is treated here as the
canonical source of truth for "which property maps to which Qt setter,
with what value transform" (see that module's own docstring). This module
stays free of PySide6 imports itself, like pybeans/design/*, so it is
unit-testable without a display; it only emits PySide6 import statements
as text into the generated files.

Deliberate divergences from widget_factory.py:
  - Constructor-time text/orientation args are skipped: widget_factory's
    own generic property loop always overwrites them immediately after
    construction, so codegen only needs the one generic statement pass.
    Exception: QGroupBox has no setText() in real Qt (its title setter
    is setTitle()) -- widget_factory's generic setText() call is a
    silent no-op for it (hasattr() fails), so the constructor-time
    QGroupBox(text) argument is actually load-bearing there. Codegen
    reproduces the same visible result via an explicit setTitle() call
    instead of relying on a constructor arg (found by actually running
    a generated project -- see CLAUDE.md's testing note about the Qt
    layer never having been run before).
  - QFrame's hardcoded setFrameShape(Box) is skipped: frame_shape is
    always present in QFrame's properties, so the generic pass always
    overwrites it anyway.
  - QLabel_Image's image_path/scaled properties are not emitted -- they
    are dead in widget_factory.apply_properties too (never read), so
    this mirrors current live-preview behaviour rather than fixing that
    pre-existing gap in this pass.
  - `visible` comes from WidgetNode.visible (the real dataclass field),
    not properties["_visible"] -- nothing ever writes that key; it is
    dead in widget_factory (design_canvas.py sets Qt visibility straight
    from node.visible, bypassing widget_factory entirely).
  - The unconditional `font = widget.font(); widget.setFont(font)`
    no-op that widget_factory runs for every widget (even ones with no
    font properties declared) is only emitted here when font_family or
    font_size is actually present -- it has zero runtime effect when
    skipped, so emitting it unconditionally would be pure clutter.
  - QDoubleSpinBox's text-stored floats are parsed at generation time;
    a bad value is skipped and reported via GeneratedModule.warnings
    instead of widget_factory's silent `except: pass`.
"""

from __future__ import annotations

import keyword
import re
from dataclasses import dataclass, field

from ..design import theme
from ..design.color_utils import readable_text_color
from ..design.layout_engine import (
    DEFAULT_JUSTIFY,
    JUSTIFY_VALUES,
    resolve_align,
    resolve_justify,
    resolve_margin,
    resolve_spacing,
)
from ..design.model import DesignDocument, WidgetNode
from ..design.size_limits import resolve_limits
from ..design.widget_registry import get_spec

_MAX_IMPORT_LINE = 99


class CodeGenError(Exception):
    """Base class for code-generation failures (FR-017)."""


class UnknownWidgetTypeError(CodeGenError):
    """A WidgetNode references a widget_type not in WIDGET_REGISTRY."""


@dataclass
class GeneratedModule:
    source: str
    class_name: str
    warnings: list[str] = field(default_factory=list)


# --------------------------------------------------------------------
# Identifier helpers
# --------------------------------------------------------------------

def to_snake_case(name: str) -> str:
    """CamelCase/PascalCase -> snake_case, acronym-aware two-pass regex."""
    s1 = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1_\2", name)
    s2 = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1)
    return s2.lower()


def _safe_identifier(name: str, used: set[str], fallback: str = "widget") -> str:
    """
    FR-017: object_name is user-editable free text, not validated as a
    Python identifier (DesignDocument.set_object_name only checks
    non-empty + uniqueness) -- sanitize before using it as a `self.<attr>`
    name, a layout variable name, or a class name. Mutates and de-dupes
    against `used` in place, so callers share one set across every kind
    of generated identifier to guarantee they can never collide.
    """
    cleaned = re.sub(r"\W", "_", name.strip()) or fallback
    if cleaned[0].isdigit():
        cleaned = f"_{cleaned}"
    if keyword.iskeyword(cleaned):
        cleaned = f"{cleaned}_"
    candidate = cleaned
    n = 1
    while candidate in used:
        n += 1
        candidate = f"{cleaned}_{n}"
    used.add(candidate)
    return candidate


# --------------------------------------------------------------------
# Qt mapping tables
# --------------------------------------------------------------------

_TYPE_TO_QT_CLASS = {"QLabel_Image": "QLabel"}


def _qt_class_name(widget_type: str) -> str:
    return _TYPE_TO_QT_CLASS.get(widget_type, widget_type)


_ALIGNMENT_EXPR = {
    "left": "Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter",
    "center": "Qt.AlignmentFlag.AlignCenter",
    "right": "Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter",
}
_FRAME_SHAPE_EXPR = {
    "box": "QFrame.Shape.Box",
    "panel": "QFrame.Shape.Panel",
    "none": "QFrame.Shape.NoFrame",
}
_ORIENTATION_EXPR = {
    "horizontal": "Qt.Orientation.Horizontal",
    "vertical": "Qt.Orientation.Vertical",
}
_SCROLLBAR_POLICY_EXPR = {
    "auto": "Qt.ScrollBarPolicy.ScrollBarAsNeeded",
    "always_on": "Qt.ScrollBarPolicy.ScrollBarAlwaysOn",
    "always_off": "Qt.ScrollBarPolicy.ScrollBarAlwaysOff",
}
_MIN_MAX_VALUE_INT_TYPES = ("QSlider", "QProgressBar", "QDial", "QSpinBox")
_LAYOUT_CLASS = {
    "vertical": "QVBoxLayout",
    "horizontal": "QHBoxLayout",
    "grid": "QGridLayout",
    "form": "QFormLayout",
}
# Phase 13 Unit 3: cross-axis alignment -> the Qt.AlignmentFlag name, per
# linear mode. "stretch" is deliberately absent: it is plain addWidget(),
# exactly what was emitted before this unit.
_CROSS_ALIGN_FLAG = {
    "vertical": {"start": "AlignLeft", "center": "AlignHCenter", "end": "AlignRight"},
    "horizontal": {"start": "AlignTop", "center": "AlignVCenter", "end": "AlignBottom"},
}


# --------------------------------------------------------------------
# Generation context
# --------------------------------------------------------------------

@dataclass
class _GenContext:
    idents: dict[str, str]
    used_idents: set[str]
    qt_widgets: set[str] = field(default_factory=set)
    needs_qt_core: bool = False
    needs_qdate: bool = False
    needs_qtime: bool = False
    needs_qdatetime: bool = False
    warnings: list[str] = field(default_factory=list)
    # Phase 8 multi-page scope extension: page_id -> display name, used
    # only to resolve a WidgetNode.nav_target_page_id into the page name
    # a generated _navigate(...) call should pass. Empty for a
    # single-page generation (nav-target emission is then simply never
    # reachable, since there's no page to resolve).
    page_name_lookup: dict[str, str] = field(default_factory=dict)


# --------------------------------------------------------------------
# Property -> statement emission
# --------------------------------------------------------------------

def _type_specific_extras(widget_type: str, ident: str, ctx: _GenContext) -> list[str]:
    ref = f"self.{ident}"
    if widget_type == "QLabel_Image":
        ctx.qt_widgets.add("QFrame")
        ctx.needs_qt_core = True
        return [
            f"{ref}.setFrameShape(QFrame.Shape.Box)",
            f"{ref}.setAlignment(Qt.AlignmentFlag.AlignCenter)",
            f'{ref}.setText("[Image]")',
        ]
    if widget_type in ("QDateEdit", "QDateTimeEdit"):
        return [f"{ref}.setCalendarPopup(True)"]
    if widget_type == "QScrollArea":
        return [f"{ref}.setWidgetResizable(True)"]
    return []


def _double_spin_statements(node: WidgetNode, ref: str, ctx: _GenContext) -> list[str]:
    props = node.properties
    lines: list[str] = []

    def emit(key: str, setter: str) -> None:
        if key not in props:
            return
        raw = props[key]
        try:
            parsed = float(raw)
        except (TypeError, ValueError):
            ctx.warnings.append(
                f"widget '{node.object_name}': {key} '{raw}' is not a valid number, skipped"
            )
            return
        lines.append(f"{ref}.{setter}({parsed!r})")

    emit("minimum", "setMinimum")
    emit("maximum", "setMaximum")
    if "decimals" in props:
        lines.append(f"{ref}.setDecimals({int(props['decimals'])})")
    emit("step", "setSingleStep")
    emit("value", "setValue")
    return lines


def _property_statements(node: WidgetNode, ident: str, ctx: _GenContext) -> list[str]:
    props = node.properties
    wt = node.widget_type
    ref = f"self.{ident}"
    lines: list[str] = []

    if "text" in props:
        # QGroupBox has no setText() in real Qt -- its title is set via
        # setTitle() (or the constructor arg, which is what
        # widget_factory.py actually relies on: its generic setText()
        # call there is a silent no-op for QGroupBox since hasattr()
        # fails). Every other type with a "text" property has setText().
        setter = "setTitle" if wt == "QGroupBox" else "setText"
        lines.append(f"{ref}.{setter}({props['text']!r})")
    if "placeholder_text" in props:
        lines.append(f"{ref}.setPlaceholderText({props['placeholder_text']!r})")
    if "read_only" in props:
        lines.append(f"{ref}.setReadOnly({bool(props['read_only'])})")
    if "checked" in props:
        lines.append(f"{ref}.setChecked({bool(props['checked'])})")
    if "checkable" in props:
        lines.append(f"{ref}.setCheckable({bool(props['checkable'])})")
    if "editable" in props and wt == "QComboBox":
        lines.append(f"{ref}.setEditable({bool(props['editable'])})")
    if "enabled" in props:
        lines.append(f"{ref}.setEnabled({bool(props['enabled'])})")
    if "max_length" in props and wt == "QLineEdit":
        lines.append(f"{ref}.setMaxLength({int(props['max_length'])})")

    if "alignment" in props and wt == "QLabel":
        ctx.needs_qt_core = True
        expr = _ALIGNMENT_EXPR.get(props["alignment"])
        if expr is None:
            ctx.warnings.append(
                f"widget '{node.object_name}': unknown alignment '{props['alignment']}', defaulted to left"
            )
            expr = _ALIGNMENT_EXPR["left"]
        lines.append(f"{ref}.setAlignment({expr})")

    if "frame_shape" in props and wt == "QFrame":
        expr = _FRAME_SHAPE_EXPR.get(props["frame_shape"], _FRAME_SHAPE_EXPR["box"])
        lines.append(f"{ref}.setFrameShape({expr})")

    if "orientation" in props and wt in ("QSlider", "QSplitter"):
        ctx.needs_qt_core = True
        expr = _ORIENTATION_EXPR.get(props["orientation"], _ORIENTATION_EXPR["horizontal"])
        lines.append(f"{ref}.setOrientation({expr})")

    if wt == "QDoubleSpinBox":
        lines.extend(_double_spin_statements(node, ref, ctx))
    elif wt in _MIN_MAX_VALUE_INT_TYPES:
        if "minimum" in props:
            lines.append(f"{ref}.setMinimum({int(props['minimum'])})")
        if "maximum" in props:
            lines.append(f"{ref}.setMaximum({int(props['maximum'])})")
        if "value" in props:
            lines.append(f"{ref}.setValue({int(props['value'])})")
        if "step" in props and wt == "QSpinBox":
            lines.append(f"{ref}.setSingleStep({int(props['step'])})")

    if "date" in props and wt == "QDateEdit":
        ctx.needs_qdate = True
        lines.append(f"{ref}.setDate(_parse_iso_date({props['date']!r}))")
    if "time" in props and wt == "QTimeEdit":
        ctx.needs_qtime = True
        lines.append(f"{ref}.setTime(_parse_iso_time({props['time']!r}))")
    if "datetime" in props and wt == "QDateTimeEdit":
        ctx.needs_qdatetime = True
        lines.append(f"{ref}.setDateTime(_parse_iso_datetime({props['datetime']!r}))")
    if props.get("display_format") and wt in ("QDateEdit", "QTimeEdit", "QDateTimeEdit"):
        lines.append(f"{ref}.setDisplayFormat({props['display_format']!r})")
    if "selected_date" in props and wt == "QCalendarWidget":
        ctx.needs_qdate = True
        lines.append(f"{ref}.setSelectedDate(_parse_iso_date({props['selected_date']!r}))")

    if "tabs" in props and wt == "QTabWidget":
        segments = [s.strip() for s in str(props["tabs"]).split(",") if s.strip()]
        title = segments[0] if segments else "Tab 1"
        if len(segments) > 1:
            ctx.warnings.append(
                f"widget '{node.object_name}': only the first tab title is honored "
                f"(multi-tab child assignment isn't supported yet)"
            )
        lines.append(f"{ref}.addTab(QWidget(), {title!r})")

    if wt == "QScrollArea":
        if "h_scrollbar_policy" in props:
            ctx.needs_qt_core = True
            expr = _SCROLLBAR_POLICY_EXPR.get(props["h_scrollbar_policy"], _SCROLLBAR_POLICY_EXPR["auto"])
            lines.append(f"{ref}.setHorizontalScrollBarPolicy({expr})")
        if "v_scrollbar_policy" in props:
            ctx.needs_qt_core = True
            expr = _SCROLLBAR_POLICY_EXPR.get(props["v_scrollbar_policy"], _SCROLLBAR_POLICY_EXPR["auto"])
            lines.append(f"{ref}.setVerticalScrollBarPolicy({expr})")

    if "items" in props and wt in ("QComboBox", "QListWidget"):
        items = [s.strip() for s in str(props["items"]).split(",") if s.strip()]
        lines.append(f"{ref}.addItems({items!r})")

    if wt == "QTableWidget":
        if "rows" in props:
            lines.append(f"{ref}.setRowCount({int(props['rows'])})")
        if "columns" in props:
            lines.append(f"{ref}.setColumnCount({int(props['columns'])})")

    font_family = props.get("font_family")
    font_size = props.get("font_size")
    if font_family or font_size:
        lines.append(f"font = {ref}.font()")
        if font_family:
            lines.append(f"font.setFamily({font_family!r})")
        if font_size:
            lines.append(f"font.setPointSize({int(font_size)})")
        lines.append(f"{ref}.setFont(font)")

    # Phase 8 readability fix: mirrors widget_factory.py's
    # apply_properties() exactly, so canvas/preview and generated code
    # render identically. See that function's comment for the "why" --
    # text_color used to be force-emitted whenever truthy (its
    # registry default is "#000000", not empty), producing invisible
    # black-on-black text whenever only background_color was set.
    text_color = props.get("text_color")
    background_color = props.get("background_color")
    default_text_color = get_spec(wt).default_properties().get("text_color")
    customized = bool(text_color) and text_color != default_text_color

    override_parts = []
    if background_color:
        effective_text_color = text_color if customized else readable_text_color(background_color)
        override_parts.append(f"color: {effective_text_color};")
        override_parts.append(f"background-color: {background_color};")
    elif customized:
        override_parts.append(f"color: {text_color};")

    # Phase 8 Unit 3: same theme-then-override cascade as
    # widget_factory.py's apply_properties() -- see that function's
    # comment for the full reasoning. `_qt_class_name(wt)` (not `wt`
    # itself) scopes the override to the widget's real Qt class, e.g.
    # QLabel_Image -> QLabel, matching how widget_factory.py resolves
    # it via type(widget).__name__ on the live instance.
    theme_qss = theme.qss_for(wt)
    qt_class = _qt_class_name(wt)
    override_qss = f"{qt_class} {{ {' '.join(override_parts)} }}" if override_parts else ""
    combined = f"{theme_qss}\n{override_qss}".strip()
    if combined:
        lines.append(f"{ref}.setStyleSheet({combined!r})")

    # Phase 8 multi-page scope extension: a "clicked" widget with a
    # nav_target_page_id wired via the Property Inspector gets one
    # guarded page-switch connection. The `getattr(self, "_navigate",
    # None) and ...` guard is load-bearing, not defensive style: Live
    # Preview instantiates Ui_{class}() on its own, separately from the
    # real page instance main.py's QStackedWidget host constructs and
    # injects `_navigate` onto -- so `self` here never has `_navigate`
    # in Preview, making this a safe no-op there, and a real page
    # switch in the generated app.
    if node.nav_target_page_id and "clicked" in get_spec(wt).signals:
        target_name = ctx.page_name_lookup.get(node.nav_target_page_id)
        if target_name is not None:
            lines.append(
                f'{ref}.clicked.connect(lambda: getattr(self, "_navigate", None) and self._navigate({target_name!r}))'
            )

    return lines


# --------------------------------------------------------------------
# Widget tree walk
# --------------------------------------------------------------------

def _emit_layout_setup(base_name: str, node: WidgetNode, ref: str, ctx: _GenContext) -> tuple[str, list[str]]:
    """`node` is the container itself -- Phase 13 Unit 2: emits its own
    resolved layout_spacing/layout_margin (falling back to the module
    defaults via the same resolve_spacing()/resolve_margin() helpers
    apply_layout() uses), not the bare defaults unconditionally."""
    layout_var = _safe_identifier(f"{base_name}_layout", ctx.used_idents)
    qt_class = _LAYOUT_CLASS[node.layout_mode]
    ctx.qt_widgets.add(qt_class)
    margin = resolve_margin(node)
    spacing = resolve_spacing(node)
    lines = [
        f"self.{layout_var} = {qt_class}({ref})",
        f"self.{layout_var}.setContentsMargins({margin}, {margin}, {margin}, {margin})",
        f"self.{layout_var}.setSpacing({spacing})",
    ]
    return layout_var, lines


def _size_limit_statements(node: WidgetNode, ident: str) -> list[str]:
    """Phase 13 Unit 4: the widget's own min/max width-height as real Qt
    limits. Qt layouts and setGeometry() both honor these natively, so
    the generated app respects them at runtime too (unlike an aspect
    ratio, which Qt has no widget-level property for). Resolved through
    the same resolve_limits() the layout engine uses, so a corrupt stored
    value degrades identically in both, and a widget with no limits emits
    nothing -- default output is byte-identical to before this unit.

    Emitted BEFORE a linear container's per-child setFixedWidth/Height
    pin (Unit 3's _emit_linear_placement, which runs later), so for an
    explicitly aligned child the pin wins: such a child is fixed at its
    design size, which the model already keeps inside these limits."""
    limits = resolve_limits(node)
    lines: list[str] = []
    for setter, value in (
        ("setMinimumWidth", limits.min_width),
        ("setMaximumWidth", limits.max_width),
        ("setMinimumHeight", limits.min_height),
        ("setMaximumHeight", limits.max_height),
    ):
        if value is not None:
            lines.append(f"self.{ident}.{setter}({round(value)})")
    return lines


def _emit_subtree(node: WidgetNode, parent_ref: str, ctx: _GenContext) -> list[str]:
    """Emits construction of `node` (parented to `parent_ref`) plus its own children."""
    ident = ctx.idents[node.node_id]
    qt_class = _qt_class_name(node.widget_type)
    ctx.qt_widgets.add(qt_class)

    lines = [
        f"self.{ident} = {qt_class}({parent_ref})",
        f"self.{ident}.setObjectName({node.object_name!r})",
    ]
    lines.extend(_type_specific_extras(node.widget_type, ident, ctx))
    lines.extend(_property_statements(node, ident, ctx))
    lines.extend(_size_limit_statements(node, ident))
    if not node.visible:
        lines.append(f"self.{ident}.setVisible(False)")
    lines.append("")

    self_ref = f"self.{ident}"
    if node.layout_mode is not None:
        layout_var, layout_lines = _emit_layout_setup(ident, node, self_ref, ctx)
        lines.extend(layout_lines)
        lines.append("")
        lines.extend(_emit_children(node, self_ref, layout_var, ctx))
    else:
        lines.extend(_emit_children(node, self_ref, None, ctx))

    return lines


def _emit_linear_placement(
    container: WidgetNode, visible_children: list[WidgetNode], layout_var: str, ctx: _GenContext,
) -> list[str]:
    """Phase 13 Unit 3: adds a "vertical"/"horizontal" container's
    children to its layout, honoring layout_align/layout_justify through
    the same resolve_align()/resolve_justify() helpers apply_layout()
    uses.

    Main axis ("justify") is expressed with addStretch(1) -- Qt's boxes
    have no space-between mode. Stretches are always emitted for the
    default ("start") too, not just the explicit values: probed against
    a real QVBoxLayout, with no stretch Qt spreads non-expanding
    children across spare room instead of packing them at the top the
    way the canvas shows them. Cross axis ("align"): anything but
    "stretch" passes a Qt.AlignmentFlag and pins that axis' size to the
    design geometry (setFixedWidth/Height) -- an aligned child is
    otherwise sized by Qt's size hint, not by the width/height the
    designer actually set, which would break WYSIWYG for exactly the
    children the user chose to align."""
    if not visible_children:
        return []
    mode = container.layout_mode
    justify = resolve_justify(container)
    if justify not in JUSTIFY_VALUES:  # hand-edited/corrupt file: degrade, never crash codegen
        justify = DEFAULT_JUSTIFY
    flag = _CROSS_ALIGN_FLAG[mode].get(resolve_align(container))  # None => stretch
    fixed_setter = "setFixedWidth" if mode == "vertical" else "setFixedHeight"
    stretch = f"self.{layout_var}.addStretch(1)"

    lines: list[str] = []
    if justify in ("center", "end"):
        lines.append(stretch)
    for index, child in enumerate(visible_children):
        if justify == "space_between" and index > 0:
            lines.append(stretch)
        ref = f"self.{ctx.idents[child.node_id]}"
        if flag is None:
            lines.append(f"self.{layout_var}.addWidget({ref})")
        else:
            ctx.needs_qt_core = True
            size = child.width if mode == "vertical" else child.height
            lines.append(f"{ref}.{fixed_setter}({round(size)})")
            lines.append(f"self.{layout_var}.addWidget({ref}, 0, Qt.AlignmentFlag.{flag})")
    if justify in ("start", "center") or (justify == "space_between" and len(visible_children) == 1):
        lines.append(stretch)
    return lines


def _emit_children(container: WidgetNode, container_ref: str, layout_var: str | None, ctx: _GenContext) -> list[str]:
    lines: list[str] = []

    if layout_var is None:
        for child in container.children:
            lines.extend(_emit_subtree(child, container_ref, ctx))
            child_ident = ctx.idents[child.node_id]
            lines.append(
                f"self.{child_ident}.setGeometry("
                f"{round(child.x)}, {round(child.y)}, {round(child.width)}, {round(child.height)})"
            )
            lines.append("")
        return lines

    mode = container.layout_mode
    visible_children = [c for c in container.children if c.visible]

    for child in container.children:
        lines.extend(_emit_subtree(child, container_ref, ctx))

    if mode in ("vertical", "horizontal"):
        lines.extend(_emit_linear_placement(container, visible_children, layout_var, ctx))
    elif mode == "grid":
        if visible_children:
            margin = resolve_margin(container)
            spacing = resolve_spacing(container)
            cell_width = max((c.width for c in visible_children), default=80)
            cell_height = max((c.height for c in visible_children), default=24)
            available_width = max(container.width - 2 * margin, cell_width)
            columns = max(1, int((available_width + spacing) // (cell_width + spacing)))
            for i, child in enumerate(visible_children):
                row, col = divmod(i, columns)
                lines.append(f"self.{layout_var}.addWidget(self.{ctx.idents[child.node_id]}, {row}, {col})")
    elif mode == "form":
        i = 0
        while i < len(visible_children):
            pair = visible_children[i:i + 2]
            if len(pair) == 2:
                label, fld = pair
                lines.append(
                    f"self.{layout_var}.addRow(self.{ctx.idents[label.node_id]}, "
                    f"self.{ctx.idents[fld.node_id]})"
                )
            else:
                lines.append(f"self.{layout_var}.addRow(self.{ctx.idents[pair[0].node_id]})")
            i += 2

    if lines and lines[-1] != "":
        lines.append("")
    return lines


# --------------------------------------------------------------------
# Module rendering
# --------------------------------------------------------------------

def _render_imports(ctx: _GenContext) -> list[str]:
    lines: list[str] = []
    needs_core = ctx.needs_qt_core or ctx.needs_qdate or ctx.needs_qtime or ctx.needs_qdatetime
    if needs_core:
        core_names = set()
        if ctx.needs_qt_core:
            core_names.add("Qt")
        if ctx.needs_qdate:
            core_names.add("QDate")
        if ctx.needs_qtime:
            core_names.add("QTime")
        if ctx.needs_qdatetime:
            core_names.add("QDateTime")
        if ctx.needs_qdate or ctx.needs_qtime or ctx.needs_qdatetime:
            core_names.add("Qt")  # the _parse_iso_* helpers reference Qt.DateFormat.ISODate
        lines.append(f"from PySide6.QtCore import {', '.join(sorted(core_names))}")

    widgets_sorted = sorted(ctx.qt_widgets)
    joined = f"from PySide6.QtWidgets import {', '.join(widgets_sorted)}"
    if len(joined) <= _MAX_IMPORT_LINE or len(widgets_sorted) == 1:
        lines.append(joined)
    else:
        lines.append("from PySide6.QtWidgets import (")
        for name in widgets_sorted:
            lines.append(f"    {name},")
        lines.append(")")
    return lines


def _render_date_helpers(ctx: _GenContext) -> list[str]:
    lines: list[str] = []
    if ctx.needs_qdate:
        lines.extend([
            "def _parse_iso_date(text: str) -> QDate:",
            '    """Mirrors widget_factory.apply_properties: invalid/empty -> today."""',
            "    date = QDate.fromString(text, Qt.DateFormat.ISODate) if text else QDate()",
            "    return date if date.isValid() else QDate.currentDate()",
            "",
            "",
        ])
    if ctx.needs_qtime:
        lines.extend([
            "def _parse_iso_time(text: str) -> QTime:",
            '    """Mirrors widget_factory.apply_properties: invalid/empty -> now."""',
            '    time = QTime.fromString(text, "HH:mm:ss") if text else QTime()',
            "    return time if time.isValid() else QTime.currentTime()",
            "",
            "",
        ])
    if ctx.needs_qdatetime:
        lines.extend([
            "def _parse_iso_datetime(text: str) -> QDateTime:",
            '    """Mirrors widget_factory.apply_properties: invalid/empty -> now."""',
            '    dt = QDateTime.fromString(text, "yyyy-MM-dd HH:mm:ss") if text else QDateTime()',
            "    return dt if dt.isValid() else QDateTime.currentDateTime()",
            "",
            "",
        ])
    while lines and lines[-1] == "":
        lines.pop()
    return lines


def derive_class_name(document: DesignDocument) -> str:
    """
    FR-017's class-name derivation, split out so callers (e.g. the AI
    Assistant's FR-014 event-handler wiring, which needs to know which
    logic/<name>.py file a document maps to) don't have to regenerate
    the full UI source just for the name, or reach into a private
    helper.
    """
    return _safe_identifier(document.root.object_name, set(), fallback="Form")


def derive_page_class_name(page_name: str, used: set[str]) -> str:
    """
    Phase 8 multi-page scope extension: a page's codegen class name
    derives from the PAGE's own name, not derive_class_name()'s
    document.root.object_name -- every DesignDocument's root defaults
    to object_name="MainWindow" (design/model.py), which would collide
    across every page's document unless the user manually renamed each
    page's root widget. `used` is shared across every page in one
    generation pass so two same-named pages still get distinct classes,
    exactly like _safe_identifier already guarantees for widget idents.
    A page migrated from a pre-Phase-8 single-document project does NOT
    use this -- it keeps its original derive_class_name() identity via
    PageEntry.codegen_identity_override (core/pages.py) so its existing
    logic/<name>.py is never orphaned.
    """
    return _safe_identifier(page_name, used, fallback="Page")


def generate_ui_module(
    document: DesignDocument,
    class_name_override: str | None = None,
    page_name_lookup: dict[str, str] | None = None,
) -> GeneratedModule:
    """
    FR-017/FR-018: turn a DesignDocument into the generated "Ui_" class
    source. Pure function of `document` (plus the two optional params)
    -- same inputs always produce byte-identical output (FR-019 relies
    on this for clean regeneration diffs).

    `class_name_override`/`page_name_lookup` are the Phase 8 multi-page
    hooks: a page's class name comes from derive_page_class_name() (or
    a migrated page's preserved identity) rather than the document's
    own root.object_name, and `page_name_lookup` resolves any
    WidgetNode.nav_target_page_id into the target page's name for the
    generated _navigate(...) call. Both default to single-page,
    pre-Phase-8 behavior when omitted.
    """
    root = document.root

    for node in document.all_nodes():
        try:
            get_spec(node.widget_type)
        except KeyError as exc:
            raise UnknownWidgetTypeError(str(exc)) from exc

    class_name = class_name_override or derive_class_name(document)

    used_idents: set[str] = set()
    idents: dict[str, str] = {}
    for node in document.all_nodes():
        idents[node.node_id] = _safe_identifier(node.object_name, used_idents, fallback="widget")

    ctx = _GenContext(idents=idents, used_idents=used_idents, page_name_lookup=page_name_lookup or {})
    ctx.qt_widgets.add("QWidget")

    body: list[str] = [
        f"form.setObjectName({root.object_name!r})",
        f"form.resize({round(root.width)}, {round(root.height)})",
        # Phase 8 Unit 3: the form/window's own themed background --
        # also what makes Live Preview pick up the theme automatically,
        # since preview.py execs this same generated setup_ui() text
        # against a real form widget rather than running main.py.
        f"form.setStyleSheet({theme.FORM_QSS!r})",
        "",
    ]

    layout_var = None
    if root.layout_mode is not None:
        layout_var, layout_lines = _emit_layout_setup("root", root, "form", ctx)
        body.extend(layout_lines)
        body.append("")

    body.extend(_emit_children(root, "form", layout_var, ctx))
    body.append(f"form.setWindowTitle({root.object_name!r})")

    source = _render_module(class_name, body, ctx)
    return GeneratedModule(source=source, class_name=class_name, warnings=ctx.warnings)


def _render_module(class_name: str, method_body: list[str], ctx: _GenContext) -> str:
    lines: list[str] = []
    lines.append('"""')
    lines.append(f"Generated interface for '{class_name}' (FR-017, FR-018).")
    lines.append("")
    lines.append("DO NOT EDIT THIS FILE BY HAND -- it is fully regenerated every time")
    lines.append("you regenerate code (FR-019) and any manual changes here will be")
    lines.append("lost. Put event handlers and business logic in")
    lines.append(f"logic/{to_snake_case(class_name)}.py instead, which PyBeans creates")
    lines.append("once and never overwrites.")
    lines.append("")
    lines.append("Widgets hidden in the designer (visible=False) are constructed here")
    lines.append("but are not added to any layout and have no explicit geometry --")
    lines.append("toggling them visible again at runtime will not make them appear.")
    lines.append('"""')
    lines.append("from __future__ import annotations")
    lines.append("")
    lines.extend(_render_imports(ctx))
    lines.append("")

    date_helpers = _render_date_helpers(ctx)
    if date_helpers:
        lines.extend(date_helpers)
        lines.append("")

    lines.append("")
    lines.append(f"class Ui_{class_name}:")
    lines.append(f"    \"\"\"Generated widget layout for '{class_name}' (FR-017).")
    lines.append("")
    lines.append("    Method name uses snake_case, not pyuic's setupUi, to satisfy")
    lines.append("    FR-017's PEP 8 requirement.")
    lines.append('    """')
    lines.append("")
    lines.append("    def setup_ui(self, form: QWidget) -> None:")
    for line in method_body:
        lines.append(f"        {line}" if line else "")
    lines.append("")

    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------
# Logic / entry-point templates (written once by codegen/service.py)
# --------------------------------------------------------------------

def generate_logic_module(class_name: str, ui_module_name: str, ui_class_name: str) -> str:
    """
    FR-018: the hand-editable half of a generated form. Written once by
    the code-gen service and never regenerated over (FR-019) -- add
    event handler methods and signal connections here.
    """
    return f'''"""
{class_name} application logic (FR-018).

This file is created once by PyBeans and is yours to edit -- interface
regeneration (FR-019) never overwrites it. Wire widget signals to
handler methods here; the generated widgets are available as
self.<name> attributes (see ui/{ui_module_name}.py for the full list).
"""
from __future__ import annotations

from PySide6.QtWidgets import QWidget

from ui.{ui_module_name} import {ui_class_name}


class {class_name}(QWidget, {ui_class_name}):
    """Pairs the generated UI with hand-written behaviour.

    Generated as a QWidget subclass by default -- there is no
    window-type field anywhere in the project data yet. Change the
    base class here if you need QMainWindow (menus/toolbars/status
    bar) or QDialog (accept/reject).
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setup_ui(self)

        # TODO: connect widget signals to handlers, e.g.:
        #     self.some_button.clicked.connect(self.on_some_button_clicked)

    # ---- event handlers --------------------------------------------
    # Add your handler methods below.
'''


def generate_main_module(class_name: str, snake_name: str) -> str:
    """
    FR-017: minimal runnable entry point for a generated project.
    Written once by the code-gen service (never regenerated over) so
    startup customization (style, high-DPI flags, splash screen)
    survives regeneration.
    """
    return f'''"""
Entry point for the generated application.

Created once by PyBeans and never overwritten -- customize QApplication
setup here as needed.
"""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication

from logic.{snake_name} import {class_name}


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet({theme.APP_QSS!r})
    window = {class_name}()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
'''


def generate_page_registry_module(pages: list[tuple[str, str, str]], start_page_name: str) -> str:
    """
    Phase 8 multi-page scope extension: the always-regenerated lookup
    table the multi-page main.py's QStackedWidget host reads at
    startup. `pages` is (page_name, class_name, snake_module_name)
    tuples in page order. Isolating this into its own always-
    regenerated file is what lets main.py itself stay write-once even
    as pages are added, renamed, or removed -- only this file (and
    each page's own ui_<name>.py) changes on a later "Generate Code".
    """
    lines: list[str] = [
        '"""',
        "Page registry for the generated multi-page application.",
        "",
        "DO NOT EDIT THIS FILE BY HAND -- it is fully regenerated every time",
        "you regenerate code and always reflects the project's current set",
        "of pages. main.py imports PAGE_CLASSES/START_PAGE from here and",
        "never needs to change as pages are added, renamed, or removed.",
        '"""',
        "from __future__ import annotations",
        "",
    ]
    for _, class_name, snake_name in pages:
        lines.append(f"from logic.{snake_name} import {class_name}")
    lines.append("")
    lines.append("PAGE_CLASSES = {")
    for page_name, class_name, _ in pages:
        lines.append(f"    {page_name!r}: {class_name},")
    lines.append("}")
    lines.append(f"START_PAGE = {start_page_name!r}")
    lines.append("")
    return "\n".join(lines)


def generate_multipage_main_module() -> str:
    """
    Phase 8 multi-page scope extension: a generic QStackedWidget-in-
    QMainWindow host, written once (like generate_main_module()) so
    startup customization survives regeneration. Used for every new
    project going forward -- including single-page ones -- specifically
    so main.py never needs touching again the first time a project
    grows from 1 page to 2: it reads PAGE_CLASSES/START_PAGE from
    ui/page_registry.py (always regenerated) rather than hardcoding a
    page count or a specific class name.
    """
    return f'''"""
Entry point for the generated application.

Created once by PyBeans and never overwritten -- customize QApplication
setup here as needed. Pages come from ui/page_registry.py (always
regenerated), so adding/renaming/removing a page never requires
touching this file.
"""
from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QMainWindow, QStackedWidget

from ui.page_registry import PAGE_CLASSES, START_PAGE


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self._stack = QStackedWidget(self)
        self.setCentralWidget(self._stack)
        self._pages = {{}}
        for name, page_cls in PAGE_CLASSES.items():
            page = page_cls()
            page._navigate = self.navigate_to
            self._stack.addWidget(page)
            self._pages[name] = page
        self.navigate_to(START_PAGE)

    def navigate_to(self, name: str) -> None:
        page = self._pages.get(name)
        if page is not None:
            self._stack.setCurrentWidget(page)
            self.setWindowTitle(page.windowTitle() or name)


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet({theme.APP_QSS!r})
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
'''
