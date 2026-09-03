"""
PyBeans' own editor (menus/docks/toolbars/status bar/panel controls)
light/dark theme.

Phase 8 scope extension (not in docs/SRS.md, though UI-002 ["The
interface shall support light and dark themes"] is): wires up
`AppSettings.theme`, which has been stored/settable since Phase 1 but
never actually applied anywhere (confirmed by inspection -- app.py's
`run()` never read it). This is the IDE's own chrome; the Design
Canvas gets its matching palette from ui/canvas_theme.py, and the
*generated/exported apps a user builds* get their own separate default
visual theme (pybeans/design/theme.py, a later Phase 8 unit) -- three
different, deliberately independent theming surfaces.

Applied at the QApplication level (`app.setStyleSheet(...)`), so a
single stylesheet cascades to every widget in every dock, not just
top-level chrome -- Qt stylesheets inherit down the widget tree unless
a more specific rule overrides them.
"""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

# Python's own brand colors (python.org's visual identity -- the two
# blues and the yellow from the Python logo). Used as *accent* colors
# in both themes -- selection highlights, dock title bars, a focus
# ring -- deliberately not as dominant fill colors, so the app still
# reads as "light" or "dark" first and "built on Python" second.
_PY_BLUE = "#306998"
_PY_BLUE_LIGHT = "#4B8BBE"
_PY_YELLOW = "#FFD43B"

# Shared between both themes so the branding touch is identical in
# each -- only the base background/text colors below differ.
_ACCENT_QSS = f"""
QWidget {{
    selection-background-color: {_PY_BLUE_LIGHT};
    selection-color: #ffffff;
}}
QMenuBar::item:selected {{
    background-color: {_PY_BLUE};
    color: #ffffff;
}}
QMenu::item:selected {{
    background-color: {_PY_BLUE};
    color: #ffffff;
}}
QDockWidget::title {{
    background-color: {_PY_BLUE};
    color: #ffffff;
    padding: 4px;
}}
QToolBar {{
    border-bottom: 2px solid {_PY_YELLOW};
}}
QPushButton:focus, QLineEdit:focus, QComboBox:focus {{
    border: 2px solid {_PY_YELLOW};
}}
QTreeView::item:selected, QListView::item:selected, QTableView::item:selected {{
    background-color: {_PY_BLUE};
    color: #ffffff;
}}
"""

# "light" used to be an empty stylesheet (pure native styling, no
# override at all). It's now the accent touch alone, layered onto
# native/Fusion-default light backgrounds -- everything not named
# above (base widget background/text, buttons, scrollbars, ...) stays
# whatever Fusion's own light rendering already looks like.
_LIGHT_QSS = _ACCENT_QSS

_DARK_QSS = _ACCENT_QSS + """
QWidget {
    background-color: #2b2b2b;
    color: #e8e8e8;
}
QMainWindow, QDialog {
    background-color: #2b2b2b;
}
QMenuBar {
    background-color: #333333;
    color: #e8e8e8;
}
QMenu {
    background-color: #333333;
    border: 1px solid #4a4a4a;
}
QToolBar {
    background-color: #333333;
    spacing: 4px;
}
QStatusBar {
    background-color: #333333;
    color: #cfcfcf;
}
QDockWidget {
    color: #e8e8e8;
    titlebar-close-icon: none;
}
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {
    background-color: #3a3a3a;
    color: #e8e8e8;
    border: 1px solid #4a4a4a;
    border-radius: 3px;
    padding: 2px;
}
QPushButton {
    background-color: #454545;
    color: #e8e8e8;
    border: 1px solid #565656;
    border-radius: 3px;
    padding: 4px 10px;
}
QPushButton:hover {
    background-color: #505050;
}
QPushButton:pressed {
    background-color: #3a3a3a;
}
QTreeView, QListView, QTableView {
    background-color: #333333;
    color: #e8e8e8;
    alternate-background-color: #383838;
}
QHeaderView::section {
    background-color: #3a3a3a;
    color: #e8e8e8;
    border: 1px solid #4a4a4a;
}
QGroupBox {
    border: 1px solid #4a4a4a;
    border-radius: 3px;
    margin-top: 8px;
}
QGroupBox::title {
    subcontrol-origin: margin;
    padding: 0 4px;
}
QScrollBar:vertical, QScrollBar:horizontal {
    background-color: #2b2b2b;
}
QScrollBar::handle {
    background-color: #4a4a4a;
    border-radius: 3px;
}
"""
# _ACCENT_QSS is prepended (not appended) in _DARK_QSS. Qt merges
# non-conflicting properties from multiple rule blocks matching the
# same selector -- e.g. QToolBar appears in both blocks here, accent's
# `border-bottom` and dark's `background-color`/`spacing` are
# different properties, so both apply together. Only an actual
# property conflict would need "last one wins" ordering; there isn't
# one between these two blocks today, but keep accent last if that
# ever changes, so branding always wins.

