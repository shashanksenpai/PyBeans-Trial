"""
Phase 13 Unit 4 (FR-010 area): real-Qt parity for min/max width-height.

tests/test_python_generator.py asserts on the generated *text*, and
tests/test_size_limits.py on the pure engine. This execs the generated
Ui_<Name> class under QT_QPA_PLATFORM=offscreen, lets real Qt lay the
children out, and reads their real geometry back -- the project's
convention for codegen changes (see CLAUDE.md's Testing section).

Geometry only: the offscreen platform has no fonts, so nothing here
depends on text, and button *heights* are compared with an explicit
limit set (a themed button's size-hint height is not the designed one).
"""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QWidget

from pybeans.codegen.python_generator import generate_ui_module
from pybeans.design.layout_engine import apply_layout
from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec

_app = QApplication.instance() or QApplication([])


def build(mode: str | None, **limits):
    """A 400x300 form whose root holds one 100x30 button named `btn`
    carrying `limits`; the engine is applied when a layout mode is set."""
    doc = DesignDocument(form_width=400, form_height=300)
    doc.root.layout_mode = mode
    btn = doc.add_widget(
        "QPushButton", x=20, y=20, width=100, height=30, object_name="btn",
        properties=get_spec("QPushButton").default_properties(),
    )
    for key, value in limits.items():
        setattr(btn, key, value)
    if mode is not None:
        apply_layout(doc.root)
    return doc, btn


def real_geometry(doc: DesignDocument, name: str = "btn") -> tuple[int, int, int, int]:
    """Execs the generated module, shows the form so the real layout
    activates, and reads one widget's parent-relative geometry back."""
    result = generate_ui_module(doc)
    namespace: dict = {}
    exec(compile(result.source, "<generated>", "exec"), namespace)
    ui = namespace[f"Ui_{result.class_name}"]()
    form = QWidget()
    ui.setup_ui(form)
    form.show()
    _app.processEvents()
    g = getattr(ui, name).geometry()
    rect = (g.x(), g.y(), g.width(), g.height())
    form.close()
    return rect


class RealQtHonorsTheLimits(unittest.TestCase):
    def test_vertical_stretch_stops_growing_at_max_width_in_the_engine_and_in_real_qt(self) -> None:
        doc, btn = build("vertical", max_width=150)
        self.assertEqual(btn.width, 150.0)  # engine: stretch capped at the max
        self.assertEqual(real_geometry(doc)[2], 150)  # real Qt: same

    def test_without_a_limit_the_same_stretch_fills_the_container(self) -> None:
        # The control for the test above: proves the cap is what stopped it.
        doc, btn = build("vertical")
        self.assertEqual(btn.width, 376)
        self.assertEqual(real_geometry(doc)[2], 376)

    def test_vertical_min_height_is_applied_by_the_engine_and_by_real_qt(self) -> None:
        doc, btn = build("vertical", min_height=60)
        self.assertEqual(btn.height, 60.0)
        self.assertGreaterEqual(real_geometry(doc)[3], 60)

    def test_horizontal_min_width_is_applied_by_the_engine_and_by_real_qt(self) -> None:
        doc, btn = build("horizontal", min_width=200)
        self.assertEqual(btn.width, 200.0)
        self.assertGreaterEqual(real_geometry(doc)[2], 200)

    def test_a_free_placed_widget_larger_than_its_max_is_clamped_by_real_qt(self) -> None:
        # No layout -> setGeometry(). Force the design size past the max (the
        # model keeps it inside normally; this is the hand-edited-file case)
        # and confirm the generated app still cannot exceed the limit.
        doc, btn = build(None, max_width=120, max_height=40)
        btn.width, btn.height = 300, 200
        _, _, width, height = real_geometry(doc)
        self.assertLessEqual(width, 120)
        self.assertLessEqual(height, 40)

    def test_a_free_placed_widget_smaller_than_its_min_is_raised_by_real_qt(self) -> None:
        doc, btn = build(None, min_width=150, min_height=50)
        btn.width, btn.height = 40, 20
        _, _, width, height = real_geometry(doc)
        self.assertGreaterEqual(width, 150)
        self.assertGreaterEqual(height, 50)


if __name__ == "__main__":
    unittest.main()
