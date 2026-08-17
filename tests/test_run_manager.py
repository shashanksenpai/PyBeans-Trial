"""
Tests for Run Application (FR-021): ApplicationRunner launches the real
generated project as a child process and can be stopped independently
of PyBeans itself (NFR-008 process isolation).

Needs PySide6 + a QApplication, and spawns a real Python subprocess
running a generated project. Run headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_run_manager`
-- the env var is inherited by the child process too, since the
generated main.py builds a real QApplication (see CLAUDE.md's Testing
section).
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from pybeans.codegen.service import generate_project_source
from pybeans.core.project import Project, ProjectSettings
from pybeans.design.model import DesignDocument
from pybeans.design.widget_registry import get_spec
import pybeans.ui.run_manager as run_manager_module
from pybeans.ui.run_manager import ApplicationRunner

_app = QApplication.instance() or QApplication([])


def make_project(root_path: Path) -> Project:
    now = datetime.now(timezone.utc).isoformat()
    return Project(
        project_id="test-project", name="TestProject", root_path=root_path,
        created_at=now, modified_at=now, settings=ProjectSettings(),
    )


def make_document() -> DesignDocument:
    doc = DesignDocument(form_width=400, form_height=300)
    props = get_spec("QPushButton").default_properties()
    doc.add_widget("QPushButton", x=10, y=10, width=100, height=30,
                    object_name="button1", properties=props)
    return doc


def _pump_until(predicate, timeout_s: float = 10.0) -> bool:
    """QProcess signals are async -- they only arrive while the event
    loop is spinning, which plain unittest never does on its own."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return False


class ApplicationRunnerLifecycle(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.mkdtemp(prefix="pybeans_run_test_")
        self.root = Path(self._tmp)
        self.addCleanup(shutil.rmtree, self._tmp, ignore_errors=True)
        self.project = make_project(self.root)
        generate_project_source(self.project, make_document())
        self.runner = ApplicationRunner()
        self.addCleanup(self.runner.shutdown)

    def test_start_launches_a_running_process_and_stop_terminates_it(self) -> None:
        self.runner.start(self.project.root_path)
        self.assertTrue(_pump_until(self.runner.is_running), "process never reported running")

        self.runner.stop()
        self.assertTrue(
            _pump_until(lambda: not self.runner.is_running(), timeout_s=15.0),
            "process never reported stopped",
        )

    def test_finished_signal_fires_with_an_exit_code(self) -> None:
        results: list[int] = []
        self.runner.finished.connect(results.append)

        self.runner.start(self.project.root_path)
        self.assertTrue(_pump_until(self.runner.is_running), "process never reported running")

        self.runner.stop()
        self.assertTrue(_pump_until(lambda: results, timeout_s=15.0), "finished signal never fired")
        self.assertEqual(len(results), 1)

    def test_launch_failed_reported_when_interpreter_is_missing(self) -> None:
        # Point the runner at a nonexistent executable so QProcess hits
        # FailedToStart -- a real missing-main.py would still start a
        # real Python process (and fail via a normal nonzero exit), so
        # this is the only reliable way to exercise this specific path.
        original_executable = run_manager_module.sys.executable
        run_manager_module.sys.executable = str(self.root / "no-such-python.exe")
        self.addCleanup(setattr, run_manager_module.sys, "executable", original_executable)

        failures: list[str] = []
        self.runner.launch_failed.connect(failures.append)

        self.runner.start(self.project.root_path)
        self.assertTrue(_pump_until(lambda: failures, timeout_s=5.0), "launch_failed never fired")
        self.assertFalse(self.runner.is_running())


if __name__ == "__main__":
    unittest.main()
