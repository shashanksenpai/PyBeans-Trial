"""
Tests for FR-017 (syntactically correct / PEP 8 generated source) and
the identifier/layout mechanics that back FR-019 (deterministic,
regeneration-safe output). Pure Python, no PySide6 -- run directly:
python tests/test_python_generator.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.codegen.python_generator import (
    GeneratedModule,
    UnknownWidgetTypeError,
    _safe_identifier,
    generate_ui_module,
    to_snake_case,
)
from pybeans.design import theme
from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec


def add(doc: DesignDocument, type_id: str, x: float, y: float, w: float, h: float,
        parent_id: str = "root", object_name: str | None = None, overrides: dict | None = None):
    """Mirrors design_canvas.py's real call shape: properties always start
    from the type's full default set (the model itself does not merge
    defaults -- the UI layer does), optionally overridden per test."""
    props = get_spec(type_id).default_properties()
    if overrides:
        props.update(overrides)
    return doc.add_widget(type_id, x=x, y=y, width=w, height=h, parent_id=parent_id,
                           object_name=object_name, properties=props)


def build_kitchen_sink_document() -> DesignDocument:
    doc = DesignDocument(form_width=800, form_height=600)

    add(doc, "QPushButton", 20, 20, 100, 30, object_name="submitButton",
        overrides={"text": "Submit", "enabled": True, "text_color": "#ffffff", "background_color": "#3366ff"})
    add(doc, "QLabel", 20, 60, 200, 24, object_name="titleLabel",
        overrides={"text": "Title", "alignment": "center", "font_family": "Arial", "font_size": 14})
    add(doc, "QLineEdit", 20, 90, 140, 26, object_name="nameEdit",
        overrides={"placeholder_text": "Enter name", "max_length": 40, "text_color": "#000000"})
    add(doc, "QComboBox", 20, 120, 140, 26, object_name="choiceCombo",
        overrides={"items": "Alpha,Beta,Gamma"})
    add(doc, "QCheckBox", 20, 150, 120, 24, object_name="agreeCheck",
        overrides={"checked": True})
    add(doc, "QLabel_Image", 20, 180, 160, 120, object_name="photoImage")
    add(doc, "QSlider", 200, 20, 150, 24, object_name="volumeSlider",
        overrides={"orientation": "vertical", "minimum": 0, "maximum": 10, "value": 5})
    add(doc, "QDoubleSpinBox", 200, 60, 100, 26, object_name="priceSpin",
        overrides={"value": "1.5", "minimum": "0.0", "maximum": "9.5", "step": "0.5", "decimals": 2})
    add(doc, "QDateEdit", 200, 90, 120, 26, object_name="startDate",
        overrides={"date": "2026-08-14", "display_format": "yyyy-MM-dd"})
    add(doc, "QTimeEdit", 200, 120, 110, 26, object_name="startTime",
        overrides={"time": "09:30:00"})
    add(doc, "QDateTimeEdit", 200, 150, 165, 26, object_name="startDateTime",
        overrides={"datetime": "2026-08-14 09:30:00"})
    add(doc, "QCalendarWidget", 380, 20, 250, 200, object_name="eventCalendar",
        overrides={"selected_date": "2026-08-14"})

    group = add(doc, "QGroupBox", 20, 320, 300, 120, object_name="detailsGroup",
                overrides={"text": "Details", "checkable": True})
    doc.set_layout_mode = None  # no-op placeholder, layout set via WidgetNode field below
    group.layout_mode = "form"
    add(doc, "QLabel", 0, 0, 80, 24, parent_id=group.node_id, object_name="emailLabel",
        overrides={"text": "Email"})
    add(doc, "QLineEdit", 0, 0, 140, 26, parent_id=group.node_id, object_name="emailEdit")
    add(doc, "QLabel", 0, 0, 80, 24, parent_id=group.node_id, object_name="soloLabel",
        overrides={"text": "Notes"})

    grid = add(doc, "QFrame", 20, 460, 320, 200, object_name="buttonGrid",
               overrides={"frame_shape": "panel"})
    grid.layout_mode = "grid"
    for i in range(5):
        add(doc, "QPushButton", 0, 0, 60, 24, parent_id=grid.node_id, object_name=f"gridButton{i}",
            overrides={"text": f"B{i}"})
    hidden = add(doc, "QPushButton", 0, 0, 60, 24, parent_id=grid.node_id, object_name="hiddenButton",
                 overrides={"text": "Hidden"})
    hidden.visible = False

    tabs = add(doc, "QTabWidget", 380, 240, 300, 200, object_name="mainTabs",
               overrides={"tabs": "Tab 1,Tab 2"})

    splitter = add(doc, "QSplitter", 380, 460, 300, 150, object_name="mainSplitter",
                    overrides={"orientation": "horizontal"})
    add(doc, "QListWidget", 0, 0, 140, 140, parent_id=splitter.node_id, object_name="leftList",
        overrides={"items": "One,Two,Three"})
    add(doc, "QTableWidget", 150, 0, 140, 140, parent_id=splitter.node_id, object_name="rightTable",
        overrides={"rows": 4, "columns": 3})

    scroll = add(doc, "QScrollArea", 20, 20, 200, 150, object_name="mainScroll",
                 overrides={"h_scrollbar_policy": "always_off", "v_scrollbar_policy": "always_on"})

    return doc


class GeneratesSyntacticallyValidSource(unittest.TestCase):
    def setUp(self) -> None:
        self.doc = build_kitchen_sink_document()
        self.result = generate_ui_module(self.doc)

    def test_compiles_without_syntax_error(self) -> None:
        compile(self.result.source, "<generated>", "exec")  # FR-017: syntactically correct

    def test_class_name_and_object_names_present(self) -> None:
        self.assertIn("class Ui_MainWindow:", self.result.source)
        self.assertIn("setObjectName('submitButton')", self.result.source)
        self.assertIn("setObjectName('gridButton3')", self.result.source)

    def test_expected_imports_present(self) -> None:
        self.assertIn("QGridLayout", self.result.source)
        self.assertIn("QFormLayout", self.result.source)
        self.assertIn("QCalendarWidget", self.result.source)

    def test_unused_imports_absent(self) -> None:
        self.assertNotIn("QFont", self.result.source)
        self.assertNotIn("QPixmap", self.result.source)
        self.assertNotIn("QColor", self.result.source)
        self.assertNotIn("QHBoxLayout", self.result.source)  # no horizontal/vertical container here

    def test_hidden_widget_not_added_to_layout(self) -> None:
        self.assertIn("self.hiddenButton.setVisible(False)", self.result.source)
        self.assertNotIn("self.buttonGrid_layout.addWidget(self.hiddenButton", self.result.source)

    def test_form_layout_pairs_and_odd_trailer(self) -> None:
        self.assertIn("self.detailsGroup_layout.addRow(self.emailLabel, self.emailEdit)", self.result.source)
        self.assertIn("self.detailsGroup_layout.addRow(self.soloLabel)", self.result.source)

    def test_group_box_title_uses_set_title_not_set_text(self) -> None:
        # QGroupBox has no setText() in real Qt (see module docstring) --
        # confirmed by actually instantiating a generated project.
        self.assertIn("self.detailsGroup.setTitle('Details')", self.result.source)
        self.assertNotIn("self.detailsGroup.setText(", self.result.source)


class RootWithLayoutMode(unittest.TestCase):
    def test_root_vertical_layout_compiles_and_wires_children(self) -> None:
        doc = DesignDocument(form_width=400, form_height=300)
        doc.root.layout_mode = "vertical"
        add(doc, "QLabel", 0, 0, 100, 24, object_name="first", overrides={"text": "First"})
        add(doc, "QLabel", 0, 0, 100, 24, object_name="second", overrides={"text": "Second"})

        result = generate_ui_module(doc)
        compile(result.source, "<generated>", "exec")
        self.assertIn("self.root_layout = QVBoxLayout(form)", result.source)
        self.assertIn("self.root_layout.addWidget(self.first)", result.source)
        self.assertIn("self.root_layout.addWidget(self.second)", result.source)
        self.assertNotIn("self.first.setGeometry", result.source)


class LayoutSpacingAndMargin(unittest.TestCase):
    """Phase 13 Unit 2: a container's own layout_spacing/layout_margin
    (not just the bare module defaults) reach the generated source."""

    def test_custom_spacing_and_margin_are_emitted(self) -> None:
        doc = DesignDocument(form_width=400, form_height=300)
        doc.root.layout_mode = "vertical"
        doc.root.layout_spacing = 20
        doc.root.layout_margin = 30
        add(doc, "QLabel", 0, 0, 100, 24, object_name="first", overrides={"text": "First"})

        result = generate_ui_module(doc)
        compile(result.source, "<generated>", "exec")
        self.assertIn("self.root_layout.setContentsMargins(30, 30, 30, 30)", result.source)
        self.assertIn("self.root_layout.setSpacing(20)", result.source)

    def test_a_container_without_a_custom_value_still_emits_the_module_defaults(self) -> None:
        # Regression guard: confirms the fallback-to-default path (not
        # just the override path) still works after this round's change.
        doc = DesignDocument(form_width=400, form_height=300)
        doc.root.layout_mode = "vertical"
        add(doc, "QLabel", 0, 0, 100, 24, object_name="first", overrides={"text": "First"})

        result = generate_ui_module(doc)
        self.assertIn("self.root_layout.setContentsMargins(12, 12, 12, 12)", result.source)
        self.assertIn("self.root_layout.setSpacing(8)", result.source)


def _aligned_root(mode: str = "vertical", align: str | None = None, justify: str | None = None, count: int = 3):
    """A root container (form-sized 400x300) with `count` 100x30 buttons
    named first/second/third, for the Phase 13 Unit 3 emission tests."""
    doc = DesignDocument(form_width=400, form_height=300)
    doc.root.layout_mode = mode
    doc.root.layout_align = align
    doc.root.layout_justify = justify
    nodes = [
        add(doc, "QPushButton", 0, 0, 100, 30, object_name=name, overrides={"text": name})
        for name in ("first", "second", "third")[:count]
    ]
    return doc, nodes


def _layout_calls(source: str) -> list[str]:
    """The root layout's placement calls and fixed-size pins, in emitted order."""
    return [
        line.strip() for line in source.splitlines()
        if "root_layout.add" in line or ".setFixed" in line
    ]


