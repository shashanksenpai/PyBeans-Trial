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
  `pages.py` (Phase 8 multi-page scope extension, pure Python): owns
  `project.data["pages"]`/`["start_page_id"]` and `migrate_project_data()`,
  the v1→v2 upgrade path a pre-Phase-8 project's `data["design"]` goes
  through the first time it's opened (`Project.from_dict()` always
  calls it). See the Current status section's Phase 8 entry for the
  full multi-page architecture (codegen, the Pages panel, per-page undo).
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
  not the widget). `panels/` holds the dockable UI (`pages_panel.py`,
  Phase 8, is the newest — passive view, same contract as
  `database_panel.py`); `main_window.py` wires everything together and
  owns the project.data["pages"][page_id]["design"] serialization
  boundary (per-page since Phase 8's Unit 5 — see Current status).
- `pybeans/codegen/` — **framework-agnostic, zero PySide6 imports**,
  same reasoning as `design/`. `python_generator.py`: pure
  `DesignDocument -> str` text generation (`generate_ui_module`,
  `generate_logic_module`, `generate_main_module`, plus Phase 8's
  `derive_page_class_name`/`generate_page_registry_module`/
  `generate_multipage_main_module`); it only emits PySide6 import
  statements as *text*, never imports PySide6 itself. Treats
  `ui/widget_factory.py` as the ground-truth property→setter mapping
  but verify against the real Qt API before assuming a setter exists
  (see "Known gaps" — `widget_factory.py` itself has at least one case
  where it silently no-ops because a setter it assumes exists doesn't).
  `service.py`: filesystem orchestration — `generate_project_source()`
  (single-page: `ui/ui_<name>.py` always overwritten atomically;
  `logic/<name>.py` and `main.py` written once, FR-019) and, since
  Phase 8, `generate_multipage_project_source()` (every page's own
  ui/logic pair, plus the always-regenerated `ui/page_registry.py` and
  a write-once multi-page `main.py`) — see Current status for the full
  multi-page codegen design.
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
- `pybeans/design/undo_stack.py` (FR-026, zero PySide6 imports, same
  convention as the rest of `design/`): `UndoStack` is a linear history
  of whole `DesignDocument.to_dict()` snapshots, not per-operation
  commands. `main_window.py` pushes a snapshot (debounced 500ms, via
  `_schedule_undo_commit`/`_commit_undo_snapshot`) whenever
  `DesignCanvasPanel.document_changed`/`geometry_committed` or
  `PropertyInspectorPanel.node_changed` fires — i.e. it hooks the same
  two canvas signals `docs/PROJECT_CONTEXT.md`'s Phase 4 note already
  flagged as "listen to both signals for any design edit". A
  `_restoring_document` guard flag stops `load_document()` calls made
  *by* undo/redo (or by opening a project) from being recorded as new
  edits. `action_undo`/`action_redo` flush any pending debounced edit
  first, so a Ctrl+Z pressed mid-debounce still undoes exactly the
  edit just made rather than skipping past it.
- `pybeans/export/service.py` (FR-024/FR-025, zero PySide6 imports,
  same "pure I/O, no Qt" convention as `core/project.py` and
  `database/manager.py`): `export_project()` copies `main.py` + the
  generated `ui/`/`logic/`/`data/`/`database/`/`resources/` dirs plus a
  fresh `requirements.txt` into a destination folder — deliberately
  excludes `project.pybeans.json`/`.pybeans/` (PyBeans-IDE-only
  authoring metadata, not part of the runnable app). `database/` is
  included alongside `data/` (not just `resources/`) because
  `codegen/crud_generator.py`'s generated `DB_PATH` is computed
  relative to its own file, so the export must preserve that sibling
  layout for a CRUD app to still find its `.db` file after being
  copied. `build_packaging_command()` only *computes* the PyInstaller
  argument list (`python -m PyInstaller main.py --name ... --onefile
  --windowed --add-data ...`) — it never runs a subprocess itself, so
  it's unit-testable without PyInstaller installed. The UI layer feeds
  that command into `ui/run_manager.py`'s `ApplicationRunner`
  (generalized from a `main.py`-only runner to accept arbitrary
  `program`/`arguments`, reused rather than re-implementing its
  buffered-line-splitting/Windows-console-hide/terminate-then-kill
  logic a second time) so packaging progress streams to the Output
  Console exactly like Run Application's does.
- `pybeans/design/color_utils.py` (Phase 8 scope extension — not in
  the SRS, see docs/PROJECT_CONTEXT.md's Phase 8 entry — zero PySide6
  imports like the rest of `design/`): `readable_text_color()`, a
  WCAG-luminance contrast picker used identically by
  `ui/widget_factory.py`'s `apply_properties()` and
  `codegen/python_generator.py`'s `_property_statements()` to fix a
  real readability bug (dark `background_color` + untouched default
  `text_color` used to render invisible black-on-black text).
- `pybeans/ui/ide_theme.py` (Phase 8, new) + `pybeans/ui/canvas_theme.py`
  (Phase 8, restructured): finally wires up `AppSettings.theme`, dead
  since Phase 1. `ide_theme.apply_ide_theme(app, theme)` sets one QSS
  string at the `QApplication` level, forces `app.setStyle("Fusion")`
  first (Windows' native style silently ignores most QSS color rules —
  a real bug found only on a real window, see Testing below), then
  repolishes every live widget (another real bug: `setStyleSheet`
  alone doesn't force already-rendered widgets to drop stale styling).
  Both themes now carry a shared Python-brand accent QSS block (blue
  dock titles/selection, a yellow focus ring/toolbar underline) —
  `_LIGHT_QSS` is no longer the empty string it started as. `canvas_theme`
  is a `CanvasPalette` dataclass behind `set_theme(name)`/`current()`
  rather than bare reassignable module constants — callers do
  `canvas_theme.current().SELECTION_COLOR` fresh each time (see the
  file's own docstring for why: a `from X import Y` binding wouldn't
  see a later reassignment). `app.py` applies both at startup;
  `MainWindow._apply_theme()` re-applies both live from Settings.
  These, the canvas theme, and the *generated apps'* own default
  visual theme (Unit 3, not built yet) are three independent theming
  surfaces. `ide_theme.apply_landing_chrome()`/`clear_landing_chrome()`
  are a third pair of functions in the same file: the landing page
  (`welcome_screen.py`) is always the same dark look regardless of the
  IDE theme, so these force just the menu bar/toolbar/status bar
  (`self._main_toolbar`, captured in `main_window.py`'s
  `_build_toolbar()`) to match it while showing, and revert to the
  real theme once a project opens — a widget's own `setStyleSheet()`
  beats the app-level one for the same selectors, so this doesn't
  touch the stored theme preference at all.
- `pybeans/ui/welcome_screen.py` (Phase 8, rewritten three times — see
  PROJECT_CONTEXT.md's Phase 8 entry for what was wrong with each
  prior version and why): the landing page. A hexagonal grid
  background (`hex_centers`/`hex_corners`/`hex_wave_intensity`, all
  pure functions) that's always at least faintly visible (alternating
  gold/blue baseline tint by column), with a broad soft wave washing
  across it. The wave's two colors are drawn as **two separate
  additively-composited passes** (`glow_weights()` + `_paint_glow_hex()`,
  `QPainter.CompositionMode_Plus`), not one pre-blended RGB color —
  overlapping light brightens toward white/cyan; blending pigment-style
  would muddy toward olive-green, confirmed by screenshot at more than
  one band width, not assumed. `recent_display_entries()` (pure) shows
  just the project name, disambiguating same-named recent projects
  with their parent folder rather than ever showing a raw path inline;
  each row is a real `QPushButton` (not a `QListWidgetItem`, which
  can't hold a `QGraphicsEffect` at all) specifically so it gets the
  same hover glow every other button on the screen gets for free.
  `pybeans/ui/hover_glow.py` (new): a real blurred yellow
  `QGraphicsDropShadowEffect` glow on every `QPushButton` app-wide,
  via one `QApplication`-level event filter (`hover_glow.install()`,
  called from `app.py`) rather than touching every dialog. `pybeans/ui/
  app_icon.py` (new): resolves an icon at **either**
  `<repo root>/resources/app_icon.png` **or**
  `<repo root>/pybeans/resources/app_icon.png` (checked in that order)
  — this repo nests an importable `pybeans` package inside a repo root
  also named `pybeans`, so "pybeans/resources/" is a genuinely
  ambiguous path, confirmed by the user hitting exactly that ambiguity
  in practice. Degrades to `None` everywhere rather than raising if
  the file isn't at either location yet. The wordmark uses a
  `"Rostex"` font with a true offset `QGraphicsDropShadowEffect`
  (opaque black, not a colored glow — a `QLabel` can only carry one
  `QGraphicsEffect`, so wordmark and glow-color-cycling were mutually
  exclusive); below it, a `"Vipnagorgialla"`-font subtitle cycles the
  tagline and feature names via a type-then-backspace animation
  (`TypewriterState`/`typewriter_text()`/`typewriter_advance()`, pure
  state machine, Qt only owns the tick timer), replacing an earlier
  static feature-chips row. Both fonts degrade to the platform default
  automatically if not installed — no fallback handling needed in this
  code. The menu bar/toolbar are fully hidden (not just recolored) on
  the landing page via `main_window._show_welcome()`, with
  `apply_landing_chrome()` kept only as a defensive fallback for any
  code path that shows them while still on the welcome screen.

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

All seven phases are built: Phase 1 (Project Management, FR-001–006),
Phase 2 (Design Canvas, FR-007–012), Phase 3 (Code Generation Engine,
FR-017–019 — DesignDocument → real .py source, `pybeans/codegen/`),
Phase 4 (Live Preview + Run, FR-020–021 — `pybeans/ui/preview.py` +
`pybeans/ui/run_manager.py`), Phase 5 (Database Integration,
FR-022–023 — `pybeans/database/` + `pybeans/codegen/crud_generator.py`),
Phase 6 (AI Assistant, FR-013–016 — `pybeans/ai/assistant.py` +
`pybeans/ai/logic_patcher.py` + `pybeans/ui/ai_worker.py`), and
Phase 7 (Export/Packaging FR-024–025 — `pybeans/export/service.py`;
Undo/Redo FR-026 — `pybeans/design/undo_stack.py`). Every M-series MVP
requirement (M-001–050) now has a built, tested code path — see
docs/PROJECT_CONTEXT.md's MVP requirement map.

Phase 8 (Visual Theming + Multi-Page Support, a post-MVP scope
extension — see docs/PROJECT_CONTEXT.md's Phase 8 entry) is now
complete, all six units built: Unit 1 (contrast-aware text color, `pybeans/design/
color_utils.py`) and Unit 2 (IDE chrome light/dark, `pybeans/ui/
ide_theme.py` + a restructured `pybeans/ui/canvas_theme.py`) are done,
followed by five landing-page/branding passes on top of Unit 2 (a
Python brand-accent pass; a cyberpunk redesign replacing it; a
landing-page structural rewrite — hex-grid background in `pybeans/ui/
welcome_screen.py`, hover glow in `pybeans/ui/hover_glow.py`, an app
icon seam in `pybeans/ui/app_icon.py`, `QProgressDialog`s for
Export/Package in `main_window.py`, hiding all workspace docks until a
project is open; a fourth pass of real-feedback fixes on that
rewrite — a dual-location icon path, landing-page-matching chrome via
`ide_theme.apply_landing_chrome()`, a broader/soothing additively-
composited hex wave, and real `QPushButton` Recent Projects rows for a
genuine hover glow; and a fifth pass — the menu bar/toolbar now fully
hidden on the landing page, its layout rebalanced to fit more recent
projects without scrolling, the wordmark given a real drop shadow +
`"Rostex"` font, and a typewriter-animated subtitle
(`TypewriterState`/`typewriter_text()`/`typewriter_advance()`, pure)
in `"Vipnagorgialla"` replacing the old static tagline and the removed
feature-chip row).

A sixth round then covered: the typewriter subtitle's font swapped
from Vipnagorgialla to `"Orbitron"` (a genuinely sci-fi/HUD face,
"futuristic" being the explicit ask) with a thick blinking block-
cursor character and independently-timed type/hold/delete phases (a
per-tick `QTimer.setInterval()` change, not just a faster fixed tick —
see `_typewriter_tick_interval()`); a `Close Project` action
(`ProjectManager.close_project()` + `MainWindow.action_close_project()`)
so there's finally a way back to the landing page without quitting the
app; every workspace dock now starts hidden EVEN INSIDE the workspace
(not just on the landing page — `_show_workspace()` no longer force-
shows them), reachable via both the existing `&View` menu and a new
toolbar "View" dropdown button (`_panels_button`); and an
adjustable-palette grid color (`EditorPreferences.grid_color`,
`canvas_theme.set_grid_color_override()`/`grid_color()`/
`grid_color_active()`, a preset dropdown + `QColorDialog` "Custom…" in
`SettingsDialog`).

That same round also completed Units 4-6 — multi-page support:
- **Unit 4** (schema + migration): `pybeans/core/pages.py` —
  `PageEntry`, `default_pages_data()`, `migrate_project_data()` (v1
  single-`data["design"]` projects additively upgraded to
  `data["pages"]`/`data["start_page_id"]`, the stale `design` key left
  in place for downgrade-safety). `PROJECT_FILE_VERSION` bumped 1 → 2.
  `Project.from_dict()` always migrates; `ProjectManager.create_project()`
  seeds a fresh project with `default_pages_data()`.
- **Unit 5** (Pages panel + switching + per-page undo):
  `pybeans/ui/panels/pages_panel.py` (passive view, same contract as
  `database_panel.py`) plus a new "Pages" dock. `MainWindow._load_page()`/
  `_switch_to_page()` swap the canvas/hierarchy/inspector exactly the
  way project-open and undo/redo restore already did, and re-point
  `self.undo_stack` at a **per-page** `UndoStack` in
  `self._undo_stacks: dict[page_id, UndoStack]` (lazily created,
  seeded from that page's own document the first time it's visited) —
  a shared stack would let Ctrl+Z after a page switch restore the
  wrong page's design. `_sync_design_to_project()` now writes into
  `project.data["pages"][self._current_page_id]["design"]`; every
  existing caller was untouched since only the method's internals
  changed. `action_add_page`/`action_delete_page`/`action_rename_page`/
  `action_set_start_page` round out the panel's signals.
- **Unit 6** (per-page codegen + nav wiring): `WidgetNode.
  nav_target_page_id` (new optional field, `None`-default so old saves
  need no migration). `codegen/python_generator.py` gained
  `derive_page_class_name()` (a page's class name comes from the
  PAGE's own name, not `document.root.object_name`, which defaults to
  `"MainWindow"` for every page and would otherwise collide),
  `generate_page_registry_module()` (always-regenerated
  `ui/page_registry.py`: `PAGE_CLASSES`/`START_PAGE`), and
  `generate_multipage_main_module()` (write-once `main.py`, a generic
  `QStackedWidget`-in-`QMainWindow` host reading the registry — used
  for every new project now, including single-page ones, so `main.py`
  never needs touching again the first time a project grows past one
  page). A "clicked"-capable widget with `nav_target_page_id` set gets
  one guarded `self._navigate(...)` connection emitted by
  `_property_statements()` — the `getattr(self, "_navigate", None) and
  ...` guard is load-bearing: Live Preview instantiates `Ui_{class}()`
  standalone (no `_navigate` attr, safe no-op), while the real
  generated app's `MainWindow` host injects `page._navigate =
  self.navigate_to` after construction. `codegen/service.py`'s
  `generate_multipage_project_source()` orchestrates all of the above
  across every page; `resolve_page_class_names()` is split out
  standalone specifically because `MainWindow.action_generate_event_handler()`
  (FR-014's AI handler wiring) needs to resolve the ACTIVE page's real
  `logic/<name>.py` file without regenerating code — using
  `derive_class_name(document)` there would always say `"MainWindow"`
  and silently patch the wrong page's file. `PropertyInspectorPanel`
  gained a "Navigation" group (only for `"clicked"`-capable widget
  types) with an "On Click, Go To:" combo. Verified end-to-end in
  `tests/test_multipage_codegen.py`, including actually `exec()`-ing
  generated multi-page code under `QT_QPA_PLATFORM=offscreen` and
  clicking a real wired button through a real Qt signal — not just
  asserting on generated source text.

- **Unit 3 — default polished visual theme** (`pybeans/design/theme.py`,
  new, pure data + QSS strings, zero PySide6 imports): one deliberately
  un-configurable default theme (confirmed with the user: one theme,
  not a preset picker) — a flat, rounded (6px), Python-blue-accented
  (`ACCENT = "#4B8BBE"`) look, keyed by registry `widget_type` (not
  always the real Qt class — `qss_for()`'s callers resolve that
  themselves, e.g. `QLabel_Image` -> `QLabel`) so both
  `widget_factory.apply_properties()` (canvas + Live Preview, since
  Preview execs generated `setup_ui()` text) and
  `python_generator.py`'s `_property_statements()` (generated source)
  read from the one place and can never visually diverge. Explicit
  `background_color`/`text_color` overrides from the Property
  Inspector still win — the theme's base QSS is emitted first, the
  override as a same-selector rule after it, so standard CSS cascade
  (later declaration wins for the same property) lets `color`/
  `background-color` be overridden while `border`/`radius`/`padding`
  stay themed. `FORM_QSS` (the form/window's own background) is
  emitted once into `generate_ui_module()`'s body, which is what makes
  it reach Live Preview automatically with no `preview.py` changes at
  all. `APP_QSS` (global chrome like `QToolTip`) is seeded once into
  every generated `main.py` (both `generate_main_module()` and the
  multi-page `generate_multipage_main_module()`) — baked as literal
  text, deliberately never imported at runtime from `pybeans.design.theme`,
  since a generated/exported/packaged app must never depend on the
  `pybeans` package being installed.
  - **A real regression found and fixed along the way**: the theme's
    QSS padding pushed some widgets' `minimumSizeHint()` above small
    explicit geometry (e.g. a 100px-wide themed `QPushButton` silently
    became 110px on canvas), because `QGraphicsProxyWidget.resize()`
    (`canvas_items.py`'s `DesignWidgetItem`, unlike a plain
    `QWidget.resize()`) clamps up to `effectiveSizeHint(Qt::MinimumSize)`.
    `widget.setMinimumSize(0, 0)` on the *wrapped* widget does **not**
    fix this — `(0, 0)` is Qt's own "unset" sentinel, so it's a
    no-op indistinguishable from never calling it, confirmed by
    isolating the exact mechanism in a standalone repro rather than
    guessing. The real fix is `self.setMinimumSize(0, 0)` on the
    **proxy itself** (`DesignWidgetItem.__init__`) — a
    `QGraphicsWidget`-level property, genuinely distinct from the
    wrapped `QWidget`'s own `minimumSize()`. Worth remembering for any
    future QSS/sizing change: this tool's core WYSIWYG guarantee (the
    exact geometry a `WidgetNode` holds is always what the canvas
    shows) can silently break from a theme change alone, and the fix
    lives on the proxy, not the widget.
  - Verified with `tests/test_theme.py` (pure), plus real
    screenshot checks (`QWidget.grab()`) of a canvas with one of every
    themed widget type and of the matching Live Preview window,
    confirming the theme actually renders coherently, not just that
    the right QSS strings get generated as text.

All six units are now built — Phase 8 is complete as scoped, modulo
any further direct feedback.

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
- Undo/Redo (FR-026) only covers the `DesignDocument` tree (widget
  add/remove/move/resize/reparent/duplicate/property edits, including
  AI-generated batches) — it does not cover project-level actions like
  Save/Save As, asset add/remove/rename, or database schema changes
  (New Database/New Table), none of which mutate the design tree.
  Undoing/redoing also always clears the current selection (the canvas
  is fully rebuilt from the restored snapshot via `load_document()`,
  same as opening a project) and undo history does not persist across
  closing and reopening a project — both reasonable given FR-026's AC
  talks about "the editing session," not persisted history.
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
- `pybeans/design/undo_stack.py` is pure Python (`tests/
  test_undo_stack.py`, no PySide6). The `main_window.py` wiring around
  it (debounce, the `_restoring_document` guard, flush-before-navigate)
  isn't covered by a permanent test file — it was verified with a
  scripted headless walkthrough (real `MainWindow` + `QCoreApplication.
  processEvents()`, same pattern as `test_run_manager.py`) confirming:
  an edit followed immediately by Ctrl+Z (before the 500ms debounce
  fires) still undoes exactly that edit, not the one before it; redo
  replays it; and undoing back-to-back returns all the way to the
  project's just-loaded baseline. Worth re-verifying the same way if
  the debounce interval or signal wiring changes.
- `pybeans/export/service.py` is pure Python (`tests/
  test_export_service.py`) — `build_packaging_command` only computes
  the PyInstaller argument list, so its tests don't need PyInstaller
  installed. End-to-end Package Application (real subprocess, via the
  generalized `ApplicationRunner`) was verified headlessly with
  PyInstaller *not* installed in this environment — confirms the
  failure path is clean (subprocess exits promptly with "No module
  named PyInstaller" on stderr routed to the Output Console, exit code
  1 propagated, `Package Application`/`Stop Packaging` actions
  correctly re-enable/disable, `ExportHistory` correctly does not
  record a failed run) rather than hanging or crashing PyBeans. If
  PyInstaller is installed, this is also the path that would exercise
  a real successful build — worth doing at least once in an
  environment that has it.
- **A real, on-screen window is not optional for runtime-restylable
  UI** — `QT_QPA_PLATFORM=offscreen` genuinely cannot catch this class
  of bug. `ui/ide_theme.py`'s Phase 8 theme switch initially only did
  `app.setStyleSheet(...)`; every headless test (asserting on the
  *string* returned by `app.styleSheet()`) passed, but the user testing
  a real window found switching dark → light left already-rendered
  widgets still visually dark — Qt's per-widget style cache doesn't
  reliably invalidate on a bare app-level stylesheet change. Fixed by
  explicitly `unpolish()`/`polish()`/`update()`-ing every widget in
  `app.allWidgets()` after every `setStyleSheet()` call; the regression
  test for this (`tests/test_ide_theme.py`) has to specifically assert
  a widget *constructed before* the switch gets repolished, since a
  widget created after would look right either way and mask the bug.
  Treat "the stylesheet string is correct" and "the already-rendered
  UI actually looks right" as two different claims for any future
  theming/restyling work — only the first is headless-testable.
- **The repolish fix above still wasn't the whole story** — the user
  retested after it and the switch still visually did nothing at all,
  even on a fresh restart. The actual root cause, found only by
  rendering a real screenshot comparison (`QWidget.grab()`, which
  proved the theme-application *code* was already correct — the
  captured before/after images genuinely differed light vs. dark) and
  then reasoning about why a real Windows window wouldn't show what an
  offscreen render did: `QT_QPA_PLATFORM=offscreen`'s default Qt style
  is already `"Fusion"` (confirmed by inspection — a fresh
  `QApplication` under it reports `style().metaObject().className()
  == "QFusionStyle"` with zero setup), while a real window on Windows
  defaults to a *native* style (`"windowsvista"`/`"windows11"`), which
  renders many controls (buttons, combo boxes, tab bars, scrollbars)
  through the OS's own UxTheme APIs — silently ignoring most QSS
  color/background-color rules on exactly those controls. This is a
  well-documented Qt/Windows behavior, not a PyBeans-specific bug: Qt's
  own docs recommend the cross-platform `"Fusion"` style whenever an
  app relies on stylesheets for its look, since Fusion is the one style
  guaranteed to actually paint every property a stylesheet sets, on
  every platform. `ide_theme.apply_ide_theme()` now calls
  `app.setStyle("Fusion")` unconditionally (both themes, not just
  dark) before applying the stylesheet — this also covers Unit 1's
  per-widget `background_color`/`text_color` styling, which has the
  exact same native-style blind spot. **This fix could not be verified
  by this session at all** — the offscreen platform's style was
  already Fusion before the fix existed, so no headless test, screenshot
  comparison, or assertion run in this sandbox can distinguish "works"
  from "doesn't work" for this specific change; it can only be
  confirmed by the user on a real window. If dark/light theming is
  ever revisited, remember `QT_QPA_PLATFORM=offscreen` cannot be
  trusted to catch *any* native-style-vs-Fusion-style discrepancy —
  it never sees the native style at all.
- **`QProgressDialog.close()` unconditionally re-emits `canceled`,
  even on a plain programmatic close on a success path** — not just
  when the user actually clicks Cancel. Confirmed by a small isolated
  script (`p.canceled.connect(...)`, never touch Cancel, call
  `p.close()`, the slot still fires) before trusting it, not assumed
  from memory. `MainWindow._close_package_progress()` (Phase 8, wiring
  a progress dialog to Package Application) disconnects `canceled`
  before calling `close()` specifically because of this — worth
  remembering for any future `QProgressDialog` usage: wiring `canceled`
  straight to a real "stop the operation" action and then closing the
  dialog on your own completion path will spuriously re-trigger that
  action every time, not just when actually canceled.
- `pybeans/ui/welcome_screen.py`'s animated background and
  `pybeans/ui/hover_glow.py`'s hover effect are both genuinely visual
  (color blending, a blurred `QGraphicsDropShadowEffect`) — headless
  assertions can confirm the *mechanism* fires (a timer is active, an
  effect gets attached/cleared, `glow_alphas()`'s math is correct) but
  not that it actually looks good. Both were checked with the same
  `QWidget.grab()` screenshot technique documented above before being
  called done — a first attempt at the welcome-screen gradient (a
  flat darkened `QLinearGradient`) passed every unit test but looked
  visibly muddy/olive in a screenshot and was redone with additive
  blending instead. Do the same visual check for any future paintEvent-
  or QGraphicsEffect-based feature; passing tests alone proved
  insufficient evidence here.
- **A real `MainWindow()` constructed for a smoke script writes to the
  REAL per-user `AppDatabase` unless you override `app_db`/
  `app_settings` yourself** — `MainWindow.__init__` does
  `self.app_db = AppDatabase()` with no path override, pointing at the
  actual `app_data_dir()` on whatever machine the script runs on. This
  is exactly what happened across multiple sessions' smoke scripts
  (Phase 6, Phase 7, Phase 8): every one that called
  `_on_project_activated` on a real `MainWindow` (needed to exercise
  the real `add_recent_project()` call) polluted the user's actual
  Recent Projects list with throwaway temp-directory projects —
  9 stale entries were found and cleaned up during the Phase 8
  landing-page redesign, some dating back to Phase 6. Always construct
  smoke-test `MainWindow`/`AppDatabase`/`AppSettings` instances against
  a `tempfile.mkdtemp()`-backed path (`AppDatabase(db_path=...)`, then
  assign it to `win.app_db`/`win.app_settings` before calling anything
  that touches recents/settings) — never let a throwaway script run
  in against the real database just because it's the constructor
  default.
