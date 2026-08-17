"""
Placeholder base + the one panel that's genuinely simple enough to
never need its own file: Output Console (SRS 6.1 UI Components list).

Widget Toolbox, Property Inspector, Object Hierarchy, Design Canvas,
and AI Assistant all had stubs here once; each has since been promoted
to its own module under panels/ as its phase landed, and MainWindow
imports the real implementations, not these.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QPlainTextEdit


class PlaceholderPanel(QWidget):
    def __init__(self, title: str, coming_in: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        label = QLabel(f"{title}\n\n(coming in {coming_in})")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setWordWrap(True)
        label.setStyleSheet("color: gray; font-style: italic;")
        layout.addWidget(label)


class OutputConsolePanel(QWidget):
    """
    FR-028-adjacent: shows log/build/run output. Unlike the other
    placeholders this one is already functional as a read-only log
    sink, since MainWindow's logging handler can write to it today.
    """
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.text_edit = QPlainTextEdit(self)
        self.text_edit.setReadOnly(True)
        self.text_edit.setMaximumBlockCount(2000)
        layout.addWidget(self.text_edit)

    def append_line(self, text: str) -> None:
        self.text_edit.appendPlainText(text)

    def recent_text(self, max_lines: int = 100) -> str:
        """FR-016: the tail of the console's content, used as context
        for AI error diagnosis rather than the full (up to 2000-block)
        history."""
        all_text = self.text_edit.toPlainText()
        lines = all_text.splitlines()
        return "\n".join(lines[-max_lines:])
