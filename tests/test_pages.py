"""
Tests for pybeans/core/pages.py (Phase 8 multi-page schema + v1 -> v2
migration). Pure Python -- no Qt/PySide6 needed, run via
`python -m unittest tests.test_pages`.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.codegen.python_generator import derive_class_name
from pybeans.core.pages import (
    DEFAULT_PAGE_NAME, PageEntry, default_pages_data, migrate_project_data, pages_from_data,
)
from pybeans.design.model import DesignDocument


class DefaultPagesData(unittest.TestCase):
    def test_seeds_one_page_matching_start_page_id(self) -> None:
        data = default_pages_data()
        self.assertIn(data["start_page_id"], data["pages"])
        self.assertEqual(len(data["pages"]), 1)

    def test_seeded_page_has_an_empty_design_document(self) -> None:
        data = default_pages_data()
        page = pages_from_data(data)[data["start_page_id"]]
        self.assertEqual(page.name, DEFAULT_PAGE_NAME)
        self.assertEqual(page.design, DesignDocument().to_dict())

    def test_two_calls_produce_different_page_ids(self) -> None:
        first = default_pages_data()
        second = default_pages_data()
        self.assertNotEqual(first["start_page_id"], second["start_page_id"])


class MigrateProjectData(unittest.TestCase):
    def test_already_migrated_payload_is_returned_unchanged(self) -> None:
        data = default_pages_data()
        self.assertIs(migrate_project_data(data), data)

    def test_empty_data_is_seeded_like_a_brand_new_project(self) -> None:
        migrated = migrate_project_data({})
        self.assertIn("pages", migrated)
        self.assertIn("start_page_id", migrated)
        self.assertEqual(len(migrated["pages"]), 1)

    def test_legacy_single_document_project_is_wrapped_as_one_page(self) -> None:
        document = DesignDocument()
        document.root.object_name = "MyForm"
        legacy_data = {"design": document.to_dict()}

        migrated = migrate_project_data(legacy_data)

        self.assertIn("pages", migrated)
        pages = pages_from_data(migrated)
        self.assertEqual(len(pages), 1)
        (page,) = pages.values()
        self.assertEqual(page.design, document.to_dict())

    def test_legacy_migration_preserves_the_stale_design_key(self) -> None:
        # Downgrade-safety: an older PyBeans build only knows about
        # data["design"], so migration must never delete it.
        document = DesignDocument()
        legacy_data = {"design": document.to_dict()}

        migrated = migrate_project_data(legacy_data)

        self.assertEqual(migrated["design"], document.to_dict())

    def test_legacy_migration_preserves_codegen_identity(self) -> None:
        # The migrated page's codegen_identity_override must match
        # derive_class_name(document) exactly, or Unit 6's per-page
        # codegen would orphan the project's existing logic/<name>.py.
        document = DesignDocument()
        document.root.object_name = "CustomMainWindow"
        legacy_data = {"design": document.to_dict()}

        migrated = migrate_project_data(legacy_data)
        (page,) = pages_from_data(migrated).values()

        self.assertEqual(page.codegen_identity_override, derive_class_name(document))

    def test_freshly_created_pages_leave_codegen_identity_override_none(self) -> None:
        data = default_pages_data()
        (page,) = pages_from_data(data).values()
        self.assertIsNone(page.codegen_identity_override)


class PageEntryRoundTrip(unittest.TestCase):
    def test_to_dict_from_dict_round_trip(self) -> None:
        page = PageEntry(name="Settings", design={"a": 1}, codegen_identity_override="Settings")
        self.assertEqual(PageEntry.from_dict(page.to_dict()), page)


if __name__ == "__main__":
    unittest.main()
