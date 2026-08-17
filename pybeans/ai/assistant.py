"""
AI Assistant task logic (FR-013, FR-014, FR-015, FR-016).

Prompt-building + response-parsing for all four features, calling
through AIProvider (see provider.py's own docstring) rather than any
vendor SDK directly. Framework-agnostic -- no PySide6, no network I/O
of its own -- so it's testable the same way as pybeans/design/* and
pybeans/codegen/*: feed in strings, assert on parsed structures out.

FR-013's generated widgets never carry x/y coordinates -- an LLM given
an optional position field reliably fills in plausible-looking-but-
wrong pixel values. Positioning is instead computed by
design/layout_engine.py's existing arrangement math via
stack_below_existing(), which places a new batch below whatever's
already in the target container without moving or rearranging any
pre-existing widget.
"""

from __future__ import annotations

import ast
import json
import re
import textwrap
from dataclasses import dataclass, field
from typing import Any

from .provider import AIMessage
from ..design.layout_engine import SUPPORTED_MODES, apply_layout, stack_below_existing
from ..design.model import DesignDocument, WidgetNode
from ..design.widget_registry import WIDGET_REGISTRY, PropertySpec, get_spec

_MAX_NESTING_DEPTH = 8
_FENCE_RE = re.compile(r"^```[a-zA-Z0-9_+-]*\n(.*?)\n?```$", re.DOTALL)


class AssistantError(Exception):
    """Raised when an AI response can't be turned into a usable result."""


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    match = _FENCE_RE.match(text)
    return match.group(1) if match else text


# --------------------------------------------------------------------
# FR-013: Generate GUI from Natural Language
# --------------------------------------------------------------------

def _describe_widget_registry() -> str:
    lines = []
    for type_id, spec in sorted(WIDGET_REGISTRY.items()):
        prop_bits = ", ".join(
            f"{p.name}:{p.kind}" + (f"[{'/'.join(p.choices)}]" if p.kind == "choice" else "")
            for p in spec.property_specs
        )
        note = " (container)" if spec.is_container else ""
        lines.append(f"- {type_id}{note}: {{{prop_bits}}}")
    return "\n".join(lines)


def build_ui_generation_messages(prompt: str) -> list[AIMessage]:
    system = (
        "You are a UI-generation assistant for PyBeans, a PySide6 GUI "
        "builder (FR-013). Given a natural-language description, respond "
        "with ONLY a JSON object (no markdown fences, no explanation) "
        "describing the widgets to create, in this exact shape:\n\n"
        '{"layout_mode": "vertical", "widgets": [{"widget_type": "QLabel", '
        '"object_name": "titleLabel", "properties": {"text": "Hello"}, '
        '"width": 100, "height": 24, "layout_mode": "vertical", "children": []}]}\n\n'
        "Rules:\n"
        "- widget_type must be one of the exact type ids listed below.\n"
        "- Never include x/y coordinates -- positions are computed "
        "automatically; including them is an error.\n"
        '- "children" is only meaningful when widget_type is a '
        "container; leave it as [] otherwise.\n"
        '- "layout_mode" (top-level and per-container) is one of '
        f"{list(SUPPORTED_MODES)}; omit or use \"vertical\" if unsure.\n"
        "- Only set properties that are listed for that widget type "
        "below; omit anything you're not confident about.\n\n"
        f"Available widget types:\n{_describe_widget_registry()}"
    )
    return [AIMessage(role="system", content=system), AIMessage(role="user", content=prompt)]


def _resolve_widget_type(name: str) -> str | None:
    if name in WIDGET_REGISTRY:
        return name
    if not name.startswith("Q"):
        candidate = f"Q{name}"
        if candidate in WIDGET_REGISTRY:
            return candidate
    lowered = name.lower()
    for type_id, spec in WIDGET_REGISTRY.items():
        if type_id.lower() == lowered or spec.display_name.lower() == lowered:
            return type_id
    return None


def _coerce_property(spec: PropertySpec, value: Any) -> Any:
    if spec.kind == "bool":
        if isinstance(value, bool):
            return value
        if isinstance(value, (int, float)):
            return bool(value)
        if isinstance(value, str):
            return value.strip().lower() in ("true", "1", "yes", "on")
        return spec.default
    if spec.kind == "int":
        try:
            return int(value)
        except (TypeError, ValueError):
            return spec.default
    if spec.kind == "choice":
        return value if isinstance(value, str) and value in spec.choices else spec.default
    return value if isinstance(value, str) else spec.default


