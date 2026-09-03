"""
Multi-page project schema (Phase 8 scope extension -- not in the
original SRS's single-form model; see docs/PROJECT_CONTEXT.md's
Phase 8 entry).

`project.data["pages"]` is a plain dict `{page_id: {"name": str,
"design": <DesignDocument.to_dict() payload>, "codegen_identity_override":
str | None}}`, alongside `project.data["start_page_id"]`. Python dict
order survives the `json.dumps`/`loads` round trip this codebase
already relies on elsewhere, so no separate ordering array is needed.

Pure Python, no Qt/PySide6 -- same layer as core/project.py, and
importable from codegen without pulling in any UI dependency.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

DEFAULT_PAGE_NAME = "Main Page"


@dataclass
class PageEntry:
    """One page's identity + design tree.

    `codegen_identity_override`, when set, is the exact class name
    (from codegen.python_generator.derive_class_name) a *migrated*
    legacy single-document project already used for its
    `logic/<name>.py` file -- see migrate_project_data()'s docstring
    for why this matters. Pages created after migration leave it None
    and get a fresh name derived from the page's own name instead
    (codegen.python_generator.derive_page_class_name).
    """
    name: str
    design: dict[str, Any]
    codegen_identity_override: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "design": self.design,
            "codegen_identity_override": self.codegen_identity_override,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "PageEntry":
        return cls(
            name=payload.get("name", DEFAULT_PAGE_NAME),
            design=payload.get("design", {}),
            codegen_identity_override=payload.get("codegen_identity_override"),
        )


def _new_page_id() -> str:
    return uuid.uuid4().hex[:12]


def default_pages_data() -> dict[str, Any]:
    """One empty starter page -- seeded into a brand-new project's
    `data` by ProjectManager.create_project()."""
    from ..design.model import DesignDocument

    page_id = _new_page_id()
    page = PageEntry(name=DEFAULT_PAGE_NAME, design=DesignDocument().to_dict())
    return {"pages": {page_id: page.to_dict()}, "start_page_id": page_id}


def migrate_project_data(data: dict[str, Any]) -> dict[str, Any]:
    """
    Additive, idempotent upgrade of a project's `data` dict to the
    pages schema (PROJECT_FILE_VERSION 1 -> 2).

    - Already has "pages": returned unchanged (already migrated, or
      already a new-format project) -- never raises, never re-wraps.
    - No "pages" and no "design": a data dict that predates even the
      single-document format (or is simply empty, e.g. a fresh
      Project() built without going through create_project()) --
      seeded with default_pages_data().
    - No "pages" but has "design": a genuine v1 single-document
      project. Wrapped as the sole page. The stale `data["design"]`
      key is deliberately LEFT IN PLACE (not deleted) as cheap
      downgrade-safety for an older PyBeans build that only knows
      about that key. Crucially, the wrapped page's
      codegen_identity_override is set to
      derive_class_name(document) -- the exact class name codegen
      already derived for this project's existing `logic/<name>.py` --
      so Unit 6's per-page codegen keeps writing to that SAME file
      instead of orphaning it behind a fresh page-name-derived class
      name the first time this project is opened after upgrading.
    """
    if "pages" in data:
        return data
    if "design" not in data:
        return {**data, **default_pages_data()}

    from ..codegen.python_generator import derive_class_name
    from ..design.model import DesignDocument

    document = DesignDocument.from_dict(data["design"])
    page = PageEntry(
        name=DEFAULT_PAGE_NAME,
        design=data["design"],
        codegen_identity_override=derive_class_name(document),
    )
    page_id = _new_page_id()
    return {**data, "pages": {page_id: page.to_dict()}, "start_page_id": page_id}


def pages_from_data(data: dict[str, Any]) -> dict[str, PageEntry]:
    """Typed view of project.data["pages"] -- callers that only need to
    read pages (not migrate) use this rather than parsing the raw dict
    themselves."""
    return {page_id: PageEntry.from_dict(payload) for page_id, payload in data.get("pages", {}).items()}
