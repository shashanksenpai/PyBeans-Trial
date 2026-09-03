"""
Tests for FR-024 Export Python Project and FR-025 Package Application
(pybeans/export/service.py). Pure Python, no PySide6/PyInstaller
required -- build_packaging_command only computes the command line, it
never spawns PyInstaller. Run with:
`python -m unittest tests.test_export_service`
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
from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec
from pybeans.export.service import (
    EXPORT_REQUIREMENTS, ExportError, build_packaging_command,
    export_project, safe_app_name,
)


def make_project(root_path: Path, name: str = "TestProject") -> Project:
    now = datetime.now(timezone.utc).isoformat()
    return Project(
        project_id="test-project", name=name, root_path=root_path,
        created_at=now, modified_at=now, settings=ProjectSettings(),
    )


def make_document() -> DesignDocument:
    doc = DesignDocument(form_width=400, form_height=300)
    props = get_spec("QPushButton").default_properties()
    doc.add_widget("QPushButton", x=10, y=10, width=100, height=30,
                    object_name="button1", properties=props)
    return doc


class ExportProject(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_export_test_")
        self.root = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.project = make_project(self.root)

    def test_raises_without_generated_main(self) -> None:
        dest = self.root.parent / "export_out_no_main"
        self.addCleanup(shutil.rmtree, dest, ignore_errors=True)
        with self.assertRaises(ExportError):
            export_project(self.project, dest)

    def test_copies_main_and_generated_subdirs(self) -> None:
        generate_project_source(self.project, make_document())
        (self.project.root_path / "resources").mkdir(exist_ok=True)
        (self.project.root_path / "resources" / "icon.png").write_bytes(b"fake-png")

        dest = self.root.parent / "export_out"
        self.addCleanup(shutil.rmtree, dest, ignore_errors=True)
        result = export_project(self.project, dest)

        self.assertTrue((dest / "main.py").is_file())
        self.assertTrue((dest / "ui").is_dir())
        self.assertTrue((dest / "logic").is_dir())
        self.assertTrue((dest / "resources" / "icon.png").is_file())
        self.assertEqual(result.destination, dest.resolve())

    def test_generates_requirements_txt(self) -> None:
        generate_project_source(self.project, make_document())
        dest = self.root.parent / "export_out_reqs"
        self.addCleanup(shutil.rmtree, dest, ignore_errors=True)
        export_project(self.project, dest)
        self.assertEqual((dest / "requirements.txt").read_text(encoding="utf-8"), EXPORT_REQUIREMENTS)

    def test_excludes_ide_only_metadata(self) -> None:
        generate_project_source(self.project, make_document())
        (self.project.root_path / "project.pybeans.json").write_text("{}", encoding="utf-8")
        (self.project.root_path / ".pybeans" / "autosave").mkdir(parents=True, exist_ok=True)

        dest = self.root.parent / "export_out_no_ide"
        self.addCleanup(shutil.rmtree, dest, ignore_errors=True)
        export_project(self.project, dest)

        self.assertFalse((dest / "project.pybeans.json").exists())
        self.assertFalse((dest / ".pybeans").exists())

    def test_nonempty_destination_without_overwrite_raises(self) -> None:
        generate_project_source(self.project, make_document())
        dest = self.root.parent / "export_out_existing"
        dest.mkdir()
        (dest / "leftover.txt").write_text("stale", encoding="utf-8")
        self.addCleanup(shutil.rmtree, dest, ignore_errors=True)

        with self.assertRaises(ExportError):
            export_project(self.project, dest)

    def test_nonempty_destination_with_overwrite_succeeds(self) -> None:
        generate_project_source(self.project, make_document())
        dest = self.root.parent / "export_out_overwrite"
        dest.mkdir()
        (dest / "leftover.txt").write_text("stale", encoding="utf-8")
        self.addCleanup(shutil.rmtree, dest, ignore_errors=True)

        result = export_project(self.project, dest, overwrite=True)
        self.assertTrue((result.destination / "main.py").is_file())

    def test_exporting_onto_project_itself_raises(self) -> None:
        generate_project_source(self.project, make_document())
        with self.assertRaises(ExportError):
            export_project(self.project, self.project.root_path)

    def test_reexport_replaces_stale_subdir_contents(self) -> None:
        generate_project_source(self.project, make_document())
        dest = self.root.parent / "export_out_stale_subdir"
        self.addCleanup(shutil.rmtree, dest, ignore_errors=True)
        export_project(self.project, dest)
        (dest / "ui" / "stale_leftover.py").write_text("# stale", encoding="utf-8")

        export_project(self.project, dest, overwrite=True)
        self.assertFalse((dest / "ui" / "stale_leftover.py").exists())


class SafeAppName(unittest.TestCase):
    def test_sanitizes_spaces_and_punctuation(self) -> None:
        self.assertEqual(safe_app_name("My Cool App!"), "My_Cool_App")

    def test_empty_name_falls_back(self) -> None:
        self.assertEqual(safe_app_name("   "), "app")

    def test_already_safe_name_untouched(self) -> None:
        self.assertEqual(safe_app_name("MyApp_2"), "MyApp_2")


class BuildPackagingCommand(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_package_test_")
        self.root = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.project = make_project(self.root, name="My App")

    def test_raises_without_generated_main(self) -> None:
        with self.assertRaises(ExportError):
            build_packaging_command(self.project)

    def test_returns_python_module_invocation(self) -> None:
        generate_project_source(self.project, make_document())
        program, arguments, working_dir = build_packaging_command(self.project)
        self.assertEqual(program, sys.executable)
        self.assertEqual(working_dir, self.project.root_path)
        self.assertEqual(arguments[:3], ["-m", "PyInstaller", "main.py"])
        self.assertIn("My_App", arguments)  # sanitized --name value present

    def test_onefile_and_windowed_flags_default_on(self) -> None:
        generate_project_source(self.project, make_document())
        _, arguments, _ = build_packaging_command(self.project)
        self.assertIn("--onefile", arguments)
        self.assertIn("--windowed", arguments)

    def test_flags_omitted_when_disabled(self) -> None:
        generate_project_source(self.project, make_document())
        _, arguments, _ = build_packaging_command(self.project, one_file=False, windowed=False)
        self.assertNotIn("--onefile", arguments)
        self.assertNotIn("--windowed", arguments)

    def test_add_data_included_only_for_nonempty_existing_dirs(self) -> None:
        generate_project_source(self.project, make_document())
        (self.project.root_path / "resources").mkdir(exist_ok=True)
        (self.project.root_path / "resources" / "icon.png").write_bytes(b"x")
        # database/ exists (PROJECT_SUBDIRS-created by a real project) but empty here
        _, arguments, _ = build_packaging_command(self.project)
        add_data_values = [
            arguments[i + 1] for i, a in enumerate(arguments) if a == "--add-data"
        ]
        self.assertTrue(any(v.startswith("resources") for v in add_data_values))
        self.assertFalse(any(v.startswith("database") for v in add_data_values))


if __name__ == "__main__":
    unittest.main()
