"""
MainWindow: application shell.

Wires together ProjectManager (core/project.py), AppDatabase/AppSettings
(core/app_database.py, core/settings.py), the DesignDocument (Phase 2),
and the UI components listed in SRS 6.1: Menu Bar, Toolbar, Project
Explorer, Widget Toolbox, Design Canvas, Property Inspector, Object
Hierarchy, AI Assistant Panel, Output Console, Status Bar.

Project Management (FR-001..006), the Design Canvas module
(FR-007..012), and Code Generation (FR-017..019) are functionally
complete here. The AI Assistant panel remains a placeholder
(ui/panels/placeholders.py).
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QKeySequence, QCloseEvent, QDesktopServices
from PySide6.QtWidgets import (
    QInputDialog, QMainWindow, QDockWidget, QFileDialog, QMessageBox,
    QStackedWidget, QWidget,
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
from ..codegen.service import CodeGenError, generate_project_source, generate_table_source
from ..database.manager import DatabaseError, DatabaseManager
from ..database.models import ColumnSchema, SchemaError, TableSchema, is_crud_eligible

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
from .panels.placeholders import OutputConsolePanel
from .preview import PreviewWindow
from .run_manager import ApplicationRunner

from ..design.model import DesignDocument, DesignError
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
        self.ai_panel = AIAssistantPanel(self)
        self.output_console = OutputConsolePanel(self)

        self._add_dock("Project Explorer", self.project_explorer, Qt.DockWidgetArea.LeftDockWidgetArea)
        self._add_dock("Widget Toolbox", self.widget_toolbox, Qt.DockWidgetArea.LeftDockWidgetArea)
        self._add_dock("Database", self.database_panel, Qt.DockWidgetArea.LeftDockWidgetArea)
        self._add_dock("Property Inspector", self.property_inspector, Qt.DockWidgetArea.RightDockWidgetArea)
        self._add_dock("Object Hierarchy", self.object_hierarchy, Qt.DockWidgetArea.RightDockWidgetArea)
        self._ai_panel_dock = self._add_dock("AI Assistant", self.ai_panel, Qt.DockWidgetArea.RightDockWidgetArea)
        self._output_console_dock = self._add_dock("Output Console", self.output_console, Qt.DockWidgetArea.BottomDockWidgetArea)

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

        # -- Design Canvas <-> Object Hierarchy <-> Property Inspector ----
        # (FR-007..012: selection and edits stay in sync across all three)
        self.design_canvas.selection_changed.connect(self._on_canvas_selection_changed)
        self.design_canvas.document_changed.connect(self._on_document_changed)
        self.design_canvas.geometry_committed.connect(self._schedule_preview_refresh)
        self.object_hierarchy.node_selected.connect(self._on_hierarchy_selection_changed)
        self.object_hierarchy.reparented.connect(self.design_canvas.reparent_item)
        self.property_inspector.node_changed.connect(self._on_property_changed)
        self.project_explorer.file_double_clicked.connect(self._on_project_file_double_clicked)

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
        self._act_settings = self._add_action(file_menu, "&Settings…", None, self.action_open_settings)
        file_menu.addSeparator()
        self._add_action(file_menu, "E&xit", "Ctrl+Q", self.close)

        edit_menu = menu_bar.addMenu("&Edit")
        self._act_undo = self._add_action(edit_menu, "&Undo", QKeySequence.StandardKey.Undo, self._not_yet_implemented)
        self._act_redo = self._add_action(edit_menu, "&Redo", QKeySequence.StandardKey.Redo, self._not_yet_implemented)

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
        toolbar.setMovable(False)
        toolbar.addAction(self._act_new)
        toolbar.addAction(self._act_open)
        toolbar.addAction(self._act_save)
        toolbar.addSeparator()
        toolbar.addAction(self._act_undo)
        toolbar.addAction(self._act_redo)
        toolbar.addSeparator()
        toolbar.addAction(self._act_run_app)
        toolbar.addAction(self._act_stop_app)

    def _set_project_actions_enabled(self, enabled: bool) -> None:
        actions = (
            self._act_save, self._act_save_as, self._act_undo, self._act_redo,
            self._act_generate_code, self._act_live_preview, self._act_run_app,
            self._act_new_database, self._act_new_table, self._act_generate_crud,
        )
        for action in actions:
            action.setEnabled(enabled)

    def _show_welcome(self) -> None:
        self.central_stack.setCurrentWidget(self.welcome_screen)

    def _show_workspace(self) -> None:
        self.central_stack.setCurrentWidget(self.design_canvas)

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

        design_payload = project.data.get("design")
        document = DesignDocument.from_dict(design_payload) if design_payload else DesignDocument()
        self.design_canvas.load_document(document)
        self.object_hierarchy.set_document(document)
        self.property_inspector.set_selection(document, [])

        self._show_workspace()
        self.app_db.add_recent_project(project.root_path, project.name)
        self._refresh_recent_projects()
        self._autosave_timer.start()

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

    def _sync_design_to_project(self) -> None:
        project = self.project_manager.active_project
        if project is not None and self.design_canvas.document is not None:
            project.data["design"] = self.design_canvas.document.to_dict()

    # ------------------------------------------------------------------
    # FR-017/FR-018/FR-019 Code Generation
    # ------------------------------------------------------------------
    def action_generate_code(self) -> None:
        project = self.project_manager.active_project
        document = self.design_canvas.document
        if project is None or document is None:
            return
        self._sync_design_to_project()
        try:
            result = generate_project_source(project, document)
        except CodeGenError as exc:
            QMessageBox.critical(self, "Code Generation Failed", str(exc))
            return

        for warning in result.warnings:
            logger.warning(warning)

        detail = "new logic file created" if result.logic_file_created else "logic file unchanged"
        self.statusBar().showMessage(f"Generated {result.ui_file.name} ({detail}).", 5000)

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

        class_name = derive_class_name(document)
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
        document = self.design_canvas.document
        if project is None or document is None:
            return
        self._sync_design_to_project()
        try:
            result = generate_project_source(project, document)
        except CodeGenError as exc:
            QMessageBox.critical(self, "Code Generation Failed", str(exc))
            return
        for warning in result.warnings:
            logger.warning(warning)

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

    def action_about(self) -> None:
        QMessageBox.about(
            self, "About PyBeans",
            f"PyBeans v{__version__}\n\n"
            f"AI-Powered Low-Code Python GUI Builder.\n"
            f"Built on PySide6.",
        )

    def _not_yet_implemented(self) -> None:
        self.statusBar().showMessage("This feature lands with the Code Generation / AI phase.", 4000)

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
        event.accept()
