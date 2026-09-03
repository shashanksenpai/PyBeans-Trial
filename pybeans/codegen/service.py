"""
Code-generation orchestration (FR-017, FR-018, FR-019): resolves file
names from the design document, writes the always-regenerated UI
module, and writes the logic module + main.py ONLY the first time --
this "create once, never overwrite" rule is FR-019's "preserve
user-written logic" requirement in practice.
"""

from __future__ import annotations

import logging
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from ..core.pages import PageEntry
from ..core.project import Project
from ..database.models import TableSchema
from ..design.model import DesignDocument
from . import crud_generator as crud_gen
from . import python_generator as gen
from .python_generator import CodeGenError, to_snake_case

logger = logging.getLogger("pybeans.codegen.service")

__all__ = [
    "CodeGenError", "CodeGenResult", "generate_project_source",
    "CrudCodeGenResult", "generate_table_source",
    "MultipageCodeGenResult", "generate_multipage_project_source", "resolve_page_class_names",
]


@dataclass
class CodeGenResult:
    ui_file: Path
    logic_file: Path
    main_file: Path
    logic_file_created: bool
    main_file_created: bool
    warnings: list[str] = field(default_factory=list)


def generate_project_source(project: Project, document: DesignDocument) -> CodeGenResult:
    """
    FR-017/FR-018/FR-019: (re)generate `<project>/ui/ui_<name>.py`
    (always overwritten) and, only the first time, `<project>/logic/
    <name>.py` and `<project>/main.py` (left untouched on every later
    call, however the design has changed since).
    """
    generated = gen.generate_ui_module(document)
    snake = to_snake_case(generated.class_name)
    ui_class_name = f"Ui_{generated.class_name}"
    ui_module_name = f"ui_{snake}"

    ui_dir = project.root_path / "ui"
    logic_dir = project.root_path / "logic"
    ui_file = ui_dir / f"{ui_module_name}.py"
    logic_file = logic_dir / f"{snake}.py"
    main_file = project.root_path / "main.py"

    _atomic_write(ui_file, generated.source)
    logger.info("Generated UI module '%s'", ui_file)

    logic_file_created = _write_once(
        logic_file,
        gen.generate_logic_module(generated.class_name, ui_module_name, ui_class_name),
    )
    main_file_created = _write_once(
        main_file, gen.generate_main_module(generated.class_name, snake)
    )
    _write_once(ui_dir / "__init__.py", "")
    _write_once(logic_dir / "__init__.py", "")

    if logic_file_created:
        logger.info("Created logic module '%s'", logic_file)
    else:
        logger.info("Logic module '%s' already exists -- left untouched", logic_file)

    for warning in generated.warnings:
        logger.warning(warning)

    return CodeGenResult(
        ui_file=ui_file,
        logic_file=logic_file,
        main_file=main_file,
        logic_file_created=logic_file_created,
        main_file_created=main_file_created,
        warnings=generated.warnings,
    )


@dataclass
class MultipageCodeGenResult:
    main_file: Path
    registry_file: Path
    main_file_created: bool
    page_results: dict[str, CodeGenResult] = field(default_factory=dict)  # page_id -> its own CodeGenResult
    warnings: list[str] = field(default_factory=list)


def resolve_page_class_names(pages: dict[str, PageEntry]) -> dict[str, str]:
    """
    The exact page_id -> class_name assignment
    generate_multipage_project_source() uses, exposed standalone so a
    caller that needs to know which logic/<name>.py file a page maps to
    WITHOUT regenerating code (e.g. MainWindow.action_generate_event_handler,
    FR-014's AI-assisted handler wiring, which must patch the SAME file
    a real generation would have written) can compute the identical
    mapping. Deterministic given `pages` in the same order it's always
    iterated in (dict insertion order, preserved through the JSON round
    trip core/pages.py's storage already relies on).
    """
    used_class_names: set[str] = set()
    resolved: dict[str, str] = {}
    for page_id, page in pages.items():
        class_name = page.codegen_identity_override or gen.derive_page_class_name(page.name, used_class_names)
        used_class_names.add(class_name)
        resolved[page_id] = class_name
    return resolved


