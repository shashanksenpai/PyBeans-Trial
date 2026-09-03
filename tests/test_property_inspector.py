"""
Regression test for M2 (NFR-003): geometry/property QSpinBoxes must not
fire valueChanged per keystroke while typing a number. Needs PySide6 +
a QApplication -- run with a real display, or headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_property_inspector`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from pybeans.design.model import DesignDocument
from pybeans.ui.panels.property_inspector import PropertyInspectorPanel

_app = QApplication.instance() or QApplication([])


class GeometrySpinBoxesDoNotTrackKeystrokes(unittest.TestCase):
    def test_x_y_width_height_spins_have_keyboard_tracking_disabled(self) -> None:
        panel = PropertyInspectorPanel()
        doc = DesignDocument(form_width=400, form_height=300)
        node = doc.add_widget("QPushButton", x=10, y=10, width=100, height=30, properties={})
        panel.set_selection(doc, [node.node_id])

        for key in ("x", "y", "width", "height"):
            spin = panel._field_widgets[key]
            self.assertFalse(
                spin.keyboardTracking(),
                f"{key} spin box should have keyboardTracking disabled (NFR-003)",
            )


class NavigationGroup(unittest.TestCase):
    """Phase 8 multi-page scope extension: the Navigation group only
    appears for widget types whose registry signals include "clicked"
    (QPushButton), never for e.g. QLabel."""

    def _select_button(self, panel: PropertyInspectorPanel) -> tuple[DesignDocument, str]:
        doc = DesignDocument(form_width=400, form_height=300)
        node = doc.add_widget("QPushButton", x=10, y=10, width=100, height=30, properties={})
        panel.set_selection(doc, [node.node_id])
        return doc, node.node_id

    def test_clicked_capable_widget_gets_a_navigation_combo(self) -> None:
        panel = PropertyInspectorPanel()
        self._select_button(panel)
        self.assertIn("nav_target_page_id", panel._field_widgets)

    def test_non_clicked_widget_gets_no_navigation_combo(self) -> None:
        panel = PropertyInspectorPanel()
        doc = DesignDocument(form_width=400, form_height=300)
        node = doc.add_widget("QLabel", x=10, y=10, width=100, height=30, properties={})
        panel.set_selection(doc, [node.node_id])
        self.assertNotIn("nav_target_page_id", panel._field_widgets)

    def test_combo_lists_the_pages_passed_to_set_page_choices(self) -> None:
        panel = PropertyInspectorPanel()
        panel.set_page_choices({"p1": "Home", "p2": "Settings"})
        self._select_button(panel)

        combo = panel._field_widgets["nav_target_page_id"]
        texts = [combo.itemText(i) for i in range(combo.count())]
        self.assertEqual(texts, ["(None)", "Home", "Settings"])

    def test_choosing_a_page_sets_nav_target_page_id_and_emits_node_changed(self) -> None:
        panel = PropertyInspectorPanel()
        panel.set_page_choices({"p1": "Home", "p2": "Settings"})
        doc, node_id = self._select_button(panel)
        received = []
        panel.node_changed.connect(lambda nid, kind: received.append((nid, kind)))

        combo = panel._field_widgets["nav_target_page_id"]
        combo.setCurrentIndex(combo.findData("p2"))

        self.assertEqual(doc.find(node_id).nav_target_page_id, "p2")
        self.assertEqual(received, [(node_id, "navigation")])

    def test_existing_nav_target_preselected_when_form_rebuilds(self) -> None:
        panel = PropertyInspectorPanel()
        panel.set_page_choices({"p1": "Home", "p2": "Settings"})
        doc, node_id = self._select_button(panel)
        doc.find(node_id).nav_target_page_id = "p2"

        panel.set_selection(doc, [node_id])  # re-select to force a form rebuild

        combo = panel._field_widgets["nav_target_page_id"]
        self.assertEqual(combo.currentData(), "p2")


if __name__ == "__main__":
    unittest.main()
