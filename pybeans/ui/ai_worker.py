"""
AIWorker (NFR-004, CI-005): runs a blocking AI call off the GUI thread
so the application stays responsive during a request, per FR-013..016's
shared requirement.

One small, generic QThread reused by all four AI features instead of
threading logic being written four times. The callable passed in must
do pure computation/network I/O only -- never touch a QWidget/
QGraphicsScene/DesignDocument; all mutation happens in the succeeded/
failed slot, which Qt's queued cross-thread signal delivery guarantees
runs on the thread that constructed this AIWorker (the GUI thread),
not the worker OS thread run() executes on.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal

logger = logging.getLogger("pybeans.ui.ai_worker")


class AIWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, task: Callable[[], Any], parent=None) -> None:
        super().__init__(parent)
        self._task = task

    def run(self) -> None:
        try:
            result = self._task()
        except Exception as exc:  # surfaced to the UI, never crashes the app
            logger.warning("AI request failed: %s", exc)
            self.failed.emit(str(exc))
        else:
            self.succeeded.emit(result)