def generate_multipage_project_source(
    project: Project, pages: dict[str, PageEntry], start_page_id: str,
) -> MultipageCodeGenResult:
    """
    Phase 8 multi-page scope extension: generate_project_source() looped
    over every page instead of one document, plus the two files that
    make multiple pages work as one runnable app --
    `<project>/ui/page_registry.py` (always regenerated, like each
    page's own ui_<name>.py) and `<project>/main.py`'s QStackedWidget
    host (write-once, like the single-page main.py -- used for every
    project going forward, including single-page ones, specifically so
    it never needs touching again the first time a project grows past
    one page).

    Each page's class name comes from resolve_page_class_names() --
    PageEntry.codegen_identity_override if migrate_project_data()
    (core/pages.py) set one -- preserving a pre-Phase-8 project's
    existing logic/<name>.py identity -- else
    gen.derive_page_class_name(page.name, ...), deduplicated across
    every page in this same call so two same-named pages still land in
    distinct files.
    """
    class_names = resolve_page_class_names(pages)
    page_name_lookup = {page_id: page.name for page_id, page in pages.items()}
    registry_entries: list[tuple[str, str, str]] = []  # (page_name, class_name, snake_module_name)
    page_results: dict[str, CodeGenResult] = {}
    warnings: list[str] = []

    for page_id, page in pages.items():
        document = DesignDocument.from_dict(page.design) if page.design else DesignDocument()
        class_name = class_names[page_id]

        generated = gen.generate_ui_module(document, class_name_override=class_name, page_name_lookup=page_name_lookup)
        snake = to_snake_case(class_name)
        ui_class_name = f"Ui_{class_name}"
        ui_module_name = f"ui_{snake}"

        ui_file = project.root_path / "ui" / f"{ui_module_name}.py"
        logic_file = project.root_path / "logic" / f"{snake}.py"

        _atomic_write(ui_file, generated.source)
        logic_file_created = _write_once(
            logic_file, gen.generate_logic_module(class_name, ui_module_name, ui_class_name),
        )
        registry_entries.append((page.name, class_name, snake))
        page_results[page_id] = CodeGenResult(
            ui_file=ui_file, logic_file=logic_file, main_file=project.root_path / "main.py",
            logic_file_created=logic_file_created, main_file_created=False, warnings=generated.warnings,
        )
        warnings.extend(generated.warnings)

    _write_once(project.root_path / "ui" / "__init__.py", "")
    _write_once(project.root_path / "logic" / "__init__.py", "")

    registry_file = project.root_path / "ui" / "page_registry.py"
    start_page_name = pages[start_page_id].name
    _atomic_write(registry_file, gen.generate_page_registry_module(registry_entries, start_page_name))

    main_file = project.root_path / "main.py"
    main_file_created = _write_once(main_file, gen.generate_multipage_main_module())

    for warning in warnings:
        logger.warning(warning)

    return MultipageCodeGenResult(
        main_file=main_file, registry_file=registry_file, main_file_created=main_file_created,
        page_results=page_results, warnings=warnings,
    )


@dataclass
class CrudCodeGenResult:
    module_file: Path
    created: bool
    warnings: list[str] = field(default_factory=list)


def generate_table_source(project: Project, db_path: Path, table: TableSchema) -> CrudCodeGenResult:
    """
    FR-023: writes <project>/data/<table.name>.py, once (like logic/
    <name>.py -- "Users shall be permitted to modify generated code" is
    the same guarantee FR-019 already gives hand-edited logic files, so
    a regenerated table's CRUD functions must never clobber hand-added
    validation). Deliberately a separate directory from <project>/
    database/, which holds only the binary .db file(s) (PROJECT_SUBDIRS'
    comment already commits that directory to that one purpose).
    """
    generated = crud_gen.generate_crud_module(table, db_filename=db_path.name)
    data_dir = project.root_path / "data"
    module_file = data_dir / f"{table.name}.py"
    created = _write_once(module_file, generated.source)
    _write_once(data_dir / "__init__.py", "")
    return CrudCodeGenResult(module_file=module_file, created=created)


def _write_once(path: Path, content: str) -> bool:
    """Returns True if `path` was just created, False if it already existed."""
    if path.exists():
        return False
    _atomic_write(path, content)
    return True


def _atomic_write(path: Path, content: str) -> None:
    """Same temp-file + Path.replace() pattern as core/project.py (NFR-007)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}_", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with open(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        tmp_path.replace(path)
    except OSError as exc:
        tmp_path.unlink(missing_ok=True)
        raise CodeGenError(f"Failed to write generated file '{path}': {exc}") from exc
