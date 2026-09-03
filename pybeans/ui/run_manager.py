"""
Run Application (FR-021, UC-014): launches the real generated project
(main.py + hand-written logic/) as a child process, so a crash or hang
in the user's own generated app can never take PyBeans down with it
(NFR-008), and the user can cleanly terminate it.

Unlike Live Preview (preview.py, FR-020, in-process/no disk I/O), Run
exercises the actual on-disk project -- including hand-written
logic/<name>.py -- so it needs a real, independently-killable OS
process rather than an in-process exec().

ApplicationRunner also backs Package Application (FR-025): its
`program`/`arguments` parameters default to `main.py` under
`sys.executable` (Run's original, only use), but main_window.py reuses
this same class to run PyInstaller for packaging too, rather than
duplicating this file's buffered-line-splitting / Windows
console-window-hiding / terminate-then-kill-grace-period logic in a
second class -- FR-025's "packaging progress shall be displayed" and
"packaging failures shall provide diagnostic information" are exactly
what this class already gives Run Application for free.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

logger = logging.getLogger("pybeans.ui.run_manager")

_TERMINATE_GRACE_MS = 3000
_CREATE_NO_WINDOW = 0x08000000


class ApplicationRunner(QObject):
    """Wraps a single QProcess running an external program, streaming its
    output line-by-line. Defaults to `sys.executable main.py` (Run
    Application's use); pass `program`/`arguments` to run something else
    (Package Application's PyInstaller invocation)."""

    output_line = Signal(str)
    finished = Signal(int)       # exit code
    launch_failed = Signal(str)  # e.g. interpreter or main.py missing

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: QProcess | None = None
        self._stdout_buf = ""
        self._stderr_buf = ""
        self._launch_description = ""  # for the launch_failed message

    def is_running(self) -> bool:
        return self._process is not None and self._process.state() != QProcess.ProcessState.NotRunning

    def start(self, working_directory: Path, program: str | None = None, arguments: list[str] | None = None) -> None:
        if self.is_running():
            return
        self._stdout_buf = ""
        self._stderr_buf = ""

        resolved_program = program or sys.executable
        resolved_arguments = list(arguments) if arguments is not None else ["main.py"]
        self._launch_description = f"{resolved_program} {' '.join(resolved_arguments)} in {working_directory}"

        process = QProcess(self)
        process.setProgram(resolved_program)
        process.setArguments(resolved_arguments)
        process.setWorkingDirectory(str(working_directory))

        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUTF8", "1")
        process.setProcessEnvironment(env)

        if sys.platform == "win32" and hasattr(process, "setCreateProcessArgumentsModifier"):
            # Spawning python.exe (not pythonw.exe) from a GUI process
            # otherwise briefly flashes a console window even though
            # stdout/stderr are piped, not inherited. Not exposed by
            # every PySide6 build, hence the hasattr guard.
            def _no_console_window(args) -> None:
                args.flags |= _CREATE_NO_WINDOW
            process.setCreateProcessArgumentsModifier(_no_console_window)

        process.readyReadStandardOutput.connect(self._on_stdout)
        process.readyReadStandardError.connect(self._on_stderr)
        process.errorOccurred.connect(self._on_error)
        process.finished.connect(self._on_finished)

        self._process = process
        process.start()

    def stop(self) -> None:
        """
        Async terminate for the interactive Stop button: request a
        graceful shutdown, then force-kill after a grace period if the
        child hasn't responded -- QProcess.terminate() on Windows posts
        WM_CLOSE, which a hung child (e.g. blocked on its own modal
        dialog) may never act on.
        """
        process = self._process
        if process is None or process.state() == QProcess.ProcessState.NotRunning:
            return
        process.terminate()
        QTimer.singleShot(_TERMINATE_GRACE_MS, lambda: self._kill_if_still_running(process))

    def _kill_if_still_running(self, process: QProcess) -> None:
        if process.state() != QProcess.ProcessState.NotRunning:
            process.kill()

    def shutdown(self) -> None:
        """Blocking terminate for MainWindow.closeEvent -- guarantees no
        orphaned process survives PyBeans exiting."""
        process = self._process
        if process is None or process.state() == QProcess.ProcessState.NotRunning:
            return
        process.terminate()
        if not process.waitForFinished(2000):
            process.kill()
            process.waitForFinished(1000)

    def _on_stdout(self) -> None:
        process = self._process
        if process is None:
            return
        text = bytes(process.readAllStandardOutput()).decode("utf-8", errors="replace")
        self._stdout_buf = self._emit_complete_lines(self._stdout_buf + text)

    def _on_stderr(self) -> None:
        process = self._process
        if process is None:
            return
        text = bytes(process.readAllStandardError()).decode("utf-8", errors="replace")
        self._stderr_buf = self._emit_complete_lines(self._stderr_buf + text)

    def _emit_complete_lines(self, buffered: str) -> str:
        *complete, remainder = buffered.split("\n")
        for line in complete:
            self.output_line.emit(line)
        return remainder

    def _on_error(self, error: QProcess.ProcessError) -> None:
        process = self._process
        if error != QProcess.ProcessError.FailedToStart or process is None:
            return  # other error kinds (Crashed, etc.) are reported via _on_finished's exit status
        message = f"Failed to launch {self._launch_description}"
        logger.error(message)
        self._process = None
        process.deleteLater()
        self.launch_failed.emit(message)

    def _on_finished(self, exit_code: int, exit_status: QProcess.ExitStatus) -> None:
        if exit_status == QProcess.ExitStatus.CrashExit:
            logger.warning("Generated application crashed (exit code %s)", exit_code)
        if self._stdout_buf:
            self.output_line.emit(self._stdout_buf)
        if self._stderr_buf:
            self.output_line.emit(self._stderr_buf)
        self._stdout_buf = ""
        self._stderr_buf = ""
        process, self._process = self._process, None
        if process is not None:
            process.deleteLater()
        self.finished.emit(exit_code)
