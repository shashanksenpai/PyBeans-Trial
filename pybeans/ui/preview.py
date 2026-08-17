"""
Live Preview window (FR-020, UC-013): renders the current design's
appearance in a real top-level window, refreshed as the design changes,
without writing anything to disk or restarting the app.

Only executes the generated UI module (Ui_<Name>.setup_ui) -- never
logic/<name>.py -- since FR-020 is about interface appearance, not
application behavior; wiring up real event handlers is what Run
Application (run_manager.py, FR-021) is for.
"""

from __future__ import annotations

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QLabel

from ..codegen.python_generator import generate_ui_module
from ..design.model import DesignDocument

logger = logging.getLogger("pybeans.ui.preview")


class PreviewWindow(QWidget):
    """
    A reusable top-level preview window. Closing it hides it rather than
    destroying it, so re-opening Live Preview just calls refresh() again
    instead of rebuilding the window.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle("Live Preview")
        self._content: QWidget | None = None
        self.last_error: str | None = None

    def refresh(self, document: DesignDocument) -> None:
        old = self._content
        try:
            generated = generate_ui_module(document)
            namespace: dict = {}
            exec(compile(generated.source, "<preview>", "exec"), namespace)
            # Not laid out in a QLayout on purpose: setup_ui() calls
            # form.resize(w, h) directly, and a layout-managed widget has
            # its geometry overridden by the layout, silently breaking
            # "preview shall accurately represent widget appearance".
            form = QWidget(self)
            namespace[f"Ui_{generated.class_name}"]().setup_ui(form)
            form.move(0, 0)
            self.resize(form.size())
            self._content, self.last_error = form, None
        except Exception as exc:  # NFR-008: a broken design must never crash the IDE
            logger.exception("Live preview render failed")
            label = QLabel(f"Preview unavailable:\n\n{exc}", self)
            label.setWordWrap(True)
            label.setStyleSheet("color: #b00020; padding: 16px; background: white;")
            label.setGeometry(0, 0, max(self.width(), 320), max(self.height(), 160))
            self._content, self.last_error = label, str(exc)
        self._content.show()
        if old is not None:
            old.setParent(None)
            old.deleteLater()

    def closeEvent(self, event) -> None:
        event.ignore()
        self.hide()
