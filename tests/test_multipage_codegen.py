"""
Tests for codegen/service.py's generate_multipage_project_source()
(Phase 8 multi-page scope extension) and the nav-target wiring in
codegen/python_generator.py's _property_statements(). Mirrors
test_codegen_service.py's temp-project fixture pattern.

The last test class actually execs the generated multi-page main.py
under QT_QPA_PLATFORM=offscreen and drives real navigation through it,
rather than just asserting on the generated source text -- this
project's established convention (see CLAUDE.md) after a prior bug
(QGroupBox's setText()) was only caught by actually running generated
code, not by static assertions on it.
"""
from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication

from pybeans.codegen.python_generator import to_snake_case
from pybeans.codegen.service import generate_multipage_project_source, resolve_page_class_names
from pybeans.core.pages import PageEntry
from pybeans.core.project import Project, ProjectSettings
from pybeans.design import theme
from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec

_app = QApplication.instance() or QApplication([])


def make_project(root_path: Path) -> Project:
    now = datetime.now(timezone.utc).isoformat()
    return Project(
        project_id="test-project", name="TestProject", root_path=root_path,
        created_at=now, modified_at=now, settings=ProjectSettings(),
    )


def make_button_document(text: str = "Click me") -> DesignDocument:
    doc = DesignDocument(form_width=300, form_height=200)
    props = get_spec("QPushButton").default_properties()
    props["text"] = text
    doc.add_widget("QPushButton", x=10, y=10, width=100, height=30, object_name="nav_button", properties=props)
    return doc


