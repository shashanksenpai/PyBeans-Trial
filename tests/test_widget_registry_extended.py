"""
Regression tests for the Task 2/3 widget_registry.py extensions: every
widget type exposes text_color/background_color (except QLabel_Image,
background_color only), and the new advanced widget types (sliders,
spin boxes, date/time editors, calendar, tab/splitter/scroll containers)
are registered correctly. Pure Python, no PySide6 -- run directly:
python tests/test_widget_registry_extended.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.design.widget_registry import WIDGET_REGISTRY, CONTAINER_TYPES, CATEGORIES, get_spec

_ORIGINAL_MVP_COUNT = 12
_ORIGINAL_MVP_TYPE_IDS = (
    "QLabel", "QPushButton", "QLineEdit", "QTextEdit", "QCheckBox",
    "QRadioButton", "QComboBox", "QListWidget", "QTableWidget", "QFrame",
    "QGroupBox", "QLabel_Image",
)
_NEW_ADVANCED_TYPES = (
    "QSlider", "QProgressBar", "QDial", "QSpinBox", "QDoubleSpinBox",
    "QDateEdit", "QTimeEdit", "QDateTimeEdit", "QCalendarWidget",
    "QTabWidget", "QSplitter", "QScrollArea",
)
_NEW_CONTAINER_TYPES = ("QTabWidget", "QSplitter", "QScrollArea")


class ColorPropertyCoverage(unittest.TestCase):
    """Task 2: every *original MVP* widget type (M-016..M-027) must expose
    text_color/background_color, except QLabel_Image which only gets
    background_color (no text). Task 3's new advanced types (sliders,
    date/time editors, etc.) were never in scope for color props."""

    def test_every_mvp_type_has_background_color(self) -> None:
        missing = [
            type_id for type_id, spec in WIDGET_REGISTRY.items()
            if type_id in _ORIGINAL_MVP_TYPE_IDS
            and "background_color" not in {p.name for p in spec.property_specs}
        ]
        self.assertEqual(missing, [], f"MVP types missing background_color: {missing}")

    def test_every_mvp_type_except_label_image_has_text_color(self) -> None:
        missing = [
            type_id for type_id, spec in WIDGET_REGISTRY.items()
            if type_id in _ORIGINAL_MVP_TYPE_IDS and type_id != "QLabel_Image"
            and "text_color" not in {p.name for p in spec.property_specs}
        ]
        self.assertEqual(missing, [], f"MVP types missing text_color: {missing}")

    def test_label_image_has_no_text_color(self) -> None:
        names = {p.name for p in get_spec("QLabel_Image").property_specs}
        self.assertNotIn("text_color", names)
        self.assertIn("background_color", names)


class AdvancedWidgetTypesRegistered(unittest.TestCase):
    """Task 3: the 12 new widget types are present with sane data."""

    def test_registry_count(self) -> None:
        self.assertEqual(
            len(WIDGET_REGISTRY), _ORIGINAL_MVP_COUNT + len(_NEW_ADVANCED_TYPES),
            f"expected {_ORIGINAL_MVP_COUNT}+{len(_NEW_ADVANCED_TYPES)} types, "
            f"got {len(WIDGET_REGISTRY)}: {sorted(WIDGET_REGISTRY)}",
        )

    def test_all_new_types_present(self) -> None:
        for type_id in _NEW_ADVANCED_TYPES:
            with self.subTest(type_id=type_id):
                self.assertIn(type_id, WIDGET_REGISTRY)

    def test_new_container_types_are_containers(self) -> None:
        for type_id in _NEW_CONTAINER_TYPES:
            with self.subTest(type_id=type_id):
                self.assertIn(type_id, CONTAINER_TYPES)
                self.assertTrue(get_spec(type_id).is_container)

    def test_non_container_new_types_are_not_containers(self) -> None:
        non_containers = set(_NEW_ADVANCED_TYPES) - set(_NEW_CONTAINER_TYPES)
        for type_id in non_containers:
            with self.subTest(type_id=type_id):
                self.assertNotIn(type_id, CONTAINER_TYPES)

    def test_categories_still_only_three(self) -> None:
        self.assertEqual(set(CATEGORIES), {"Input", "Display", "Container"})

    def test_slider_default_properties(self) -> None:
        defaults = get_spec("QSlider").default_properties()
        self.assertEqual(defaults, {
            "orientation": "horizontal", "minimum": 0, "maximum": 100, "value": 50,
        })

    def test_double_spin_box_default_properties(self) -> None:
        defaults = get_spec("QDoubleSpinBox").default_properties()
        self.assertEqual(defaults, {
            "minimum": "0.0", "maximum": "100.0", "value": "0.0",
            "step": "0.1", "decimals": 2,
        })

    def test_tab_widget_default_properties(self) -> None:
        defaults = get_spec("QTabWidget").default_properties()
        self.assertEqual(defaults, {"tabs": "Tab 1"})

    def test_scroll_area_default_properties(self) -> None:
        defaults = get_spec("QScrollArea").default_properties()
        self.assertEqual(defaults, {"h_scrollbar_policy": "auto", "v_scrollbar_policy": "auto"})

    def test_menu_widgets_deliberately_not_registered(self) -> None:
        # SRS S-005/S-006/S-007 -- deliberately deferred, see widget_registry.py comment.
        self.assertNotIn("QMenuBar", WIDGET_REGISTRY)
        self.assertNotIn("QStatusBar", WIDGET_REGISTRY)

    def test_every_new_type_has_default_size_and_signals_tuple(self) -> None:
        for type_id in _NEW_ADVANCED_TYPES:
            with self.subTest(type_id=type_id):
                spec = get_spec(type_id)
                self.assertIsInstance(spec.default_size, tuple)
                self.assertEqual(len(spec.default_size), 2)
                self.assertGreater(spec.default_size[0], 0)
                self.assertGreater(spec.default_size[1], 0)
                self.assertIsInstance(spec.signals, tuple)


if __name__ == "__main__":
    unittest.main()
