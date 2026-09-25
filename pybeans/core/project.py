"""
Project model and ProjectManager.

Implements:
  FR-001 Create New Project     FR-004 Auto Save
  FR-002 Open Existing Project  FR-005 Recover Project
  FR-003 Save Project           FR-006 Manage Project Assets

Traces to UC-001 (Create New Project) and its alternative/exception
flows (A1-A3, E1-E3) in the SRS.
"""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .constants import (
    PROJECT_FILE_NAME,
    PROJECT_FILE_VERSION,
    PROJECT_SUBDIRS,
    AUTOSAVE_SUBDIR,
    PROJECT_NAME_PATTERN,
    RESERVED_WINDOWS_NAMES,
    DEFAULT_TARGET_FRAMEWORK,
)
from .pages import default_pages_data, migrate_project_data

logger = logging.getLogger("pybeans.core.project")


# --------------------------------------------------------------------------
# Exceptions - callers (UI layer) turn these into the dialogs/messages
# described in UC-001's Alternative and Exception flows.
# --------------------------------------------------------------------------

class ProjectError(Exception):
    """Base class for project-related failures."""


class InvalidProjectNameError(ProjectError):
    """UC-001 / A2: entered project name contains unsupported characters."""


class ProjectAlreadyExistsError(ProjectError):
    """UC-001 / A1: the specified project folder already exists."""


class MissingRequiredFieldError(ProjectError):
    """UC-001 / A3: mandatory fields are incomplete."""


class InsufficientStorageError(ProjectError):
    """UC-001 / E1: project creation failed due to lack of disk space."""


class PermissionDeniedError(ProjectError):
    """UC-001 / E2: selected directory is not writable."""


class ProjectLoadError(ProjectError):
    """FR-002: invalid or corrupted project file."""


# --------------------------------------------------------------------------
# Validation helpers
# --------------------------------------------------------------------------

def validate_project_name(name: str) -> None:
    """BR-002. Raises InvalidProjectNameError / MissingRequiredFieldError."""
    if not name or not name.strip():
        raise MissingRequiredFieldError("Project name is required.")
    name = name.strip()
    if not PROJECT_NAME_PATTERN.match(name):
        raise InvalidProjectNameError(
            f"Project name '{name}' contains unsupported characters, "
            f"or is longer than 100 characters."
        )
    if name.upper() in RESERVED_WINDOWS_NAMES:
        raise InvalidProjectNameError(
            f"'{name}' is a reserved name and cannot be used on Windows."
        )
    if name in {".", ".."}:
        raise InvalidProjectNameError(f"'{name}' is not a valid project name.")


