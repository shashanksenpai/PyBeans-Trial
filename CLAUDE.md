# PyBeans

AI-powered low-code Python GUI builder targeting PySide6. Full spec: @docs/PROJECT_CONTEXT.md

## Stack & commands

- Python 3.12+, PySide6, SQLite, plain JSON project files
- Run: `pip install -r requirements.txt && python main.py`
- No `pytest` config — stdlib `unittest`, run with
  `python -m unittest discover tests`. Verify non-Qt modules with direct
  `python -c` assertions or a test file. Qt modules can now be run
  headlessly with `QT_QPA_PLATFORM=offscreen` (confirmed working this
  session) — no real display needed to actually instantiate/exercise
  widgets, which is a much stronger check than reading the PySide6 API
  and hoping; use it before claiming Qt-dependent code works.

## Architecture

- `pybeans/design/` — **framework-agnostic, zero PySide6 imports.**
  `WidgetNode`/`DesignDocument` (tree model), `widget_registry.py` (the
  12 MVP widget types), `alignment.py` (grid snap + alignment guides,
  pure math), `layout_engine.py` (h/v/grid/form auto-arrange, pure
  math). This boundary is load-bearing — don't let a PySide6 import
  creep into this package; it's what keeps the model unit-testable
  without a display and reusable if we ever target another GUI
  framework (SRS 2.1 explicitly wants this).
- `pybeans/core/` — project lifecycle (`project.py`: create/open/save/
  autosave/recover, all exception-per-failure-mode), app-level SQLite
  (`app_database.py`: recents/settings/AI config), `settings.py`.
- `pybeans/ai/` — pluggable `AIProvider` interface + registry
  (`provider.py`), Anthropic/OpenAI implementations in `providers/`.
  Provider SDKs are imported lazily inside `complete()`, not at module
  load, so installing PyBeans doesn't force every provider's SDK.
  `assistant.py` (FR-013..016, framework-agnostic) is the task layer on
  top — prompt builders + response parsers for Generate UI/Event
  Handlers/Explain/Fix Errors, calling through `AIManager.generate()`
  rather than any vendor SDK directly. `logic_patcher.py` (also
  framework-agnostic, `ast`-based) is a separate, AI-agnostic "safely
  splice a method into an existing hand-edited .py file" utility that
  FR-014 builds on.
- `pybeans/ui/` — PySide6 layer. `widget_factory.py` turns a registry
  type_id into a real `QWidget`. `canvas_items.py` has
  `DesignWidgetItem`, a `QGraphicsProxyWidget` wrapping that real
  widget (inner widget is mouse-transparent so drags hit the proxy,
  not the widget). `panels/` holds the dockable UI; `main_window.py`
  wires everything together and owns the project.data["design"]
  serialization boundary.
