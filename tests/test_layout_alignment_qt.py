"""
Phase 13 Unit 3 (FR-010): real-Qt parity for layout_align/layout_justify.

Unlike tests/test_layout_engine.py (pure math) and
tests/test_python_generator.py (asserts on generated *text*), this execs
the generated Ui_<Name> class under QT_QPA_PLATFORM=offscreen, lets a
real QVBoxLayout/QHBoxLayout lay the children out, and reads their real
geometry back -- the project's convention for codegen changes (see
CLAUDE.md's Testing section) after earlier bugs that passed every
source-text assertion.

What can and cannot be compared exactly:
  * CROSS axis (align): the generated code pins the child's cross-axis
    size to the design geometry, so a root container's real x/width (or
    y/height) matches the engine's output pixel for pixel.
  * MAIN axis (justify): the codegen never sets main-axis geometry for
    laid-out children, so Qt sizes them by size hint (a themed button is
    25px tall, not the designed 30) and exact offsets legitimately
    differ. The meaningful claim -- "flush to the margin", "equal gaps",
    "centered" -- is asserted for the engine AND for real Qt.
  * NESTED containers: a themed QFrame's 1px QSS border shrinks its
    layout content rect, which is a pre-existing offset (it shows up for
    plain stretch too) -- so nested checks allow 1px of slack.
Geometry only: the offscreen platform has no fonts, so nothing here
depends on text.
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
from pybeans.design.layout_engine import ALIGN_VALUES, DEFAULT_MARGIN, JUSTIFY_VALUES, apply_layout
from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec

_app = QApplication.instance() or QApplication([])

SIZE = (400, 300)
NAMES = ("first", "second", "third")


def build(mode: str, align: str | None, justify: str | None, nested: bool):
    """Returns (document, [the three child WidgetNodes]) with the engine
    already applied to the container."""
    doc = DesignDocument(form_width=SIZE[0], form_height=SIZE[1])

    def add(widget_type, w, h, parent_id="root", name=None):
        return doc.add_widget(
            widget_type, x=0, y=0, width=w, height=h, parent_id=parent_id, object_name=name,
            properties=get_spec(widget_type).default_properties(),
        )

    if nested:
        container = add("QFrame", *SIZE, name="box")
        parent_id = container.node_id
    else:
        container, parent_id = doc.root, "root"
    container.layout_mode = mode
    container.layout_align = align
    container.layout_justify = justify
    children = [add("QPushButton", 100, 30, parent_id=parent_id, name=name) for name in NAMES]
    apply_layout(container)
    return doc, children


def real_qt_rects(doc: DesignDocument) -> list[tuple[int, int, int, int]]:
    """Execs the generated module, shows the form so the real layout
    activates, and reads each child's parent-relative geometry back."""
    result = generate_ui_module(doc)
    namespace: dict = {}
    exec(compile(result.source, "<generated>", "exec"), namespace)
    ui = namespace[f"Ui_{result.class_name}"]()
    form = QWidget()
    ui.setup_ui(form)
    form.show()
    _app.processEvents()
    rects = []
    for name in NAMES:
        g = getattr(ui, name).geometry()
        rects.append((g.x(), g.y(), g.width(), g.height()))
    form.close()
    return rects


class RealQtParity(unittest.TestCase):
    def _slack(self, nested: bool) -> int:
        return 1 if nested else 0

    def test_cross_axis_alignment_matches_the_engine(self) -> None:
        for nested in (False, True):
            for mode in ("vertical", "horizontal"):
                for align in ALIGN_VALUES:
                    if mode == "horizontal" and align == "stretch":
                        continue  # pre-existing gap, pinned in KnownGaps below -- not a Unit 3 regression
                    with self.subTest(nested=nested, mode=mode, align=align):
                        doc, kids = build(mode, align, "start", nested)
                        qt = real_qt_rects(doc)
                        # vertical: cross axis is x/width (indices 0, 2); horizontal: y/height (1, 3)
                        pos, size = (0, 2) if mode == "vertical" else (1, 3)
                        for kid, rect in zip(kids, qt):
                            engine = (kid.x, kid.y, kid.width, kid.height)
                            self.assertLessEqual(abs(rect[pos] - engine[pos]), self._slack(nested), (engine, rect))
                            self.assertLessEqual(
                                abs(rect[size] - engine[size]), 2 * self._slack(nested), (engine, rect),
                            )

    def _assert_justified(self, starts, ends, justify, label, slack) -> None:
        """Main-axis semantics, identical for the engine and real Qt."""
        margin, total = DEFAULT_MARGIN, (SIZE[1], SIZE[0])[label[1]]
        top_gap, bottom_gap = starts[0] - margin, (total - margin) - ends[-1]
        gaps = [starts[i + 1] - ends[i] for i in range(len(starts) - 1)]
        if justify == "start":
            self.assertLessEqual(abs(top_gap), slack, label)
            self.assertGreater(bottom_gap, 0, label)  # packed to the start, space left at the far end
        elif justify == "end":
            self.assertLessEqual(abs(bottom_gap), slack, label)
            self.assertGreater(top_gap, 0, label)
        elif justify == "center":
            self.assertLessEqual(abs(top_gap - bottom_gap), slack + 1, label)
            self.assertGreater(top_gap, 0, label)
        else:  # space_between
            self.assertLessEqual(abs(top_gap), slack, label)
            self.assertLessEqual(abs(bottom_gap), slack, label)
            self.assertLessEqual(abs(gaps[0] - gaps[1]), slack + 1, label)
            self.assertGreater(gaps[0], 8, label)  # wider than the plain spacing

    def test_main_axis_justification_holds_in_the_engine_and_in_real_qt(self) -> None:
        for nested in (False, True):
            for mode in ("vertical", "horizontal"):
                for justify in JUSTIFY_VALUES:
                    with self.subTest(nested=nested, mode=mode, justify=justify):
                        doc, kids = build(mode, "center", justify, nested)
                        axis = 1 if mode == "vertical" else 0  # start index into (x, y, w, h)
                        length = axis + 2
                        label = (f"{mode}/{justify}/nested={nested}", 0 if mode == "vertical" else 1)

                        engine = [(k.x, k.y, k.width, k.height) for k in kids]
                        self._assert_justified(
                            [r[axis] for r in engine], [r[axis] + r[length] for r in engine],
                            justify, label, slack=0,
                        )
                        qt = real_qt_rects(doc)
                        self._assert_justified(
                            [r[axis] for r in qt], [r[axis] + r[length] for r in qt],
                            justify, label, slack=2 if nested else 1,
                        )


class KnownGaps(unittest.TestCase):
    """Real canvas-vs-generated-app mismatches this unit's parity test
    surfaced but did not introduce -- recorded as expected failures of
    the DESIRED behavior, so fixing one flips it to an "unexpected
    success" that demands this note be updated."""

    @unittest.expectedFailure
    def test_horizontal_stretch_fills_the_cross_axis_in_real_qt(self) -> None:
        # The engine's default "stretch" fills a horizontal container's
        # full height (276px here). Real Qt only does that for widgets
        # whose vertical size policy can grow: QPushButton's is Fixed, so
        # it keeps its ~25px size-hint height and sits vertically centered.
        # (Vertical containers are fine -- buttons expand horizontally.)
        # Unchanged since before Unit 3; fixing it means emitting a size
        # policy for default-stretch output, which changes existing apps.
        doc, kids = build("horizontal", "stretch", "start", nested=False)
        qt = real_qt_rects(doc)
        self.assertEqual([r[3] for r in qt], [k.height for k in kids])


if __name__ == "__main__":
    unittest.main()
