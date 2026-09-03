"""
Tests for Live Preview (FR-020): PreviewWindow renders the current
design's appearance in-process (no disk I/O), and degrades gracefully
on a broken design (NFR-008) instead of raising or crashing the IDE.

Needs PySide6 + a QApplication. Run with a real display, or headlessly
via `QT_QPA_PLATFORM=offscreen python -m unittest tests.test_preview`
(see CLAUDE.md's Testing section).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication, QLabel, QPushButton

from pybeans.design import theme
from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec
from pybeans.ui.preview import PreviewWindow

_app = QApplication.instance() or QApplication([])


def make_document() -> DesignDocument:
    doc = DesignDocument(form_width=400, form_height=300)
    props = get_spec("QPushButton").default_properties()
    props["text"] = "Click me"
    doc.add_widget("QPushButton", x=10, y=10, width=100, height=30,
                    object_name="button1", properties=props)
    return doc


class PreviewWindowRender(unittest.TestCase):
    def test_refresh_renders_real_widget(self) -> None:
        window = PreviewWindow()
        window.refresh(make_document())

        self.assertIsNone(window.last_error)
        button = window.findChild(QPushButton)
        self.assertIsNotNone(button)
        self.assertEqual(button.text(), "Click me")

    def test_refresh_applies_the_default_theme(self) -> None:
        # Phase 8 Unit 3: Preview execs the same generated setup_ui()
        # text a real app would run, so the theme reaches it with no
        # preview.py code of its own -- confirm that's actually true.
        window = PreviewWindow()
        window.refresh(make_document())

        self.assertEqual(window._content.styleSheet(), theme.FORM_QSS)
        button = window.findChild(QPushButton)
        self.assertIn(theme.ACCENT, button.styleSheet())

    def test_bad_widget_type_shows_error_without_raising(self) -> None:
        doc = make_document()
        node = next(doc.all_nodes())
        node.widget_type = "NotARealWidgetType"

        window = PreviewWindow()
        window.refresh(doc)  # must not raise -- NFR-008

        self.assertIsNotNone(window.last_error)
        self.assertIsNotNone(window.findChild(QLabel))

    def test_second_refresh_replaces_content_and_clears_prior_error(self) -> None:
        window = PreviewWindow()

        broken = make_document()
        node = next(broken.all_nodes())
        node.widget_type = "NotARealWidgetType"
        window.refresh(broken)
        self.assertIsNotNone(window.last_error)

        window.refresh(make_document())
        self.assertIsNone(window.last_error)
        self.assertIsNotNone(window.findChild(QPushButton))
        self.assertIsNone(window.findChild(QLabel))


if __name__ == "__main__":
    unittest.main()
