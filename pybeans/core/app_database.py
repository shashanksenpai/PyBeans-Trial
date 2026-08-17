"""
PyBeans' own local database (SRS Section 9): stores IDE-level data --
NOT the databases a user's generated project connects to (that's
FR-022/FR-023, handled by a separate database module later).

Entities (SRS 9.4): RecentProject, ApplicationSettings, AIConfiguration,
AutoSaveSession, ExportHistory.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .constants import app_data_dir, APP_DB_FILE_NAME, MAX_RECENT_PROJECTS

SCHEMA = """
CREATE TABLE IF NOT EXISTS recent_project (
    project_path   TEXT PRIMARY KEY,
    project_name   TEXT NOT NULL,
    last_opened_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS application_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ai_configuration (
    provider_id     TEXT PRIMARY KEY,
    display_name    TEXT NOT NULL,
    is_default      INTEGER NOT NULL DEFAULT 0,
    extra_config    TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS autosave_session (
    project_path TEXT PRIMARY KEY,
    last_autosave_at TEXT NOT NULL,
    snapshot_path TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS export_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_path TEXT NOT NULL,
    export_path  TEXT NOT NULL,
    export_type  TEXT NOT NULL,
    exported_at  TEXT NOT NULL
);
"""


@dataclass
class RecentProjectEntry:
    project_path: str
    project_name: str
    last_opened_at: str


class AppDatabase:
    """
    Thin, dependency-free wrapper around sqlite3 for PyBeans' own
    settings/recents store. Not an ORM by design (SRS 9.2: ORM support
    is a future enhancement) -- plain SQL keeps this module small and
    dependency-free.
    """

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path) if db_path else (app_data_dir() / APP_DB_FILE_NAME)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _init_schema(self) -> None:
        with closing(self._connect()) as conn, conn:
            conn.executescript(SCHEMA)

    # ---- RecentProject --------------------------------------------------
    def add_recent_project(self, project_path: str | Path, project_name: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """INSERT INTO recent_project (project_path, project_name, last_opened_at)
                   VALUES (?, ?, ?)
                   ON CONFLICT(project_path) DO UPDATE SET
                       project_name = excluded.project_name,
                       last_opened_at = excluded.last_opened_at""",
                (str(project_path), project_name, now),
            )
            # Trim to MAX_RECENT_PROJECTS, oldest first.
            conn.execute(
                """DELETE FROM recent_project WHERE project_path IN (
                       SELECT project_path FROM recent_project
                       ORDER BY last_opened_at DESC
                       LIMIT -1 OFFSET ?
                   )""",
                (MAX_RECENT_PROJECTS,),
            )

    def get_recent_projects(self) -> list[RecentProjectEntry]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM recent_project ORDER BY last_opened_at DESC"
            ).fetchall()
        return [RecentProjectEntry(**dict(row)) for row in rows]

    def remove_recent_project(self, project_path: str | Path) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM recent_project WHERE project_path = ?", (str(project_path),))

    # ---- ApplicationSettings ---------------------------------------------
    def set_setting(self, key: str, value: Any) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """INSERT INTO application_settings (key, value) VALUES (?, ?)
                   ON CONFLICT(key) DO UPDATE SET value = excluded.value""",
                (key, json.dumps(value)),
            )

    def get_setting(self, key: str, default: Any = None) -> Any:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT value FROM application_settings WHERE key = ?", (key,)
            ).fetchone()
        return json.loads(row["value"]) if row else default

    def get_all_settings(self) -> dict[str, Any]:
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT key, value FROM application_settings").fetchall()
        return {row["key"]: json.loads(row["value"]) for row in rows}

    # ---- AIConfiguration ---------------------------------------------------
    # NOTE: API keys/secrets are NEVER stored here (NFR-012: no plaintext
    # credential storage). This table only holds *non-secret* provider
    # metadata; see pybeans/ai/provider.py + credential_store.py for keys.
    def upsert_ai_provider_config(
        self, provider_id: str, display_name: str, is_default: bool = False,
        extra_config: dict[str, Any] | None = None,
    ) -> None:
        with closing(self._connect()) as conn, conn:
            if is_default:
                conn.execute("UPDATE ai_configuration SET is_default = 0")
            conn.execute(
                """INSERT INTO ai_configuration (provider_id, display_name, is_default, extra_config)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(provider_id) DO UPDATE SET
                       display_name = excluded.display_name,
                       is_default = excluded.is_default,
                       extra_config = excluded.extra_config""",
                (provider_id, display_name, int(is_default), json.dumps(extra_config or {})),
            )

    def get_ai_provider_configs(self) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute("SELECT * FROM ai_configuration").fetchall()
        result = []
        for row in rows:
            d = dict(row)
            d["is_default"] = bool(d["is_default"])
            d["extra_config"] = json.loads(d["extra_config"])
            result.append(d)
        return result

    def get_default_ai_provider(self) -> dict[str, Any] | None:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM ai_configuration WHERE is_default = 1"
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["is_default"] = bool(d["is_default"])
        d["extra_config"] = json.loads(d["extra_config"])
        return d

    # ---- AutoSaveSession -----------------------------------------------
    def record_autosave_session(self, project_path: str | Path, snapshot_path: str | Path) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """INSERT INTO autosave_session (project_path, last_autosave_at, snapshot_path)
                   VALUES (?, ?, ?)
                   ON CONFLICT(project_path) DO UPDATE SET
                       last_autosave_at = excluded.last_autosave_at,
                       snapshot_path = excluded.snapshot_path""",
                (str(project_path), now, str(snapshot_path)),
            )

    def clear_autosave_session(self, project_path: str | Path) -> None:
        with closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM autosave_session WHERE project_path = ?", (str(project_path),))

    # ---- ExportHistory ---------------------------------------------------
    def record_export(self, project_path: str | Path, export_path: str | Path, export_type: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with closing(self._connect()) as conn, conn:
            conn.execute(
                """INSERT INTO export_history (project_path, export_path, export_type, exported_at)
                   VALUES (?, ?, ?, ?)""",
                (str(project_path), str(export_path), export_type, now),
            )

    def get_export_history(self, project_path: str | Path) -> list[dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                "SELECT * FROM export_history WHERE project_path = ? ORDER BY exported_at DESC",
                (str(project_path),),
            ).fetchall()
        return [dict(row) for row in rows]
