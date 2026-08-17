"""
Safely splicing generated code into an existing, possibly hand-edited
Python source file (FR-014's "existing user code shall not be
overwritten without confirmation" AC, against logic/<name>.py, which
codegen/service.py guarantees is write-once/user-owned per FR-019).

ast-based rather than text/regex matching, so it's robust to whatever
the user has done to the file since it was generated -- not just the
pristine generated template. Pure Python, no PySide6.
"""

from __future__ import annotations

import ast


class LogicPatchError(Exception):
    """Raised when a source file can't be safely auto-edited."""


def _parse(source: str) -> ast.Module:
    try:
        return ast.parse(source)
    except SyntaxError as exc:
        raise LogicPatchError(
            f"The file has a syntax error and can't be safely auto-edited: {exc}. "
            f"Fix it, then try again."
        ) from exc


def _find_class(tree: ast.Module, class_name: str) -> ast.ClassDef:
    matches = [n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name]
    if not matches:
        raise LogicPatchError(f"Could not find class '{class_name}' in the file.")
    if len(matches) > 1:
        raise LogicPatchError(
            f"Found more than one top-level class named '{class_name}'; refusing to guess which to edit."
        )
    return matches[0]


def _find_init(class_node: ast.ClassDef) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    for node in class_node.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "__init__":
            return node
    return None


def find_existing_method(source: str, class_name: str, method_name: str) -> tuple[int, int] | None:
    """Returns the 1-indexed inclusive (start_line, end_line) of an
    existing method named `method_name` in `class_name`'s body
    (including its decorators, if any), or None if no such method
    exists."""
    tree = _parse(source)
    class_node = _find_class(tree, class_name)
    for node in class_node.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == method_name:
            start = node.decorator_list[0].lineno if node.decorator_list else node.lineno
            return start, node.end_lineno
    return None


def insert_or_replace_method(
    source: str, class_name: str, method_source: str, replace_range: tuple[int, int] | None = None,
) -> str:
    """Inserts `method_source` (already indented for class-body use) at
    the end of `class_name`'s body, or replaces the exact
    `replace_range` (1-indexed inclusive, from find_existing_method) if
    given -- only the targeted lines are touched, nothing else in the
    file is reformatted."""
    tree = _parse(source)
    class_node = _find_class(tree, class_name)
    lines = source.splitlines()
    method_lines = method_source.rstrip("\n").splitlines()

    if replace_range is not None:
        start, end = replace_range
        new_lines = lines[:start - 1] + method_lines + lines[end:]
    else:
        if not class_node.body:
            raise LogicPatchError(f"Class '{class_name}' has an empty body; can't auto-insert.")
        insert_after = class_node.body[-1].end_lineno
        new_lines = lines[:insert_after] + [""] + method_lines + lines[insert_after:]

    return "\n".join(new_lines) + "\n"


def insert_signal_connection(source: str, class_name: str, connection_line: str) -> tuple[str, bool]:
    """
    Appends `connection_line` (a single bare statement, e.g.
    "self.button.clicked.connect(self.on_button_clicked)") as the last
    statement of __init__'s body, matching its existing indentation.

    Returns (new_source, changed). `changed` is False (source
    unchanged) if __init__ doesn't exist, or an equivalent connection
    is already present -- compared via ast.unparse()'s canonical form,
    not string containment, so whitespace/quote-style differences
    don't produce a harmless-but-ugly duplicate on repeated use.
    """
    tree = _parse(source)
    class_node = _find_class(tree, class_name)
    init_node = _find_init(class_node)
    if init_node is None or not init_node.body:
        return source, False

    try:
        proposed_tree = ast.parse(connection_line)
    except SyntaxError as exc:
        raise LogicPatchError(f"Generated connection line is not valid Python: {exc}") from exc
    if len(proposed_tree.body) != 1:
        raise LogicPatchError("Generated connection line must be a single statement.")
    proposed_unparsed = ast.unparse(proposed_tree.body[0])

    for stmt in init_node.body:
        if ast.unparse(stmt) == proposed_unparsed:
            return source, False

    last_stmt = init_node.body[-1]
    indent = " " * last_stmt.col_offset
    lines = source.splitlines()
    insert_after = last_stmt.end_lineno
    new_lines = lines[:insert_after] + [f"{indent}{connection_line}"] + lines[insert_after:]
    return "\n".join(new_lines) + "\n", True


def get_top_level_block_source(source: str, name: str) -> str:
    """Extracts the exact source text of a top-level def/class named
    `name` (FR-015's function picker, and reused wherever a caller
    needs to slice out just one block instead of a whole file)."""
    tree = _parse(source)
    lines = source.splitlines()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == name:
            start = node.decorator_list[0].lineno if node.decorator_list else node.lineno
            return "\n".join(lines[start - 1:node.end_lineno])
    raise LogicPatchError(f"No top-level function or class named '{name}' found.")


def list_top_level_defs(source: str) -> list[str]:
    """FR-015: names of top-level functions/classes, for the Explain
    Code function picker."""
    tree = _parse(source)
    return [
        node.name for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