_THEMES = {"light": _LIGHT_QSS, "dark": _DARK_QSS}


def apply_ide_theme(app: QApplication, theme: str) -> None:
    """Applies PyBeans' own light/dark editor chrome. Raises ValueError
    for anything other than "light"/"dark" -- AppSettings.theme already
    validates this the same way, so an invalid name here means a bug,
    not bad user input."""
    if theme not in _THEMES:
        raise ValueError(f"Unknown IDE theme '{theme}'. Expected one of {sorted(_THEMES)}.")

    # Real bug, found only by the user testing an actual on-screen
    # Windows window (not by any headless/offscreen test, which
    # doesn't use the native theme engine at all and so can't see
    # this): Qt's native platform styles (Windows' "windowsvista"/
    # "windows11") render many controls -- buttons, combo boxes, tab
    # bars, scrollbars -- through the OS's own UxTheme APIs, which
    # silently ignore most QSS color/background-color rules on those
    # controls. "Fusion" is Qt's own cross-platform style and is the
    # one Qt itself recommends whenever an app relies on stylesheets
    # for its look -- it actually paints every property a stylesheet
    # sets, on every platform, so light mode's now-nonempty accent-only
    # stylesheet (see _LIGHT_QSS) still renders correctly instead of
    # silently no-opping. Set unconditionally here (not just for
    # "dark") so both themes -- and Unit 1's per-widget
    # background_color/text_color styling, which has the same
    # native-style blind spot -- render reliably everywhere.
    app.setStyle("Fusion")

    app.setStyleSheet(_THEMES[theme])

    # setStyleSheet() alone doesn't reliably force already-rendered
    # widgets to drop stale cached styling -- confirmed against a real
    # window, not just headless tests: switching from dark back to
    # light left every already-shown widget still rendering dark until
    # explicitly unpolished/repolished. Qt's per-widget style cache
    # only fully invalidates this way, not on a bare stylesheet-string
    # change. Iterating every widget (not just top-level windows)
    # guarantees dock contents/nested children pick it up too.
    for widget in app.allWidgets():
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()


# --------------------------------------------------------------------
# Landing-page chrome: the welcome screen (welcome_screen.py) is
# always the same near-black cyberpunk background, deliberately
# independent of the user's chosen light/dark IDE theme -- it's a
# fixed branding treatment, not something that should follow a
# preference. But that meant a *light*-themed menu bar/toolbar/status
# bar sitting directly above the always-dark landing page read as a
# visibly jarring seam (found via a real screenshot, not guessed).
# Forcing those three widgets to match the landing page while it's
# showing, and reverting when it isn't, fixes the seam without making
# the landing page itself follow the IDE theme.
# --------------------------------------------------------------------
_LANDING_CHROME_QSS = """
QMenuBar {
    background-color: #08080f;
    color: #dbe7ee;
}
QMenuBar::item:selected {
    background-color: #163049;
}
QToolBar {
    background-color: #08080f;
    border: none;
    spacing: 4px;
}
QStatusBar {
    background-color: #08080f;
    color: #6b8494;
}
"""


def apply_landing_chrome(menu_bar, toolbar, status_bar) -> None:
    """A widget's own setStyleSheet() takes precedence over the
    QApplication-level stylesheet's rules for the same selectors, so
    this cleanly overrides apply_ide_theme()'s choice for just these
    three widgets without touching the stored theme or anything else
    onscreen."""
    menu_bar.setStyleSheet(_LANDING_CHROME_QSS)
    toolbar.setStyleSheet(_LANDING_CHROME_QSS)
    status_bar.setStyleSheet(_LANDING_CHROME_QSS)


def clear_landing_chrome(menu_bar, toolbar, status_bar) -> None:
    """Reverts to whatever apply_ide_theme()'s app-level stylesheet
    already specifies for these widgets -- an empty per-widget
    stylesheet falls back to the cascade, it doesn't force "no style"."""
    menu_bar.setStyleSheet("")
    toolbar.setStyleSheet("")
    status_bar.setStyleSheet("")