def _coerce_positive_number(value: Any, default: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return float(default)
    return number if number > 0 else float(default)


def _build_node(raw: Any, depth: int, warnings: list[str]) -> dict | None:
    if not isinstance(raw, dict):
        warnings.append(f"Skipped a non-object widget entry: {raw!r}")
        return None
    raw_type = raw.get("widget_type")
    if not isinstance(raw_type, str):
        warnings.append("Skipped a widget entry with no widget_type.")
        return None
    type_id = _resolve_widget_type(raw_type)
    if type_id is None:
        warnings.append(f"Skipped unknown widget type '{raw_type}'.")
        return None
    spec = get_spec(type_id)

    object_name = raw.get("object_name")
    if not isinstance(object_name, str) or not object_name.strip():
        object_name = None
    else:
        object_name = object_name.strip()

    properties = dict(spec.default_properties())
    raw_props = raw.get("properties")
    if isinstance(raw_props, dict):
        for prop_spec in spec.property_specs:
            if prop_spec.name in raw_props:
                properties[prop_spec.name] = _coerce_property(prop_spec, raw_props[prop_spec.name])

    default_w, default_h = spec.default_size
    width = _coerce_positive_number(raw.get("width"), default_w)
    height = _coerce_positive_number(raw.get("height"), default_h)

    node: dict = {
        "widget_type": type_id, "object_name": object_name, "properties": properties,
        "width": width, "height": height, "layout_mode": None, "children": [],
    }

    if spec.is_container:
        layout_mode = raw.get("layout_mode")
        if layout_mode in SUPPORTED_MODES:
            node["layout_mode"] = layout_mode
        raw_children = raw.get("children")
        if isinstance(raw_children, list):
            if depth >= _MAX_NESTING_DEPTH:
                warnings.append("Skipped deeply nested children (max depth reached).")
            else:
                for child_raw in raw_children:
                    child_node = _build_node(child_raw, depth + 1, warnings)
                    if child_node is not None:
                        node["children"].append(child_node)

    return node


@dataclass
class GeneratedWidgetBatch:
    nodes: list[dict]
    warnings: list[str] = field(default_factory=list)
    layout_mode: str = "vertical"


def parse_generated_widgets(response_text: str) -> GeneratedWidgetBatch:
    """FR-013: parses/validates an AI response into a tree of plain
    dicts ready for apply_generated_widgets(). Invalid individual
    widget entries are skipped with a warning, not a hard failure --
    only a fundamentally unparseable response raises AssistantError."""
    stripped = _strip_code_fences(response_text)
    try:
        payload = json.loads(stripped)
    except json.JSONDecodeError as exc:
        raise AssistantError(f"AI response was not valid JSON: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("widgets"), list):
        raise AssistantError('AI response JSON did not match the expected {"widgets": [...]} shape.')

    layout_mode = payload.get("layout_mode")
    if layout_mode not in SUPPORTED_MODES:
        layout_mode = "vertical"

    warnings: list[str] = []
    nodes = []
    for raw in payload["widgets"]:
        node = _build_node(raw, depth=0, warnings=warnings)
        if node is not None:
            nodes.append(node)

    return GeneratedWidgetBatch(nodes=nodes, warnings=warnings, layout_mode=layout_mode)


def apply_generated_widgets(
    document: DesignDocument, parent_id: str, batch: GeneratedWidgetBatch,
) -> list[WidgetNode]:
    """
    Materializes a GeneratedWidgetBatch into real WidgetNodes under
    `parent_id`, then positions the new top-level batch via
    stack_below_existing (never touching pre-existing siblings) and
    any nested containers' own children via a plain apply_layout (safe
    since a freshly-created container starts with no pre-existing
    content to protect).
    """
    parent = document.find(parent_id)
    created = [_materialize(document, parent_id, node) for node in batch.nodes]

    stack_below_existing(parent, created, mode=batch.layout_mode)
    for node, created_node in zip(batch.nodes, created):
        _position_subtree(node, created_node)

    return created


def _materialize(document: DesignDocument, parent_id: str, node: dict) -> WidgetNode:
    object_name = document.ensure_unique_object_name(node["object_name"], node["widget_type"])
    created = document.add_widget(
        node["widget_type"], x=0, y=0, width=node["width"], height=node["height"],
        parent_id=parent_id, object_name=object_name, properties=node["properties"],
    )
    for child in node["children"]:
        _materialize(document, created.node_id, child)
    return created


def _position_subtree(node: dict, created_node: WidgetNode) -> None:
    if node["children"] and node["layout_mode"] in SUPPORTED_MODES:
        created_node.layout_mode = node["layout_mode"]
        apply_layout(created_node)
    for child_node, child_created in zip(node["children"], created_node.children):
        _position_subtree(child_node, child_created)


# --------------------------------------------------------------------
# FR-014: Generate Event Handler Code
# --------------------------------------------------------------------

def handler_method_name(object_name: str, signal_name: str) -> str:
    return f"on_{object_name}_{signal_name}"


def build_event_handler_messages(
    widget_type: str, object_name: str, signal_name: str, existing_logic_source: str,
) -> list[AIMessage]:
    method_name = handler_method_name(object_name, signal_name)
    system = (
        "You are a Python/PySide6 assistant writing a single event "
        "handler method for a generated GUI application (FR-014).\n\n"
        f"Respond with ONLY the method definition -- exactly one "
        f"`def {method_name}(self, ...):` method (correct parameters "
        f"for the signal's payload if it has one), fully implemented "
        f"with sensible default behavior for a {widget_type}'s "
        f"'{signal_name}' signal. No surrounding class, no imports, no "
        "markdown fences, no explanation -- just the raw method source."
    )
    user = (
        f"Widget: self.{object_name} ({widget_type})\n"
        f"Signal to handle: {signal_name}\n\n"
        f"Existing file, for context and style only (do not repeat it back):\n"
        f"```python\n{existing_logic_source}\n```"
    )
    return [AIMessage(role="system", content=system), AIMessage(role="user", content=user)]


def extract_handler_method(response_text: str, expected_name: str) -> str:
    """Validates the AI response is exactly one function named
    `expected_name` and returns its source re-indented for insertion
    into a class body (4 spaces)."""
    source = _strip_code_fences(response_text).strip()
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise AssistantError(f"AI response was not valid Python: {exc}") from exc

    functions = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    if len(functions) != 1:
        raise AssistantError(
            f"Expected exactly one method definition in the AI response, found {len(functions)}."
        )
    func = functions[0]
    if func.name != expected_name:
        raise AssistantError(f"AI response defined '{func.name}', expected '{expected_name}'.")

    lines = source.splitlines()
    start = (func.decorator_list[0].lineno if func.decorator_list else func.lineno) - 1
    end = func.end_lineno
    dedented = textwrap.dedent("\n".join(lines[start:end]))
    return textwrap.indent(dedented, "    ")


# --------------------------------------------------------------------
# FR-015: Explain Generated Code
# --------------------------------------------------------------------

def build_explain_messages(code_text: str, context_label: str) -> list[AIMessage]:
    system = (
        "You are a Python/PySide6 assistant helping a user understand "
        "generated code (FR-015). Explain what the given code does in "
        "clear, plain language a non-expert could follow. Do not modify "
        "or rewrite the code -- only explain it."
    )
    user = f"Explain the following code ({context_label}):\n\n```python\n{code_text}\n```"
    return [AIMessage(role="system", content=system), AIMessage(role="user", content=user)]


# --------------------------------------------------------------------
# FR-016: AI Error Assistance
# --------------------------------------------------------------------

def build_error_assistance_messages(recent_output: str) -> list[AIMessage]:
    system = (
        "You are a Python/PySide6 debugging assistant (FR-016). The user "
        "will give you recent output from their application, which may "
        "be noisy (interleaved log lines, not necessarily a clean "
        "isolated traceback). Locate any Python error/traceback within "
        "it. If you find one: identify the likely cause(s) and suggest a "
        "specific correction. If you find no error in the given text, "
        "say so plainly instead of inventing one. The user will decide "
        "whether to apply any suggested fix -- do not claim to have "
        "applied one yourself."
    )
    user = f"Recent application output:\n\n```\n{recent_output}\n```"
    return [AIMessage(role="system", content=system), AIMessage(role="user", content=user)]
