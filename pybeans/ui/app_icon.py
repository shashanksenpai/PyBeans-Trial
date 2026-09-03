"""
PyBeans' application icon -- Phase 8 scope extension. Shared between
`main_window.py` (window/taskbar icon via `setWindowIcon`) and
`welcome_screen.py` (the landing page's inline header icon) so the
"where is the icon file" logic lives in exactly one place.

The icon file itself isn't shipped in the repo -- it's provided by the
user. This repo has a genuinely confusing nested layout (repo root
`pybeans/` contains the importable package, also named `pybeans/`), so
"pybeans/resources/app_icon.png" has two equally-plausible readings --
confirmed a real point of confusion in practice, not a hypothetical
one. Both are checked, repo-root-relative first (the more natural
reading of "the pybeans folder" for someone browsing the project, not
the Python import system):
  - `<repo root>/resources/app_icon.png`          (repo-root-relative)
  - `<repo root>/pybeans/resources/app_icon.png`   (inside the package)
Every function here degrades gracefully to `None` when the file isn't
at either location yet, rather than raising -- an application icon is
cosmetic, never something that should be able to crash startup.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon, QPixmap

_ICON_FILENAME = "app_icon.png"


def icon_path() -> Path | None:
    """Path to the icon file if it exists at either candidate location, else None."""
    package_dir = Path(__file__).resolve().parent.parent  # .../pybeans/pybeans
    candidates = (
        package_dir.parent / "resources" / _ICON_FILENAME,  # .../pybeans/resources/app_icon.png
        package_dir / "resources" / _ICON_FILENAME,          # .../pybeans/pybeans/resources/app_icon.png
    )
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def load_icon() -> QIcon | None:
    path = icon_path()
    if path is None:
        return None
    icon = QIcon(str(path))
    return icon if not icon.isNull() else None


def load_pixmap(size: int) -> QPixmap | None:
    path = icon_path()
    if path is None:
        return None
    pixmap = QPixmap(str(path))
    if pixmap.isNull():
        return None
    return pixmap.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
