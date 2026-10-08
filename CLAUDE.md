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
- `pybeans/server/` (Phase 9, new, zero PySide6 imports) — a FastAPI
  backend for the browser-based React design canvas, running alongside
  the desktop app. `session.py`'s `ProjectSession` is the non-UI
  counterpart to `MainWindow`'s project/page/undo lifecycle (parallel
  implementation, not shared — `main_window.py` itself is untouched);
  `routes/*.py` are thin wrappers calling `ProjectSession`, which
  itself calls `ProjectManager`/`DesignDocument`/`UndoStack`/
  `pages_from_data` directly, the same calls `MainWindow` makes.
  `app.py`'s `create_app()` builds a fresh app + fresh session per call
  (so tests get isolation via `TestClient` with no shared state) and
  mounts `frontend/dist/` (once built) last, so it never shadows
  `/api/*`. `python -m pybeans.server` binds `127.0.0.1` only — no
  auth, single local user, same machine as the desktop app.
- `frontend/` (Phase 9, new, sibling to `pybeans/` — kept out of Python
  packaging entirely) — Vite + React + TypeScript. `src/api/client.ts`
  is typed fetch wrappers 1:1 over `pybeans/server/routes/*.py`;
  `src/lib/alignment.ts` is a direct port of `design/alignment.py`
  (kept behaviorally identical, not just "similar," so the browser
  canvas's snap-to-grid/alignment guides match the desktop canvas).
  `Toolbox`/`PropertyInspector` render entirely off the
  `WidgetTypeSpec`/`PropertySpec` JSON the registry endpoint serves —
  zero per-widget-type frontend code. `Canvas.tsx` uses `react-rnd` for
  move/resize (not `@dnd-kit`/`react-dnd`, which are sortable-list
  abstractions, wrong fit for free-form absolute-position canvas
  widgets — see docs/PROJECT_CONTEXT.md's Phase 9 entry) and plain
  HTML5 drag events for toolbox-to-canvas add, with snapping applied at
  `onDragStop`/`onResizeStop` (commit-time), not live during the drag —
  a deliberate choice to avoid fighting `react-draggable`'s own
  internal position tracking. `npm test` (Vitest) covers the pure
  `alignment.ts` port and every click-based component interaction;
  actual drag/resize gestures need a real browser to verify, the same
  "can't fully verify a Qt-layer interaction headlessly" caveat this
  project already has for the desktop canvas.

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

Phase 9 (Browser-Based React Design Canvas — a second, **additive**
drag-and-drop editing surface running in a browser, alongside the
PySide6 desktop app, not replacing it) is underway: Units 1-3 of the
plan (`docs/PROJECT_CONTEXT.md`'s Phase 9 entry) are done — a FastAPI
backend (`pybeans/server/`) exposing the same framework-agnostic
`pybeans/design`/`pybeans/core`/etc. modules the desktop app already
uses, and a React+TypeScript frontend (`frontend/`, sibling to
`pybeans/`) with a real drag-and-drop toolbox, a free-form move/resize
canvas (`react-rnd`), a generic property inspector, and an object
hierarchy — all driven by the same `WidgetNode`/`WidgetTypeSpec` JSON
shapes, zero per-widget-type frontend code. `python -m pybeans.server`
runs it; `npm run dev` in `frontend/` for live frontend development
(proxied to the backend), or `npm run build` once for the single-command
shipped path (FastAPI serves the built static bundle, no Node.js needed
at runtime). 414 Python tests + 22 frontend (Vitest) tests passing,
confirmed the existing desktop suite needed zero changes.

This is a checkpoint, per the plan: undo/redo wiring, code generation/
Run/Export in the browser, AI Assistant in the browser, and multi-page/
database panels are real follow-on units, not yet built — see
docs/PROJECT_CONTEXT.md's Phase 9 entry for the roadmap and the exact
architecture decisions (why stateful not stateless, why `react-rnd`
over `@dnd-kit`/`react-dnd`, why snapping is commit-time not
live-during-drag). Actual drag/resize *feel* (not just that it renders
and typechecks) needs a real browser to verify — same "structurally
verified, not visually verified" caveat this project has flagged for
every prior Qt-layer change with no display available.

The user then confirmed the checkpoint went well ("so much more
smoother") and asked to scale toward professional-grade tooling, plus
a dark mode toggle for the browser canvas itself. The toggle is done:
`frontend/src/state/useTheme.ts` (persists to `localStorage`, defaults
to the OS `prefers-color-scheme`) + `components/ThemeToggle.tsx`,
toggling a `data-theme` attribute on `<html>` that every color in
`index.css` now goes through as a CSS custom property (`--bg-panel`,
`--text-primary`, etc. — no component hardcodes a color) — a
completely separate implementation from the desktop app's own
`ide_theme.py`/`canvas_theme.py` light/dark system, same token-based
approach in spirit. Verified: typecheck, build, and a dedicated
`useTheme.test.ts` (3 tests) confirming the attribute/localStorage
logic; the visual result itself needs the user's own look, same
real-browser caveat as Phase 9's drag/resize.

The professional-tooling scale-up is tracked as a full phased roadmap
(Phase 10 onward) in **`docs/ROADMAP.md`**, seeded from a feature
wishlist the user pasted (preserved verbatim there for reference) and
organized around the ~12-system MVP priority order the user's own
pasted text suggested. Read that file before starting any Phase 10+
work — each phase still gets its own real design pass (`EnterPlanMode`,
same as Phase 9) when work on it actually begins; the roadmap entries
are intentionally one-paragraph scope sketches, not implementation
plans.

**Phase 10 ("Canvas Power Tools") Round 1 is done**: multi-select
(shift-click, `SelectionContext`'s new `Set<string>`-based API),
marquee/lasso select (`lib/geometry.ts`'s `rectsIntersect`, top-level
widgets only for now), and keyboard arrow-key nudge, batched
server-side into one undo entry per key event via a new
`POST /api/widgets/nudge` (`ProjectSession.nudge_widgets()`) —
mirroring the desktop `design_canvas.py::nudge_selected()`'s own
already-shipped batching, confirmed by reading it, not assumed. Two
real bugs were found by an actual failing test, not by inspection: (1)
`react-draggable` fires `onDragStart` unconditionally on every
mousedown with no `stopPropagation()`, *before* `onClick` ever runs —
selection-on-click has to happen in `onDragStart`, not `onClick`, or a
shift-click gets silently pre-empted; (2) a "harmless redundant"
second `select()` call in the hit-area's `onClick` turned out to
un-toggle what `onDragStart` had just toggled on, breaking shift-click
— see `docs/PROJECT_CONTEXT.md`'s Phase 10 entry for the full story,
worth reading before touching `Canvas.tsx`'s selection wiring again.
Round 2 (copy/paste/duplicate, lock/hide, z-order, group/ungroup),
Round 3a (infinite canvas + zoom/pan), and Round 3b (rulers,
measurement overlays, Alt fine-movement, marquee-in-the-void) are all
done too, see below — Phase 10 is complete as scoped.

**Interstitial round done (2026-09-04), ahead of Round 2/Phase 11 at
the user's own request**: Recent Projects + a remembered default
location (`ProjectSession` now shares the desktop app's own
`AppDatabase`/`pybeans.db` — same file, so recents are shared across
both apps), a server-backed directory picker (`GET
/api/filesystem/browse`, since the browser can't get a real OS path
from a native picker) replacing hand-typed paths in a new `LandingGate`
(Recent Projects / New Project / Open Project, `App.tsx`), a working
"Close Project" button, and a real (browser-only) fix for the
`QLabel_Image` widget — upload via a new `POST /api/projects/assets`
and render via a real `<img>` in `Canvas.tsx`. 11 new Python tests (428
total), 18 new frontend tests (68 total), plus real end-to-end `curl`
verification against a live `uvicorn` process on an isolated
`AppDatabase` (never the real per-user one — see
`docs/PROJECT_CONTEXT.md`'s 10a entry for a near-miss on that point
caught before it happened). Full details in `docs/PROJECT_CONTEXT.md`'s
"10a" entry and `docs/ROADMAP.md`.

**Phase 10 Round 2 done (2026-09-04)**: copy/cut/paste/duplicate,
delete (added on top of the original list -- the browser had no way to
delete a widget at all before this), lock/hide, and z-order/group/
ungroup. All keyboard-shortcut driven (Ctrl/Cmd+C/X/V/D/G/Shift+G/]/[)
except lock/hide, which are icon toggles on each `ObjectHierarchy` row
instead. Z-order needed zero new backend endpoints -- it's pure
client-side sibling-index math feeding the existing `reparent_widget`,
and (unlike desktop's own session-only z-order) persists through
save/reload. **Three real, pre-existing bugs found, not by inspection
alone** -- `DesignDocument._remove_subtree` double-deleted every
child, `_instantiate_clone` embedded `WidgetNode` objects where
`from_dict()` expected dicts, and a batch containing both a container
and its own nested child crashed mid-loop after partially mutating the
document -- all three were latent bugs that predate this round, never
caught because every existing test/UI action only ever
removed/cloned/batched *leaf* widgets. A fourth bug (`group_widgets`
naively inverting z-order against an untouched sibling) was caught by
hand-tracing before it ever shipped. Full story, including the exact
fix for each, in `docs/PROJECT_CONTEXT.md`'s "10b" entry -- read it
before touching `_remove_subtree`/`_instantiate_clone`/`group_widgets`/
`ungroup_widget` again. 17 new Python tests (445 total), 25 new
frontend tests (99 total), plus the same real-`uvicorn`-process +
isolated-`AppDatabase` end-to-end verification convention as every
prior round.

**Phase 10 Round 3a done (2026-09-17)**: infinite canvas + zoom/pan,
the viewport foundation for Round 3b's rulers/measurement overlays.
New `frontend/src/lib/viewport.ts` (pure zoom/pan math, incl. the
manual equivalent of Qt's cursor-anchored-zoom transform, since CSS
has no built-in for it) + `frontend/src/state/useCanvasViewport.ts` (a
standalone hook, not a Context — only `Canvas.tsx` needs this state).
`.canvas-surface` now sits inside a `.canvas-viewport` wrapper
carrying `transform: translate(pan) scale(zoom)`, with a new
`.canvas-grid-layer` behind it finally making the (already-snapped-to
since Round 1) grid visible. Zoom: a `ZoomControls` toolbar,
Ctrl/Cmd+`=`/`-`/`0`, and cursor-anchored Ctrl/Cmd+wheel, bounded
10%–400% with one unified step constant — deliberately improving on
desktop, which has no bounds and two inconsistent step constants.
Pan: Space+drag (mirroring desktop's Space → `ScrollHandDrag`,
reimplemented by hand since CSS has no equivalent mode) and plain
wheel/trackpad scroll. Confirmed by reading `react-draggable`/
`re-resizable` source directly that both already divide delta math by
a `scale` prop, so `<Rnd scale={zoom}>` was the only change needed —
`onDrag`/`onDragStop`/`onResizeStop` and `lib/alignment.ts` are
untouched. Marquee-select deliberately still only starts within
`.canvas-surface`'s own bounds, not the surrounding void — a
documented scope limit, not an oversight, deferred to Round 3b. 22 new
frontend tests (130 total) — see `docs/PROJECT_CONTEXT.md`'s "10c"
entry for the full story, including a real userEvent keymap gotcha
(`=`/`-` aren't in its default keyboard map at all) worth knowing
before writing another keyboard-shortcut test.

**Phase 10 Round 3b done (2026-09-17), closing out Phase 10**: rulers
(`frontend/src/lib/ruler.ts` — pure "nice number" tick-interval math,
plain DOM `<div>`s for rendering rather than Canvas2D/SVG, deliberately
avoiding a native-binding dependency this project has already been
burned by once), a live drag/resize measurement overlay
(`frontend/src/lib/measurement.ts` + a new `onResize` react-rnd
callback, confirmed to exist by reading `node_modules/react-rnd`'s own
types — counter-scales by `1/zoom` so its text doesn't grow/shrink with
zoom), an Alt-drag-bypasses-snap fine-movement modifier (the
Figma/Sketch/Illustrator convention — no desktop precedent exists;
deliberately no Alt+Arrow keyboard binding, since plain arrow is
already the finest unit this pixel-integer geometry model has), and
the marquee-in-the-void fix — `handleMouseDown` is gone, merged into
`handleViewportMouseDown` via a new `surfaceRef` that lets one check
distinguish a void click, a form-background click, and a widget click.
24 new frontend tests (149 total) — see `docs/PROJECT_CONTEXT.md`'s
"10d" entry for the full story, including two claims spot-verified
directly against `node_modules` source before being trusted.

**Phase 11 — Component Tree Polish done (2026-09-17)**: breadcrumb
navigation, drag-to-reparent, and collapse/expand state for
`frontend/src/components/ObjectHierarchy.tsx`. Zero backend changes —
reuses the existing `reparentWidget` API end to end (already wired to
`App.tsx`'s `handleReparentWidget` since Phase 10's z-order feature;
`pybeans/design/model.py`'s `reparent_widget()` already
validates/rejects self- and descendant-cycle reparenting and already
recomputes x/y on a container change). Drag-to-reparent is hand-rolled
plain HTML5 native drag events (matching `Toolbox.tsx`'s own
convention, not a DnD library) — desktop's own hierarchy panel uses
Qt's built-in `QTreeWidget` `InternalMove` instead, no browser
equivalent exists. Collapse/expand state is local to
`ObjectHierarchy.tsx` (no Context — nothing else needs it); clicking a
breadcrumb segment selects it and un-collapses its own ancestors so
the row is guaranteed visible. **Deliberate v1 scope limit**: dropping
onto a row reparents as that row's last child, not a precise sibling
position (sibling order is already covered by Phase 10's Ctrl+]/[
shortcuts) — a new "Page Root" pseudo-row is the only way to drag a
widget back out to the top level. 15 new frontend tests (164 total) —
see `docs/PROJECT_CONTEXT.md`'s Phase 11 entry for the full story,
including two real test-authoring mistakes caught by actually running
the tests (both involving the breadcrumb and the tree independently
showing/hiding the same node name for different reasons).

**Phase 12 — Property Inspector Overhaul done (2026-09-17)**: a
sectioned panel (Layout/Appearance/Typography/Behavior/Responsive)
replaces `PropertyInspector.tsx`'s old flat per-`PropertySpec` list.
No backend schema change — a new `frontend/src/lib/propertySections.ts`
(pure) maps every property name currently in `widget_registry.py`
(individually classified by hand, not a heuristic) to a section, with
a `'behavior'` fallback. **Layout also gained real x/y/width/height
fields** — a genuine gap found by reading the desktop equivalent (only
canvas drag/resize could edit geometry before this phase); disabled
while locked, matching locked's documented "prevents drag/resize"
meaning (every other section stays editable regardless of lock state).
Sections are collapsible, reusing Phase 11's exact local-collapse
pattern from `ObjectHierarchy.tsx` — collapse state lives in a new
`key`-remounted `PropertyForm` subcomponent specifically because a
`key` on JSX a component *returns* doesn't reset that component's own
`useState` hooks, only the state of whatever's actually keyed.
**Responsive is a static, honest, disabled placeholder** ("Per-
breakpoint property overrides arrive with Phase 15") — no breakpoint
data model exists yet, mirroring desktop's own Signals-group treatment
of a named-but-unbuilt feature. 12 new frontend tests (176 total) —
see `docs/PROJECT_CONTEXT.md`'s Phase 12 entry for the full story.

**Phase 13 Unit 1 — Auto-Layout Engine, in progress (2026-09-17)**:
wires the already-built (desktop-only until now) `layout_mode`/
`apply_layout()` engine (`pybeans/design/layout_engine.py`, FR-010)
into the browser for the first time — confirmed by grepping
`frontend/src` that it had zero wiring at all (no route, no session
method, no UI), despite the engine and real codegen'd `QVBoxLayout`/
etc. output already existing. This unit only closes that gap: zero new
Python data-model fields, zero `layout_engine.py`/codegen changes.
New `ProjectSession.set_layout_mode()` + `PATCH /widgets/{id}/
layout-mode` mirror `set_locked`'s shape exactly, gated to container
widget types (mirrors desktop's own `apply_layout_to()` gate). One-shot
apply, not live reflow, matching the already-documented "editor-time,
not live" decision — the frontend just re-fetches the document
afterward, no new `Canvas.tsx` rendering logic needed. New "Layout
Mode" `<select>` in `PropertyInspector.tsx`'s Layout section (Phase 12),
shown only for containers. 4 new Python tests (450 total) + 5 new
frontend tests (181 total), plus a real end-to-end check against a live
`uvicorn` process confirming `layout_mode` and the rearranged children's
geometry survive save/close/reopen. Alignment/justification, min/max
width-height, aspect-ratio locking, and any live/continuous canvas
reflow are still deferred to a later unit.

**Phase 13 Unit 2 — per-container spacing/margin, same day**: closes
the literal novel part of the roadmap's Phase 13 line ("padding/
margin/gap... as a real editable container property") — confirmed at
the start of Unit 1 that nothing customized these anywhere, not even
on desktop. New shared `layout_engine.py::resolve_spacing()`/
`resolve_margin()` (fall back to the module defaults when a
container's own `layout_spacing`/`layout_margin` is `None`), used by
both `apply_layout()` (whose `spacing`/`margin` params became `int |
None`) and codegen — which meant desktop's `apply_layout_to()` and the
browser's own `set_layout_mode()` both started respecting
per-container overrides with **zero call-site changes** at either
location. `python_generator.py`'s two independent hardcoded-constant
call sites (`_emit_layout_setup`'s margin/spacing emission, and the
grid column-count math) both now resolve per-node, verified consistent
by a pre-existing `GridColumnFormulaParity` test passing unchanged.
Two new single-field endpoints (`layout-spacing`/`layout-margin`,
matching this codebase's one-field-per-setter convention), new
"Spacing"/"Margin" fields in `PropertyInspector.tsx` shown once a
layout mode is active, with placeholder text showing the live default.
UI stays browser-only, matching Unit 1's own scope boundary. Found and
filled a real, pre-existing gap along the way: `apply_layout()` itself
had zero dedicated pure-Python tests before this unit (confirmed by
grepping `tests/`) — new `tests/test_layout_engine.py` covers it for
the first time. 18 new Python tests (468 total) + 5 new frontend tests
(186 total), plus a real Qt-instantiation spot-check (reading a live
`QVBoxLayout.spacing()`/`.contentsMargins()` back from actually-executed
generated code) and the usual live-`uvicorn` end-to-end check. See
`docs/PROJECT_CONTEXT.md`'s Phase 13 entry for the full story.

**Phase 13 Unit 3 — flexbox-style alignment/distribution (built in an
earlier session, verified and documented 2026-10-08)**: two new
optional `WidgetNode` fields, `layout_align` (cross axis: `stretch` |
`start` | `center` | `end`) and `layout_justify` (main axis: `start` |
`center` | `end` | `space_between`), `None` = default (stretch / start,
i.e. exactly the pre-Unit-3 behavior). Honored only by the two linear
modes (`ALIGNABLE_MODES` = vertical/horizontal; grid/form store the
value but ignore it). `layout_engine.py` folded the near-duplicate
`_apply_vertical`/`_apply_horizontal` into one `_apply_linear()` so
alignment is implemented once, with `resolve_align()`/`resolve_justify()`
shared by `apply_layout()` and codegen (same pattern as Unit 2).
`python_generator.py`'s new `_emit_linear_placement()` expresses justify
as `addStretch(1)` calls (Qt boxes have no space-between mode) and
align as a `Qt.AlignmentFlag` plus `setFixedWidth`/`setFixedHeight` on
the aligned child (otherwise Qt sizes it by size hint, not the designed
geometry). **Behavior change worth knowing**: a trailing `addStretch(1)`
is now emitted even for the default `start` justify, because a real
`QVBoxLayout` spreads non-expanding children across spare room unless
told to pack — so a regenerated `ui/ui_*.py` for an existing
vertical/horizontal container now packs children like the canvas shows
(`logic/*.py` is untouched). Two new endpoints (`PATCH /widgets/{id}/
layout-align`, `.../layout-justify`, validated before mutating, each
re-applies the layout if an alignable mode is active); `PropertyInspector`
shows "Align"/"Distribute" selects for vertical/horizontal containers
only, with direction-aware labels (`lib/layout.ts::alignmentLabels` —
stored values are axis-relative, but a vertical stack shows Top/Bottom
and a horizontal one Left/Right) and picking the default sends `null`
so an untouched container stays unset in the file. Verified by a new
real-Qt parity test (`tests/test_layout_alignment_qt.py`, which execs
generated code and reads real geometry back) plus new engine, codegen
and server tests and 14 new frontend tests; the Python suite went
468 → 521 and the frontend 186 → 200, all passing, `tsc -b` clean, and
a live-`uvicorn` end-to-end
check (isolated `AppDatabase`) of both routes, validation, undo/redo and
save persistence. **One pinned known gap, not a Unit 3 regression**
(`KnownGaps` in that test, an `expectedFailure` that will flip to an
unexpected success when fixed): in a *horizontal* container the engine's
default stretch fills the full height, but real Qt only does that for
widgets whose vertical size policy can grow — `QPushButton`'s is Fixed,
so the generated app keeps its size-hint height. Vertical containers are
fine. (Min/max width-height came next, as Unit 4 below.)

**Phase 13 Unit 4 — per-widget min/max width-height (2026-10-08)**: four
optional `WidgetNode` fields (`min_width`/`max_width`/`min_height`/
`max_height`, `None` = no limit), valid on ANY widget type. New pure
`pybeans/design/size_limits.py` (`resolve_limits`/`clamp_size`/
`clamp_dimension`/`validate_limits`) is the single definition every
consumer uses so they cannot disagree — same "one helper, many
consumers" shape as `resolve_spacing()`/`resolve_align()`. It must not
import `model.py` at runtime (`model.py` imports it). Stored values are
sanitized on read (non-positive/NaN/bool/str degrade to "no limit";
min > max resolves with the minimum winning) so a hand-edited file can
never crash resize/layout/codegen; *new* values are validated strictly.
Consumers: `DesignDocument.resize_widget` (clamp after the 8px floor;
limits win over it); `layout_engine.apply_layout()` (clamps every child
BEFORE measuring so main-axis math, grid cell size and container
grow-to-fit see real sizes, caps `stretch` at the child's max — the child
stays at the margin, where Qt puts a size-capped widget — and bounds the
form-mode widths); `python_generator.py::_size_limit_statements()` emits
real `setMinimum*/setMaximum*` only for fields that are set (default
output byte-identical), BEFORE Unit 3's per-child `setFixedWidth/Height`
pin so an explicitly-aligned child is fixed at its design size regardless
of limits. One endpoint, `PATCH /widgets/{id}/size-limits`, body = all
four nullable fields (full replace) — a *deliberate* deviation from the
one-field-per-setter convention, because min <= max is a cross-field rule
that only a single atomic request can validate before mutating
(`ProjectSession.set_size_limits()`: validate → store → re-clamp the
widget's own size → re-apply the parent's layout if it has a mode → one
undo step). Frontend: `lib/sizeLimits.ts` mirrors the Python helper (and
`resizeBounds()` hands react-rnd `minWidth/maxWidth/...`, never min > max);
`Canvas.tsx` passes the bounds to `<Rnd>` and re-clamps in `onResizeStop`
AFTER the grid snap (snapping 95 → 100 could exceed a max of 95; not
Alt-bypassable); four blank-means-none fields in the Inspector's Layout
section, editable even when locked. **A latent bug this exposed and fixed**:
the Inspector's uncontrolled Width/Height inputs (`defaultValue`) kept
showing a stale number when the server changed the size underneath them
(e.g. a new max re-clamping the selected widget) — now keyed by value; a
regression test fails without the key (mutation-checked).
**Verified in a real browser for the first time** (the `browser-automation`
skill; headless, isolated `AppDatabase`, built `frontend/dist`): Units 1-3's
Layout Mode/Spacing/Align/Distribute controls render and behave (a vertical
space-between stack gave equal 73px gaps), and Unit 4 with real mouse
gestures on the NW resize handle — an unconstrained control grew
336×30 → 380×50, a `max_width=150` widget's width held at exactly 150
while its height grew, and a `min_height=50` widget's height held at
exactly 50 while its width shrank; an invalid min > max showed the server's
message and changed nothing; 0 console errors. **Lesson from doing it
wrong first**: my first drag "controls" did not actually move anything
(one grabbed the CONTAINER's handle instead, widening it), so "it stayed
at the max" would have proved nothing — a diagonal drag where only one
axis is constrained is a self-checking design (the free axis must move).
Python suite 521 → 570, frontend 200 → 216, all passing, `tsc -b` and
`npm run build` clean; real-Qt parity in `tests/test_size_limits_qt.py`
(stretch stops at max, min applied, free-placed `setGeometry` clamped by
real Qt), each mutation-checked. Still deferred for Phase 13: aspect-ratio
locking (planned as Unit 5: editor-time only, since Qt has no widget-level
aspect property to emit), live canvas reflow, and desktop UI for any of
the Unit 1-4 controls (all browser-only so far).

## Known gaps / likely bug locations

- **Observed in a headless browser run only (2026-10-08), not confirmed on
  a real display**: for small widgets nested inside a container, the
  right/bottom resize handles (`se`/`e`/`s`/`sw`/`ne`) were not
  hit-testable (`elementFromPoint` returned the node itself) while the
  top/left ones (`nw`/`n`/`w`) were. Identical for widgets with no size
  limits, so it predates Unit 4. Suspect `.canvas-node { overflow: hidden }`
  (`index.css`) clipping the half of each handle that sticks out past the
  node, but that is a hypothesis, not a diagnosis. The user reported
  drag-resize felt smooth in Phase 9, so check on a real display before
  treating it as a bug.

- **FIXED (Phase 10 Round 3b, 2026-09-17)**: Browser canvas
  marquee-select previously only started within `.canvas-surface`'s
  own bounds (the form), not the surrounding pannable void introduced
  by Phase 10 Round 3a's infinite canvas — see `docs/PROJECT_CONTEXT.md`'s
  "10d" entry for the fix.
- The browser canvas's measurement overlay (Phase 10 Round 3b) shares
  the same nested-widget coordinate-frame limitation the alignment
  guides below already have — both compute in parent-relative space,
  so both are only correctly anchored for top-level widgets today.
- Browser canvas resize handles (`react-rnd`/`re-resizable`) keep a
  fixed CSS px size regardless of zoom — `re-resizable`'s `scale` prop
  corrects the resize *delta* math but not the handles' own rendered
  size, so they'll look oversized at low zoom / undersized at high
  zoom. Flagged, not fixed, in Round 3a — a polish item.
- Alignment guides only work between top-level widgets, not ones
  nested inside a container (documented limitation, not a bug).
- The Qt layer (canvas_items.py, all of ui/panels/, main_window.py
  wiring) was written against the PySide6 API but never run before
  being handed off — a prior sandbox had no display. Treat bugs found
  here as expected, not surprising. Most likely spots: resize-handle
  hit-testing, which container a dropped widget lands in when nested.
  (`QT_QPA_PLATFORM=offscreen` now works for headless verification of
  this layer too, if you don't have a real display available. **But**:
  confirmed by direct check (`QFontDatabase.families()`) that the
  `offscreen` platform in this sandbox has **zero fonts registered at
  all** — any screenshot taken under `offscreen` renders all text as
  tofu boxes regardless of whether real text rendering is actually
  broken, so it's useless for verifying anything text/font-related
  (geometry/layout checks are still fine, since those aren't
  font-dependent). Drop `QT_QPA_PLATFORM=offscreen` entirely (plain
  `python script.py`) to get the real native `windows` platform with
  real fonts — confirmed working, 286 real families available — for
  any screenshot that needs to prove text is actually visible.)
- **FIXED (2026-09-04)**: `theme.py`'s `_field_qss()` (shared by
  `QLineEdit`/`QTextEdit`/`QComboBox`/every spin+date+time-edit type),
  plus `QListWidget`/`QTableWidget`/`QProgressBar`/`QTabBar::tab`'s
  QSS, set an explicit `background-color` without ever setting
  `color` — invisible light-on-white text on any dark-mode OS (the
  ambient app palette's text color leaks through since the stylesheet
  never overrides it). This was a real, product-wide bug reaching
  every generated app *and* the live Design Canvas (same `theme.py` is
  the single source for both) — found by actually running a generated
  calculator app on this dark-mode Windows machine and grabbing a real
  `QWidget.grab()` screenshot, not by reading the QSS. Fixed by adding
  a `FIELD_TEXT = "#1a1a1a"` constant to every affected rule; new
  regression test in `tests/test_theme.py`. Full story in
  `docs/PROJECT_CONTEXT.md`'s "Bug fix — dark-mode invisible text"
  entry — if a user reports "text isn't visible" again, check whether
  they're on a project generated *before* this fix (its `ui/ui_*.py`
  just needs regenerating; `logic/*.py` is untouched by this) rather
  than assuming a new bug.
- `widget_factory.apply_properties` silently no-ops for `QGroupBox`'s
  "text" property (`hasattr(widget, "setText")` is False — QGroupBox's
  real setter is `setTitle()`); the title only actually gets set via
  the constructor arg. Found while building codegen and confirmed by
  actually running a generated project. `widget_factory.py` itself
  hasn't been fixed (codegen works around it) — worth fixing there too
  since the live canvas preview likely has the same effective behavior
  (it happens to work only because the constructor sets it once).
- `QLabel_Image`'s `image_path`/`scaled` properties are still declared
  but dead in **desktop's** `widget_factory.apply_properties` (never
  read) — the desktop canvas preview and codegen both still show/emit
  a static "[Image]" placeholder. Deliberately left as-is (see the
  10a entry in docs/PROJECT_CONTEXT.md for why) even though the
  **browser** app's own `image_path` now works for real (upload +
  render, `pybeans/server/routes/assets.py` + `Canvas.tsx`) as of the
  2026-09-04 interstitial round.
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
- **Phase 9's server** (`pybeans/server/`) is tested the same stdlib-
  `unittest` way as everything else, via `fastapi.testclient.TestClient`
  (`tests/test_server_api.py`) — no real Uvicorn process needed for
  tests, `create_app()` builds an isolated app+session per test. For a
  genuine end-to-end check beyond `TestClient` (real HTTP, real
  process), run `python -m pybeans.server` and `curl`/`httpx` it
  directly — this is how the write-to-disk save path and the built
  `frontend/dist/` static-serving path were actually confirmed working
  this round, not assumed from the route code alone.
- **Phase 9's frontend** (`frontend/`) uses Vitest + React Testing
  Library, run via `npm test` from `frontend/` (a different runner
  than the rest of this repo, unavoidably — there's no Python
  equivalent to typecheck/test TypeScript). `npx tsc -b` and
  `npm run build` are both real, fast checks worth running after any
  frontend change — the auto-installed "latest" toolchain
  (`vite@8`/rolldown, `jsdom@30`) failed outright on this machine (a
  known npm optional-dependency native-binding resolution bug, plus an
  ESM/CJS interop break in `jsdom`'s own dependency chain against this
  Node version) — `frontend/package.json` deliberately pins `vite@^5`/
  `vitest@^2`/`jsdom@^25`/`@vitejs/plugin-react@^4`/`typescript@~5.7`
  instead. If `npm install` ever needs re-running and hits the same
  "Cannot find native binding" error again, don't chase newer versions
  by default — that's what broke it the first time.
- Real drag/resize *feel* in the browser canvas (Phase 9 Unit 3)
  cannot be verified in this environment at all — no browser, and
  jsdom doesn't faithfully simulate `react-draggable`/`re-resizable`'s
  real mouse-event sequencing (confirmed: `userEvent` drag simulation
  wasn't even attempted for this reason, unlike click interactions,
  which test cleanly). Verified as far as automation reasonably can:
  typecheck, production build, and click-only component behavior via
  RTL. Actually dragging/resizing a widget needs the user to try it in
  a real browser — flag this the same way every prior Qt-layer
  visual-only change in this project has been flagged.
