"""
Tests for ui/panels/ai_assistant_panel.py (FR-013..016). Needs PySide6
+ a QApplication. Run with a real display, or headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_ai_assistant_panel`.

Note (see CLAUDE.md's Testing section, and tests/test_database_panel.py):
QWidget.isVisible() is False for everything in a widget tree that's
never been shown top-level, regardless of a child's own explicit
show/hide state -- assertions here use isHidden() instead where that
distinction matters.
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from pybeans.design.model import DesignDocument
from pybeans.ui.panels.ai_assistant_panel import AIAssistantPanel

_app = QApplication.instance() or QApplication([])


class GenerateUiTab(unittest.TestCase):
    def test_generate_button_disabled_on_empty_prompt(self) -> None:
        panel = AIAssistantPanel()
        self.assertFalse(panel._generate_button.isEnabled())
        panel._prompt_edit.setPlainText("   ")
        self.assertFalse(panel._generate_button.isEnabled())
        panel._prompt_edit.setPlainText("a login form")
        self.assertTrue(panel._generate_button.isEnabled())

    def test_click_emits_signal_with_prompt_text(self) -> None:
        panel = AIAssistantPanel()
        received = []
        panel.generate_ui_requested.connect(received.append)
        panel._prompt_edit.setPlainText("a login form")
        panel._generate_button.click()
        self.assertEqual(received, ["a login form"])


class EventHandlersTab(unittest.TestCase):
    def test_no_selection_disables_button(self) -> None:
        panel = AIAssistantPanel()
        panel.set_selected_widget(None)
        self.assertFalse(panel._handler_button.isEnabled())
        self.assertIn("No widget selected", panel._selection_label.text())

    def test_selecting_widget_with_signals_populates_combo(self) -> None:
        document = DesignDocument()
        node = document.add_widget("QPushButton", x=0, y=0, width=100, height=30, object_name="btn1")
        panel = AIAssistantPanel()
        panel.set_selected_widget(node)
        self.assertTrue(panel._handler_button.isEnabled())
        self.assertGreater(panel._signal_combo.count(), 0)
        self.assertIn("clicked", [panel._signal_combo.itemText(i) for i in range(panel._signal_combo.count())])

    def test_widget_with_no_signals_disables_button(self) -> None:
        document = DesignDocument()
        node = document.add_widget("QFrame", x=0, y=0, width=100, height=30, object_name="frame1")
        panel = AIAssistantPanel()
        panel.set_selected_widget(node)
        self.assertFalse(panel._handler_button.isEnabled())

    def test_generate_handler_click_emits_node_id_and_signal(self) -> None:
        document = DesignDocument()
        node = document.add_widget("QPushButton", x=0, y=0, width=100, height=30, object_name="btn1")
        panel = AIAssistantPanel()
        panel.set_selected_widget(node)
        received = []
        panel.generate_handler_requested.connect(lambda nid, sig: received.append((nid, sig)))
        panel._handler_button.click()
        self.assertEqual(len(received), 1)
        self.assertEqual(received[0][0], node.node_id)


class ExplainCodeTab(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_aipanel_test_")
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)

    def test_file_selection_change_emits_signal(self) -> None:
        panel = AIAssistantPanel()
        files = [Path(self._tmp) / "main.py"]
        panel.set_explainable_files(files)
        received = []
        panel.file_selection_changed.connect(received.append)
        panel._file_combo.setCurrentIndex(1)
        self.assertEqual(received[-1], str(files[0]))

    def test_function_combo_repopulated(self) -> None:
        panel = AIAssistantPanel()
        panel.set_functions_for_current_file(["foo", "bar"])
        items = [panel._function_combo.itemText(i) for i in range(panel._function_combo.count())]
        self.assertEqual(items, ["Whole file", "foo", "bar"])

    def test_explain_file_button_emits_request(self) -> None:
        panel = AIAssistantPanel()
        target = Path(self._tmp) / "main.py"
        panel.set_explainable_files([target])
        panel._file_combo.setCurrentIndex(1)
        received = []
        panel.explain_requested.connect(lambda path, func: received.append((path, func)))
        panel._explain_file_button.click()
        self.assertEqual(received, [(str(target), None)])

    def test_explain_snippet_button_emits_text(self) -> None:
        panel = AIAssistantPanel()
        panel._snippet_edit.setPlainText("def f(): pass")
        received = []
        panel.explain_snippet_requested.connect(received.append)
        panel._explain_snippet_button.click()
        self.assertEqual(received, ["def f(): pass"])

    def test_show_explanation_sets_output_text(self) -> None:
        panel = AIAssistantPanel()
        panel.show_explanation("this function does X")
        self.assertEqual(panel._explain_output.toPlainText(), "this function does X")


class FixErrorsTab(unittest.TestCase):
    def test_diagnose_button_emits_signal(self) -> None:
        panel = AIAssistantPanel()
        received = []
        panel.error_assistance_requested.connect(lambda: received.append(True))
        panel._diagnose_button.click()
        self.assertEqual(received, [True])

    def test_show_error_diagnosis_sets_output_text(self) -> None:
        panel = AIAssistantPanel()
        panel.show_error_diagnosis("likely cause: ...")
        self.assertEqual(panel._errors_output.toPlainText(), "likely cause: ...")


class BusyState(unittest.TestCase):
    def test_busy_disables_all_action_buttons(self) -> None:
        document = DesignDocument()
        node = document.add_widget("QPushButton", x=0, y=0, width=100, height=30, object_name="btn1")
        panel = AIAssistantPanel()
        panel._prompt_edit.setPlainText("a form")
        panel.set_selected_widget(node)

        panel.set_busy(True)
        for button in panel._action_buttons:
            self.assertFalse(button.isEnabled())

        panel.set_busy(False)
        self.assertTrue(panel._generate_button.isEnabled())
        self.assertTrue(panel._handler_button.isEnabled())
        self.assertTrue(panel._explain_file_button.isEnabled())
        self.assertTrue(panel._explain_snippet_button.isEnabled())
        self.assertTrue(panel._diagnose_button.isEnabled())

    def test_busy_then_not_busy_respects_generate_button_disabled_state(self) -> None:
        panel = AIAssistantPanel()  # empty prompt -> generate button should stay disabled
        panel.set_busy(True)
        panel.set_busy(False)
        self.assertFalse(panel._generate_button.isEnabled())


if __name__ == "__main__":
    unittest.main()
