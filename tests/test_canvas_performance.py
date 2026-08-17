"""
Regression tests for M3 (canvas performance): confirms each optimization
is actually wired up, not a benchmark (see the scratch benchmark scripts
used during development for the before/after numbers). Needs PySide6 +
a QApplication -- run with a real display, or headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_canvas_performance`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QApplication, QGraphicsItem

from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec
from pybeans.ui.panels.design_canvas import DesignCanvasPanel

_app = QApplication.instance() or QApplication([])


class _FakeMouseEvent:
    def __init__(self, button=Qt.MouseButton.LeftButton, buttons=Qt.MouseButton.LeftButton):
        self._button = button
        self._buttons = buttons

    def button(self) -> Qt.MouseButton:
        return self._button

    def buttons(self) -> Qt.MouseButton:
        return self._buttons


def make_panel_with_widget():
    panel = DesignCanvasPanel(grid_size=10, snap_enabled=False)
    doc = DesignDocument(form_width=400, form_height=300)
    panel.load_document(doc)
    node = doc.add_widget("QPushButton", x=50, y=50, width=100, height=30, properties=get_spec("QPushButton").default_properties())
    item = panel._create_item(node, doc.root)
    item.widget().setMinimumSize(1, 1)
    return panel, doc, item


class ItemCoordinateCacheEnabled(unittest.TestCase):
    def test_new_items_use_item_coordinate_cache(self) -> None:
        _, _, item = make_panel_with_widget()
        self.assertEqual(item.cacheMode(), QGraphicsItem.CacheMode.ItemCoordinateCache)


class AntialiasingTogglesWithDrag(unittest.TestCase):
    def test_press_disables_antialiasing_release_restores_it(self) -> None:
        panel, doc, item = make_panel_with_widget()
        self.assertTrue(panel.view.renderHints() & QPainter.RenderHint.Antialiasing)

        panel._on_scene_mouse_press(_FakeMouseEvent(button=Qt.MouseButton.LeftButton))
        self.assertFalse(panel.view.renderHints() & QPainter.RenderHint.Antialiasing)

        panel._on_scene_mouse_release(_FakeMouseEvent())
        self.assertTrue(panel.view.renderHints() & QPainter.RenderHint.Antialiasing)

    def test_right_button_press_does_not_disable_antialiasing(self) -> None:
        panel, doc, item = make_panel_with_widget()
        panel._on_scene_mouse_press(_FakeMouseEvent(button=Qt.MouseButton.RightButton))
        self.assertTrue(panel.view.renderHints() & QPainter.RenderHint.Antialiasing)


class GuideRecomputeIsDebounced(unittest.TestCase):
    def test_second_immediate_call_is_skipped(self) -> None:
        panel, doc, item = make_panel_with_widget()
        sibling_node = doc.add_widget(
            "QLabel", x=200, y=53, width=50, height=20, properties=get_spec("QLabel").default_properties(),
        )
        sibling = panel._create_item(sibling_node, doc.root)
        sibling.widget().setMinimumSize(1, 1)

        panel.scene.clearSelection()
        item.setSelected(True)

        panel._on_scene_mouse_move(_FakeMouseEvent())
        first_calc_time = panel._last_guide_calc_time
        self.assertNotEqual(first_calc_time, 0.0)

        # immediately-following call, well within the debounce window,
        # must not re-run the expensive recompute
        panel._on_scene_mouse_move(_FakeMouseEvent())
        self.assertEqual(panel._last_guide_calc_time, first_calc_time)

    def test_call_after_debounce_window_elapses_recomputes(self) -> None:
        panel, doc, item = make_panel_with_widget()
        panel.scene.clearSelection()
        item.setSelected(True)

        panel._on_scene_mouse_move(_FakeMouseEvent())
        self.assertNotEqual(panel._last_guide_calc_time, 0.0)

        panel._last_guide_calc_time = 0.0  # simulate the debounce window having elapsed
        panel._on_scene_mouse_move(_FakeMouseEvent())
        # if the recompute had been (wrongly) skipped, _last_guide_calc_time
        # would still read the 0.0 we just forced -- a passing clock-tick
        # comparison isn't reliable here since two time.monotonic() calls
        # microseconds apart can round to the same value on some systems.
        self.assertNotEqual(panel._last_guide_calc_time, 0.0)


if __name__ == "__main__":
    unittest.main()
