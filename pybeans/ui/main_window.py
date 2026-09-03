"""
MainWindow: application shell.

Wires together ProjectManager (core/project.py), AppDatabase/AppSettings
(core/app_database.py, core/settings.py), the DesignDocument (Phase 2),
and the UI components listed in SRS 6.1: Menu Bar, Toolbar, Project
Explorer, Widget Toolbox, Design Canvas, Property Inspector, Object
Hierarchy, AI Assistant Panel, Output Console, Status Bar.

All eight SRS modules are wired here: Project Management (FR-001..006),
Design Canvas (FR-007..012), AI Assistant (FR-013..016), Code
Generation (FR-017..019), Live Preview + Run (FR-020..021), Database
Integration (FR-022..023), Export/Packaging (FR-024..025), and Undo/
Redo (FR-026) -- this was the last phase built (Phase 7). Only the
Output Console dock still uses the placeholders.py stub
(OutputConsolePanel isn't tied to a not-yet-built SRS module, unlike
the AI panel it originally sat alongside).
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QKeySequence, QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QApplication, QInputDialog, QMainWindow, QDockWidget, QFileDialog, QMessageBox,
    QMenu, QProgressDialog, QStackedWidget, QToolButton, QWidget,
)

from .. import __version__
from ..core.project import (
    ProjectManager, ProjectSettings, ProjectError, InvalidProjectNameError,
    ProjectAlreadyExistsError, MissingRequiredFieldError, InsufficientStorageError,
    PermissionDeniedError, ProjectLoadError,
)
from ..core.app_database import AppDatabase
from ..core.settings import AppSettings
from ..ai.assistant import (
    AssistantError, apply_generated_widgets, build_error_assistance_messages,
    build_event_handler_messages, build_explain_messages, build_ui_generation_messages,
    extract_handler_method, handler_method_name, parse_generated_widgets,
)
from ..ai.logic_patcher import (
    LogicPatchError, find_existing_method, get_top_level_block_source,
    insert_or_replace_method, insert_signal_connection, list_top_level_defs,
)
from ..ai.provider import AIManager, CredentialStore
from ..codegen.python_generator import derive_class_name, to_snake_case
from ..codegen.service import (
    CodeGenError, generate_multipage_project_source, generate_table_source, resolve_page_class_names,
)
from ..database.manager import DatabaseError, DatabaseManager
from ..database.models import ColumnSchema, SchemaError, TableSchema, is_crud_eligible
from ..export.service import ExportError, build_packaging_command, export_project

from . import app_icon, canvas_theme, ide_theme
from .welcome_screen import WelcomeScreen
from .ai_worker import AIWorker
from .dialogs.new_project_dialog import NewProjectDialog
from .dialogs.new_table_dialog import NewTableDialog
from .dialogs.settings_dialog import SettingsDialog
from .dialogs.recovery_dialog import prompt_recover_project
from .panels.ai_assistant_panel import AIAssistantPanel
from .panels.database_panel import DatabasePanel
from .panels.project_explorer import ProjectExplorerPanel
from .panels.widget_toolbox import WidgetToolboxPanel
from .panels.property_inspector import PropertyInspectorPanel
from .panels.object_hierarchy import ObjectHierarchyPanel
from .panels.design_canvas import DesignCanvasPanel
from .panels.pages_panel import PagesPanel
from .panels.placeholders import OutputConsolePanel
from .preview import PreviewWindow
from .run_manager import ApplicationRunner

from ..core.pages import PageEntry, default_pages_data, pages_from_data
from ..design.model import DesignDocument, DesignError
from ..design.undo_stack import UndoStack
from ..design.widget_registry import CONTAINER_TYPES

logger = logging.getLogger("pybeans.ui.main_window")


class _QtLogHandler(logging.Handler):
    """Routes Python logging records into the Output Console dock."""

    def __init__(self, console: OutputConsolePanel) -> None:
        super().__init__()
        self._console = console
        self.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-8s %(name)s: %(message)s", "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._console.append_line(self.format(record))
        except RuntimeError:
            pass  # widget already destroyed during shutdown


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("PyBeans")
        icon = app_icon.load_icon()
        if icon is not None:
            self.setWindowIcon(icon)
        self.resize(1400, 900)

        # -- backing services --------------------------------------------
        self.project_manager = ProjectManager()
        self.app_db = AppDatabase()
        self.app_settings = AppSettings(self.app_db)
        self.credential_store = CredentialStore()
        self.ai_manager = AIManager(self.credential_store)
        self.database_manager = DatabaseManager()
        self._ai_workers: dict[str, AIWorker] = {}
        self._configure_ai_provider()

        self._autosave_timer = QTimer(self)
        self._autosave_timer.timeout.connect(self._on_autosave_tick)

        # -- central widget: welcome screen <-> workspace -----------------
        self.welcome_screen = WelcomeScreen(self)
        self.welcome_screen.new_project_requested.connect(self.action_new_project)
        self.welcome_screen.open_project_requested.connect(self.action_open_project)
        self.welcome_screen.recent_project_selected.connect(self._open_project_path)

        self.design_canvas = DesignCanvasPanel(
            grid_size=self.app_settings.editor_preferences.grid_size,
            snap_enabled=self.app_settings.editor_preferences.snap_to_grid,
            parent=self,
        )

        self.central_stack = QStackedWidget(self)
        self.central_stack.addWidget(self.welcome_screen)
        self.central_stack.addWidget(self.design_canvas)
        self.setCentralWidget(self.central_stack)

        # -- docks (UI-006: single main window, no separate popouts) ------
        self.project_explorer = ProjectExplorerPanel(self)
        self.widget_toolbox = WidgetToolboxPanel(self)
        self.database_panel = DatabasePanel(self)
        self.property_inspector = PropertyInspectorPanel(self)
        self.object_hierarchy = ObjectHierarchyPanel(self)
        self.pages_panel = PagesPanel(self)
        self.ai_panel = AIAssistantPanel(self)
        self.output_console = OutputConsolePanel(self)

        self._workspace_docks = [
            self._add_dock("Project Explorer", self.project_explorer, Qt.DockWidgetArea.LeftDockWidgetArea),
            self._add_dock("Widget Toolbox", self.widget_toolbox, Qt.DockWidgetArea.LeftDockWidgetArea),
            self._add_dock("Database", self.database_panel, Qt.DockWidgetArea.LeftDockWidgetArea),
            self._add_dock("Pages", self.pages_panel, Qt.DockWidgetArea.LeftDockWidgetArea),
            self._add_dock("Property Inspector", self.property_inspector, Qt.DockWidgetArea.RightDockWidgetArea),
            self._add_dock("Object Hierarchy", self.object_hierarchy, Qt.DockWidgetArea.RightDockWidgetArea),
        ]
        self._ai_panel_dock = self._add_dock("AI Assistant", self.ai_panel, Qt.DockWidgetArea.RightDockWidgetArea)
        self._output_console_dock = self._add_dock("Output Console", self.output_console, Qt.DockWidgetArea.BottomDockWidgetArea)
        self._workspace_docks.extend([self._ai_panel_dock, self._output_console_dock])

        # Phase 8 (per direct feedback, two rounds running: these docks
        # are meaningless on the landing page, and even inside the
        # workspace all seven at once read as clutter): every workspace
        # dock starts--and stays--hidden until the user opts in. Each
        # dock's own toggleViewAction() is exposed through both the
        # &View menu and the toolbar's "View" button (_build_toolbar())
        # so re-showing one is always one click away; a handful of
        # actions (Run Application, Generate Code) also self-reveal the
        # one dock they report through (e.g. Output Console) as a
        # progressive-disclosure convenience, not a re-opt-out of this.
        for dock in self._workspace_docks:
            dock.hide()

        # route app logging into the console dock
        logging.getLogger("pybeans").addHandler(_QtLogHandler(self.output_console))

        # -- Live Preview + Run (Phase 4, FR-020/FR-021) ------------------
        self._preview_window: PreviewWindow | None = None
        self._preview_refresh_timer = QTimer(self)
        self._preview_refresh_timer.setSingleShot(True)
        self._preview_refresh_timer.setInterval(300)
        self._preview_refresh_timer.timeout.connect(self._do_preview_refresh)

        self._runner = ApplicationRunner(self)
        self._runner.output_line.connect(self.output_console.append_line)
        self._runner.finished.connect(self._on_run_finished)
        self._runner.launch_failed.connect(self._on_run_launch_failed)

        # -- Package Application (Phase 7, FR-025) -- a second, independent
        # ApplicationRunner instance so a long-running PyInstaller build
        # can never be confused with (or blocked by) Run Application.
        self._packager = ApplicationRunner(self)
        self._packager.output_line.connect(self.output_console.append_line)
        self._packager.output_line.connect(self._on_package_output_for_progress)
        self._packager.finished.connect(self._on_package_finished)
        self._packager.launch_failed.connect(self._on_package_launch_failed)
        self._package_progress: QProgressDialog | None = None  # Phase 8: shown while packaging runs

        # -- Undo/Redo (Phase 7, FR-026) -- whole-document snapshot stack.
        # See design/undo_stack.py's docstring for why a snapshot model
        # (vs. per-operation commands) was chosen. Phase 8: undo history
        # is now per-page (self._undo_stacks), not project-wide -- a
        # shared stack would let Ctrl+Z after switching pages restore
        # the WRONG page's design. self.undo_stack is re-pointed at the
        # active page's own UndoStack instance in _load_page(); every
        # other self.undo_stack.* call site is unaffected since only
        # the reference target changes.
        self.undo_stack = UndoStack()
        self._undo_stacks: dict[str, UndoStack] = {}
        self._current_page_id: str | None = None
        self._restoring_document = False  # guards against re-recording our own undo/redo restores
        self._undo_commit_timer = QTimer(self)
        self._undo_commit_timer.setSingleShot(True)
        self._undo_commit_timer.setInterval(500)
        self._undo_commit_timer.timeout.connect(self._commit_undo_snapshot)

        # -- Design Canvas <-> Object Hierarchy <-> Property Inspector ----
        # (FR-007..012: selection and edits stay in sync across all three)
        self.design_canvas.selection_changed.connect(self._on_canvas_selection_changed)
        self.design_canvas.document_changed.connect(self._on_document_changed)
        self.design_canvas.geometry_committed.connect(self._schedule_preview_refresh)
        self.design_canvas.geometry_committed.connect(self._schedule_undo_commit)
        self.object_hierarchy.node_selected.connect(self._on_hierarchy_selection_changed)
        self.object_hierarchy.reparented.connect(self.design_canvas.reparent_item)
        self.property_inspector.node_changed.connect(self._on_property_changed)
        self.project_explorer.file_double_clicked.connect(self._on_project_file_double_clicked)

        # -- Pages (Phase 8 multi-page scope extension, core/pages.py) ----
        self.pages_panel.page_activated.connect(self._switch_to_page)
        self.pages_panel.page_add_requested.connect(self.action_add_page)
        self.pages_panel.page_delete_requested.connect(self.action_delete_page)
        self.pages_panel.page_renamed.connect(self.action_rename_page)
        self.pages_panel.set_start_page_requested.connect(self.action_set_start_page)

        # -- AI Assistant (Phase 6, FR-013..016) --------------------------
        self.ai_panel.generate_ui_requested.connect(self.action_generate_ui_from_prompt)
        self.ai_panel.generate_handler_requested.connect(self.action_generate_event_handler)
        self.ai_panel.file_selection_changed.connect(self._on_explain_file_selection_changed)
        self.ai_panel.explain_requested.connect(self.action_explain_code)
        self.ai_panel.explain_snippet_requested.connect(self.action_explain_snippet)
        self.ai_panel.error_assistance_requested.connect(self.action_get_error_assistance)

        self._build_menu_bar()
        self._build_toolbar()
        self.statusBar().showMessage("Ready")

        self._show_welcome()
        self._refresh_recent_projects()
        self._apply_autosave_interval()

    # ------------------------------------------------------------------
    # Layout helpers
    # ------------------------------------------------------------------
    def _add_dock(self, title: str, widget: QWidget, area: Qt.DockWidgetArea) -> QDockWidget:
        dock = QDockWidget(title, self)
        dock.setObjectName(f"dock_{title.replace(' ', '_').lower()}")
        dock.setWidget(widget)
        self.addDockWidget(area, dock)
        return dock

    def _build_menu_bar(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("&File")
        self._act_new = self._add_action(file_menu, "&New Project…", "Ctrl+N", self.action_new_project)
        self._act_open = self._add_action(file_menu, "&Open Project…", "Ctrl+O", self.action_open_project)
        self.recent_menu = file_menu.addMenu("Open &Recent")
        file_menu.addSeparator()
        self._act_save = self._add_action(file_menu, "&Save Project", "Ctrl+S", self.action_save_project)
        self._act_save_as = self._add_action(file_menu, "Save &As…", "Ctrl+Shift+S", self.action_save_project_as)
        file_menu.addSeparator()
        self._act_close_project = self._add_action(file_menu, "&Close Project", "Ctrl+Shift+W", self.action_close_project)
        file_menu.addSeparator()
        self._act_settings = self._add_action(file_menu, "&Settings…", None, self.action_open_settings)
        file_menu.addSeparator()
        self._add_action(file_menu, "E&xit", "Ctrl+Q", self.close)

        edit_menu = menu_bar.addMenu("&Edit")
        self._act_undo = self._add_action(edit_menu, "&Undo", QKeySequence.StandardKey.Undo, self.action_undo)
        self._act_redo = self._add_action(edit_menu, "&Redo", QKeySequence.StandardKey.Redo, self.action_redo)

        code_menu = menu_bar.addMenu("&Code")
        self._act_generate_code = self._add_action(code_menu, "&Generate Code", "Ctrl+G", self.action_generate_code)

        database_menu = menu_bar.addMenu("&Database")
        self._act_new_database = self._add_action(database_menu, "&New Database…", None, self.action_new_database)
        self._act_new_table = self._add_action(database_menu, "New &Table…", None, self.action_new_table)
        database_menu.addSeparator()
        self._act_generate_crud = self._add_action(database_menu, "&Generate CRUD", None, self.action_generate_crud)

        run_menu = menu_bar.addMenu("&Run")
        self._act_live_preview = self._add_action(run_menu, "&Live Preview", "Ctrl+R", self.action_live_preview)
        run_menu.addSeparator()
        self._act_run_app = self._add_action(run_menu, "Run &Application", "F5", self.action_run_application)
        self._act_stop_app = self._add_action(run_menu, "&Stop Application", "Shift+F5", self.action_stop_application)
        self._act_stop_app.setEnabled(False)

        export_menu = menu_bar.addMenu("&Export")
        self._act_export_project = self._add_action(export_menu, "&Export Project…", None, self.action_export_project)
        export_menu.addSeparator()
        self._act_package_app = self._add_action(export_menu, "&Package Application", None, self.action_package_application)
        self._act_stop_package = self._add_action(export_menu, "Stop &Packaging", None, self.action_stop_packaging)
        self._act_stop_package.setEnabled(False)

        ai_menu = menu_bar.addMenu("&AI")
        self._add_action(ai_menu, "Show AI Assistant &Panel", None, self._show_ai_panel)

        view_menu = menu_bar.addMenu("&View")
        for dock in self.findChildren(QDockWidget):
            view_menu.addAction(dock.toggleViewAction())

        help_menu = menu_bar.addMenu("&Help")
        self._add_action(help_menu, "&About PyBeans", None, self.action_about)

        self._set_project_actions_enabled(False)

    def _add_action(self, menu, text, shortcut, slot) -> QAction:
        action = QAction(text, self)
        if shortcut:
            action.setShortcut(shortcut)
        action.triggered.connect(slot)
        menu.addAction(action)
        return action

    def _build_toolbar(self) -> None:
        toolbar = self.addToolBar("Main")
        self._main_toolbar = toolbar
        toolbar.setMovable(False)
        toolbar.addAction(self._act_new)
        toolbar.addAction(self._act_open)
        toolbar.addAction(self._act_save)
        toolbar.addSeparator()
        toolbar.addAction(self._act_close_project)
        toolbar.addSeparator()
        toolbar.addAction(self._act_undo)
        toolbar.addAction(self._act_redo)
        toolbar.addSeparator()
        toolbar.addAction(self._act_run_app)
        toolbar.addAction(self._act_stop_app)
        toolbar.addSeparator()

        # Phase 8 (per direct feedback: the workspace docks all start
        # hidden now -- see __init__/_show_workspace() -- so this is
        # the "ribbon" affordance for re-showing them, alongside the
        # equivalent &View menu entries built in _build_menu_bar()).
        self._panels_button = QToolButton(toolbar)
        self._panels_button.setText("View")
        self._panels_button.setToolTip("Show or hide workspace panels")
        self._panels_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        panels_menu = QMenu(self._panels_button)
        for dock in self._workspace_docks:
            panels_menu.addAction(dock.toggleViewAction())
        self._panels_button.setMenu(panels_menu)
        toolbar.addWidget(self._panels_button)

    def _set_project_actions_enabled(self, enabled: bool) -> None:
        actions = (
            self._act_save, self._act_save_as, self._act_close_project,
            self._act_generate_code, self._act_live_preview, self._act_run_app,
            self._act_new_database, self._act_new_table, self._act_generate_crud,
            self._act_export_project, self._act_package_app,
        )
        for action in actions:
            action.setEnabled(enabled)
        if not enabled:
            self._act_undo.setEnabled(False)
            self._act_redo.setEnabled(False)

    def _show_welcome(self) -> None:
        self.central_stack.setCurrentWidget(self.welcome_screen)
        # Phase 8 (per direct feedback: "the ribbon part is not
        # required at the landing page... needed only when at
        # workspace"): the menu bar and toolbar aren't needed on the
        # landing page at all -- its own New/Open Project buttons
        # already cover those, and hiding them reclaims that vertical
        # space for the page itself. apply_landing_chrome() is kept as
        # a defensive no-visible-effect fallback (see its docstring)
        # in case either is ever shown again while landing is active.
        self.menuBar().setVisible(False)
        self._main_toolbar.setVisible(False)
        ide_theme.apply_landing_chrome(self.menuBar(), self._main_toolbar, self.statusBar())

    def _show_workspace(self) -> None:
        self.central_stack.setCurrentWidget(self.design_canvas)
        self.menuBar().setVisible(True)
        self._main_toolbar.setVisible(True)
        ide_theme.clear_landing_chrome(self.menuBar(), self._main_toolbar, self.statusBar())
        # Phase 8 (per direct feedback): the workspace tool docks
        # (Project Explorer, Widget Toolbox, Database, Property
        # Inspector, Object Hierarchy, AI Assistant, Output Console)
        # stay hidden here too -- they used to be force-shown on every
        # project open, which is exactly the clutter that was reported.
        # The user opts in per-dock via the View menu/toolbar button
        # instead (see _build_menu_bar()/_build_toolbar()).

    # ------------------------------------------------------------------
    # FR-001 Create New Project
    # ------------------------------------------------------------------
    def action_new_project(self) -> None:
        dialog = NewProjectDialog(default_location=self.app_settings.default_project_location, parent=self)
        while dialog.exec() == NewProjectDialog.DialogCode.Accepted:
            values = dialog.result_values
            try:
                settings = ProjectSettings(author=values["author"], description=values["description"])
                project = self.project_manager.create_project(
                    name=values["name"], parent_directory=values["location"], settings=settings,
                )
            except (
                InvalidProjectNameError, ProjectAlreadyExistsError,
                MissingRequiredFieldError, InsufficientStorageError,
                PermissionDeniedError, ProjectError,
            ) as exc:
                dialog.show_error(str(exc))
                continue  # A1/A2/A3/E1/E2/E3: let user correct and retry
            else:
                self._on_project_activated(project)
                return
        # dialog cancelled

    # ------------------------------------------------------------------
    # FR-002 Open Existing Project
    # ------------------------------------------------------------------
    def action_open_project(self) -> None:
        start_dir = self.app_settings.default_project_location or str(Path.home())
        chosen_dir = QFileDialog.getExistingDirectory(self, "Open Project", start_dir)
        if chosen_dir:
            self._open_project_path(chosen_dir)

    def _open_project_path(self, path: str) -> None:
        try:
            project = self.project_manager.open_project(path)
        except ProjectLoadError as exc:
            QMessageBox.critical(self, "Cannot Open Project", str(exc))
            self.app_db.remove_recent_project(path)
            self._refresh_recent_projects()
            return

        # UC-016: check for recoverable auto-saved data on open.
        snapshot = self.project_manager.find_recoverable_snapshot(project.root_path)
        if snapshot is not None:
            snapshot_time = datetime.fromtimestamp(snapshot.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
            if prompt_recover_project(project.name, snapshot_time, self):
                project = self.project_manager.recover_from_snapshot(snapshot, project.root_path)
            else:
                self.project_manager.discard_recovery(project.root_path)

        self._on_project_activated(project)

    def _on_project_activated(self, project) -> None:
        self.project_explorer.set_project_root(project.root_path)
        self.database_panel.set_project_root(project.root_path)
        self.ai_panel.set_explainable_files(self._discover_explainable_files(project.root_path))
        self.setWindowTitle(f"PyBeans — {project.name}")
        self.statusBar().showMessage(f"Project '{project.name}' opened at {project.root_path}", 5000)
        self._set_project_actions_enabled(True)

        # Phase 8 multi-page scope extension: project.data["pages"]/
        # ["start_page_id"] are always present here -- Project.from_dict()
        # runs every loaded project's data through migrate_project_data()
        # (core/pages.py), and create_project() seeds a fresh project
        # with default_pages_data() directly, so there's always at least
        # one valid page to open.
        self._undo_stacks = {}
        self._load_page(project.data["start_page_id"])
        self._refresh_pages_panel()

        self._show_workspace()
        self.app_db.add_recent_project(project.root_path, project.name)
        self._refresh_recent_projects()
        self._autosave_timer.start()

    def _refresh_pages_panel(self) -> None:
        project = self.project_manager.active_project
        if project is None:
            return
        names = {page_id: page.name for page_id, page in pages_from_data(project.data).items()}
        self.pages_panel.set_pages(names, project.data.get("start_page_id"), self._current_page_id)
        self.property_inspector.set_page_choices(names)

    def _load_page(self, page_id: str) -> None:
        """Loads `page_id`'s design into the canvas/hierarchy/inspector
        and points self.undo_stack at that page's own history --
        creating a fresh one, seeded from the just-loaded document, the
        first time this page is visited this session; a page visited
        again later keeps whatever history it already accumulated."""
        project = self.project_manager.active_project
        page_payload = project.data["pages"][page_id]
        design_payload = page_payload.get("design")
        document = DesignDocument.from_dict(design_payload) if design_payload else DesignDocument()

        self._current_page_id = page_id
        self._restoring_document = True
        try:
            self.design_canvas.load_document(document)
            self.object_hierarchy.set_document(document)
            self.property_inspector.set_selection(document, [])
        finally:
            self._restoring_document = False

        undo_stack = self._undo_stacks.get(page_id)
        if undo_stack is None:
            undo_stack = UndoStack()
            undo_stack.reset(document.to_dict())
            self._undo_stacks[page_id] = undo_stack
        self.undo_stack = undo_stack
        self._update_undo_redo_actions()

    def _switch_to_page(self, page_id: str) -> None:
        if page_id == self._current_page_id:
            return
        self._flush_pending_undo_commit()
        self._sync_design_to_project()
        self._load_page(page_id)
        self._refresh_pages_panel()
        self._schedule_preview_refresh()

    # ------------------------------------------------------------------
    # Phase 8 multi-page scope extension (core/pages.py)
    # ------------------------------------------------------------------
    def action_add_page(self) -> None:
        project = self.project_manager.active_project
        if project is None:
            return
        existing_names = {page.name for page in pages_from_data(project.data).values()}
        base_name, n = "New Page", 1
        name = base_name
        while name in existing_names:
            n += 1
            name = f"{base_name} {n}"

        page_id = uuid.uuid4().hex[:12]
        project.data["pages"][page_id] = PageEntry(name=name, design=DesignDocument().to_dict()).to_dict()
        self._switch_to_page(page_id)

    def action_delete_page(self, page_id: str) -> None:
        project = self.project_manager.active_project
        if project is None or page_id not in project.data["pages"]:
            return
        if len(project.data["pages"]) <= 1:
            QMessageBox.warning(self, "Delete Page", "A project must have at least one page.")
            return
        page_name = project.data["pages"][page_id]["name"]
        reply = QMessageBox.question(
            self, "Delete Page", f"Delete page '{page_name}'? This cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        del project.data["pages"][page_id]
        self._undo_stacks.pop(page_id, None)
        if project.data.get("start_page_id") == page_id:
            project.data["start_page_id"] = next(iter(project.data["pages"]))
        if self._current_page_id == page_id:
            self._current_page_id = None  # force _load_page to treat the fallback as a real switch
            self._load_page(project.data["start_page_id"])
        self._refresh_pages_panel()

    def action_rename_page(self, page_id: str, new_name: str) -> None:
        project = self.project_manager.active_project
        if project is None or page_id not in project.data["pages"]:
            return
        project.data["pages"][page_id]["name"] = new_name
        self._refresh_pages_panel()

    def action_set_start_page(self, page_id: str) -> None:
        project = self.project_manager.active_project
        if project is None or page_id not in project.data["pages"]:
            return
        project.data["start_page_id"] = page_id
        self._refresh_pages_panel()

    # ------------------------------------------------------------------
    # FR-003 Save / Save As
    # ------------------------------------------------------------------
    def action_save_project(self) -> None:
        self._sync_design_to_project()
        try:
            self.project_manager.save_project()
        except ProjectError as exc:
            QMessageBox.critical(self, "Save Failed", str(exc))
            return
        self.statusBar().showMessage("Project saved.", 3000)

    def action_save_project_as(self) -> None:
        project = self.project_manager.active_project
        if project is None:
            return
        self._sync_design_to_project()
        chosen_dir = QFileDialog.getExistingDirectory(self, "Save Project As — Choose Location", str(project.root_path.parent))
        if not chosen_dir:
            return
        try:
            new_project = self.project_manager.save_project_as(project, chosen_dir)
        except ProjectError as exc:
            QMessageBox.critical(self, "Save As Failed", str(exc))
            return
        self._on_project_activated(new_project)

    def action_close_project(self) -> None:
        """Phase 8 (per direct feedback: there was no way back to the
        landing page once a project was open): returns to the start
        screen without exiting PyBeans, after the same save-or-discard
        prompt closeEvent() already uses for app exit."""
        project = self.project_manager.active_project
        if project is None:
            return
        self._sync_design_to_project()
        reply = QMessageBox.question(
            self, "Save Before Closing?",
            f"Save changes to '{project.name}' before returning to the start screen?",
            QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Save,
        )
        if reply == QMessageBox.StandardButton.Cancel:
            return
        if reply == QMessageBox.StandardButton.Save:
            try:
                self.project_manager.save_project()
            except ProjectError as exc:
                QMessageBox.critical(self, "Save Failed", str(exc))
                return

        if self._preview_window is not None:
            self._preview_window.hide()
        self._runner.stop()
        self._packager.stop()
        self._autosave_timer.stop()
        self.project_manager.close_project()
        self.setWindowTitle("PyBeans")
        self._set_project_actions_enabled(False)
        self._show_welcome()
        self._refresh_recent_projects()

    def _sync_design_to_project(self) -> None:
        """Writes the canvas's live document back into the CURRENTLY
        ACTIVE page's own project.data["pages"][page_id]["design"]
        (Phase 8 multi-page scope extension) -- every caller of this
        method keeps working unchanged since the canvas always holds
        whichever page _load_page()/_switch_to_page() last loaded."""
        project = self.project_manager.active_project
        if project is not None and self.design_canvas.document is not None and self._current_page_id is not None:
            project.data["pages"][self._current_page_id]["design"] = self.design_canvas.document.to_dict()

    # ------------------------------------------------------------------
    # FR-017/FR-018/FR-019 Code Generation
    # ------------------------------------------------------------------
    def _generate_all_pages_source(self, project):
        """Phase 8 multi-page scope extension: regenerates every page's
        ui_<name>.py/logic/<name>.py plus ui/page_registry.py and
        main.py's QStackedWidget host (see codegen/service.py's
        generate_multipage_project_source). Shared by every action that
        needs current-on-disk generated code -- Generate Code, Run
        Application, Export, Package -- so a change on one page is
        never silently missing from a run/export triggered while a
        different page happens to be the one open on canvas.
        Returns None (having already shown the error dialog) on
        CodeGenError."""
        self._sync_design_to_project()
        try:
            result = generate_multipage_project_source(
                project, pages_from_data(project.data), project.data["start_page_id"],
            )
        except CodeGenError as exc:
            QMessageBox.critical(self, "Code Generation Failed", str(exc))
            return None
        for warning in result.warnings:
            logger.warning(warning)
        return result

    def action_generate_code(self) -> None:
        project = self.project_manager.active_project
        if project is None or self.design_canvas.document is None:
            return
        result = self._generate_all_pages_source(project)
        if result is None:
            return

        page_count = len(result.page_results)
        new_logic_count = sum(1 for r in result.page_results.values() if r.logic_file_created)
        detail = f"{new_logic_count} new logic file(s)" if new_logic_count else "logic unchanged"
        self.statusBar().showMessage(f"Generated {page_count} page(s) ({detail}).", 5000)

    # ------------------------------------------------------------------
    # FR-022/FR-023 Database Integration
    # ------------------------------------------------------------------
    def action_new_database(self) -> None:
        project = self.project_manager.active_project
        if project is None:
            return
        name = ""
        while True:
            name, ok = QInputDialog.getText(self, "New Database", "Database name:", text=name)
            if not ok:
                return
            name = name.strip()
            if not name:
                QMessageBox.warning(self, "New Database", "Database name is required.")
                continue
            try:
                self.database_manager.create_database(project.root_path, name)
            except DatabaseError as exc:
                QMessageBox.warning(self, "New Database", str(exc))
                continue
            break
        self.database_panel.refresh()
        self.statusBar().showMessage(f"Created database '{name}.db'.", 5000)

    def action_new_table(self) -> None:
        project = self.project_manager.active_project
        if project is None:
            return
        db_path = self.database_panel.selected_database_path()
        if db_path is None:
            self.statusBar().showMessage("Select a database first.", 4000)
            return

        dialog = NewTableDialog(self)
        while dialog.exec() == NewTableDialog.DialogCode.Accepted:
            values = dialog.result_values
            table = TableSchema(
                name=values["name"],
                columns=tuple(
                    ColumnSchema(
                        name=c["name"], sql_type=c["sql_type"],
                        primary_key=c["primary_key"], nullable=c["nullable"],
                    )
                    for c in values["columns"]
                ),
            )
            try:
                self.database_manager.create_table(db_path, table)
            except (SchemaError, DatabaseError) as exc:
                dialog.show_error(str(exc))
                continue
            break
        self.database_panel.refresh()

    def action_generate_crud(self) -> None:
        project = self.project_manager.active_project
        if project is None:
            return
        db_path = self.database_panel.selected_database_path()
        if db_path is None:
            self.statusBar().showMessage("Select a database first.", 4000)
            return
        table_names = self.database_panel.selected_table_names()
        if not table_names:
            self.statusBar().showMessage("Select one or more tables first.", 4000)
            return

        try:
            tables_by_name = {t.name: t for t in self.database_manager.list_tables(db_path)}
        except DatabaseError as exc:
            QMessageBox.critical(self, "Generate CRUD Failed", str(exc))
            return

        generated = 0
        skipped = []
        for name in table_names:
            table = tables_by_name.get(name)
            if table is None or not is_crud_eligible(table):
                skipped.append(name)
                continue
            generate_table_source(project, db_path, table)
            generated += 1

        self.database_panel.refresh()
        if skipped:
            self.statusBar().showMessage(
                f"Generated CRUD for {generated} table(s); skipped: {', '.join(skipped)}.", 6000,
            )
        else:
            self.statusBar().showMessage(f"Generated CRUD for {generated} table(s).", 5000)

    # ------------------------------------------------------------------
    # FR-013..016 AI Assistant
    # ------------------------------------------------------------------
    def _configure_ai_provider(self) -> None:
        """Reads the SRS-9.4 ai_configuration table (existing but,
        before Phase 6, never actually written to) for the user's
        chosen default provider, so AIManager.generate() has something
        to call. Invoked once at startup and again whenever Settings
        is accepted, since the AI provider isn't project-scoped."""
        default_provider = self.app_db.get_default_ai_provider()
        if default_provider is not None:
            self.ai_manager.configure(default_provider["provider_id"])

    def _ai_provider_ready(self) -> bool:
        provider = self.ai_manager.active_provider
        if provider is None or not provider.is_configured():
            QMessageBox.warning(
                self, "AI Assistant",
                "No AI provider is configured. Set one up in Settings first.",
            )
            return False
        return True

    def _show_ai_panel(self) -> None:
        self._ai_panel_dock.show()
        self._ai_panel_dock.raise_()

    def _start_ai_worker(self, key: str, task, on_success, on_failure) -> None:
        """Runs `task` (a zero-arg callable doing the actual network
        call) off the GUI thread (NFR-004/CI-005), then delivers its
        result back on the GUI thread via `on_success`/`on_failure`.
        `key` both identifies the worker for cleanup and acts as a
        same-action re-entrancy guard -- in practice this is largely
        redundant with set_busy(True) disabling every AI action button
        the moment any one worker starts, but it's cheap insurance."""
        if key in self._ai_workers:
            return
        self.ai_panel.set_busy(True)
        worker = AIWorker(task, self)
        worker.succeeded.connect(on_success)
        worker.failed.connect(on_failure)
        worker.finished.connect(lambda: self._on_ai_worker_finished(key, worker))
        self._ai_workers[key] = worker
        worker.start()

    def _on_ai_worker_finished(self, key: str, worker: AIWorker) -> None:
        self._ai_workers.pop(key, None)
        self.ai_panel.set_busy(False)
        worker.deleteLater()

    def _on_ai_failed(self, message: str) -> None:
        QMessageBox.warning(self, "AI Assistant", message)

    # ---- FR-013: Generate GUI from Natural Language --------------------
    def action_generate_ui_from_prompt(self, prompt: str) -> None:
        project = self.project_manager.active_project
        document = self.design_canvas.document
        if project is None or document is None or not prompt.strip():
            return
        if not self._ai_provider_ready():
            return

        messages = build_ui_generation_messages(prompt.strip())
        self._start_ai_worker(
            "generate_ui",
            lambda: self.ai_manager.generate(messages).text,
            self._on_generate_ui_succeeded,
            self._on_ai_failed,
        )

    def _on_generate_ui_succeeded(self, response_text: str) -> None:
        document = self.design_canvas.document
        if document is None:
            return
        try:
            batch = parse_generated_widgets(response_text)
        except AssistantError as exc:
            QMessageBox.warning(self, "Generate UI", str(exc))
            return

        parent_id = "root"
        selected = self.design_canvas.selected_node_ids()
        if len(selected) == 1:
            try:
                node = document.find(selected[0])
            except DesignError:
                node = None
            if node is not None and node.widget_type in CONTAINER_TYPES:
                parent_id = node.node_id

        created = apply_generated_widgets(document, parent_id, batch)
        self.design_canvas.sync_new_nodes(created, document.find(parent_id))

        detail = f"Added {len(created)} widget(s)."
        if batch.warnings:
            detail += f" {len(batch.warnings)} item(s) skipped -- see log."
            for warning in batch.warnings:
                logger.warning(warning)
        self.statusBar().showMessage(detail, 6000)

    # ---- FR-014: Generate Event Handler Code ---------------------------
    def action_generate_event_handler(self, node_id: str, signal_name: str) -> None:
        project = self.project_manager.active_project
        document = self.design_canvas.document
        if project is None or document is None:
            return
        if not self._ai_provider_ready():
            return
        try:
            node = document.find(node_id)
        except DesignError:
            return

        # Phase 8: derive_class_name(document) would always say
        # "MainWindow" (every DesignDocument.root defaults to that
        # object_name) -- the ACTIVE PAGE's real class name (and thus
        # its actual logic/<name>.py file) must come from the same
        # resolution generate_multipage_project_source() uses, or this
        # could silently patch a different page's logic file.
        class_names = resolve_page_class_names(pages_from_data(project.data))
        class_name = class_names.get(self._current_page_id) or derive_class_name(document)
        snake = to_snake_case(class_name)
        logic_file = project.root_path / "logic" / f"{snake}.py"
        if not logic_file.is_file():
            QMessageBox.warning(
                self, "Generate Event Handler",
                "No logic file exists yet -- use Code > Generate Code first.",
            )
            return

        source = logic_file.read_text(encoding="utf-8")
        handler_name = handler_method_name(node.object_name, signal_name)
        try:
            existing_range = find_existing_method(source, class_name, handler_name)
        except LogicPatchError as exc:
            QMessageBox.warning(self, "Generate Event Handler", str(exc))
            return

        if existing_range is not None:
            reply = QMessageBox.question(
                self, "Replace Existing Handler?",
                f"'{handler_name}' already exists in {logic_file.name}. Replace it?",
            )
            if reply != QMessageBox.StandardButton.Yes:
                return

        messages = build_event_handler_messages(node.widget_type, node.object_name, signal_name, source)

        def _on_success(response_text: str) -> None:
            self._apply_generated_handler(logic_file, class_name, node.object_name, signal_name, handler_name, response_text)

        self._start_ai_worker(
            "event_handler",
            lambda: self.ai_manager.generate(messages).text,
            _on_success,
            self._on_ai_failed,
        )

    def _apply_generated_handler(
        self, logic_file: Path, class_name: str, object_name: str, signal_name: str,
        handler_name: str, response_text: str,
    ) -> None:
        try:
            method_source = extract_handler_method(response_text, handler_name)
            current_source = logic_file.read_text(encoding="utf-8")
            current_range = find_existing_method(current_source, class_name, handler_name)
            new_source = insert_or_replace_method(current_source, class_name, method_source, current_range)
            connection_line = f"self.{object_name}.{signal_name}.connect(self.{handler_name})"
            new_source, connection_added = insert_signal_connection(new_source, class_name, connection_line)
            logic_file.write_text(new_source, encoding="utf-8")
        except (AssistantError, LogicPatchError) as exc:
            QMessageBox.warning(self, "Generate Event Handler", str(exc))
            return

        detail = f"Added '{handler_name}' to {logic_file.name}."
        if not connection_added:
            detail += " (signal connection already existed.)"
        self.statusBar().showMessage(detail, 5000)

    # ---- FR-015: Explain Generated Code ---------------------------------
    def _discover_explainable_files(self, root_path: Path) -> list[Path]:
        files = []
        main_file = root_path / "main.py"
        if main_file.is_file():
            files.append(main_file)
        for subdir in ("ui", "logic", "data"):
            dir_path = root_path / subdir
            if dir_path.is_dir():
                files.extend(sorted(dir_path.glob("*.py")))
        return files

    def _on_explain_file_selection_changed(self, file_path) -> None:
        if not file_path:
            self.ai_panel.set_functions_for_current_file([])
            return
        try:
            names = list_top_level_defs(Path(file_path).read_text(encoding="utf-8"))
        except (OSError, LogicPatchError):
            names = []
        self.ai_panel.set_functions_for_current_file(names)

    def action_explain_code(self, file_path: str, function_name) -> None:
        if not self._ai_provider_ready():
            return
        try:
            source = Path(file_path).read_text(encoding="utf-8")
        except OSError as exc:
            QMessageBox.warning(self, "Explain Code", f"Could not read '{file_path}': {exc}")
            return

        if function_name:
            try:
                code_text = get_top_level_block_source(source, function_name)
            except LogicPatchError as exc:
                QMessageBox.warning(self, "Explain Code", str(exc))
                return
            context_label = f"{Path(file_path).name}, function '{function_name}'"
        else:
            code_text, context_label = source, Path(file_path).name

        messages = build_explain_messages(code_text, context_label)
        self._start_ai_worker(
            "explain", lambda: self.ai_manager.generate(messages).text,
            self.ai_panel.show_explanation, self._on_ai_failed,
        )

    def action_explain_snippet(self, snippet: str) -> None:
        if not snippet.strip() or not self._ai_provider_ready():
            return
        messages = build_explain_messages(snippet, "pasted snippet")
        self._start_ai_worker(
            "explain", lambda: self.ai_manager.generate(messages).text,
            self.ai_panel.show_explanation, self._on_ai_failed,
        )

    # ---- FR-016: AI Error Assistance -------------------------------------
    def action_get_error_assistance(self) -> None:
        if not self._ai_provider_ready():
            return
        recent_output = self.output_console.recent_text()
        if not recent_output.strip():
            QMessageBox.information(self, "Fix Errors", "No recent output to diagnose.")
            return
        messages = build_error_assistance_messages(recent_output)
        self._start_ai_worker(
            "fix_errors", lambda: self.ai_manager.generate(messages).text,
            self.ai_panel.show_error_diagnosis, self._on_ai_failed,
        )

    # ------------------------------------------------------------------
    # FR-020 Live Preview
    # ------------------------------------------------------------------
    def action_live_preview(self) -> None:
        project = self.project_manager.active_project
        document = self.design_canvas.document
        if project is None or document is None:
            return
        if self._preview_window is None:
            self._preview_window = PreviewWindow(self)
        self._preview_window.setWindowTitle(f"Live Preview — {project.name}")
        self._do_preview_refresh()
        self._preview_window.show()
        self._preview_window.raise_()
        self._preview_window.activateWindow()

    def _schedule_preview_refresh(self) -> None:
        if self._preview_window is None or not self._preview_window.isVisible():
            return
        self._preview_refresh_timer.start()

    def _do_preview_refresh(self) -> None:
        document = self.design_canvas.document
        if self._preview_window is None or document is None:
            return
        self._preview_window.refresh(document)

    # ------------------------------------------------------------------
    # FR-021 Run Application
    # ------------------------------------------------------------------
    def action_run_application(self) -> None:
        project = self.project_manager.active_project
        if project is None or self.design_canvas.document is None:
            return
        # Phase 8: the FULL multi-page app is (re)generated and run here
        # (not just the active page's document) so page-to-page
        # navigation wired via the Property Inspector's Navigation
        # group can actually be exercised end-to-end -- Live Preview
        # stays single-page/fast-iteration on purpose (action_live_preview).
        if self._generate_all_pages_source(project) is None:
            return

        self._output_console_dock.show()
        self._output_console_dock.raise_()
        self.output_console.append_line(f"--- Running {project.name} ---")
        self._act_run_app.setEnabled(False)
        self._act_stop_app.setEnabled(True)
        self._runner.start(project.root_path)

    def action_stop_application(self) -> None:
        self._runner.stop()

    def _on_run_finished(self, exit_code: int) -> None:
        self.output_console.append_line(f"--- Process exited with code {exit_code} ---")
        self._act_run_app.setEnabled(True)
        self._act_stop_app.setEnabled(False)
        self.statusBar().showMessage(f"Application exited with code {exit_code}.", 5000)

    def _on_run_launch_failed(self, message: str) -> None:
        self.output_console.append_line(f"--- {message} ---")
        self._act_run_app.setEnabled(True)
        self._act_stop_app.setEnabled(False)
        QMessageBox.critical(self, "Run Failed", message)

    # ------------------------------------------------------------------
    # FR-024 Export Project / FR-025 Package Application
    # ------------------------------------------------------------------
    def action_export_project(self) -> None:
        project = self.project_manager.active_project
        if project is None or self.design_canvas.document is None:
            return
        # UC-015 <<include>> UC-010: ensure code is current -- every
        # page, per Phase 8, not just the one open on canvas.
        if self._generate_all_pages_source(project) is None:
            return

        chosen_dir = QFileDialog.getExistingDirectory(
            self, "Export Project — Choose Destination", str(project.root_path.parent),
        )
        if not chosen_dir:
            return
        destination = Path(chosen_dir)

        overwrite = False
        if destination.exists() and any(destination.iterdir()):
            reply = QMessageBox.question(
                self, "Export Project",
                f"'{destination}' is not empty. Overwrite its contents?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            overwrite = True

        # Phase 8: export is a synchronous filesystem copy with no
        # granular per-file progress signal from export_project() --
        # an indeterminate (busy) bar is the honest thing to show
        # rather than a fabricated percentage. No cancel button: a
        # copy interrupted mid-way would leave a half-written
        # destination, which is worse than just waiting it out.
        progress = QProgressDialog(f"Exporting to {destination}…", None, 0, 0, self)
        progress.setWindowTitle("Export Project")
        progress.setWindowModality(Qt.WindowModality.WindowModal)
        progress.setMinimumDuration(0)
        progress.show()
        QApplication.processEvents()
        try:
            result = export_project(project, destination, overwrite=overwrite)
        except ExportError as exc:
            progress.close()
            QMessageBox.critical(self, "Export Failed", str(exc))
            return
        progress.close()

        self.app_db.record_export(project.root_path, result.destination, "export")
        self.statusBar().showMessage(f"Exported project to {result.destination}.", 6000)

    def action_package_application(self) -> None:
        project = self.project_manager.active_project
        if project is None or self.design_canvas.document is None:
            return
        if self._packager.is_running():
            return
        if self._generate_all_pages_source(project) is None:
            return
        try:
            program, arguments, working_dir = build_packaging_command(project)
        except ExportError as exc:
            QMessageBox.critical(self, "Package Application Failed", str(exc))
            return

        self._output_console_dock.show()
        self._output_console_dock.raise_()
        self.output_console.append_line(f"--- Packaging {project.name} (this can take a while) ---")
        self._act_package_app.setEnabled(False)
        self._act_stop_package.setEnabled(True)

        # Phase 8: PyInstaller's own stdout has no clean percentage,
        # so this is indeterminate too -- but unlike Export, packaging
        # already streams real progress *text* (PyInstaller's stage
        # messages) via output_line, so the dialog's label is kept
        # live-updated with the latest line rather than a static
        # message. Cancel is wired to the real Stop Packaging action
        # (safe here, unlike mid-copy Export -- terminating a
        # subprocess is exactly what Stop Packaging already does).
        self._package_progress = QProgressDialog(f"Packaging {project.name}…", "Cancel", 0, 0, self)
        self._package_progress.setWindowTitle("Package Application")
        self._package_progress.setWindowModality(Qt.WindowModality.WindowModal)
        self._package_progress.setMinimumDuration(0)
        self._package_progress.canceled.connect(self.action_stop_packaging)
        self._package_progress.show()

        self._packager.start(working_dir, program=program, arguments=arguments)

    def action_stop_packaging(self) -> None:
        self._packager.stop()

    def _on_package_output_for_progress(self, line: str) -> None:
        if self._package_progress is not None and line.strip():
            self._package_progress.setLabelText(line.strip()[-200:])

    def _close_package_progress(self) -> None:
        # Real Qt behavior, not a hypothetical: QProgressDialog.close()
        # unconditionally emits `canceled` too (confirmed by inspection
        # -- closing programmatically, not just clicking Cancel, flips
        # wasCanceled() and fires the signal). Disconnect first so a
        # *successful* packaging run doesn't spuriously re-invoke
        # action_stop_packaging() on an already-finished process --
        # harmless (ApplicationRunner.stop() no-ops when nothing is
        # running) but semantically wrong to fire on a success path.
        if self._package_progress is not None:
            self._package_progress.canceled.disconnect(self.action_stop_packaging)
            self._package_progress.close()
            self._package_progress = None

    def _on_package_finished(self, exit_code: int) -> None:
        self._close_package_progress()
        self.output_console.append_line(f"--- Packaging exited with code {exit_code} ---")
        self._act_package_app.setEnabled(True)
        self._act_stop_package.setEnabled(False)
        project = self.project_manager.active_project
        if exit_code == 0 and project is not None:
            dist_dir = project.root_path / "dist"
            self.app_db.record_export(project.root_path, dist_dir, "package")
            self.statusBar().showMessage(f"Packaged application to {dist_dir}.", 6000)
        else:
            self.statusBar().showMessage(f"Packaging failed (exit code {exit_code}) -- see Output Console.", 6000)

    def _on_package_launch_failed(self, message: str) -> None:
        self._close_package_progress()
        self.output_console.append_line(f"--- {message} ---")
        self._act_package_app.setEnabled(True)
        self._act_stop_package.setEnabled(False)
        QMessageBox.critical(self, "Package Application Failed", message)

    # ------------------------------------------------------------------
    # FR-004 Auto Save
    # ------------------------------------------------------------------
    def _apply_autosave_interval(self) -> None:
        self._autosave_timer.setInterval(self.app_settings.autosave_interval_seconds * 1000)

    def _on_autosave_tick(self) -> None:
        project = self.project_manager.active_project
        if project is None:
            return
        self._sync_design_to_project()
        snapshot_path = self.project_manager.autosave(project)
        if snapshot_path and snapshot_path.exists():
            self.app_db.record_autosave_session(project.root_path, snapshot_path)
            logger.debug("Auto-saved '%s'", project.name)

    # ------------------------------------------------------------------
    # Settings / About / misc
    # ------------------------------------------------------------------
    def action_open_settings(self) -> None:
        dialog = SettingsDialog(self.app_settings, self.credential_store, self.app_db, parent=self)
        if dialog.exec() == SettingsDialog.DialogCode.Accepted:
            self._apply_autosave_interval()
            prefs = self.app_settings.editor_preferences
            self.design_canvas.set_grid_size(prefs.grid_size)
            self.design_canvas.set_snap_enabled(prefs.snap_to_grid)
            self._configure_ai_provider()
            self._apply_theme()

    def _apply_theme(self) -> None:
        """Re-applies the IDE chrome + canvas theme live after Settings
        is accepted (Phase 8) -- app.py's run() does the equivalent at
        startup, before a QApplication instance is reachable here."""
        theme = self.app_settings.theme
        app = QApplication.instance()
        if app is not None:
            ide_theme.apply_ide_theme(app, theme)
        canvas_theme.set_theme(theme)
        canvas_theme.set_grid_color_override(self.app_settings.editor_preferences.grid_color)
        self.design_canvas.scene.update()

    def action_about(self) -> None:
        QMessageBox.about(
            self, "About PyBeans",
            f"PyBeans v{__version__}\n\n"
            f"AI-Powered Low-Code Python GUI Builder.\n"
            f"Built on PySide6.",
        )

    # ------------------------------------------------------------------
    # FR-026 Undo / Redo
    # ------------------------------------------------------------------
    def action_undo(self) -> None:
        self._flush_pending_undo_commit()
        payload = self.undo_stack.undo()
        if payload is None:
            return
        self._restore_document_snapshot(payload)
        self.statusBar().showMessage("Undo.", 2000)

    def action_redo(self) -> None:
        self._flush_pending_undo_commit()
        payload = self.undo_stack.redo()
        if payload is None:
            return
        self._restore_document_snapshot(payload)
        self.statusBar().showMessage("Redo.", 2000)

    def _restore_document_snapshot(self, payload: dict) -> None:
        document = DesignDocument.from_dict(payload)
        self._restoring_document = True
        try:
            self.design_canvas.load_document(document)
            self.object_hierarchy.set_document(document)
            self.property_inspector.set_selection(document, [])
        finally:
            self._restoring_document = False
        self._schedule_preview_refresh()
        self._update_undo_redo_actions()

    def _schedule_undo_commit(self) -> None:
        """
        Debounced so a burst of edits (e.g. every keystroke in a
        multiline_text Property Inspector field -- see
        PropertyInspectorPanel._make_property_field's QTextEdit case)
        collapses into one undo step instead of one per keystroke.
        Real single commits (drag-release, spinbox editingFinished,
        etc.) already only fire once, so this just adds a small,
        unnoticeable delay for them.
        """
        if self._restoring_document:
            return  # our own undo()/redo()/project-load restore, not a new edit
        self._undo_commit_timer.start()

    def _flush_pending_undo_commit(self) -> None:
        """Commits any pending debounced edit immediately, so undo()/redo()
        always navigates from a snapshot that matches the canvas's actual
        current state -- otherwise a Ctrl+Z pressed within the debounce
        window would skip past the just-made edit instead of undoing it."""
        if self._undo_commit_timer.isActive():
            self._undo_commit_timer.stop()
            self._commit_undo_snapshot()

    def _commit_undo_snapshot(self) -> None:
        document = self.design_canvas.document
        if document is None:
            return
        self.undo_stack.push(document.to_dict())
        self._update_undo_redo_actions()

    def _update_undo_redo_actions(self) -> None:
        self._act_undo.setEnabled(self.undo_stack.can_undo)
        self._act_redo.setEnabled(self.undo_stack.can_redo)

    # ------------------------------------------------------------------
    # Design Canvas <-> Object Hierarchy <-> Property Inspector sync
    # ------------------------------------------------------------------
    def _on_canvas_selection_changed(self, node_ids: list[str]) -> None:
        document = self.design_canvas.document
        if document is None:
            return
        self.object_hierarchy.select_nodes(node_ids)
        self.property_inspector.set_selection(document, node_ids)
        self._update_ai_panel_selection(document, node_ids)

    def _on_hierarchy_selection_changed(self, node_ids: list[str]) -> None:
        document = self.design_canvas.document
        if document is None:
            return
        self.design_canvas.select_node(node_ids[0] if node_ids else None)
        self.property_inspector.set_selection(document, node_ids)
        self._update_ai_panel_selection(document, node_ids)

    def _update_ai_panel_selection(self, document: DesignDocument, node_ids: list[str]) -> None:
        node = None
        if len(node_ids) == 1:
            try:
                node = document.find(node_ids[0])
            except DesignError:
                node = None
        self.ai_panel.set_selected_widget(node)

    def _on_document_changed(self) -> None:
        self.object_hierarchy.refresh()
        self._schedule_preview_refresh()
        self._schedule_undo_commit()

    def _on_project_file_double_clicked(self, path: str) -> None:
        """Opens a Project Explorer file with the OS's default handler --
        PyBeans has no in-app source viewer/editor (not in the SRS's
        module list), so this hands off to whatever the user already
        has associated with the file type (VS Code, Notepad, etc.)."""
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            QMessageBox.warning(self, "Cannot Open File", f"No application is associated with:\n{path}")

    def _on_property_changed(self, node_id: str, kind: str) -> None:
        if kind == "geometry":
            self.design_canvas.sync_item_from_node(node_id)
        elif kind == "appearance":
            self.design_canvas.refresh_widget_appearance(node_id)
            self.design_canvas.sync_item_from_node(node_id)
        elif kind == "name":
            self.object_hierarchy.refresh()
        self._schedule_preview_refresh()
        self._schedule_undo_commit()

    def _refresh_recent_projects(self) -> None:
        entries = self.app_db.get_recent_projects()
        self.welcome_screen.set_recent_projects(entries)

        self.recent_menu.clear()
        if not entries:
            empty_action = QAction("(No recent projects)", self)
            empty_action.setEnabled(False)
            self.recent_menu.addAction(empty_action)
        for entry in entries:
            action = QAction(entry.project_name, self)
            action.setToolTip(entry.project_path)
            action.triggered.connect(lambda checked=False, p=entry.project_path: self._open_project_path(p))
            self.recent_menu.addAction(action)

    # ------------------------------------------------------------------
    def closeEvent(self, event: QCloseEvent) -> None:
        project = self.project_manager.active_project
        if project is not None:
            self._sync_design_to_project()
            reply = QMessageBox.question(
                self, "Save Before Closing?",
                f"Save changes to '{project.name}' before closing?",
                QMessageBox.StandardButton.Save | QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Save,
            )
            if reply == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
            if reply == QMessageBox.StandardButton.Save:
                try:
                    self.project_manager.save_project()
                except ProjectError as exc:
                    QMessageBox.critical(self, "Save Failed", str(exc))
                    event.ignore()
                    return
        # Only stop a running app / hide the preview once the close is
        # actually going through -- not above, before the Cancel check,
        # since killing the user's running app as a side effect of an
        # aborted close (Cancel) would be a surprising regression.
        if self._preview_window is not None:
            self._preview_window.hide()
        self._runner.shutdown()
        self._packager.shutdown()
        event.accept()