class LinearJustifyEmission(unittest.TestCase):
    """Phase 13 Unit 3: layout_justify -> addStretch placement. Probed
    against a real QVBoxLayout first: with no stretch at all Qt spreads
    non-expanding children out, so even the default ("start") must emit
    a trailing stretch to match what the canvas shows."""

    STRETCH = "self.root_layout.addStretch(1)"

    def _calls(self, justify: str | None, count: int = 3, mode: str = "vertical") -> list[str]:
        doc, _ = _aligned_root(mode=mode, justify=justify, count=count)
        result = generate_ui_module(doc)
        compile(result.source, "<generated>", "exec")
        return _layout_calls(result.source)

    def _add(self, name: str) -> str:
        return f"self.root_layout.addWidget(self.{name})"

    def test_unset_behaves_as_start_with_a_trailing_stretch(self) -> None:
        self.assertEqual(
            self._calls(None),
            [self._add("first"), self._add("second"), self._add("third"), self.STRETCH],
        )
        self.assertEqual(self._calls("start"), self._calls(None))

    def test_center_stretches_both_ends(self) -> None:
        self.assertEqual(
            self._calls("center"),
            [self.STRETCH, self._add("first"), self._add("second"), self._add("third"), self.STRETCH],
        )

    def test_end_stretches_only_before(self) -> None:
        self.assertEqual(
            self._calls("end"),
            [self.STRETCH, self._add("first"), self._add("second"), self._add("third")],
        )

    def test_space_between_stretches_only_between_children(self) -> None:
        self.assertEqual(
            self._calls("space_between"),
            [self._add("first"), self.STRETCH, self._add("second"), self.STRETCH, self._add("third")],
        )

    def test_space_between_with_a_single_child_falls_back_to_start(self) -> None:
        self.assertEqual(self._calls("space_between", count=1), [self._add("first"), self.STRETCH])

    def test_horizontal_uses_the_same_stretch_placement(self) -> None:
        self.assertEqual(
            self._calls("end", mode="horizontal"),
            [self.STRETCH, self._add("first"), self._add("second"), self._add("third")],
        )

    def test_hidden_children_are_not_added_and_get_no_stretch(self) -> None:
        doc, nodes = _aligned_root(justify="space_between")
        nodes[1].visible = False
        calls = _layout_calls(generate_ui_module(doc).source)
        self.assertEqual(calls, [self._add("first"), self.STRETCH, self._add("third")])

    def test_an_unknown_justify_value_degrades_to_the_default_instead_of_crashing(self) -> None:
        self.assertEqual(self._calls("spread"), self._calls(None))

    def test_a_grid_container_ignores_justify(self) -> None:
        doc, _ = _aligned_root(mode="grid", justify="center")
        source = generate_ui_module(doc).source
        self.assertNotIn("addStretch", source)