- `pybeans/codegen/` — **framework-agnostic, zero PySide6 imports**,
  same reasoning as `design/`. `python_generator.py`: pure
  `DesignDocument -> str` text generation (`generate_ui_module`,
  `generate_logic_module`, `generate_main_module`); it only emits
  PySide6 import statements as *text*, never imports PySide6 itself.
  Treats `ui/widget_factory.py` as the ground-truth property→setter
  mapping but verify against the real Qt API before assuming a setter
  exists (see "Known gaps" — `widget_factory.py` itself has at least
  one case where it silently no-ops because a setter it assumes exists
  doesn't). `service.py`: filesystem orchestration —
  `ui/ui_<name>.py` is always overwritten atomically; `logic/<name>.py`
  and `main.py` are written once and never touched again (FR-019).
- `pybeans/ui/preview.py` (FR-020, in-process, no disk I/O) and
  `pybeans/ui/run_manager.py` (FR-021, real `QProcess` subprocess of
  the on-disk generated project) are the Phase 4 pair — deliberately
  different execution models, see docs/PROJECT_CONTEXT.md's phase-4
  entry for why. Wired to a new `&Run` menu (Ctrl+R / F5 / Shift+F5) in
  `main_window.py`; Run's stdout/stderr route to the existing Output
  Console dock.
- `pybeans/database/` — **framework-agnostic, zero PySide6 imports**,
  same reasoning as `design/`. `models.py`: `ColumnSchema`/`TableSchema`
  + identifier/schema validation. `manager.py`: `DatabaseManager`, a
  project-scoped `sqlite3` wrapper for the databases a *generated
  project* creates/connects to (FR-022) — unrelated to
  `core/app_database.py`, which is PyBeans' own IDE metadata store.
  `pybeans/codegen/crud_generator.py` (pure, mirrors
  `python_generator.py`) + `service.py`'s `generate_table_source()`
  (FR-023) write `<project>/data/<table>.py` once, never overwritten —
  deliberately a different directory from `<project>/database/`, which
  holds only the binary `.db` file(s). Wired to a new `&Database` menu
  + dock (`ui/panels/database_panel.py`).
- `pybeans/ui/ai_worker.py`'s `AIWorker(QThread)` is the one place any
  AI network call actually runs (NFR-004/CI-005: must not block the
  GUI) — reused by all four AI features rather than each rolling its
  own threading. `ui/panels/ai_assistant_panel.py` (4 tabs) is
  passive-view, same convention as `DatabasePanel` — it never touches
  `AIManager`/`DesignDocument`/files itself, only emits signals that
  `main_window.py`'s `action_*` methods act on.

## Conventions

- Every requirement-driven module/method has a docstring citing its
  FR-/M-/UC- ID from the SRS. Keep doing this — it's what makes
  traceability checkable later.
- Dataclasses + `from __future__ import annotations` throughout.
  `pathlib.Path`, never raw strings, for filesystem paths.
- Saves are atomic (write to temp file, then `Path.replace()`) —
  follow this pattern for any new persistence code (NFR-007 Data
  Integrity).
- One exception subclass per user-facing failure mode (see
  `core/project.py`) so the UI layer can show a specific, correct
  message rather than a generic catch-all.
- Object names in the design tree must stay unique
  (`DesignDocument.set_object_name` enforces this) — don't bypass it.
  Note `add_widget()` itself only dedupes when `object_name=None`; an
  explicitly-passed name is used as-is with no collision check — any
  caller with an externally-suggested name (e.g. from AI generation)
  should run it through `ensure_unique_object_name()` first, not
  `add_widget()` directly.

## Current status

Phase 1 (Project Management, FR-001–006), Phase 2 (Design Canvas,
FR-007–012), Phase 3 (Code Generation Engine, FR-017–019 —
DesignDocument → real .py source, `pybeans/codegen/`), Phase 4
(Live Preview + Run, FR-020–021 — `pybeans/ui/preview.py` +
`pybeans/ui/run_manager.py`), Phase 5 (Database Integration,
FR-022–023 — `pybeans/database/` + `pybeans/codegen/crud_generator.py`),
and Phase 6 (AI Assistant, FR-013–016 — `pybeans/ai/assistant.py` +
`pybeans/ai/logic_patcher.py` + `pybeans/ui/ai_worker.py`) are built.
Phase 7 (Export/packaging FR-024–025, Undo/Redo FR-026) is next.

## Known gaps / likely bug locations

- Alignment guides only work between top-level widgets, not ones
  nested inside a container (documented limitation, not a bug).
- The Qt layer (canvas_items.py, all of ui/panels/, main_window.py
  wiring) was written against the PySide6 API but never run before
  being handed off — a prior sandbox had no display. Treat bugs found
  here as expected, not surprising. Most likely spots: resize-handle
  hit-testing, which container a dropped widget lands in when nested.
  (`QT_QPA_PLATFORM=offscreen` now works for headless verification of
  this layer too, if you don't have a real display available.)
- `widget_factory.apply_properties` silently no-ops for `QGroupBox`'s
  "text" property (`hasattr(widget, "setText")` is False — QGroupBox's
  real setter is `setTitle()`); the title only actually gets set via
  the constructor arg. Found while building codegen and confirmed by
  actually running a generated project. `widget_factory.py` itself
  hasn't been fixed (codegen works around it) — worth fixing there too
  since the live canvas preview likely has the same effective behavior
  (it happens to work only because the constructor sets it once).
- `QLabel_Image`'s `image_path`/`scaled` properties are declared but
  dead in `widget_factory.apply_properties` (never read) — the canvas
  preview always shows a static "[Image]" placeholder. Codegen mirrors
  this rather than fixing it (see docs/PROJECT_CONTEXT.md).
- No undo/redo yet (FR-026, deferred to a later phase).
- `SettingsDialog`'s AI provider section is minimal by design (Phase 6
  only added what's needed to make `AIManager.configure()` callable):
  it doesn't pre-fill an already-stored API key on reopen, has no
  "test connection" button, and has no per-provider model-override
  field (each provider's hardcoded `default_model` is always used).
  Real gaps, not required by FR-013–016's acceptance criteria — a
  reasonable next-polish-pass target if the AI features get expanded.

## Testing

- `pybeans/design/*` is pure Python — when you touch it, verify with
  real assertions (`python3 -c "..."` or a proper test file), not just
  a read-through. This package already caught one real bug this way
  (`duplicate_widget` wasn't registering the parent link).
- `pybeans/core/*` (project lifecycle, app database) is also pure
  Python and should be tested the same way.
- `pybeans/ui/*` needs PySide6 and a display — this is where you have
  an advantage over prior sessions: actually run it and report back
  what breaks.
- `tests/test_reparent_geometry.py` was the first real regression test
  in the project; `tests/test_python_generator.py` and
  `tests/test_codegen_service.py` follow the same stdlib-`unittest`
  style. Run all with `python -m unittest discover tests`.
- For codegen specifically: `compile(source, "<generated>", "exec")`
  verifies syntax without needing PySide6 installed at all, but that's
  not sufficient on its own to trust the output — it caught zero of the
  QGroupBox `setText`/`setTitle` bug above. Actually instantiating the
  generated project under `QT_QPA_PLATFORM=offscreen` is what caught
  that; prefer it over compile()-only checks when changing
  `codegen/python_generator.py`'s property-mapping logic.
- `tests/test_preview.py` and `tests/test_run_manager.py` (Phase 4)
  follow the same headless pattern. `test_run_manager.py` spawns a real
  `python.exe` subprocess (a generated project's `main.py`) and drives
  it via `QCoreApplication.processEvents()` polling, since `QProcess`
  signals are async and plain `unittest` never spins an event loop on
  its own — `waitForFinished()` alone isn't enough to observe
  intermediate state like `is_running()` transitioning. Confirmed under
  `QT_QPA_PLATFORM=offscreen` the child process's terminate() → kill()
  fallback (see `ApplicationRunner.stop()`) actually gets exercised, not
  just terminate() alone — worth knowing if a future change to the
  grace-period timing looks like it "shouldn't matter" in this sandbox.
- `pybeans/database/*` is pure Python (no PySide6) — tested the same
  way as `design/*`, via `tests/test_database_models.py` and
  `tests/test_database_manager.py`. `tests/test_crud_generator.py`
  goes further than `compile()`-only for `python_generator.py`'s tests
  did: it also `exec()`s the generated module and inspects real
  function signatures via `inspect.signature` — that needs a `__file__`
  entry injected into the exec namespace up front (bare `exec()`
  doesn't populate it the way real module import does, and the
  generated code's `DB_PATH` line depends on it). `tests/
  test_database_panel.py` is the Qt layer (headless, same pattern as
  `test_preview.py`); note `QWidget.isVisible()` is `False` for
  *everything* in a widget tree that's never actually been `.show()`n
  top-level (which headless tests generally don't do) regardless of a
  child's own explicit show/hide state — use `isHidden()` instead when
  testing a specific widget's visibility toggle without a shown window
  (see `tests/test_widget_toolbox_search.py` for the existing
  precedent; two tests in `test_database_panel.py` initially had this
  backwards and silently passed in the "always False" direction).
- `pybeans/ai/assistant.py` and `pybeans/ai/logic_patcher.py` are pure
  Python — tested the same way, no network/keyring access needed
  anywhere. For anything that needs a *configured* `AIManager` without
  real network calls (`tests/test_ai_provider_manager.py`,
  `tests/test_settings_dialog.py`, the Phase 6 `MainWindow` smoke
  test), register a fake `AIProvider` subclass via `registry.register()`
  — the same plugin seam `AnthropicProvider`/`OpenAIProvider` use — and
  give it a real (even if fake) `api_key` directly rather than routing
  through the real `CredentialStore`. A fake provider configured via
  `AIManager.configure()` still pulls its key from the *real*
  `CredentialStore` (real OS keyring) unless you bypass it — leaving
  `is_configured()` `False`, which makes `MainWindow._ai_provider_ready()`
  pop a real `QMessageBox.warning()`. Under `QT_QPA_PLATFORM=offscreen`
  that `.exec()` opens a real local modal event loop with no user to
  click it, so a headless script just hangs forever with no error —
  same root cause as the already-known `closeEvent`/`QMessageBox.question`
  gotcha. Any new headless `MainWindow` smoke script should monkeypatch
  `QMessageBox.warning`/`critical`/`information` to a loud no-op as a
  blanket safety net, not just the one dialog you expect to hit.
- `tests/test_ai_worker.py` follows `test_run_manager.py`'s
  `QCoreApplication.processEvents()`-polling pattern for `AIWorker`
  (a `QThread`), and additionally asserts real thread identity
  (`threading.current_thread()` inside the task vs. inside the
  `succeeded`-connected slot) rather than just trusting Qt's queued
  cross-thread signal delivery — a real check, not just documentation,
  that mutation code never accidentally runs off the GUI thread.
- Canvas widgets (Design Canvas) live inside `QGraphicsProxyWidget`s,
  not the panel's direct `QObject` tree — `panel.findChild(QPushButton)`
  finds nothing even for a widget that's genuinely on the canvas. That
  only works for `PreviewWindow` (Phase 4), which constructs real
  `QPushButton(parent_widget)` instances directly. To verify a
  programmatically-added canvas widget, check
  `DesignCanvasPanel._node_items` (node_id → `DesignWidgetItem`) or the
  `DesignDocument` model itself.
