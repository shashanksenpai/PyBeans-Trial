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


if __name__ == "__main__":
    unittest.main()
