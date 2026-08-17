"""
AI Assistant panel (FR-013..016): four tabs, one per feature.

Passive view -- collects input and emits signals; MainWindow owns
AIManager/DesignDocument/file access and calls back into
set_busy()/show_explanation()/show_error_diagnosis()/etc., matching
DatabasePanel's established convention (Phase 5). Failures are shown
by MainWindow via QMessageBox, the same convention already used for
CodeGenError/DatabaseError elsewhere -- this panel has no error-display
surface of its own.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox, QLabel, QPushButton, QTabWidget, QTextEdit, QVBoxLayout, QWidget,
)

from ...design.model import WidgetNode
from ...design.widget_registry import get_spec


class AIAssistantPanel(QWidget):
    generate_ui_requested = Signal(str)
    generate_handler_requested = Signal(str, str)   # node_id, signal_name
    file_selection_changed = Signal(object)         # file path (str) or None
    explain_requested = Signal(str, object)         # file_path, function_name (str | None)
    explain_snippet_requested = Signal(str)
    error_assistance_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._selected_node: WidgetNode | None = None

        tabs = QTabWidget(self)
        tabs.addTab(self._build_generate_tab(), "Generate UI")
        tabs.addTab(self._build_handler_tab(), "Event Handlers")
        tabs.addTab(self._build_explain_tab(), "Explain Code")
        tabs.addTab(self._build_errors_tab(), "Fix Errors")

        self._action_buttons = [
            self._generate_button, self._handler_button,
            self._explain_file_button, self._explain_snippet_button, self._diagnose_button,
        ]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(tabs)

    # ---- Generate UI (FR-013) ------------------------------------------
    def _build_generate_tab(self) -> QWidget:
        widget = QWidget(self)
        self._prompt_edit = QTextEdit(widget)
        self._prompt_edit.setPlaceholderText(
            'Describe the UI you want, e.g. "a login form with username, '
            'password, and a submit button"'
        )
        self._prompt_edit.textChanged.connect(self._update_generate_button)

        self._generate_button = QPushButton("Generate", widget)
        self._generate_button.setEnabled(False)
        self._generate_button.clicked.connect(
            lambda: self.generate_ui_requested.emit(self._prompt_edit.toPlainText().strip())
        )

        layout = QVBoxLayout(widget)
        layout.addWidget(self._prompt_edit)
        layout.addWidget(self._generate_button)
        return widget

    def _update_generate_button(self) -> None:
        self._generate_button.setEnabled(bool(self._prompt_edit.toPlainText().strip()))

    # ---- Event Handlers (FR-014) ---------------------------------------
    def _build_handler_tab(self) -> QWidget:
        widget = QWidget(self)
        self._selection_label = QLabel("No widget selected.", widget)
        self._selection_label.setWordWrap(True)

        self._signal_combo = QComboBox(widget)

        self._handler_button = QPushButton("Generate Handler", widget)
        self._handler_button.setEnabled(False)
        self._handler_button.clicked.connect(self._on_generate_handler_clicked)

        layout = QVBoxLayout(widget)
        layout.addWidget(self._selection_label)
        layout.addWidget(self._signal_combo)
        layout.addWidget(self._handler_button)
        layout.addStretch()
        return widget

    def _on_generate_handler_clicked(self) -> None:
        if self._selected_node is None or self._signal_combo.count() == 0:
            return
        self.generate_handler_requested.emit(self._selected_node.node_id, self._signal_combo.currentText())

    def _update_handler_button(self) -> None:
        self._handler_button.setEnabled(self._selected_node is not None and self._signal_combo.count() > 0)

    def set_selected_widget(self, node: WidgetNode | None) -> None:
        self._selected_node = node
        self._signal_combo.clear()
        if node is None:
            self._selection_label.setText("No widget selected.")
        else:
            spec = get_spec(node.widget_type)
            if not spec.signals:
                self._selection_label.setText(f"{node.object_name} ({node.widget_type}) has no signals to handle.")
            else:
                self._selection_label.setText(f"Selected: {node.object_name} ({node.widget_type})")
                self._signal_combo.addItems(spec.signals)
        self._update_handler_button()

    # ---- Explain Code (FR-015) -----------------------------------------
    def _build_explain_tab(self) -> QWidget:
        widget = QWidget(self)
        self._file_combo = QComboBox(widget)
        self._file_combo.addItem("(choose a file)", None)
        self._file_combo.currentIndexChanged.connect(
            lambda _index: self.file_selection_changed.emit(self._file_combo.currentData())
        )

        self._function_combo = QComboBox(widget)
        self._function_combo.addItem("Whole file", None)

        self._explain_file_button = QPushButton("Explain Selected File", widget)
        self._explain_file_button.clicked.connect(self._on_explain_file_clicked)

        self._snippet_edit = QTextEdit(widget)
        self._snippet_edit.setPlaceholderText("...or paste a code snippet to explain")

        self._explain_snippet_button = QPushButton("Explain Snippet", widget)
        self._explain_snippet_button.clicked.connect(self._on_explain_snippet_clicked)

        self._explain_output = QTextEdit(widget)
        self._explain_output.setReadOnly(True)

        layout = QVBoxLayout(widget)
        layout.addWidget(QLabel("File:", widget))
        layout.addWidget(self._file_combo)
        layout.addWidget(self._function_combo)
        layout.addWidget(self._explain_file_button)
        layout.addWidget(self._snippet_edit)
        layout.addWidget(self._explain_snippet_button)
        layout.addWidget(self._explain_output)
        return widget

    def _on_explain_file_clicked(self) -> None:
        file_path = self._file_combo.currentData()
        if file_path is None:
            return
        self.explain_requested.emit(file_path, self._function_combo.currentData())

    def _on_explain_snippet_clicked(self) -> None:
        snippet = self._snippet_edit.toPlainText().strip()
        if snippet:
            self.explain_snippet_requested.emit(snippet)

    def set_explainable_files(self, files: list[Path]) -> None:
        self._file_combo.clear()
        self._file_combo.addItem("(choose a file)", None)
        for path in files:
            self._file_combo.addItem(str(path), str(path))
        self._function_combo.clear()
        self._function_combo.addItem("Whole file", None)

    def set_functions_for_current_file(self, names: list[str]) -> None:
        self._function_combo.clear()
        self._function_combo.addItem("Whole file", None)
        for name in names:
            self._function_combo.addItem(name, name)

    def show_explanation(self, text: str) -> None:
        self._explain_output.setPlainText(text)

    # ---- Fix Errors (FR-016) -------------------------------------------
    def _build_errors_tab(self) -> QWidget:
        widget = QWidget(self)
        self._diagnose_button = QPushButton("Diagnose Recent Output", widget)
        self._diagnose_button.clicked.connect(self.error_assistance_requested.emit)

        self._errors_output = QTextEdit(widget)
        self._errors_output.setReadOnly(True)

        layout = QVBoxLayout(widget)
        layout.addWidget(self._diagnose_button)
        layout.addWidget(self._errors_output)
        return widget

    def show_error_diagnosis(self, text: str) -> None:
        self._errors_output.setPlainText(text)

    # ---- Shared MainWindow-facing API -----------------------------------
    def set_busy(self, busy: bool) -> None:
        if busy:
            for button in self._action_buttons:
                button.setEnabled(False)
        else:
            self._update_generate_button()
            self._update_handler_button()
            self._explain_file_button.setEnabled(True)
            self._explain_snippet_button.setEnabled(True)
            self._diagnose_button.setEnabled(True)
