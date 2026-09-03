"""
Application bootstrap: logging setup, QApplication construction, theme
application, and the NFR-001 startup-time self-check.
"""

from __future__ import annotations

import logging
import sys
import time

from PySide6.QtWidgets import QApplication

from .core.app_database import AppDatabase
from .core.constants import APP_NAME, APP_ORG, STARTUP_BUDGET_SECONDS, LOG_SUBDIR, app_data_dir
from .core.settings import AppSettings
from .ui import app_icon, canvas_theme, hover_glow, ide_theme
from .ui.main_window import MainWindow

logger = logging.getLogger("pybeans.app")


def _configure_logging() -> None:
    """NFR-028/FR-028: timestamped logs supporting diagnostics."""
    log_dir = app_data_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "pybeans.log"

    root_logger = logging.getLogger("pybeans")
    root_logger.setLevel(logging.DEBUG)

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-8s %(name)s: %(message)s")
    )
    root_logger.addHandler(file_handler)

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setLevel(logging.WARNING)
    stream_handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
    root_logger.addHandler(stream_handler)


def run() -> int:
    """Entry point invoked by main.py. Returns the process exit code."""
    start_time = time.monotonic()

    _configure_logging()
    logger.info("Starting %s", APP_NAME)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_ORG)

    app_settings = AppSettings(AppDatabase())
    theme = app_settings.theme
    ide_theme.apply_ide_theme(app, theme)
    canvas_theme.set_theme(theme)
    canvas_theme.set_grid_color_override(app_settings.editor_preferences.grid_color)
    hover_glow.install(app)
    icon = app_icon.load_icon()
    if icon is not None:
        app.setWindowIcon(icon)

    window = MainWindow()
    window.show()

    elapsed = time.monotonic() - start_time
    logger.info("Startup completed in %.2fs", elapsed)
    if elapsed > STARTUP_BUDGET_SECONDS:
        logger.warning(
            "Startup took %.2fs, exceeding the %.0fs NFR-001 budget.",
            elapsed, STARTUP_BUDGET_SECONDS,
        )

    return app.exec()
