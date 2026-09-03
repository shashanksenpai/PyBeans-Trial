"""
AppSettings: typed convenience layer over AppDatabase's key-value store.

Implements FR-027 (theme, auto-save interval, default project location,
AI provider settings, editor preferences).
"""

from __future__ import annotations

from dataclasses import dataclass

from .app_database import AppDatabase
from .constants import DEFAULT_AUTOSAVE_INTERVAL_SECONDS, DEFAULT_THEME


@dataclass
class EditorPreferences:
    snap_to_grid: bool = True
    grid_size: int = 10
    show_alignment_guides: bool = True
    # "" means "use the active light/dark theme's default grid color"
    # (pybeans/ui/canvas_theme.py); any other value is a user-picked
    # "#rrggbb" override, applied via canvas_theme.set_grid_color_override().
    grid_color: str = ""


class AppSettings:
    """Reads/writes application_settings rows through AppDatabase."""

    def __init__(self, db: AppDatabase) -> None:
        self._db = db

    # -- Theme (UI-002) ----------------------------------------------------
    @property
    def theme(self) -> str:
        return self._db.get_setting("theme", DEFAULT_THEME)

    @theme.setter
    def theme(self, value: str) -> None:
        if value not in ("light", "dark"):
            raise ValueError("theme must be 'light' or 'dark'")
        self._db.set_setting("theme", value)

    # -- Auto-save interval (FR-004) ---------------------------------------
    @property
    def autosave_interval_seconds(self) -> int:
        return self._db.get_setting("autosave_interval_seconds", DEFAULT_AUTOSAVE_INTERVAL_SECONDS)

    @autosave_interval_seconds.setter
    def autosave_interval_seconds(self, value: int) -> None:
        if value < 10:
            raise ValueError("autosave_interval_seconds must be >= 10")
        self._db.set_setting("autosave_interval_seconds", int(value))

    # -- Default project location -------------------------------------------
    @property
    def default_project_location(self) -> str | None:
        return self._db.get_setting("default_project_location", None)

    @default_project_location.setter
    def default_project_location(self, value: str) -> None:
        self._db.set_setting("default_project_location", value)

    # -- Editor preferences --------------------------------------------------
    @property
    def editor_preferences(self) -> EditorPreferences:
        raw = self._db.get_setting("editor_preferences", {})
        return EditorPreferences(**raw) if raw else EditorPreferences()

    @editor_preferences.setter
    def editor_preferences(self, value: EditorPreferences) -> None:
        self._db.set_setting("editor_preferences", value.__dict__)