class LinearAlignEmission(unittest.TestCase):
    """Phase 13 Unit 3: layout_align -> Qt alignment flag plus a fixed
    cross-axis size pinned to the design geometry (an aligned child is
    otherwise sized by Qt's size hint, not the designed width/height)."""

    def _source(self, align: str | None, mode: str = "vertical") -> str:
        doc, _ = _aligned_root(mode=mode, align=align, justify="start", count=1)
        source = generate_ui_module(doc).source
        compile(source, "<generated>", "exec")
        return source

    def test_vertical_center_pins_the_width_and_centers_horizontally(self) -> None:
        source = self._source("center")
        self.assertIn("self.first.setFixedWidth(100)", source)
        self.assertIn("self.root_layout.addWidget(self.first, 0, Qt.AlignmentFlag.AlignHCenter)", source)
        self.assertIn("from PySide6.QtCore import Qt", source)

    def test_vertical_start_and_end_flags(self) -> None:
        self.assertIn("Qt.AlignmentFlag.AlignLeft)", self._source("start"))
        self.assertIn("Qt.AlignmentFlag.AlignRight)", self._source("end"))

    def test_horizontal_pins_the_height_and_uses_top_center_bottom_flags(self) -> None:
        source = self._source("end", mode="horizontal")
        self.assertIn("self.first.setFixedHeight(30)", source)
        self.assertNotIn("setFixedWidth", source)
        self.assertIn("Qt.AlignmentFlag.AlignBottom)", source)
        self.assertIn("Qt.AlignmentFlag.AlignTop)", self._source("start", mode="horizontal"))
        self.assertIn("Qt.AlignmentFlag.AlignVCenter)", self._source("center", mode="horizontal"))

    def test_stretch_and_unset_emit_plain_add_widget_with_no_size_pin(self) -> None:
        for align in (None, "stretch"):
            source = self._source(align)
            self.assertIn("self.root_layout.addWidget(self.first)", source)
            self.assertNotIn("setFixed", source)
            self.assertNotIn("addWidget(self.first, 0,", source)

    def test_an_unknown_align_value_degrades_to_stretch(self) -> None:
        source = self._source("diagonal")
        self.assertIn("self.root_layout.addWidget(self.first)", source)
        self.assertNotIn("setFixed", source)


