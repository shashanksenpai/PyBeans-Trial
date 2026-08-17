"""
Tests for ai/assistant.py (FR-013..016): prompt building + response
parsing, pure Python, no PySide6, no network -- run directly:
python tests/test_ai_assistant.py
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.ai.assistant import (
    AssistantError, apply_generated_widgets, build_error_assistance_messages,
    build_event_handler_messages, build_explain_messages, build_ui_generation_messages,
    extract_handler_method, handler_method_name, parse_generated_widgets,
)
from pybeans.design.model import DesignDocument


class BuildUiGenerationMessages(unittest.TestCase):
    def test_contains_prompt_and_known_type_ids(self) -> None:
        messages = build_ui_generation_messages("a login form")
        self.assertEqual(messages[-1].content, "a login form")
        system = messages[0].content
        self.assertIn("QPushButton", system)
        self.assertIn("QLabel", system)
        self.assertIn("x/y", system)  # explicit instruction not to include positions


class ParseGeneratedWidgets(unittest.TestCase):
    def test_valid_nested_json(self) -> None:
        response = """
        {"layout_mode": "vertical", "widgets": [
            {"widget_type": "QLabel", "object_name": "titleLabel",
             "properties": {"text": "Hello"}, "width": 120, "height": 24},
            {"widget_type": "QGroupBox", "object_name": "box1", "children": [
                {"widget_type": "QPushButton", "object_name": "okButton",
                 "properties": {"text": "OK"}}
            ]}
        ]}
        """
        batch = parse_generated_widgets(response)
        self.assertEqual(batch.warnings, [])
        self.assertEqual(len(batch.nodes), 2)
        self.assertEqual(batch.nodes[0]["widget_type"], "QLabel")
        self.assertEqual(batch.nodes[0]["properties"]["text"], "Hello")
        self.assertEqual(batch.nodes[1]["widget_type"], "QGroupBox")
        self.assertEqual(len(batch.nodes[1]["children"]), 1)
        self.assertEqual(batch.nodes[1]["children"][0]["widget_type"], "QPushButton")

    def test_strips_markdown_fences(self) -> None:
        response = '```json\n{"widgets": [{"widget_type": "QLabel"}]}\n```'
        batch = parse_generated_widgets(response)
        self.assertEqual(len(batch.nodes), 1)

    def test_unknown_widget_type_skipped_with_warning(self) -> None:
        response = '{"widgets": [{"widget_type": "QFrobnicator"}, {"widget_type": "QLabel"}]}'
        batch = parse_generated_widgets(response)
        self.assertEqual(len(batch.nodes), 1)
        self.assertEqual(len(batch.warnings), 1)
        self.assertIn("QFrobnicator", batch.warnings[0])

    def test_near_miss_type_name_resolved(self) -> None:
        response = '{"widgets": [{"widget_type": "PushButton"}]}'
        batch = parse_generated_widgets(response)
        self.assertEqual(len(batch.nodes), 1)
        self.assertEqual(batch.nodes[0]["widget_type"], "QPushButton")

    def test_missing_size_falls_back_to_spec_default(self) -> None:
        response = '{"widgets": [{"widget_type": "QPushButton"}]}'
        batch = parse_generated_widgets(response)
        self.assertEqual(batch.nodes[0]["width"], 100)
        self.assertEqual(batch.nodes[0]["height"], 30)

    def test_invalid_size_falls_back_to_spec_default(self) -> None:
        response = '{"widgets": [{"widget_type": "QPushButton", "width": "not-a-number", "height": -5}]}'
        batch = parse_generated_widgets(response)
        self.assertEqual(batch.nodes[0]["width"], 100)
        self.assertEqual(batch.nodes[0]["height"], 30)

    def test_bool_property_coerced_from_string(self) -> None:
        response = '{"widgets": [{"widget_type": "QPushButton", "properties": {"enabled": "false"}}]}'
        batch = parse_generated_widgets(response)
        self.assertEqual(batch.nodes[0]["properties"]["enabled"], False)

    def test_choice_property_out_of_range_falls_back_to_default(self) -> None:
        response = '{"widgets": [{"widget_type": "QLabel", "properties": {"alignment": "diagonal"}}]}'
        batch = parse_generated_widgets(response)
        self.assertEqual(batch.nodes[0]["properties"]["alignment"], "left")

    def test_non_json_response_raises_assistant_error(self) -> None:
        with self.assertRaises(AssistantError):
            parse_generated_widgets("not json at all")

    def test_wrong_shape_raises_assistant_error(self) -> None:
        with self.assertRaises(AssistantError):
            parse_generated_widgets('{"foo": "bar"}')

    def test_non_object_widget_entry_skipped(self) -> None:
        response = '{"widgets": ["just a string", {"widget_type": "QLabel"}]}'
        batch = parse_generated_widgets(response)
        self.assertEqual(len(batch.nodes), 1)
        self.assertEqual(len(batch.warnings), 1)

    def test_deep_nesting_beyond_max_depth_is_truncated_not_crashed(self) -> None:
        node = {"widget_type": "QGroupBox", "children": []}
        cursor = node
        for _ in range(20):
            child = {"widget_type": "QGroupBox", "children": []}
            cursor["children"].append(child)
            cursor = child
        import json
        response = json.dumps({"widgets": [node]})
        batch = parse_generated_widgets(response)  # must not raise / stack overflow
        self.assertEqual(len(batch.nodes), 1)


class ApplyGeneratedWidgets(unittest.TestCase):
    def test_materializes_tree_and_positions_below_existing(self) -> None:
        document = DesignDocument(form_width=400, form_height=300)
        existing = document.add_widget("QLabel", x=10, y=10, width=100, height=24, object_name="existing")

        response = '{"widgets": [{"widget_type": "QPushButton", "object_name": "newButton"}]}'
        batch = parse_generated_widgets(response)
        created = apply_generated_widgets(document, "root", batch)

        self.assertEqual(len(created), 1)
        self.assertEqual(created[0].object_name, "newButton")
        self.assertGreater(created[0].y, existing.y + existing.height)  # placed below, not overlapping
        self.assertEqual(existing.x, 10)
        self.assertEqual(existing.y, 10)  # untouched

    def test_object_name_collision_resolved_via_ensure_unique(self) -> None:
        document = DesignDocument(form_width=400, form_height=300)
        document.add_widget("QLabel", x=0, y=0, width=100, height=24, object_name="dup")

        response = '{"widgets": [{"widget_type": "QLabel", "object_name": "dup"}]}'
        batch = parse_generated_widgets(response)
        created = apply_generated_widgets(document, "root", batch)

        self.assertNotEqual(created[0].object_name, "dup")
        self.assertEqual(len(document.object_names()), 2)  # no silent collision


class EventHandlerMessages(unittest.TestCase):
    def test_handler_method_name_deterministic(self) -> None:
        self.assertEqual(handler_method_name("submitButton", "clicked"), "on_submitButton_clicked")

    def test_build_messages_reference_widget_and_signal(self) -> None:
        messages = build_event_handler_messages("QPushButton", "submitButton", "clicked", "class Foo: pass")
        combined = messages[0].content + messages[1].content
        self.assertIn("submitButton", combined)
        self.assertIn("clicked", combined)
        self.assertIn("on_submitButton_clicked", combined)


class ExtractHandlerMethod(unittest.TestCase):
    def test_well_formed_response(self) -> None:
        response = "def on_button_clicked(self):\n    print('clicked')\n"
        result = extract_handler_method(response, "on_button_clicked")
        self.assertIn("    def on_button_clicked(self):", result)
        self.assertIn("        print('clicked')", result)

    def test_strips_markdown_fences(self) -> None:
        response = "```python\ndef on_button_clicked(self):\n    pass\n```"
        result = extract_handler_method(response, "on_button_clicked")
        self.assertIn("def on_button_clicked(self):", result)

    def test_wrong_name_raises(self) -> None:
        response = "def on_other_clicked(self):\n    pass\n"
        with self.assertRaises(AssistantError):
            extract_handler_method(response, "on_button_clicked")

    def test_two_functions_raises(self) -> None:
        response = "def on_button_clicked(self):\n    pass\n\ndef helper():\n    pass\n"
        with self.assertRaises(AssistantError):
            extract_handler_method(response, "on_button_clicked")

    def test_syntax_error_raises(self) -> None:
        with self.assertRaises(AssistantError):
            extract_handler_method("def on_button_clicked(self:\n    pass", "on_button_clicked")


class ExplainAndErrorMessages(unittest.TestCase):
    def test_build_explain_messages_includes_code_and_label(self) -> None:
        messages = build_explain_messages("def f(): pass", "main.py")
        self.assertIn("def f(): pass", messages[-1].content)
        self.assertIn("main.py", messages[-1].content)

    def test_build_error_assistance_messages_includes_output(self) -> None:
        messages = build_error_assistance_messages("Traceback...\nValueError: bad")
        self.assertIn("ValueError: bad", messages[-1].content)
        self.assertIn("noisy", messages[0].content.lower())


if __name__ == "__main__":
    unittest.main()