def _check_writable(directory: Path) -> None:
    """UC-001 / E2. Raises PermissionDeniedError if not writable."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        probe = directory / f".pybeans_write_test_{uuid.uuid4().hex}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
    except OSError as exc:
        raise PermissionDeniedError(
            f"'{directory}' is not writable: {exc}"
        ) from exc


def _check_disk_space(directory: Path, required_bytes: int = 10 * 1024 * 1024) -> None:
    """UC-001 / E1. Conservative check; real usage grows as the user works."""
    try:
        usage = shutil.disk_usage(directory if directory.exists() else directory.parent)
    except OSError as exc:
        raise InsufficientStorageError(f"Could not determine free space: {exc}") from exc
    if usage.free < required_bytes:
        raise InsufficientStorageError(
            f"Insufficient storage space at '{directory}' "
            f"({usage.free} bytes free, {required_bytes} required)."
        )


# --------------------------------------------------------------------------
# Project model
# --------------------------------------------------------------------------

@dataclass
class ProjectSettings:
    """FR-027-adjacent, but scoped to a single project (not app-wide)."""
    target_framework: str = DEFAULT_TARGET_FRAMEWORK
    description: str = ""
    author: str = ""
    python_requires: str = ">=3.12"


@dataclass
class Project:
    """
    In-memory representation of a PyBeans project.

    `data` holds the yet-to-be-formalised design state (widgets, layout
    tree, AI config, etc.) that later modules (Design Canvas, Code
    Generator) will read/write. Keeping it as an open dict here avoids
    this module having to know about widget schemas that don't exist yet.
    """
    project_id: str
    name: str
    root_path: Path
    created_at: str
    modified_at: str
    settings: ProjectSettings = field(default_factory=ProjectSettings)
    data: dict[str, Any] = field(default_factory=dict)
    file_format_version: int = PROJECT_FILE_VERSION

    # -- paths -------------------------------------------------------
    @property
    def config_file(self) -> Path:
        return self.root_path / PROJECT_FILE_NAME

    @property
    def autosave_dir(self) -> Path:
        return self.root_path / AUTOSAVE_SUBDIR

    # -- (de)serialisation --------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "file_format_version": self.file_format_version,
            "project_id": self.project_id,
            "name": self.name,
            "created_at": self.created_at,
            "modified_at": self.modified_at,
            "settings": asdict(self.settings),
            "data": self.data,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any], root_path: Path) -> "Project":
        try:
            settings_dict = payload.get("settings", {})
            return cls(
                project_id=payload["project_id"],
                name=payload["name"],
                root_path=root_path,
                created_at=payload["created_at"],
                modified_at=payload["modified_at"],
                settings=ProjectSettings(**settings_dict),
                data=migrate_project_data(payload.get("data", {})),
                file_format_version=payload.get("file_format_version", PROJECT_FILE_VERSION),
            )
        except (KeyError, TypeError) as exc:
            raise ProjectLoadError(f"Project file is corrupted or invalid: {exc}") from exc


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------------
# ProjectManager
# --------------------------------------------------------------------------

class ProjectManager:
    """
    Owns the create/open/save/autosave/recover lifecycle for a single
    active project (UC-001..UC-004, UC-016). A future multi-project /
    tabbed-workspace feature would hold multiple ProjectManagers.
    """

    def __init__(self) -> None:
        self._active_project: Project | None = None

    @property
    def active_project(self) -> Project | None:
        return self._active_project

    def close_project(self) -> None:
        """Clears the active project reference without touching anything
        on disk (Phase 8: lets the UI return to the start screen without
        exiting PyBeans -- the caller is responsible for saving/discarding
        unsaved changes first)."""
        self._active_project = None

    # ---- FR-001 Create New Project -----------------------------------
    def create_project(
        self,
        name: str,
        parent_directory: str | Path,
        settings: ProjectSettings | None = None,
    ) -> Project:
        """
        Main Success Scenario steps 8-13 of UC-001.

        Raises MissingRequiredFieldError, InvalidProjectNameError,
        ProjectAlreadyExistsError, InsufficientStorageError,
        PermissionDeniedError on the corresponding flows.
        """
        # Step 8: validate all inputs (A2, A3)
        validate_project_name(name)
        if not parent_directory:
            raise MissingRequiredFieldError("Project location is required.")

        parent_directory = Path(parent_directory).expanduser().resolve()
        project_root = parent_directory / name.strip()

        # A1: existing project name
        if project_root.exists() and any(project_root.iterdir()):
            raise ProjectAlreadyExistsError(
                f"A project already exists at '{project_root}'. "
                f"Choose a different name or location."
            )

        _check_disk_space(parent_directory)
        _check_writable(parent_directory)

        # Step 9-10: create structure + config, using a temp staging dir so
        # that a mid-failure (E3) never leaves a partial project (per the
        # SRS's Failure postcondition: "No incomplete or corrupted project
        # shall remain").
        staging_root = Path(tempfile.mkdtemp(prefix="pybeans_new_"))
        try:
            for subdir in PROJECT_SUBDIRS:
                (staging_root / subdir).mkdir(parents=True, exist_ok=True)

            timestamp = _now_iso()
            project = Project(
                project_id=str(uuid.uuid4()),
                name=name.strip(),
                root_path=project_root,
                created_at=timestamp,
                modified_at=timestamp,
                settings=settings or ProjectSettings(),
                data=default_pages_data(),
            )
            (staging_root / PROJECT_FILE_NAME).write_text(
                json.dumps(project.to_dict(), indent=2, ensure_ascii=False),
                encoding="utf-8",
            )

            # Step 9 (commit): move the fully-built structure into place
            # atomically-ish (single rename where the OS supports it).
            if project_root.exists():
                shutil.rmtree(project_root)
            shutil.move(str(staging_root), str(project_root))
            project.root_path = project_root

        except OSError as exc:
            shutil.rmtree(staging_root, ignore_errors=True)
            shutil.rmtree(project_root, ignore_errors=True)
            logger.exception("Unexpected failure while creating project")
            raise ProjectError(f"Unexpected system failure during project creation: {exc}") from exc
        finally:
            shutil.rmtree(staging_root, ignore_errors=True)

        # Step 13: becomes the active project
        self._active_project = project
        logger.info("Created project '%s' at %s", project.name, project.root_path)
        return project

    # ---- FR-002 Open Existing Project ---------------------------------
    def open_project(self, path: str | Path) -> Project:
        """
        Loads project.pybeans.json from `path` (a project root directory,
        or the config file itself). Raises ProjectLoadError on invalid/
        corrupted projects (FR-002 acceptance criteria).
        """
        path = Path(path).expanduser().resolve()
        config_file = path if path.name == PROJECT_FILE_NAME else path / PROJECT_FILE_NAME
        root_path = config_file.parent

        if not config_file.is_file():
            raise ProjectLoadError(f"No PyBeans project found at '{path}'.")

        try:
            payload = json.loads(config_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ProjectLoadError(f"Project file is corrupted or unreadable: {exc}") from exc

        project = Project.from_dict(payload, root_path)

        if project.file_format_version > PROJECT_FILE_VERSION:
            logger.warning(
                "Project '%s' was created with a newer PyBeans format (v%d > v%d). "
                "Some data may not load correctly.",
                project.name, project.file_format_version, PROJECT_FILE_VERSION,
            )

        self._active_project = project
        logger.info("Opened project '%s' from %s", project.name, project.root_path)
        return project

    # ---- FR-003 Save Project -------------------------------------------
    def save_project(self, project: Project | None = None) -> None:
        """
        Writes project.pybeans.json to disk. Writes to a temp file first
        and replaces atomically so a crash mid-write can't corrupt the
        existing save (NFR-007 Data Integrity).
        """
        project = project or self._active_project
        if project is None:
            raise ProjectError("No active project to save.")

        project.modified_at = _now_iso()
        payload = json.dumps(project.to_dict(), indent=2, ensure_ascii=False)

        project.root_path.mkdir(parents=True, exist_ok=True)
        tmp_fd, tmp_path_str = tempfile.mkstemp(
            dir=str(project.root_path), prefix=".pybeans_save_", suffix=".tmp"
        )
        tmp_path = Path(tmp_path_str)
        try:
            with open(tmp_fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            tmp_path.replace(project.config_file)  # atomic on POSIX & NTFS
        except OSError as exc:
            tmp_path.unlink(missing_ok=True)
            raise ProjectError(f"Failed to save project: {exc}") from exc

        logger.info("Saved project '%s'", project.name)

    def save_project_as(self, project: Project, new_parent_directory: str | Path, new_name: str | None = None) -> Project:
        """FR-003's 'Save As' (M-004)."""
        new_name = (new_name or project.name).strip()
        validate_project_name(new_name)
        new_parent_directory = Path(new_parent_directory).expanduser().resolve()
        new_root = new_parent_directory / new_name

        if new_root.exists() and any(new_root.iterdir()):
            raise ProjectAlreadyExistsError(f"A project already exists at '{new_root}'.")

        _check_disk_space(new_parent_directory)
        _check_writable(new_parent_directory)

        shutil.copytree(project.root_path, new_root, ignore=shutil.ignore_patterns(AUTOSAVE_SUBDIR.split("/")[-1]))
        new_project = Project(
            project_id=str(uuid.uuid4()),  # Save As creates a distinct project (BR-001)
            name=new_name,
            root_path=new_root,
            created_at=_now_iso(),
            modified_at=_now_iso(),
            settings=project.settings,
            data=project.data,
        )
        self._active_project = new_project
        self.save_project(new_project)
        return new_project

    # ---- FR-004 Auto Save ----------------------------------------------
    def autosave(self, project: Project | None = None) -> Path:
        """
        Writes a timestamped snapshot under <project>/.pybeans/autosave/
        WITHOUT touching the main project.pybeans.json, so the user's
        last explicit save is never silently overwritten (NFR-009).
        Old snapshots are pruned, keeping the most recent few.
        """
        project = project or self._active_project
        if project is None:
            return Path()  # nothing to do; caller (UI timer) just no-ops

        project.autosave_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        snapshot_path = project.autosave_dir / f"autosave_{timestamp}.json"

        payload = json.dumps(project.to_dict(), indent=2, ensure_ascii=False)
        tmp_path = snapshot_path.with_suffix(".tmp")
        try:
            tmp_path.write_text(payload, encoding="utf-8")
            tmp_path.replace(snapshot_path)
        except OSError as exc:
            tmp_path.unlink(missing_ok=True)
            logger.warning("Autosave failed (will retry next interval): %s", exc)
            return Path()

        self._prune_autosaves(project, keep=5)
        logger.debug("Autosaved project '%s' -> %s", project.name, snapshot_path.name)
        return snapshot_path

    def _prune_autosaves(self, project: Project, keep: int) -> None:
        snapshots = sorted(project.autosave_dir.glob("autosave_*.json"))
        for stale in snapshots[:-keep] if len(snapshots) > keep else []:
            stale.unlink(missing_ok=True)

    # ---- FR-005 Recover Project -----------------------------------------
    def find_recoverable_snapshot(self, project_root: str | Path) -> Path | None:
        """
        Called at startup (or when opening a project) per UC-016. Returns
        the newest autosave snapshot if it is more recent than the last
        explicit save, else None.
        """
        project_root = Path(project_root).expanduser().resolve()
        config_file = project_root / PROJECT_FILE_NAME
        autosave_dir = project_root / AUTOSAVE_SUBDIR
        if not autosave_dir.is_dir():
            return None

        snapshots = sorted(autosave_dir.glob("autosave_*.json"))
        if not snapshots:
            return None
        newest = snapshots[-1]

        if not config_file.is_file():
            return newest  # project was never explicitly saved at all

        try:
            saved_payload = json.loads(config_file.read_text(encoding="utf-8"))
            snapshot_payload = json.loads(newest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return newest  # config unreadable; trust the snapshot

        if snapshot_payload.get("modified_at", "") > saved_payload.get("modified_at", ""):
            return newest
        return None

    def recover_from_snapshot(self, snapshot_path: str | Path, project_root: str | Path) -> Project:
        """User accepted recovery (UC-016 main flow)."""
        snapshot_path = Path(snapshot_path)
        payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
        project = Project.from_dict(payload, Path(project_root).expanduser().resolve())
        self._active_project = project
        # Recovered data becomes canonical only once explicitly saved,
        # per FR-005: "Successfully recovered projects shall replace
        # temporary recovery files" -- we do that replacement here.
        self.save_project(project)
        self._clear_autosaves(project)
        return project

    def discard_recovery(self, project_root: str | Path) -> None:
        """User declined recovery; clear stale snapshots so we don't re-prompt."""
        project_root = Path(project_root).expanduser().resolve()
        autosave_dir = project_root / AUTOSAVE_SUBDIR
        self._clear_autosaves_at(autosave_dir)

    def _clear_autosaves(self, project: Project) -> None:
        self._clear_autosaves_at(project.autosave_dir)

    @staticmethod
    def _clear_autosaves_at(autosave_dir: Path) -> None:
        if autosave_dir.is_dir():
            for f in autosave_dir.glob("autosave_*.json"):
                f.unlink(missing_ok=True)

    # ---- FR-006 Manage Project Assets ------------------------------------
    def add_asset(self, project: Project, source_file: str | Path, subfolder: str = "") -> Path:
        """Copies a resource (image/icon/font) into <project>/resources/."""
        source_file = Path(source_file).expanduser().resolve()
        if not source_file.is_file():
            raise ProjectError(f"Asset not found: '{source_file}'.")

        dest_dir = project.root_path / "resources" / subfolder
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / source_file.name
        if dest_path.exists():
            raise ProjectError(f"An asset named '{source_file.name}' already exists.")

        shutil.copy2(source_file, dest_path)
        logger.info("Added asset '%s' to project '%s'", source_file.name, project.name)
        return dest_path

    def add_asset_bytes(
        self, project: Project, filename: str, data: bytes, subfolder: str = "",
    ) -> Path:
        """Like add_asset, but for bytes already in memory (a browser
        upload) instead of a file that already exists on disk."""
        dest_dir = project.root_path / "resources" / subfolder
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / filename
        if dest_path.exists():
            raise ProjectError(f"An asset named '{filename}' already exists.")

        dest_path.write_bytes(data)
        logger.info("Added asset '%s' to project '%s'", filename, project.name)
        return dest_path

    def remove_asset(self, project: Project, asset_relative_path: str | Path) -> None:
        asset_path = project.root_path / "resources" / asset_relative_path
        if not asset_path.is_file():
            raise ProjectError(f"Asset not found: '{asset_relative_path}'.")
        asset_path.unlink()
        logger.info("Removed asset '%s' from project '%s'", asset_relative_path, project.name)

    def rename_asset(self, project: Project, asset_relative_path: str | Path, new_name: str) -> Path:
        asset_path = project.root_path / "resources" / asset_relative_path
        if not asset_path.is_file():
            raise ProjectError(f"Asset not found: '{asset_relative_path}'.")
        new_path = asset_path.with_name(new_name)
        if new_path.exists():
            raise ProjectError(f"An asset named '{new_name}' already exists.")
        asset_path.rename(new_path)
        logger.info("Renamed asset '%s' -> '%s'", asset_relative_path, new_name)
        return new_path

    def list_assets(self, project: Project) -> list[Path]:
        resources_dir = project.root_path / "resources"
        if not resources_dir.is_dir():
            return []
        return sorted(p for p in resources_dir.rglob("*") if p.is_file())