class SnakeCaseConversion(unittest.TestCase):
    def test_simple(self) -> None:
        self.assertEqual(to_snake_case("MainWindow"), "main_window")

    def test_trailing_acronym(self) -> None:
        self.assertEqual(to_snake_case("MainWindowUI"), "main_window_ui")

    def test_leading_acronym(self) -> None:
        self.assertEqual(to_snake_case("HTTPServer"), "http_server")


class SafeIdentifier(unittest.TestCase):
    def test_sanitizes_invalid_characters(self) -> None:
        used: set[str] = set()
        self.assertEqual(_safe_identifier("My Window!", used), "My_Window_")

    def test_deduplicates_collisions(self) -> None:
        used: set[str] = set()
        first = _safe_identifier("foo!", used)
        second = _safe_identifier("foo?", used)
        self.assertEqual(first, "foo_")
        self.assertEqual(second, "foo__2")

    def test_leading_digit_gets_prefixed(self) -> None:
        used: set[str] = set()
        self.assertEqual(_safe_identifier("2Window", used), "_2Window")

    def test_python_keyword_gets_suffixed(self) -> None:
        used: set[str] = set()
        self.assertEqual(_safe_identifier("class", used), "class_")


class Determinism(unittest.TestCase):
    def test_same_document_generates_byte_identical_source(self) -> None:
        doc = build_kitchen_sink_document()
        first = generate_ui_module(doc)
        second = generate_ui_module(doc)
        self.assertEqual(first.source, second.source)


class GridColumnFormulaParity(unittest.TestCase):
    def test_grid_row_col_matches_layout_engine_formula(self) -> None:
        # 5 visible 60x24 buttons in a 320-wide QFrame (margin=12, spacing=8,
        # from layout_engine.DEFAULT_MARGIN/DEFAULT_SPACING) -> matches the
        # same column-count formula _apply_grid uses at design time.
        doc = build_kitchen_sink_document()
        result = generate_ui_module(doc)
        # available_width = 320 - 24 = 296; columns = (296+8)//(60+8) = 4
        self.assertIn("self.buttonGrid_layout.addWidget(self.gridButton0, 0, 0)", result.source)
        self.assertIn("self.buttonGrid_layout.addWidget(self.gridButton3, 0, 3)", result.source)
        self.assertIn("self.buttonGrid_layout.addWidget(self.gridButton4, 1, 0)", result.source)


class UnknownWidgetType(unittest.TestCase):
    def test_raises_codegen_error(self) -> None:
        doc = DesignDocument()
        node = doc.add_widget("QPushButton", x=0, y=0, width=10, height=10)
        node.widget_type = "QNoSuchWidget"
        with self.assertRaises(UnknownWidgetTypeError):
            generate_ui_module(doc)