class GenerateMultipageProjectSource(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_multipage_codegen_test_")
        self.root = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.project = make_project(self.root)

    def _two_pages(self) -> tuple[dict[str, PageEntry], str]:
        home_id, settings_id = "home", "settings"
        pages = {
            home_id: PageEntry(name="Home", design=make_button_document().to_dict()),
            settings_id: PageEntry(name="Settings", design=DesignDocument().to_dict()),
        }
        return pages, home_id

    def test_generates_one_ui_and_logic_file_per_page(self) -> None:
        pages, start_id = self._two_pages()
        result = generate_multipage_project_source(self.project, pages, start_id)

        self.assertEqual(set(result.page_results), set(pages))
        for page_result in result.page_results.values():
            self.assertTrue(page_result.ui_file.is_file())
            self.assertTrue(page_result.logic_file.is_file())

    def test_main_and_ui_files_seed_the_default_theme(self) -> None:
        # Phase 8 Unit 3, mirrored into the multi-page templates.
        pages, start_id = self._two_pages()
        result = generate_multipage_project_source(self.project, pages, start_id)

        main_source = result.main_file.read_text(encoding="utf-8")
        self.assertIn("app.setStyleSheet(", main_source)
        self.assertIn("QToolTip", main_source)
        for page_result in result.page_results.values():
            self.assertIn(theme.FORM_QSS, page_result.ui_file.read_text(encoding="utf-8"))

    def test_writes_a_page_registry_listing_every_page(self) -> None:
        pages, start_id = self._two_pages()
        result = generate_multipage_project_source(self.project, pages, start_id)

        registry_source = result.registry_file.read_text(encoding="utf-8")
        self.assertIn("PAGE_CLASSES = {", registry_source)
        self.assertIn("'Home'", registry_source)
        self.assertIn("'Settings'", registry_source)
        self.assertIn("START_PAGE = 'Home'", registry_source)

    def test_main_file_created_once_and_untouched_by_a_later_generation_with_different_pages(self) -> None:
        pages, start_id = self._two_pages()
        first = generate_multipage_project_source(self.project, pages, start_id)
        self.assertTrue(first.main_file_created)
        main_contents_after_first = first.main_file.read_text(encoding="utf-8")

        pages_v2, start_id_v2 = self._two_pages()
        pages_v2["third"] = PageEntry(name="Third Page", design=DesignDocument().to_dict())
        second = generate_multipage_project_source(self.project, pages_v2, start_id_v2)

        self.assertFalse(second.main_file_created)
        self.assertEqual(second.main_file.read_text(encoding="utf-8"), main_contents_after_first)
        # ...but the registry DOES pick up the new page.
        self.assertIn("'Third Page'", second.registry_file.read_text(encoding="utf-8"))

    def test_duplicate_page_names_get_distinct_deduplicated_class_names(self) -> None:
        pages = {
            "a": PageEntry(name="Page", design=DesignDocument().to_dict()),
            "b": PageEntry(name="Page", design=DesignDocument().to_dict()),
        }
        result = generate_multipage_project_source(self.project, pages, "a")
        ui_files = {r.ui_file.name for r in result.page_results.values()}
        self.assertEqual(len(ui_files), 2)  # distinct filenames despite identical page names

    def test_migrated_page_keeps_its_codegen_identity_override(self) -> None:
        pages = {
            "legacy": PageEntry(name="Main Page", design=DesignDocument().to_dict(), codegen_identity_override="MyOldForm"),
        }
        result = generate_multipage_project_source(self.project, pages, "legacy")
        page_result = result.page_results["legacy"]
        self.assertEqual(page_result.ui_file.name, "ui_my_old_form.py")
        self.assertEqual(page_result.logic_file.name, "my_old_form.py")

    def test_nav_target_on_a_clicked_capable_widget_emits_a_navigate_call(self) -> None:
        pages, start_id = self._two_pages()
        pages[start_id].design["root"]["children"][0]["nav_target_page_id"] = "settings"
        result = generate_multipage_project_source(self.project, pages, start_id)

        ui_source = result.page_results[start_id].ui_file.read_text(encoding="utf-8")
        self.assertIn("self._navigate('Settings')", ui_source)
        self.assertIn(".clicked.connect(", ui_source)

    def test_nav_target_on_a_non_clicked_widget_emits_nothing(self) -> None:
        pages, start_id = self._two_pages()
        # A QLabel has no "clicked" signal -- setting nav_target_page_id
        # on one must not produce a broken `.clicked.connect(...)` call.
        label_doc = DesignDocument(form_width=300, form_height=200)
        label_doc.add_widget("QLabel", x=0, y=0, width=50, height=20, object_name="lbl", properties={})
        label_payload = label_doc.to_dict()
        label_payload["root"]["children"][0]["nav_target_page_id"] = "settings"
        pages[start_id].design = label_payload

        result = generate_multipage_project_source(self.project, pages, start_id)

        ui_source = result.page_results[start_id].ui_file.read_text(encoding="utf-8")
        self.assertNotIn("_navigate", ui_source)


class ResolvePageClassNames(unittest.TestCase):
    """Must match generate_multipage_project_source()'s own class-name
    assignment exactly -- this is what lets MainWindow.
    action_generate_event_handler() (FR-014) find the right
    logic/<name>.py file for the active page without regenerating code."""

    def test_matches_the_class_names_a_real_generation_actually_writes(self) -> None:
        pages = {
            "a": PageEntry(name="Home", design=DesignDocument().to_dict()),
            "b": PageEntry(name="Settings", design=DesignDocument().to_dict()),
        }
        resolved = resolve_page_class_names(pages)

        tmp = tempfile.mkdtemp(prefix="pybeans_resolve_test_")
        try:
            project = make_project(Path(tmp))
            result = generate_multipage_project_source(project, pages, "a")
            for page_id, page_result in result.page_results.items():
                self.assertEqual(to_snake_case(resolved[page_id]) + ".py", page_result.logic_file.name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_migrated_page_resolves_to_its_override_not_a_fresh_name(self) -> None:
        pages = {"legacy": PageEntry(name="Main Page", design={}, codegen_identity_override="MyOldForm")}
        self.assertEqual(resolve_page_class_names(pages), {"legacy": "MyOldForm"})

    def test_duplicate_page_names_resolve_to_distinct_class_names(self) -> None:
        pages = {
            "a": PageEntry(name="Page", design={}),
            "b": PageEntry(name="Page", design={}),
        }
        resolved = resolve_page_class_names(pages)
        self.assertEqual(len(set(resolved.values())), 2)


class RealNavigationThroughGeneratedCode(unittest.TestCase):
    """Actually execs the generated project and drives real Qt signals
    through it, rather than trusting the generated source text alone."""

    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_multipage_exec_test_")
        self.root = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.project = make_project(self.root)

        home = PageEntry(name="Home", design=make_button_document("Go to Settings").to_dict())
        home.design["root"]["children"][0]["nav_target_page_id"] = "settings"
        settings = PageEntry(name="Settings", design=DesignDocument().to_dict())
        self.pages = {"home": home, "settings": settings}
        self.result = generate_multipage_project_source(self.project, self.pages, "home")

        self._orig_sys_path = list(sys.path)
        sys.path.insert(0, str(self.root))
        self.addCleanup(self._restore_sys_path)

    def _restore_sys_path(self) -> None:
        sys.path[:] = self._orig_sys_path
        for mod_name in list(sys.modules):
            if mod_name in ("ui", "logic", "main") or mod_name.startswith(("ui.", "logic.")):
                del sys.modules[mod_name]

    def test_start_page_shows_first_and_navigate_to_switches_the_stack(self) -> None:
        import main as generated_main  # the just-exec'd project's own main.py

        window = generated_main.MainWindow()
        self.addCleanup(window.deleteLater)

        self.assertIs(window._stack.currentWidget(), window._pages["Home"])
        window.navigate_to("Settings")
        self.assertIs(window._stack.currentWidget(), window._pages["Settings"])

    def test_clicking_the_wired_button_navigates_through_the_real_signal(self) -> None:
        import main as generated_main

        window = generated_main.MainWindow()
        self.addCleanup(window.deleteLater)

        home_page = window._pages["Home"]
        home_page.nav_button.click()

        self.assertIs(window._stack.currentWidget(), window._pages["Settings"])


if __name__ == "__main__":
    unittest.main()
