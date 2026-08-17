"""
Tests for ai/logic_patcher.py (FR-014): ast-based splicing of
generated code into an existing, possibly hand-edited Python source
file. Pure Python -- run directly: python tests/test_logic_patcher.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.ai.logic_patcher import (
    LogicPatchError, find_existing_method, get_top_level_block_source,
    insert_or_replace_method, insert_signal_connection, list_top_level_defs,
)

SAMPLE_SOURCE = '''\
from __future__ import annotations

from PySide6.QtWidgets import QWidget


class LoginForm(QWidget):
    """Docstring."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setup_ui(self)

    def on_submit_clicked(self):
        print("submit")
'''


class FindExistingMethod(unittest.TestCase):
    def test_finds_existing_method(self) -> None:
        result = find_existing_method(SAMPLE_SOURCE, "LoginForm", "on_submit_clicked")
        self.assertIsNotNone(result)
        start, end = result
        lines = SAMPLE_SOURCE.splitlines()
        self.assertIn("def on_submit_clicked", lines[start - 1])

    def test_returns_none_for_missing_method(self) -> None:
        result = find_existing_method(SAMPLE_SOURCE, "LoginForm", "on_cancel_clicked")
        self.assertIsNone(result)

    def test_decorated_method_range_includes_decorator(self) -> None:
        source = SAMPLE_SOURCE.replace(
            "    def on_submit_clicked(self):",
            "    @staticmethod\n    def on_submit_clicked(self):",
        )
        start, end = find_existing_method(source, "LoginForm", "on_submit_clicked")
        lines = source.splitlines()
        self.assertIn("@staticmethod", lines[start - 1])

    def test_async_def_matched(self) -> None:
        source = SAMPLE_SOURCE.replace(
            "    def on_submit_clicked(self):",
            "    async def on_submit_clicked(self):",
        )
        self.assertIsNotNone(find_existing_method(source, "LoginForm", "on_submit_clicked"))

    def test_ambiguous_duplicate_class_raises(self) -> None:
        source = SAMPLE_SOURCE + "\n\nclass LoginForm:\n    pass\n"
        with self.assertRaises(LogicPatchError):
            find_existing_method(source, "LoginForm", "on_submit_clicked")

    def test_missing_class_raises(self) -> None:
        with self.assertRaises(LogicPatchError):
            find_existing_method(SAMPLE_SOURCE, "NoSuchClass", "on_submit_clicked")

    def test_syntax_error_input_raises(self) -> None:
        with self.assertRaises(LogicPatchError):
            find_existing_method("def broken(:\n    pass", "LoginForm", "x")

    def test_nested_class_with_same_name_not_matched(self) -> None:
        source = (
            "class Outer:\n"
            "    class LoginForm:\n"
            "        def on_submit_clicked(self): pass\n"
        )
        with self.assertRaises(LogicPatchError):
            find_existing_method(source, "LoginForm", "on_submit_clicked")


class InsertOrReplaceMethod(unittest.TestCase):
    def test_insert_appends_at_end_of_class_body(self) -> None:
        method = "    def on_cancel_clicked(self):\n        print('cancel')"
        new_source = insert_or_replace_method(SAMPLE_SOURCE, "LoginForm", method)
        compile(new_source, "<test>", "exec")
        self.assertIn("def on_cancel_clicked", new_source)
        self.assertIn("def on_submit_clicked", new_source)  # untouched

    def test_replace_range_swaps_only_that_method(self) -> None:
        replace_range = find_existing_method(SAMPLE_SOURCE, "LoginForm", "on_submit_clicked")
        new_method = "    def on_submit_clicked(self):\n        print('replaced')"
        new_source = insert_or_replace_method(SAMPLE_SOURCE, "LoginForm", new_method, replace_range)
        compile(new_source, "<test>", "exec")
        self.assertIn("print('replaced')", new_source)
        self.assertNotIn('print("submit")', new_source)
        # untouched preamble (imports, docstring, __init__) survives byte-for-byte
        self.assertTrue(new_source.startswith(SAMPLE_SOURCE.split("def on_submit_clicked")[0]))

    def test_crlf_input_normalizes_to_lf_output(self) -> None:
        crlf_source = SAMPLE_SOURCE.replace("\n", "\r\n")
        method = "    def on_cancel_clicked(self):\n        pass"
        new_source = insert_or_replace_method(crlf_source, "LoginForm", method)
        self.assertNotIn("\r\n", new_source)
        compile(new_source, "<test>", "exec")


class InsertSignalConnection(unittest.TestCase):
    def test_appends_with_matching_indentation(self) -> None:
        line = "self.submitButton.clicked.connect(self.on_submit_clicked)"
        new_source, changed = insert_signal_connection(SAMPLE_SOURCE, "LoginForm", line)
        self.assertTrue(changed)
        self.assertIn(f"        {line}", new_source)
        compile(new_source, "<test>", "exec")

    def test_duplicate_connection_not_added_twice(self) -> None:
        line = "self.submitButton.clicked.connect(self.on_submit_clicked)"
        once, _ = insert_signal_connection(SAMPLE_SOURCE, "LoginForm", line)
        twice, changed = insert_signal_connection(once, "LoginForm", line)
        self.assertFalse(changed)
        self.assertEqual(once, twice)

    def test_equivalent_connection_with_different_formatting_detected_as_duplicate(self) -> None:
        line = "self.submitButton.clicked.connect(self.on_submit_clicked)"
        once, _ = insert_signal_connection(SAMPLE_SOURCE, "LoginForm", line)
        differently_quoted = "self.submitButton.clicked.connect(  self.on_submit_clicked )"
        _, changed = insert_signal_connection(once, "LoginForm", differently_quoted)
        self.assertFalse(changed)

    def test_no_init_returns_unchanged(self) -> None:
        source = "class Bare:\n    pass\n"
        new_source, changed = insert_signal_connection(source, "Bare", "self.x.connect(self.y)")
        self.assertFalse(changed)
        self.assertEqual(source, new_source)


class TopLevelBlocks(unittest.TestCase):
    def test_get_top_level_block_source_function(self) -> None:
        source = "def foo():\n    return 1\n\n\ndef bar():\n    return 2\n"
        block = get_top_level_block_source(source, "bar")
        self.assertIn("def bar():", block)
        self.assertNotIn("def foo", block)

    def test_get_top_level_block_source_missing_raises(self) -> None:
        with self.assertRaises(LogicPatchError):
            get_top_level_block_source("def foo(): pass", "missing")

    def test_list_top_level_defs(self) -> None:
        names = list_top_level_defs(SAMPLE_SOURCE)
        self.assertIn("LoginForm", names)


if __name__ == "__main__":
    unittest.main()
