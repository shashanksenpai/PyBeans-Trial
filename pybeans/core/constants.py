"""
Application-wide constants.

Centralising these here means naming rules, file formats, and default
paths (BR-002, BR-003 in the SRS) are defined exactly once.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

APP_NAME = "PyBeans"
APP_ORG = "PyBeansProject"

# --- Project file format -------------------------------------------------
# BR-004: project config file is auto-generated, human-readable, and
# version-controllable -> plain JSON, not a binary/pickle format.
PROJECT_FILE_NAME = "project.pybeans.json"
# Phase 8 scope extension: v2 adds project.data["pages"]/["start_page_id"]
# (core/pages.py) alongside the old single project.data["design"] a v1
# file used. Bumped so an older PyBeans build opening a v2 file at least
# hits the existing version-mismatch path instead of silently mishandling
# the new shape -- migrate_project_data() is what upgrades v1 -> v2 data.
PROJECT_FILE_VERSION = 2

# BR-003: every project gets this directory structure on creation.
PROJECT_SUBDIRS = (
    "ui",          # generated interface code (FR-018: UI separated from logic)
    "logic",       # user/event-handler business logic
    "resources",   # images, icons, fonts (FR-006)
    "database",    # user-project SQLite databases (FR-022)
    "data",        # generated CRUD data-access modules (FR-023)
    ".pybeans",    # internal: autosave, cache, logs - not meant for hand editing
)
AUTOSAVE_SUBDIR = ".pybeans/autosave"
LOG_SUBDIR = ".pybeans/logs"

# BR-002: project naming convention. Keep it filesystem-safe on both
# Windows and Linux (NFR-025 cross-platform support).
_INVALID_NAME_CHARS = r'<>:"/\\|?*\x00-\x1f'
PROJECT_NAME_PATTERN = re.compile(rf'^[^{_INVALID_NAME_CHARS}]{{1,100}}$')
RESERVED_WINDOWS_NAMES = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

# --- App-level (IDE) database ---------------------------------------------
# Distinct from any database a *user's generated project* connects to.
# Stores: RecentProject, ApplicationSettings, AIConfiguration,
# AutoSaveSession, ExportHistory (SRS 9.4).
def app_data_dir() -> Path:
    """Per-OS location for PyBeans' own settings/recents DB, logs, cache."""
    if sys.platform.startswith("win"):
        base = Path.home() / "AppData" / "Roaming" / APP_ORG / APP_NAME
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        base = Path.home() / ".local" / "share" / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


APP_DB_FILE_NAME = "pybeans.db"

# --- Defaults (overridable via Settings dialog / FR-027) ------------------
DEFAULT_AUTOSAVE_INTERVAL_SECONDS = 120
DEFAULT_THEME = "light"          # "light" | "dark"  (UI-002)
DEFAULT_TARGET_FRAMEWORK = "PySide6"
MAX_RECENT_PROJECTS = 10

# NFR-001: startup budget, used by the splash/startup-timing self-check.
STARTUP_BUDGET_SECONDS = 5.0
