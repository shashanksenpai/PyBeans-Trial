"""
Tests for ui/ai_worker.py (NFR-004/CI-005): AIWorker runs a callable
off the GUI thread and delivers the result back on it. Needs PySide6 +
a QApplication. Run with a real display, or headlessly via
`QT_QPA_PLATFORM=offscreen python -m unittest tests.test_ai_worker`
(see CLAUDE.md's Testing section).
"""
from __future__ import annotations

import sys
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from pybeans.ui.ai_worker import AIWorker

_app = QApplication.instance() or QApplication([])


def _pump_until(predicate, timeout_s: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return False


class AIWorkerTests(unittest.TestCase):
    def test_success_path_emits_result(self) -> None:
        results = []
        worker = AIWorker(lambda: "hello")
        worker.succeeded.connect(results.append)
        worker.start()
        self.assertTrue(_pump_until(lambda: results), "succeeded never fired")
        self.assertEqual(results, ["hello"])

    def test_failure_path_emits_message_not_success(self) -> None:
        successes, failures = [], []

        def _boom():
            raise ValueError("kaboom")

        worker = AIWorker(_boom)
        worker.succeeded.connect(successes.append)
        worker.failed.connect(failures.append)
        worker.start()
        self.assertTrue(_pump_until(lambda: failures), "failed never fired")
        self.assertIn("kaboom", failures[0])
        self.assertEqual(successes, [])

    def test_task_runs_off_main_thread_result_delivered_on_main_thread(self) -> None:
        task_thread = {}
        slot_thread = {}

        def _task():
            task_thread["thread"] = threading.current_thread()
            return "ok"

        def _on_succeeded(_result):
            slot_thread["thread"] = threading.current_thread()

        worker = AIWorker(_task)
        worker.succeeded.connect(_on_succeeded)
        worker.start()
        self.assertTrue(_pump_until(lambda: "thread" in slot_thread))

        self.assertIsNot(task_thread["thread"], threading.main_thread())
        self.assertIs(slot_thread["thread"], threading.main_thread())


if __name__ == "__main__":
    unittest.main()
