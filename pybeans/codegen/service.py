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
