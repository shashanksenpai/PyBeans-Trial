"""
Export and Packaging -- Implements SRS 5.8: FR-024 Export Python Project,
FR-025 Package Application.

FR-024 (export_project): copies the *generated, runnable* parts of a
project (main.py, ui/, logic/, data/, database/, resources/) plus a
freshly generated requirements.txt into a destination folder -- a
standalone Python project a recipient can
`pip install -r requirements.txt && python main.py` without ever
opening PyBeans. Deliberately excludes project.pybeans.json and
.pybeans/ (PyBeans-IDE-only metadata/autosave/logs -- PROJECT_SUBDIRS'
own comment already commits .pybeans/ to "internal ... not meant for
hand editing"): those describe the *authoring* environment, not the
*runtime* one a recipient needs.

FR-025 (build_packaging_command): computes the PyInstaller invocation
(SRS 10.2's named packaging tool) for a project's generated main.py.
This module only *computes* the command -- it never spawns the
subprocess itself, so it stays testable without a real PyInstaller
install or a Qt event loop. The UI layer (main_window.py) feeds the
result into ui/run_manager.py's ApplicationRunner, the same QProcess
wrapper that already streams Run Application's output (FR-021) --
reused rather than duplicated, since "packaging progress shall be
displayed" / "packaging failures shall provide diagnostic information"
(FR-025 AC) is exactly what that class already does for a child
process's stdout/stderr.

No PySide6 dependency, same convention as core/project.py and
database/manager.py -- real filesystem I/O, but nothing UI-specific.
"""

from __future__ import annotations

import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

from ..core.project import Project

# database/ isn't just resources -- an exported CRUD app's data/<table>.py
# resolves its DB_PATH relative to its own file, so database/ must sit
# alongside data/ in the export at the same relative position it has in
# the source project (see codegen/crud_generator.py's DB_PATH line).
EXPORTED_SUBDIRS = ("ui", "logic", "data", "database", "resources")
EXPORT_REQUIREMENTS = "PySide6>=6.7\n"

_UNSAFE_APP_NAME_CHARS = re.compile(r"[^A-Za-z0-9_-]+")


class ExportError(Exception):
    """Raised for FR-024/FR-025 failures the UI layer turns into a message box."""


@dataclass
class ExportResult:
    destination: Path
    copied_paths: list[Path] = field(default_factory=list)


def export_project(project: Project, destination: str | Path, overwrite: bool = False) -> ExportResult:
    """
    FR-024: copies the runnable project into `destination`.

    Raises ExportError if `destination` exists and is non-empty and
    `overwrite` is False -- mirrors ProjectManager.create_project's "no
    surprise overwrite" behaviour (UC-001/A1); the caller (UI) is
    expected to confirm with the user and pass overwrite=True to
    proceed. Also raises if no generated main.py exists yet (the user
    needs Code > Generate Code first -- UC-015's <<include>> of UC-010).
    """
    destination = Path(destination).expanduser().resolve()
    if destination == project.root_path:
        raise ExportError("Export destination cannot be the project itself.")
    if destination.exists() and any(destination.iterdir()) and not overwrite:
        raise ExportError(
            f"'{destination}' already exists and is not empty. "
            f"Choose a different location or confirm overwrite."
        )

    main_file = project.root_path / "main.py"
    if not main_file.is_file():
        raise ExportError("No generated main.py found -- use Code > Generate Code first.")

    destination.mkdir(parents=True, exist_ok=True)
    copied: list[Path] = []

    dest_main = destination / "main.py"
    shutil.copy2(main_file, dest_main)
    copied.append(dest_main)

    for subdir in EXPORTED_SUBDIRS:
        source_dir = project.root_path / subdir
        if not source_dir.is_dir():
            continue
        dest_dir = destination / subdir
        if dest_dir.exists():
            shutil.rmtree(dest_dir)
        shutil.copytree(source_dir, dest_dir)
        copied.append(dest_dir)

    requirements_file = destination / "requirements.txt"
    requirements_file.write_text(EXPORT_REQUIREMENTS, encoding="utf-8")
    copied.append(requirements_file)

    return ExportResult(destination=destination, copied_paths=copied)


def safe_app_name(name: str, fallback: str = "app") -> str:
    """Sanitizes a project name into a filesystem/executable-safe name for PyInstaller's --name."""
    cleaned = _UNSAFE_APP_NAME_CHARS.sub("_", name.strip()).strip("_")
    return cleaned or fallback


def build_packaging_command(
    project: Project, one_file: bool = True, windowed: bool = True,
) -> tuple[str, list[str], Path]:
    """
    FR-025: computes the PyInstaller invocation for `project`'s
    generated main.py.

    Returns (program, arguments, working_directory), ready for
    ui.run_manager.ApplicationRunner.start(working_directory, program=...,
    arguments=...). Invoked as `<python> -m PyInstaller ...` (not a
    bare "pyinstaller" executable) so it works whenever PyInstaller is
    installed into the same interpreter running PyBeans, without
    depending on it being on PATH separately.

    Output goes to <project>/dist (the built app) and <project>/build
    (PyInstaller's own intermediate files) -- sibling directories to
    the other generated-artifact locations (ui/, data/), not one of
    PROJECT_SUBDIRS since they're disposable build output, not part of
    the project a recipient needs.

    Raises ExportError if no generated main.py exists yet.
    """
    main_file = project.root_path / "main.py"
    if not main_file.is_file():
        raise ExportError("No generated main.py found -- use Code > Generate Code first.")

    app_name = safe_app_name(project.name)
    dist_dir = project.root_path / "dist"
    build_dir = project.root_path / "build"

    arguments = [
        "-m", "PyInstaller", "main.py",
        "--name", app_name,
        "--distpath", str(dist_dir),
        "--workpath", str(build_dir),
        "--specpath", str(build_dir),
        "--noconfirm",
    ]
    if one_file:
        arguments.append("--onefile")
    if windowed:
        arguments.append("--windowed")

    # PyInstaller's --add-data separator is platform-specific: "SRC;DEST"
    # on Windows, "SRC:DEST" everywhere else.
    add_data_sep = ";" if sys.platform == "win32" else ":"
    for subdir in ("resources", "database"):
        source_dir = project.root_path / subdir
        if source_dir.is_dir() and any(source_dir.iterdir()):
            arguments.extend(["--add-data", f"{subdir}{add_data_sep}{subdir}"])

    return sys.executable, arguments, project.root_path