class TextReadability(unittest.TestCase):
    """Phase 8: mirrors pybeans/ui/widget_factory.py's contrast-aware
    text color fix -- see color_utils.readable_text_color."""

    def _generate(self, overrides: dict) -> str:
        doc = DesignDocument()
        add(doc, "QPushButton", 0, 0, 80, 24, object_name="btn", overrides=overrides)
        return generate_ui_module(doc).source

    def test_no_background_emits_only_the_themed_base_stylesheet(self) -> None:
        # Phase 8 Unit 3: QPushButton always gets the theme's default
        # QSS now, so "no forced stylesheet" no longer holds -- what's
        # actually being guarded is that no override block is appended
        # when nothing was explicitly customized.
        source = self._generate({})  # default text_color, no background_color
        self.assertIn(f"self.btn.setStyleSheet({theme.qss_for('QPushButton')!r})", source)

    def test_dark_background_with_default_text_gets_white_text(self) -> None:
        source = self._generate({"background_color": "#222222"})
        self.assertIn("QPushButton { color: #ffffff; background-color: #222222; }", source)

    def test_light_background_with_default_text_gets_black_text(self) -> None:
        source = self._generate({"background_color": "#f0f0f0"})
        self.assertIn("QPushButton { color: #000000; background-color: #f0f0f0; }", source)

    def test_explicit_text_color_respected_even_on_dark_background(self) -> None:
        source = self._generate({"background_color": "#111111", "text_color": "#ff00ff"})
        self.assertIn("QPushButton { color: #ff00ff; background-color: #111111; }", source)

    def test_explicit_text_color_with_no_background_still_applies(self) -> None:
        source = self._generate({"text_color": "#ff00ff"})
        self.assertIn("QPushButton { color: #ff00ff; }", source)


class SizeLimitEmission(unittest.TestCase):
    """Phase 13 Unit 4: a widget's min/max width-height become real Qt
    setMinimum*/setMaximum* calls (Qt layouts and setGeometry honor them
    natively); a widget without limits emits nothing at all."""

    @staticmethod
    def _source(root_layout: str | None = None, align: str | None = None, **limits) -> str:
        doc = DesignDocument(form_width=400, form_height=300)
        doc.root.layout_mode = root_layout
        doc.root.layout_align = align
        node = add(doc, "QPushButton", 10, 10, 100, 30, object_name="btn", overrides={"text": "btn"})
        for key, value in limits.items():
            setattr(node, key, value)
        source = generate_ui_module(doc).source
        compile(source, "<generated>", "exec")
        return source

    def test_all_four_limits_are_emitted_as_qt_setters(self) -> None:
        source = self._source(min_width=50, max_width=200, min_height=20, max_height=80)
        self.assertIn("self.btn.setMinimumWidth(50)", source)
        self.assertIn("self.btn.setMaximumWidth(200)", source)
        self.assertIn("self.btn.setMinimumHeight(20)", source)
        self.assertIn("self.btn.setMaximumHeight(80)", source)

    def test_only_the_limits_that_are_set_are_emitted(self) -> None:
        source = self._source(max_width=150)
        self.assertIn("self.btn.setMaximumWidth(150)", source)
        for absent in ("setMinimumWidth", "setMinimumHeight", "setMaximumHeight"):
            self.assertNotIn(absent, source)

    def test_no_limits_means_output_is_unchanged(self) -> None:
        source = self._source()
        for absent in ("setMinimumWidth", "setMaximumWidth", "setMinimumHeight", "setMaximumHeight"):
            self.assertNotIn(absent, source)

    def test_limits_apply_in_a_layout_container_too(self) -> None:
        source = self._source(root_layout="vertical", max_width=150)
        self.assertIn("self.btn.setMaximumWidth(150)", source)

    def test_an_aligned_childs_fixed_size_pin_comes_after_and_so_wins(self) -> None:
        source = self._source(root_layout="vertical", align="center", max_width=150)
        self.assertLess(source.index("setMaximumWidth(150)"), source.index("setFixedWidth(100)"))

    def test_corrupt_stored_values_degrade_instead_of_crashing_codegen(self) -> None:
        source = self._source(min_width="wide", max_width=-4, min_height=True)
        for absent in ("setMinimumWidth", "setMaximumWidth", "setMinimumHeight"):
            self.assertNotIn(absent, source)

    def test_min_greater_than_max_resolves_like_the_layout_engine(self) -> None:
        source = self._source(min_width=200, max_width=100)
        self.assertIn("self.btn.setMinimumWidth(200)", source)
        self.assertIn("self.btn.setMaximumWidth(200)", source)  # the max is raised to meet the min


if __name__ == "__main__":
    unittest.main()
