"""
Application Settings dialog (FR-027): theme, auto-save interval,
default project location, AI provider settings, editor preferences.
"""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QDialog, QFormLayout, QVBoxLayout, QHBoxLayout, QComboBox, QSpinBox,
    QLineEdit, QPushButton, QFileDialog, QColorDialog, QDialogButtonBox, QCheckBox,
    QGroupBox, QLabel, QMessageBox,
)

from ...core.app_database import AppDatabase
from ...core.settings import AppSettings, EditorPreferences
from ...ai.provider import registry, CredentialStore, AIProviderError
from .. import canvas_theme

_CUSTOM_GRID_COLOR_LABEL = "Custom…"


class SettingsDialog(QDialog):
    def __init__(
        self, settings: AppSettings, credential_store: CredentialStore,
        app_db: AppDatabase, parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("PyBeans Settings")
        self.setMinimumWidth(460)
        self._settings = settings
        self._credential_store = credential_store
        self._app_db = app_db

        # -- General ---------------------------------------------------
        self.theme_combo = QComboBox(self)
        self.theme_combo.addItems(["light", "dark"])
        self.theme_combo.setCurrentText(settings.theme)

        self.autosave_spin = QSpinBox(self)
        self.autosave_spin.setRange(10, 3600)
        self.autosave_spin.setSuffix(" sec")
        self.autosave_spin.setValue(settings.autosave_interval_seconds)

        self.default_location_edit = QLineEdit(self)
        self.default_location_edit.setText(settings.default_project_location or "")
        browse_btn = QPushButton("Browse…", self)
        browse_btn.clicked.connect(self._browse_default_location)
        location_row = QHBoxLayout()
        location_row.addWidget(self.default_location_edit)
        location_row.addWidget(browse_btn)

        general_form = QFormLayout()
        general_form.addRow("Theme:", self.theme_combo)
        general_form.addRow("Auto-save interval:", self.autosave_spin)
        general_form.addRow("Default project location:", location_row)
        general_group = QGroupBox("General", self)
        general_group.setLayout(general_form)

        # -- Editor preferences -----------------------------------------
        prefs = settings.editor_preferences
        self.snap_checkbox = QCheckBox("Snap to grid", self)
        self.snap_checkbox.setChecked(prefs.snap_to_grid)
        self.grid_size_spin = QSpinBox(self)
        self.grid_size_spin.setRange(1, 100)
        self.grid_size_spin.setValue(prefs.grid_size)
        self.guides_checkbox = QCheckBox("Show alignment guides", self)
        self.guides_checkbox.setChecked(prefs.show_alignment_guides)

        self.grid_color_combo = QComboBox(self)
        self.grid_color_combo.addItems(list(canvas_theme.GRID_COLOR_PRESETS))
        self.grid_color_combo.addItem(_CUSTOM_GRID_COLOR_LABEL)
        self._custom_grid_color = ""
        self.grid_color_combo.setCurrentIndex(self._initial_grid_color_index(prefs.grid_color))
        self.grid_color_combo.currentTextChanged.connect(self._on_grid_color_choice_changed)

        editor_form = QFormLayout()
        editor_form.addRow(self.snap_checkbox)
        editor_form.addRow("Grid size:", self.grid_size_spin)
        editor_form.addRow(self.guides_checkbox)
        editor_form.addRow("Grid color:", self.grid_color_combo)
        editor_group = QGroupBox("Editor", self)
        editor_group.setLayout(editor_form)

        # -- AI provider ---------------------------------------------------
        self.provider_combo = QComboBox(self)
        self.provider_combo.addItems(registry.available())
        self.api_key_edit = QLineEdit(self)
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText("Stored securely via OS keyring, never in plain text")

        ai_form = QFormLayout()
        ai_form.addRow("Provider:", self.provider_combo)
        ai_form.addRow("API Key:", self.api_key_edit)
        ai_note = QLabel(
            "NFR-012: keys are stored via your OS credential manager "
            "(Keychain / Credential Manager / Secret Service), not in project files."
        )
        ai_note.setWordWrap(True)
        ai_note.setStyleSheet("color: gray; font-size: 11px;")
        ai_form.addRow(ai_note)
        ai_group = QGroupBox("AI Assistant", self)
        ai_group.setLayout(ai_form)

        # -- buttons -----------------------------------------------------
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(general_group)
        layout.addWidget(editor_group)
        layout.addWidget(ai_group)
        layout.addWidget(buttons)

    def _browse_default_location(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Select Default Project Location", self.default_location_edit.text())
        if chosen:
            self.default_location_edit.setText(chosen)

    def _initial_grid_color_index(self, saved_grid_color: str) -> int:
        """Which combo entry matches the already-saved grid_color: a
        preset if it's an exact hex match, "Custom..." (with the swatch
        remembered) if it's a value the presets don't cover, else the
        first entry ("Theme Default") for an empty/never-set value."""
        preset_names = list(canvas_theme.GRID_COLOR_PRESETS)
        if not saved_grid_color:
            return 0
        for index, name in enumerate(preset_names):
            if canvas_theme.GRID_COLOR_PRESETS[name].lower() == saved_grid_color.lower():
                return index
        self._custom_grid_color = saved_grid_color
        return len(preset_names)  # the "Custom…" entry, added right after the presets

    def _on_grid_color_choice_changed(self, text: str) -> None:
        if text != _CUSTOM_GRID_COLOR_LABEL:
            return
        initial = QColor(self._custom_grid_color) if self._custom_grid_color else canvas_theme.current().GRID_COLOR
        color = QColorDialog.getColor(initial, self, "Choose Grid Color")
        if color.isValid():
            self._custom_grid_color = color.name()
        elif not self._custom_grid_color:
            # Cancelled with nothing picked yet -- don't leave "Custom…"
            # selected with no actual color behind it.
            self.grid_color_combo.setCurrentIndex(0)

    def _selected_grid_color(self) -> str:
        choice = self.grid_color_combo.currentText()
        if choice == _CUSTOM_GRID_COLOR_LABEL:
            return self._custom_grid_color
        return canvas_theme.GRID_COLOR_PRESETS[choice]

    def _on_accept(self) -> None:
        self._settings.theme = self.theme_combo.currentText()
        self._settings.autosave_interval_seconds = self.autosave_spin.value()
        if self.default_location_edit.text().strip():
            self._settings.default_project_location = self.default_location_edit.text().strip()
        self._settings.editor_preferences = EditorPreferences(
            snap_to_grid=self.snap_checkbox.isChecked(),
            grid_size=self.grid_size_spin.value(),
            show_alignment_guides=self.guides_checkbox.isChecked(),
            grid_color=self._selected_grid_color(),
        )

        if self.api_key_edit.text().strip():
            provider_id = self.provider_combo.currentText()
            try:
                self._credential_store.set_api_key(provider_id, self.api_key_edit.text().strip())
            except AIProviderError as exc:
                # Non-fatal: other settings still save, key just wasn't persisted.
                QMessageBox.warning(self, "Could Not Save API Key", str(exc))
            else:
                # Phase 6: this is the minimum wiring needed for AIManager
                # to ever know which provider to configure() -- the
                # ai_configuration table already existed (SRS 9.4) but
                # nothing wrote to it until now.
                provider_cls = registry.get(provider_id)
                self._app_db.upsert_ai_provider_config(
                    provider_id, provider_cls.display_name, is_default=True,
                )

        self.accept()
