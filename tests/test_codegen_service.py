"""
Tests for FR-019 (regenerate without clobbering user-written logic) and
the atomic-write mechanics of codegen/service.py. Pure Python, no
PySide6 -- run directly: python tests/test_codegen_service.py
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pybeans.codegen.service import generate_project_source
from pybeans.core.project import Project, ProjectSettings
from pybeans.design import theme
from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec


def make_project(root_path: Path) -> Project:
    now = datetime.now(timezone.utc).isoformat()
    return Project(
        project_id="test-project", name="TestProject", root_path=root_path,
        created_at=now, modified_at=now, settings=ProjectSettings(),
    )


def make_document() -> DesignDocument:
    doc = DesignDocument(form_width=400, form_height=300)
    props = get_spec("QPushButton").default_properties()
    props["text"] = "Click me"
    doc.add_widget("QPushButton", x=10, y=10, width=100, height=30,
                    object_name="button1", properties=props)
    return doc


class GenerateProjectSource(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_codegen_test_")
        self.root = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.project = make_project(self.root)

    def test_first_generation_creates_ui_logic_and_main(self) -> None:
        result = generate_project_source(self.project, make_document())
        self.assertTrue(result.ui_file.is_file())
        self.assertTrue(result.logic_file.is_file())
        self.assertTrue(result.main_file.is_file())
        self.assertTrue(result.logic_file_created)
        self.assertTrue(result.main_file_created)

    def test_main_file_seeds_the_default_theme(self) -> None:
        # Phase 8 Unit 3.
        result = generate_project_source(self.project, make_document())
        main_source = result.main_file.read_text(encoding="utf-8")
        self.assertIn("app.setStyleSheet(", main_source)
        self.assertIn("QToolTip", main_source)

    def test_ui_file_seeds_the_form_background(self) -> None:
        result = generate_project_source(self.project, make_document())
        ui_source = result.ui_file.read_text(encoding="utf-8")
        self.assertIn(theme.FORM_QSS, ui_source)

    def test_regeneration_preserves_hand_edited_logic_file(self) -> None:
        result = generate_project_source(self.project, make_document())
        custom_content = "# hand-written logic\ndef custom_handler():\n    return 42\n"
        result.logic_file.write_text(custom_content, encoding="utf-8")

        doc2 = make_document()
        props = get_spec("QLabel").default_properties()
        props["text"] = "New Label"
        doc2.add_widget("QLabel", x=10, y=50, width=100, height=24,
                         object_name="label1", properties=props)
        result2 = generate_project_source(self.project, doc2)

        self.assertFalse(result2.logic_file_created)
        self.assertEqual(result2.logic_file.read_text(encoding="utf-8"), custom_content)
        self.assertIn("label1", result2.ui_file.read_text(encoding="utf-8"))

    def test_main_file_also_preserved_on_regeneration(self) -> None:
        result = generate_project_source(self.project, make_document())
        custom_main = "# custom startup\n"
        result.main_file.write_text(custom_main, encoding="utf-8")

        result2 = generate_project_source(self.project, make_document())
        self.assertFalse(result2.main_file_created)
        self.assertEqual(result2.main_file.read_text(encoding="utf-8"), custom_main)

    def test_no_tmp_files_left_behind(self) -> None:
        generate_project_source(self.project, make_document())
        leftovers = list(self.root.rglob("*.tmp"))
        self.assertEqual(leftovers, [])

    def test_init_files_created_once(self) -> None:
        generate_project_source(self.project, make_document())
        ui_init = self.root / "ui" / "__init__.py"
        logic_init = self.root / "logic" / "__init__.py"
        self.assertTrue(ui_init.is_file())
        self.assertTrue(logic_init.is_file())

        ui_init.write_text("# custom marker\n", encoding="utf-8")
        generate_project_source(self.project, make_document())
        self.assertEqual(ui_init.read_text(encoding="utf-8"), "# custom marker\n")


if __name__ == "__main__":
    unittest.main()
