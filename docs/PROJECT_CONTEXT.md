# PyBeans — Project Context

Full SRS lives at `docs/SRS.md` (converted from the original .docx).
It's ~3000 lines, so it's deliberately **not** imported here — read it
on demand (`Read docs/SRS.md`, or a specific section) when a task
needs the exact acceptance criteria, not every session.

## What PyBeans is

Desktop IDE (PySide6) for visually building Python GUI apps: drag-drop
canvas, AI-assisted generation, code generation to real .py source,
SQLite integration, live preview, export/packaging.

## MVP requirement map (M-series = Version 1.0 "Must Have")

| Module | FR range | M range | Status |
|---|---|---|---|
| Project Management | FR-001–006 | M-001–006 | ✅ Done |
| GUI Designer + Widget Library | FR-007–012 | M-007–027 | ✅ Done |
| Property Inspector | FR-011 | M-028–035 | ✅ Done (signals shown, not yet wired to handlers) |
| Code Generation | FR-017–019 | M-036–039 | ✅ Done |
| AI Features | FR-013–016 | M-040–043 | ✅ Done |
| Preview | FR-020–021 | M-044–045 | ✅ Done |
| Database | FR-022–023 | M-046–047 | ✅ Done |
| Export/Packaging | FR-024–025 | — | ✅ Done (Phase 7) |
| Reliability (autosave/undo/crash recovery) | FR-004–005, FR-026 | M-048–050 | ✅ Done (Undo/Redo landed in Phase 7) |

Every M-001–050 MVP requirement is now built.

## Phase plan (build order, as agreed with the project owner)

1. ✅ Core app shell + Project Management
2. ✅ Design Canvas (WidgetNode tree, 12 widgets, canvas/toolbox/
   inspector/hierarchy panels, layout engine, alignment guides).
   **UX overhaul pass (post-launch)**: unified `DesignWidgetItem.apply_geometry()`
   as the single geometry-write path (fixed a real bug where grid-snap
   silently ate keyboard nudges and re-snapped alignment-guide precision);
   layout-aware drop (dropping into an active layout container positions
   immediately via `apply_layout()`); drop-zone hover highlighting;
   alignment guides now compare against every visible widget via live
   `mapRectToScene()`, not just top-level siblings; nesting indicator
   outline; multi-select `GroupBoundingBoxItem` with proportional resize
   (same-parent selections only); live W×H resize tooltip; Shift+drag
   aspect-ratio lock on corner handles; `QSpinBox.setKeyboardTracking(False)`
   on Property Inspector geometry fields (NFR-003); profiled and fixed
   canvas perf (`ItemCoordinateCache`, antialiasing off during drag —
   the single biggest lever, ~58% per-tick reduction — alignment-guide
   debounce; explicit viewport-update-mode was tested and confirmed a
   no-op, not applied); Widget Toolbox search/filter; cursor-anchored
   zoom fix (`setTransformationAnchor` was missing); Space+drag pan;
   right-click context menu (Delete/Duplicate/Bring to Front/Send to
   Back/Reset Size); `pybeans/ui/canvas_theme.py` centralizes canvas
   colors. See `pybeans/ui/canvas_items.py`, `pybeans/ui/panels/design_canvas.py`,
   and `tests/test_canvas_*.py` / `test_widget_toolbox_search.py` /
   `test_property_inspector.py`.
3. ✅ **Code Generation Engine** (`pybeans/codegen/`) — DesignDocument →
   production Python source. `python_generator.py` is pure-Python
   (no PySide6 import, unit-testable without a display) and emits
   `ui/ui_<name>.py` (Ui_<Name> class, snake_case setup_ui method —
   deliberately not pyuic's camelCase, for PEP 8/FR-017); `service.py`
   writes that file atomically every regeneration, and writes
   `logic/<name>.py` + `main.py` **once**, never overwriting them again
   (FR-019 — the pyuic-split prior art). Wired to Edit menu → Code →
   Generate Code (Ctrl+G) in `main_window.py`. Verified by actually
   running a generated project headlessly (`QT_QPA_PLATFORM=offscreen`),
   not just `compile()` — see "Design decisions" below for one real bug
   that surfaced only by doing that (QGroupBox has no `setText()`).
4. ✅ **Live Preview + Run** (FR-020–021) — two deliberately different
   execution models, not one:
   - **Live Preview** (`pybeans/ui/preview.py`, `PreviewWindow`) never
     touches disk: it calls `codegen.python_generator.generate_ui_module()`
     directly (the same in-memory string `codegen/service.py` would
     otherwise write to `ui/ui_<name>.py`), `exec()`s it into a fresh
     namespace, and runs `Ui_<Name>().setup_ui(form)` onto a plain
     `QWidget`. Only the UI module — never `logic/<name>.py` — since
     FR-020 is about appearance, not behavior. A reused top-level window
     (closing hides, not destroys) auto-refreshes on a 300ms debounce
     timer hooked into the same signals that already drive Object
     Hierarchy/Property Inspector sync.
   - **Run Application** (`pybeans/ui/run_manager.py`, `ApplicationRunner`)
     is the opposite: it regenerates via `generate_project_source()` (same
     path as Generate Code) and launches the *real* on-disk `main.py` as
     a genuine `QProcess` child, with `sys.executable`/`cwd=project.root_path`
     so the generated absolute imports (`from ui.X import`, `from logic.X
     import`) resolve. Real process isolation is deliberate — FR-021
     requires the user be able to terminate it, and a crash/hang in the
     user's generated app must never take PyBeans down (NFR-008).
   - Wired to a new `&Run` menu (Ctrl+R / F5 / Shift+F5) in
     `main_window.py`; Run output routes to the existing Output Console
     dock rather than a new one.
   - See "Design decisions" below for two real, non-obvious findings from
     this pass: a pre-existing signal gap in `design_canvas.py` (drag/
     resize/nudge never notified listeners), and a Windows-only Qt API
     that isn't actually exposed by every PySide6 build.
5. ✅ **Database Integration Module** (FR-022–023) — a database-*binding*
   feature for the generated end-user application, not PyBeans' own
   storage (that's `core/app_database.py`, unrelated). Three layers,
   mirroring the `design/` + `codegen/python_generator.py` +
   `codegen/service.py` split:
   - `pybeans/database/` (new, framework-agnostic): `models.py`
     (`ColumnSchema`/`TableSchema` frozen dataclasses, identifier/schema
     validation) and `manager.py` (`DatabaseManager`, a project-scoped
     `sqlite3` wrapper — unlike `AppDatabase`, no `db_path` bound in
     `__init__`, since a project can have several `.db` files).
   - `pybeans/codegen/crud_generator.py` (new): pure `TableSchema` →
     source string, same zero-I/O contract as `python_generator.py`.
     Only ever called on tables passing `database.models.is_crud_eligible`
     (table + every column name is a valid Python identifier) — tables
     PyBeans creates always qualify; an introspected table with a
     "weird" existing name (e.g. `"order items"`) is still listed
     (FR-022's "existing databases shall be connected") but CRUD
     generation is simply not offered for that one entry, rather than
     sanitizing its name into a separate SQL-name-vs-Python-name
     tracking scheme.
   - `codegen/service.py`'s new `generate_table_source()` writes
     `<project>/data/<table>.py` **once** (`_write_once`, like
     `logic/<name>.py`) — deliberately a *new* directory, separate from
     `<project>/database/` (which holds only the binary `.db` file(s),
     per that directory's own `PROJECT_SUBDIRS` comment).
   - New `&Database` menu + dock (`ui/panels/database_panel.py`,
     `ui/dialogs/new_table_dialog.py`) in `main_window.py`, following
     the `&Code`/`&Run`-gets-its-own-menu precedent.
   - See "Design decisions" below for two real correctness findings
     from this pass: `sqlite3.connect()` silently creating an empty
     file for a nonexistent path (breaks "connect to existing" error
     reporting unless guarded explicitly), and `PRAGMA table_info`'s
     `notnull` metadata not reflecting an *implicit* PK non-nullability.
6. ✅ **AI Assistant Module** (FR-013–016) — built on the existing
   `AIProvider`/`AIManager`/`CredentialStore` interface in
   `pybeans/ai/provider.py`, which had been constructed in
   `main_window.py` since Phase 1 but never actually called until now.
   - `pybeans/ai/assistant.py` (new, framework-agnostic): prompt
     builders + response parsers for all four FRs, mirroring
     `codegen/`'s pure-function convention. FR-013's generated widgets
     **never carry x/y coordinates** — an LLM given an optional
     position field reliably fills in plausible-looking-but-wrong
     pixel values, defeating the point. Positioning instead reuses
     `design/layout_engine.py`'s existing per-mode arrangement math via
     a new `stack_below_existing()`, which places a new AI-generated
     batch below whatever's already in the target container without
     moving or rearranging anything the user already placed.
   - `pybeans/ai/logic_patcher.py` (new, pure, `ast`-based): safely
     splices an AI-generated event-handler method into an existing,
     possibly hand-edited `logic/<name>.py` (FR-014's "not overwritten
     without confirmation" AC) — walks top-level `ast` nodes only (not
     `ast.walk`) so a same-named nested class/decorated method/`async
     def` are all handled correctly; refuses (rather than guesses) on
     an ambiguous duplicate top-level class or a syntactically invalid
     file. No changes to `codegen/python_generator.py`'s
     `generate_logic_module` template were needed — the `ast` approach
     works regardless of whether the original TODO comment survived.
   - `pybeans/ui/ai_worker.py` (new): one small generic `AIWorker(QThread)`
     reused by all four features, satisfying NFR-004/CI-005 ("network
     operations shall not block the GUI"). `MainWindow` keeps a strong
     reference to each in-flight worker (a GC'd `QThread` mid-`run()`
     is a crash) and it doubles as the re-entrancy guard.
   - New `ui/panels/ai_assistant_panel.py` (4-tab, passive-view, same
     "collects input + emits signals, MainWindow owns the mutation"
     convention as `DatabasePanel`) replaces the old `placeholders.py`
     stub; new `&AI` menu.
   - Along the way: fixed a real, previously-latent bug in
     `DesignDocument.add_widget` (an explicitly-passed `object_name`
     was never checked for uniqueness, only the auto-generated-name
     path was) via a new public `ensure_unique_object_name()`; and
     wired the already-built-but-dead `ai_configuration` table (SRS
     9.4) in `core/app_database.py` for its originally-intended purpose
     — `SettingsDialog` now writes to it, `MainWindow` reads it to know
     which provider to `AIManager.configure()`.
   - See "Design decisions" below for the full list of edge cases the
     `ast`-based patcher needed to get right.
7. ✅ **Export/Packaging (FR-024–025) + Undo/Redo (FR-026)** — the
   final phase, closing out every M-series requirement.
   - `pybeans/export/service.py` (new, framework-agnostic, same "pure
     I/O, no Qt" convention as `core/project.py`/`database/manager.py`):
     `export_project()` copies `main.py` + the generated
     `ui/`/`logic/`/`data/`/`database/`/`resources/` directories plus a
     freshly written `requirements.txt` into a destination the user
     picks — a standalone Python project a recipient can
     `pip install -r requirements.txt && python main.py` without
     PyBeans. Deliberately excludes `project.pybeans.json`/`.pybeans/`
     (PyBeans-IDE-only authoring metadata — PROJECT_SUBDIRS' own
     comment already commits `.pybeans/` to "not meant for hand
     editing"). `database/` is exported alongside `data/`, not treated
     as just another resource dir, because `crud_generator.py`'s
     generated `DB_PATH` is computed relative to its own file — the
     two directories' sibling layout has to survive the copy for an
     exported CRUD app to still find its `.db` file.
   - `build_packaging_command()` (same module) computes the PyInstaller
     invocation (`python -m PyInstaller main.py --name ... --onefile
     --windowed --add-data ...`, output to `<project>/dist` +
     `<project>/build`) but never runs it — it's pure computation,
     unit-testable without PyInstaller installed. `ui/run_manager.py`'s
     `ApplicationRunner` (originally Run Application-only, FR-021) was
     generalized to accept an arbitrary `program`/`arguments` pair
     instead of hardcoding `sys.executable main.py`, so packaging
     reuses its already-correct buffered-line-splitting/Windows-
     console-hide/terminate-then-kill-grace-period logic rather than a
     second, divergent copy of it. `MainWindow` runs a *second*,
     independent `ApplicationRunner` instance for packaging
     (`self._packager`) so a long PyInstaller build can never be
     confused with, or blocked by, Run Application.
   - Verified end-to-end with PyInstaller genuinely *not* installed in
     this environment (see CLAUDE.md's Testing section) — the failure
     path (subprocess exits promptly, "No module named PyInstaller" on
     stderr routed to the Output Console, UI state cleanly restored)
     confirms FR-025's "packaging failures shall provide diagnostic
     information" AC holds even in the everyday case where the
     optional tool isn't installed yet.
   - Wired the already-built-but-dead `export_history` table (SRS 9.4,
     `AppDatabase.record_export`) — same pattern as Phase 6 wiring up
     `ai_configuration`: the schema and method existed since Phase 1
     but nothing called them until this phase gave them a real caller.
   - `pybeans/design/undo_stack.py` (new, framework-agnostic): a linear
     history of whole `DesignDocument.to_dict()` snapshots was chosen
     over a per-operation command/inverse-command pattern. The design
     tree is already fully (de)serializable (project save/autosave use
     exactly this), and NFR-002's 500-widget budget makes a full-tree
     snapshot trivially cheap — so one integration point at each of
     `DesignCanvasPanel.document_changed`/`geometry_committed` and
     `PropertyInspectorPanel.node_changed` covers every mutation
     (drag/resize/nudge, add/remove/reparent/duplicate/paste, layout
     mode, AI-generated batches, property edits), instead of
     instrumenting every one of those call sites with its own inverse
     operation. This is exactly the integration seam Phase 4's design
     decisions note (below) already flagged: "If you need 'any design
     edit' in a future feature, listen to both signals."
   - The undo-commit push is debounced 500ms (`MainWindow.
     _schedule_undo_commit`/`_commit_undo_snapshot`) so a burst of
     `node_changed` emissions from a `multiline_text` Property
     Inspector field's `QTextEdit.textChanged` (fires per keystroke,
     see `property_inspector.py`) collapses into one undo step instead
     of one per character. `action_undo`/`action_redo` flush any
     pending debounced edit first (`_flush_pending_undo_commit`) — the
     real bug this avoids: without it, a Ctrl+Z pressed within that
     500ms window would still see the *old* top-of-stack snapshot (the
     state *before* the just-made edit hadn't been pushed yet), so undo
     would skip past the edit the user just made entirely instead of
     reverting it.
   - A `MainWindow._restoring_document` guard flag stops
     `DesignCanvasPanel.load_document()` calls made *by* undo/redo (or
     by opening/creating a project) from being recorded as new edits —
     `load_document()` itself emits `document_changed`, which would
     otherwise re-trigger the undo-commit path during a restore.
8. ✅ **Visual Theming + Multi-Page Support** — a **post-MVP scope
   extension**, not a reinterpretation of any existing FR: `docs/SRS.md`
   defines a single-form desktop app with a `UI-002` theme *setting*
   but no light/dark rendering and no page concept. New code here cites
   "Phase 8 scope extension" in place of an FR-/M- ID, honestly, rather
   than inventing one. Six independently-shippable units, in dependency order, ALL DONE: (1) contrast-
   aware text color, (2) IDE chrome light/dark, (3) a default
   polished visual theme for canvas/generated/exported/packaged apps
   (depends on 1) -- built last, deliberately, after (4)-(6) below: the
   user prioritized multi-page over the default theme, and the new
   multi-page `main.py` template (Unit 6) turned out generic enough
   that Unit 3 landing afterward needed no changes to it, confirming
   that ordering choice was sound, (4) multi-page
   project schema + migration, (5) a Pages panel + per-page undo
   (depends on 4), (6) per-page codegen + minimal click-to-navigate
   wiring (depends on 5).
   - ✅ **Unit 1 — contrast-aware text color** (`pybeans/design/
     color_utils.py`, new, framework-agnostic like `alignment.py`):
     fixes a real bug where `text_color` defaulted to `"#000000"` and
     was force-applied *unconditionally* (it's truthy by default) while
     `background_color` defaulted to `""` and was only applied when
     set — so a user-chosen dark `background_color` with the untouched
     default `text_color` rendered invisible black-on-black text, with
     no contrast logic anywhere. `readable_text_color()` picks black or
     white via WCAG relative luminance (0.179 break-even threshold, not
     a naive 0.5 midpoint), falling back to the old default (`"#000000"`)
     for a malformed color rather than raising, since callers are deep
     in property-application code paths that must never crash on bad
     user/AI-supplied input. "Was text_color customized?" is answered
     by comparing it against `get_spec(type_id).default_properties()`'s
     value for that type — no new schema field; the only false-negative
     (user re-picks the exact default color on purpose) is harmless.
     Applied identically in the two places that already mirror all
     per-widget property logic: `pybeans/ui/widget_factory.py`'s
     `apply_properties()` (Qt canvas/preview rendering) and
     `pybeans/codegen/python_generator.py`'s `_property_statements()`
     (generated source text) — verified end-to-end on *both* paths, not
     just via generated-source substring checks: a real widget built by
     `create_widget_instance()` and a real `Ui_<Name>` class `exec()`'d
     from actual generated source both produce the expected
     `styleSheet()` for a dark-background case. Also genuinely fixes a
     second, previously-unnoticed bug: black text used to be
     force-applied even when *no* background_color was set at all
     (fighting any future theme/dark-mode styling); now nothing is
     applied in that case, letting native/theme styling flow through.
   - ✅ **Unit 2 — IDE chrome light/dark**: wires up `AppSettings.theme`,
     which had been stored/settable via `SettingsDialog` since Phase 1
     but never actually applied anywhere (confirmed by inspection —
     `app.py`'s `run()` never read it; this is the exact same
     "already-built-but-dead scaffolding" pattern as the
     `ai_configuration`/`export_history` tables before their phases).
     Two new/changed pieces:
     - `pybeans/ui/ide_theme.py` (new): `apply_ide_theme(app, theme)`
       sets one QSS stylesheet at the `QApplication` level — light is
       deliberately an *empty* string (Qt's native styling already
       reads as light, and `setStyleSheet("")` is exactly how switching
       back to light needs to cleanly clear whatever was set before);
       dark covers `QMainWindow`/menus/docks/toolbars/status bar plus
       the common form controls (`QLineEdit`/`QComboBox`/`QPushButton`/
       tree & list/table views) that live *inside* dock panels — a
       single app-level stylesheet cascades to every child widget, not
       just top-level chrome, so this one file covers the whole IDE.
     - `pybeans/ui/canvas_theme.py` (restructured): the old flat,
       always-light `QColor` module constants (`SELECTION_COLOR` etc.)
       are now a `CanvasPalette` dataclass behind `set_theme(name)`/
       `current()`, with real light *and* dark palettes. Deliberately
       **not** kept as reassignable bare module globals: `canvas_items.py`/
       `design_canvas.py` used to do `from .canvas_theme import
       SELECTION_COLOR`, and a `from X import Y` binding points at
       whatever object `Y` was *at import time* — a later
       `canvas_theme.SELECTION_COLOR = new_color` reassignment would
       never be seen by that already-bound name (a real, well-known
       Python gotcha, not a hypothetical one). Every canvas paint call
       site now does `canvas_theme.current().SELECTION_COLOR` (or
       caches `palette = canvas_theme.current()` once per `paint()`
       call) instead, which is always live. One related fix along the
       way: `DesignCanvasPanel`'s drop-highlight item used to bake its
       pen/brush color in only once, the first time the highlight
       `QGraphicsRectItem` was created, and never touch it again on
       later drags — re-applied every call now, so a live theme switch
       can't leave a stale color on an already-created highlight.
     - `app.py`'s `run()` reads `AppSettings(AppDatabase()).theme` at
       startup and applies both; `MainWindow._apply_theme()` (called
       from `action_open_settings` right after a Settings dialog
       accept) re-applies both live, plus `design_canvas.scene.update()`
       to force an immediate repaint.
     - **Real bug found only by the user testing a real, on-screen
       window** — not by this session's headless (`QT_QPA_PLATFORM=
       offscreen`) test suite, which structurally cannot observe it:
       `app.setStyleSheet("")` alone does not reliably force an
       *already-rendered* widget to drop cached dark styling and
       revert to light — switching dark → light left every currently-
       visible widget still rendering dark. `ide_theme.apply_ide_theme()`
       now explicitly walks `app.allWidgets()` and calls
       `widget.style().unpolish(widget)` / `.polish(widget)` /
       `.update()` on each after every `setStyleSheet()` call, which is
       the standard fix for this well-known Qt behavior. Regression-
       tested by asserting a widget *constructed before* the theme
       switch is among the ones actually repolished (a widget created
       *after* would pick up new styling automatically either way and
       wouldn't have caught this). Worth remembering for any future
       runtime-restylable feature: a headless smoke test confirming
       `app.styleSheet()` has the right *string* is not proof the
       already-rendered UI actually looks right — this class of bug
       needs a real display.
     - PyBeans' own IDE theme, the canvas/Design-Canvas theme, and the
       *generated apps a user builds* (Unit 3, not started yet) are
       three deliberately independent theming surfaces — a dark IDE
       does not imply a dark generated app, and vice versa.
     - **Second real bug, same theme switch, found only after the
       first fix**: the repolish fix above wasn't sufficient either —
       the user re-tested on a real window and the switch still did
       nothing at all. Root cause, found by rendering an actual
       `QWidget.grab()` screenshot comparison (which proved the
       theme-application *code* itself was already correct) and then
       reasoning about the gap between that render and a real Windows
       window: `QT_QPA_PLATFORM=offscreen`'s default Qt style is
       already `"Fusion"`, while a real Windows window defaults to a
       *native* style that silently ignores most QSS color rules on
       complex controls (buttons, combo boxes, tab bars, scrollbars) —
       a well-documented Qt/Windows behavior, not a PyBeans bug.
       `apply_ide_theme()` now calls `app.setStyle("Fusion")`
       unconditionally before applying either theme's stylesheet,
       since Fusion is the one style Qt itself recommends for any
       stylesheet-driven app, and Unit 1's per-widget
       `background_color`/`text_color` styling has this exact same
       blind spot. This specific fix could not be verified by this
       session at all — offscreen's style was already Fusion before
       the fix existed, so nothing headless can distinguish "works"
       from "doesn't work" here; only a real window can confirm it.
   - ✅ **Python brand accent (requested after Unit 2 landed)**: a
     "touch of blue and yellow" nod to Python's own logo colors,
     applied as *accents* rather than dominant fills — the app still
     reads as light/dark mode first. `ui/ide_theme.py` gained
     `_PY_BLUE`/`_PY_BLUE_LIGHT`/`_PY_YELLOW` (`#306998`/`#4B8BBE`/
     `#FFD43B`) and a shared `_ACCENT_QSS` block (blue dock title bars,
     blue menu/list/tree selection highlights, a yellow focus ring on
     inputs/buttons, a yellow underline beneath the toolbar) — used by
     **both** themes now, not just dark: `_LIGHT_QSS`, previously a
     genuinely empty string ("no override at all"), is now
     `_ACCENT_QSS` alone, so light mode keeps its native/Fusion
     backgrounds but picks up the same brand touch dark mode gets.
     `ui/canvas_theme.py`'s `SELECTION_COLOR`/`DROP_HIGHLIGHT_*` (light
     and dark) were retuned to the matching Python blues, so the
     Design Canvas's selection outline — one of the most-seen elements
     in the app — carries the same accent as the chrome. Verified
     visually via the same `QWidget.grab()` screenshot technique used
     to diagnose the Fusion-style bug above, on a real `MainWindow`
     instance in both themes.
   - ✅ **Cyberpunk redesign (the accent pass above was judged "looks
     bad" — replaced with a bolder treatment, not a tweak)**: three
     pieces.
     - `ui/welcome_screen.py`'s background is no longer static: a
       `QTimer`-driven `paintEvent` continuously blends two neon glow
       blobs (yellow, blue) with `QPainter.CompositionMode_Plus`
       (additive blending) over a near-black base — additive blending,
       not a flat alpha-blended gradient, is what makes overlapping
       light actually read as "glowing" rather than muddy; a first
       attempt using a plain darkened `QLinearGradient` looked flat and
       olive-green in a screenshot check and was redone this way
       instead. `glow_alphas(phase)` (a pure function, pulled out of
       `paintEvent` specifically so the transition math is unit-testable
       without constructing a widget) drives each glow's alpha via a
       shared cosine cycle, so dominance swaps smoothly between the two
       colors rather than jumping. The timer only runs while the screen
       is actually visible (`showEvent`/`hideEvent` start/stop it) —
       no point repainting a hidden widget forever once a project is
       open and `central_stack` has switched away. Content sits in
       semi-opaque dark "panel" cards (neon-blue border) on top, so
       text stays readable while still tinting with whatever the
       background is doing underneath.
     - `ui/hover_glow.py` (new): every `QPushButton` in PyBeans' own UI
       gets a real, blurred yellow glow on hover — QSS has no
       box-shadow equivalent, so this needed an actual
       `QGraphicsDropShadowEffect` (zero offset + blur reads as "glow,"
       not "shadow"), applied/cleared via a single `HoverGlowFilter`
       installed once, application-wide, on `QApplication` (`app.py`).
       This is the reason it didn't need touching `new_project_dialog.py`,
       `new_table_dialog.py`, `settings_dialog.py`, or
       `welcome_screen.py` individually — a `QApplication`-level event
       filter sees Enter/Leave for every `QPushButton` anywhere in the
       app, present and future, for free.
     - Export/Package now show a `QProgressDialog` while the user
       waits (previously: nothing, just the Output Console filling in
       quietly). Export's is a plain indeterminate busy bar with no
       cancel button — `export_project()` has no per-file progress
       signal to show a real percentage from, and canceling mid-copy
       would leave a half-written destination, worse than waiting.
       Package's is also indeterminate (PyInstaller's own stdout has
       no clean percentage either) but its label text is kept
       live-updated with the latest `ApplicationRunner.output_line`
       (PyInstaller's own stage messages), and its Cancel button is
       wired to the real `action_stop_packaging()` — safe here, unlike
       Export, since terminating the subprocess is exactly what Stop
       Packaging already does. **Real, non-obvious Qt behavior found
       and fixed along the way**: `QProgressDialog.close()` — even a
       plain programmatic close on a *successful* completion path, not
       just the user clicking the button — unconditionally re-emits
       `canceled` too. Confirmed by inspection, not assumed: a small
       script wiring `canceled` to a tracking slot and calling
       `.close()` on a never-clicked dialog printed a fired signal.
       Left unhandled, every successful packaging run would have
       spuriously re-invoked `action_stop_packaging()` on an
       already-finished process — harmless in effect
       (`ApplicationRunner.stop()` no-ops when nothing is running) but
       semantically backwards. Fixed by disconnecting `canceled` in
       `_close_package_progress()` before calling `.close()`.
   - ✅ **Landing page redesign (real user testing found real problems
     the cyberpunk pass above didn't catch)**: a screenshot of the
     actual running app surfaced two genuine bugs plus a request for a
     full structural redesign, not a tweak.
     - **Bug: every workspace dock was visible on the landing page.**
       `MainWindow` created and showed all seven tool docks (Project
       Explorer, Widget Toolbox, Database, Property Inspector, Object
       Hierarchy, AI Assistant, Output Console) at startup regardless
       of whether a project was open — meaningless clutter before
       `_on_project_activated` ever runs. Fixed by hiding all of them
       (tracked in a new `self._workspace_docks` list) right after
       creation, and showing them only from `_show_workspace()`
       (called both at project activation and Save As), verified via a
       real `MainWindow` screenshot with zero project loaded.
     - **Bug (self-inflicted): 9 of 10 real Recent Projects entries
       were smoke-test junk.** Every prior phase's (and this phase's)
       smoke scripts that constructed a real `MainWindow()` without
       overriding `app_db` wrote into the actual per-user
       `AppDatabase` — see CLAUDE.md's Testing section for the
       cleanup and the standing rule this established. Removed by
       hand (`AppDatabase.remove_recent_project()`) for every entry
       whose path lived under `AppData\Local\Temp`.
     - `pybeans/ui/welcome_screen.py` structural rewrite: a single
       centered vertical column (icon + two-tone wordmark, two primary
       actions, recent projects, a quiet feature-highlight chip row,
       version) replacing the first pass's two side-by-side bordered
       panels — the centered-column shape is the same convention
       VS Code/JetBrains/Xcode use for their own launcher screens, and
       is what "professional" and "minimalistic" cash out to here
       concretely, not just an adjective.
     - Background replaced entirely: a hexagonal grid
       (`hex_centers`/`hex_corners`, pure functions) where a diagonal
       wavefront (`hex_wave_intensity`) lights individual hexes up in
       sequence, colored yellow through blue as it sweeps — not the
       two-blob ambient glow from the first pass, which the user
       explicitly didn't like. **Two more real bugs found by screenshot,
       not by the passing unit tests**: (1) the first wave-width value
       (0.10, linear falloff) covered nearly half the screen in a
       muddy olive-green — yellow and blue aren't adjacent hues, so any
       *wide* blended region between them reads as muddy, confirming
       this is a real, recurring failure mode for this codebase's
       color-blending code, not a one-off; fixed by narrowing the band
       (0.045) and switching to a squared falloff, so only a couple of
       hex-columns are ever actually mid-transition — the muddy tone
       still exists but only briefly, in a thin band, reading as a
       crisp light-chase rather than a wash. (2) the lit-hex border
       alpha had a `+ 40` floor meant to keep it visible at low
       intensity, which instead left a permanent faint tint on every
       hex that had *ever* been part of the wave, not just the
       currently-lit ones — removed so intensity fully reaches zero
       alpha, matching the always-transparent baseline exactly.
     - Recent Projects (`recent_display_entries()`, pure/pathlib-only):
       shows the project name only, never the raw filesystem path
       inline — the full path is still available via `QListWidgetItem.
       setToolTip()`, one hover away. A name that collides with
       another *currently listed* recent entry gets its immediate
       parent folder name appended (`"MyProject · Downloads"`), not
       the full path — just enough to disambiguate.
     - `pybeans/ui/app_icon.py` (new, shared between `welcome_screen.py`
       and `main_window.py`/`app.py`): resolves `pybeans/resources/
       app_icon.png` (inside the importable package, via `__file__`,
       so it works regardless of process cwd) and degrades to `None`
       everywhere, never raising, since an app icon is cosmetic and
       must never be able to crash startup. The actual icon file isn't
       shipped in the repo — provided by the user separately. The
       landing page's wordmark (`_wordmark_html()`) approximates the
       provided reference logo's font treatment (bold/`QFont.Weight.
       Black`, slightly letter-spaced via `QFont.setLetterSpacing()`
       — not CSS `letter-spacing`, which Qt's stylesheet system doesn't
       reliably support — two-tone blue "Py" / yellow "Beans") rather
       than reproducing the exact artwork, which Claude has no
       mechanism to extract pixel data from (an image pasted inline in
       chat isn't a file path Claude can read).
   - ✅ **Four follow-up fixes from real user feedback on the redesign
     above** — a live screenshot review, not a re-guess.
     - **Icon path was genuinely ambiguous, not just unset.** The user
       tried `pybeans/resources/app_icon.png` and it wasn't found —
       `icon_path()` only checked the package-internal location
       (`<repo root>/pybeans/resources/`). This repo's nested layout
       (an importable `pybeans` package living inside a repo root also
       named `pybeans`) makes "pybeans/resources/" genuinely ambiguous
       between two equally-plausible real paths, confirmed by the user
       hitting exactly that ambiguity, not a hypothetical one. Fixed
       by checking both, repo-root-relative first (`icon_path()` now
       returns a list-checked result, not a single computed path) —
       the more natural reading of "the pybeans folder" for someone
       browsing the project rather than the Python import system.
     - **Landing chrome now matches the always-dark landing page
       regardless of IDE theme.** `ide_theme.apply_landing_chrome()`/
       `clear_landing_chrome()` (new) force the menu bar/toolbar/status
       bar to the same near-black look as `welcome_screen.py` while it
       is showing, and revert to whatever the user's actual chosen
       theme specifies once a project opens — a widget's own
       `setStyleSheet()` takes precedence over the `QApplication`-level
       stylesheet for the same selectors, so this cleanly overrides
       just these three widgets without touching the stored theme
       preference. `MainWindow._show_welcome()`/`_show_workspace()`
       call these; `self._main_toolbar` had to be captured as an
       attribute in `_build_toolbar()` (it wasn't before) to have
       something to target.
     - **The hex background was redesigned again**: "soothing," a
       "broad wave," and hexagons "slightly visible" even at rest were
       all real, specific complaints about the *previous* screenshot-
       verified version, not vague dissatisfaction. `hex_wave_intensity`'s
       default width went from 0.045 (a crisp, narrow sweep, the
       previous fix's deliberate answer to the *original* muddy-olive
       bug) to 0.34 with linear (not squared) falloff — broad and soft.
       Broadening it reopened the muddy-color risk the narrow version
       had specifically avoided, so the fix isn't width-based this
       time: `glow_weights()` (new, brought back the cosine-crossfade
       shape a since-deleted `glow_alphas` had used in an even earlier
       revision) and `_paint_glow_hex()` draw each lit hex *twice*,
       once per color, under `QPainter.CompositionMode_Plus` (additive
       compositing) instead of pre-blending a single interpolated RGB
       color — overlapping yellow + blue light brightens toward
       white/cyan the way real light actually mixes, rather than
       muddying toward brown/olive the way pigments do, so a *broad*
       lit region no longer implies a muddy one. `hex_centers()` now
       also returns each hex's column index (a 3rd tuple element) so
       the always-visible baseline state can deterministically
       alternate a faint gold/blue tint by column instead of one flat
       grey-blue color, and that baseline alpha was raised from 28 to
       45 — "slightly visible... even without" the wave passing over it.
     - **Recent Projects rewritten from `QListWidget` items to real
       `QPushButton` rows** (inside a `QScrollArea`, capped at ~190px
       tall) specifically so each row can carry the same real
       `QGraphicsDropShadowEffect` hover glow every other button on
       this screen already gets for free from the app-wide
       `HoverGlowFilter` (`hover_glow.py`) — a `QListWidgetItem` isn't
       a `QWidget` and structurally cannot hold a graphics effect at
       all, so genuine parity with the button glow wasn't reachable by
       styling a `QListWidget` harder. Each row also gained a solid
       (not transparent) dark panel background so it reads clearly at
       rest against the animated hex background behind it — low
       resting-state contrast against a busy background, not just
       "no hover feedback," was the actual complaint. Interaction
       changed from double-click to single-click as a side effect of
       using real buttons — a reasonable, arguably more standard
       launcher-screen convention (VS Code's own recent-projects list
       opens on a single click), not treated as a regression.
   - ✅ **Fifth pass — a fresh screenshot with specific areas circled**,
     not vague dissatisfaction. Four changes.
     - **Menu bar + toolbar now fully hidden on the landing page**
       ("the ribbon part is not required at the landing page... needed
       only when at workspace"), not just re-colored to match (the
       previous pass's fix). `MainWindow._show_welcome()`/
       `_show_workspace()` now call `self.menuBar().setVisible(...)`/
       `self._main_toolbar.setVisible(...)` directly — `ide_theme.
       apply_landing_chrome()`/`clear_landing_chrome()` are kept as a
       defensive no-visible-effect fallback for either ever being
       shown again while landing is active, not removed. Settings
       becomes unreachable from the landing page as a direct
       consequence (no menu, no toolbar) — a real, known tradeoff of
       the literal request, not something a substitute gear-icon was
       added to paper over, since none was asked for.
     - **Layout rebalanced for less scrolling**: header's leading
       `addStretch` dropped from 3 to 1 (pulls the icon/wordmark up),
       the feature-chip row removed entirely (its content moved into
       the typewriter subtitle instead — see below), and the Recent
       Projects scroll area's max height raised 190px -> 320px — all
       three specifically so more than 2 recent projects are visible
       without scrolling, the literal ask. The "RECENT PROJECTS" label
       itself was also "not visible enough" per direct feedback:
       10px/`#8fa8b8` -> 13px/700-weight/`#d8e6ee`.
     - **Wordmark**: font family set to `"Rostex"` (`QFont("Rostex")`
       — Qt substitutes gracefully if the family isn't installed on a
       given machine, never raises) and the zero-offset colored glow
       effect replaced with a true offset drop shadow (`QColor(0,0,0,
       200)`, `offset(3,3)`, `blurRadius=10`) — "shadow effect"
       specifically, not the glow already there. A `QLabel` can only
       carry one `QGraphicsEffect` at a time, so this is a genuine
       either/or, not glow-plus-shadow.
     - **Feature chips replaced by a typewriter-animated subtitle**:
       cycles through the app's tagline and all six feature names
       (`_TYPEWRITER_PHRASES`), typing one character at a time, holding
       briefly, then deleting one character at a time before moving to
       the next phrase, looping forever. The state machine
       (`TypewriterState`, `typewriter_text()`, `typewriter_advance()`)
       is a plain dataclass + two pure functions with zero Qt/timer
       references — the same "extract the pure logic, wire a thin Qt
       layer on top" shape as `hex_wave_intensity`/`glow_weights`
       above, and for the same reason: every typing/holding/deleting/
       phrase-advance transition is then directly assertable in a test
       without a `QTimer` or real elapsed time involved. Font family
       set to `"Vipnagorgialla"`, same graceful-substitution behavior
       as the wordmark's `"Rostex"`. Driven by its own `QTimer`
       (`_typewriter_timer`, 55ms/character), started/stopped alongside
       `_glow_timer` in `showEvent`/`hideEvent` for the same reason
       (don't animate a hidden widget forever).
   - ✅ **Sixth pass — landing-page polish + a workspace-navigation gap**,
     four independent fixes from direct feedback on the fifth pass plus
     the multi-page work below.
     - **Typewriter subtitle**: swapped `"Vipnagorgialla"` for
       `"Orbitron"` (a real sci-fi/geometric HUD font on Google Fonts,
       matching "needs to look futuristic" more literally than a
       generic display face), added a thick blinking cursor
       (`_TYPEWRITER_CURSOR_CHAR = "█"`, a full block, not a thin `|`),
       and reworked the timing so a phrase is visible ~2s and erased in
       ~1s *regardless of its length* -- the old model ticked one
       character per fixed-interval `QTimer` tick for typing, holding,
       *and* deleting alike, so a 39-character phrase took ~4x longer
       to erase than a 13-character one. The fix keeps the pure state
       machine (`typewriter_advance()`) untouched -- it still just
       processes "one tick = one char/hold-step" -- and instead has the
       Qt layer (`_advance_typewriter()`) call
       `self._typewriter_timer.setInterval(...)` after every tick,
       computed by a new `_typewriter_tick_interval()`: a fixed
       `_TYPEWRITER_HOLD_TICK_MS` while `state.holding_ticks > 0`
       (checked first, mirroring `typewriter_advance()`'s own
       precedence -- `deleting` is already `True` during the hold, so
       checking it first would misfire), else
       `_TYPEWRITER_DELETE_SECONDS * 1000 / len(phrase)` while
       deleting, else the fixed typing interval. The cursor blinks on
       its own independent `QTimer` (`_cursor_timer`, 500ms,
       `_advance_cursor_blink()`), and both the typing tick and the
       blink tick funnel through one `_refresh_typewriter_label()` so
       neither can stomp the other's half of the label text.
     - **A way back to the landing page**: there was previously no UI
       path from an open project back to the start screen short of
       quitting PyBeans entirely. `ProjectManager.close_project()` (new,
       trivial -- clears `self._active_project`) +
       `MainWindow.action_close_project()` (new, wired to File > Close
       Project and a toolbar button) reuse `closeEvent()`'s existing
       save-or-discard `QMessageBox.question()` prompt, then call
       `self._runner.stop()`/`self._packager.stop()` (the *interactive*
       stop, not `closeEvent()`'s blocking `shutdown()` -- a project
       close should offer to stop cleanly, not force-kill, and the
       runner/packager need to stay reusable for the *next* project
       opened in the same PyBeans session, which `shutdown()` isn't
       guaranteed to leave in a restartable state) before returning to
       `_show_welcome()`.
     - **Workspace docks decluttered further, not just on landing**:
       the prior pass hid all seven docks on the landing page but
       force-`.show()`'d every one of them the moment a project opened
       -- exactly the clutter the user was still seeing, per a fresh
       screenshot with all seven circled. `_show_workspace()` no longer
       calls `dock.show()` at all; docks stay hidden until the user
       opts in. A `&View` menu with each dock's `toggleViewAction()`
       already existed in the menu bar, but wasn't a **ribbon**
       affordance as asked ("clicking View button in ribbon") -- a new
       `QToolButton` (`_panels_button`, `InstantPopup` mode, its own
       `QMenu` built from `self._workspace_docks`) was added directly
       to the toolbar for that. Nothing about `action_run_application`'s
       existing `self._output_console_dock.show()` self-reveal (so
       Run's output is visible without a manual step) needed to change
       -- that's progressive disclosure of one specific dock for one
       specific action, not a re-opt-out of the decluttering.
     - **Grid color, adjustable**: `EditorPreferences.grid_color: str`
       (new field, `""` default meaning "use the active theme's
       `GRID_COLOR`" -- backward compatible since `EditorPreferences(**raw)`
       already tolerates a saved dict missing a newer field).
       `canvas_theme.py` gained a module-level override
       (`set_grid_color_override()`/`grid_color()`/`grid_color_active()`,
       same "call fresh each time, never bind at import time" pattern
       Unit 2 already established for `current()`) -- `grid_color_active()`
       (the more-visible dotted grid shown while dragging) lightens the
       override 50% via `QColor.lighter(150)` rather than needing its
       own separate stored color. `SettingsDialog` exposes it as a
       `GRID_COLOR_PRESETS` name->hex dict (`canvas_theme.py`, a small
       curated "palette" -- the literal word used in the request) plus
       a `"Custom…"` entry that opens `QColorDialog.getColor()`.
       `design_canvas.py`'s `_CanvasScene.drawBackground()` now calls
       `canvas_theme.grid_color()`/`grid_color_active()` instead of
       reading `palette.GRID_COLOR`/`GRID_COLOR_ACTIVE` directly.
   - ✅ **Unit 4 — pages schema + migration** (`pybeans/core/pages.py`,
     new, pure Python, same layer as `core/project.py`): `PageEntry`
     (`name`, `design` -- a raw `DesignDocument.to_dict()` payload,
     matching how `project.data["design"]` was already stored --
     `codegen_identity_override`), `default_pages_data()` (one empty
     starter page, seeded by `ProjectManager.create_project()` for
     every new project going forward), and `migrate_project_data()` --
     additive and idempotent: a payload that already has `"pages"` is
     returned as-is; one with neither `"pages"` nor `"design"` (an
     empty/pre-format `data` dict) is seeded fresh; a genuine v1
     single-document payload (`"design"` present, no `"pages"`) is
     wrapped as that project's sole page. The stale `data["design"]`
     key is deliberately **left in place**, not deleted, as cheap
     downgrade-safety for an older PyBeans build that only knows that
     key. `PROJECT_FILE_VERSION` bumped 1 -> 2 in `core/constants.py`;
     `Project.from_dict()` runs every loaded payload's `data` through
     `migrate_project_data()` unconditionally, so this is the one
     choke point that guarantees `project.data["pages"]`/
     `["start_page_id"]` are always present downstream -- no defensive
     fallback code was added anywhere else in the UI layer, on the
     strength of that invariant.
     - **The identity-preservation subtlety** (not in the original
       draft plan, found while writing the migration): every
       `DesignDocument.root` defaults to `object_name="MainWindow"`
       (`design/model.py`), so if a migrated legacy page's codegen
       class name were freshly derived from the *page's own name*
       (Unit 6's `derive_page_class_name()`) rather than preserved from
       what the project's *existing* `logic/<name>.py` file was already
       named, migration would silently orphan that hand-written file --
       codegen would think no logic file exists yet for the "new" class
       name and create a second one alongside the orphaned original,
       breaking FR-019's write-once guarantee for every project that
       predates this feature. `PageEntry.codegen_identity_override` is
       the fix: set to `derive_class_name(document)` (the same
       resolution the project's `logic/<name>.py` was originally
       written under) during migration, left `None` for every page
       created after migration (which get a fresh page-name-derived
       identity instead, via Unit 6's `resolve_page_class_names()`).
       Verified in `tests/test_pages.py` by asserting the migrated
       page's override matches `derive_class_name()` exactly, not just
       that migration "succeeds".
   - ✅ **Unit 5 — Pages panel + switching + per-page undo**:
     `pybeans/ui/panels/pages_panel.py` (new) is a passive view, same
     contract as `database_panel.py` -- every mutation (add/rename/
     delete/set-start-page) is actually carried out by `MainWindow`
     (`action_add_page`/`action_delete_page`/`action_rename_page`/
     `action_set_start_page`), which then calls `set_pages()` to
     reflect the result back; the panel never edits `project.data`
     itself. A new "Pages" dock joins `self._workspace_docks` (so it
     inherits the sixth pass's decluttering -- hidden by default,
     reachable via the `&View` menu/toolbar button like every other
     dock, deliberately not special-cased to be visible-by-default even
     though it's central to this feature, for consistency with the
     just-shipped "declutter everything" fix).
     - **Page switching** (`MainWindow._load_page()`/`_switch_to_page()`)
       reuses the exact swap sequence project-open and undo/redo-restore
       already used (`design_canvas.load_document()` /
       `object_hierarchy.set_document()` /
       `property_inspector.set_selection()`, wrapped in the existing
       `_restoring_document` guard) -- confirmed by reading
       `design_canvas.py` that `load_document()` is already a full
       destructive scene rebuild, identical in shape to what those two
       existing call sites needed, so no new canvas-side plumbing was
       required.
     - **Per-page undo, not a shared stack**: `self._undo_stacks: dict[page_id,
       UndoStack]`, lazily created (and `.reset()` with that page's own
       just-loaded document) the first time a page is visited in a
       session, preserved thereafter; `self.undo_stack` is re-pointed
       to the target page's stack inside `_load_page()`. A shared stack
       would let Ctrl+Z *after switching pages* restore the wrong
       page's design -- a real correctness bug, not a UX nicety -- and
       the fix is a pure reference re-point: every one of the ~8
       existing `self.undo_stack.*` call sites (`action_undo`,
       `_commit_undo_snapshot`, etc.) needed zero changes, since only
       *which* `UndoStack` object `self.undo_stack` happens to name
       changed, never how it's called.
     - `_sync_design_to_project()` now writes into
       `project.data["pages"][self._current_page_id]["design"]` instead
       of the old flat `project.data["design"]` -- every existing
       caller (`action_save_project`, `action_generate_code`,
       `action_run_application`, `action_export_project`,
       `action_package_application`, `action_close_project`) needed no
       changes, since the method's name and contract ("sync the live
       canvas back to the project") stayed the same.
   - ✅ **Unit 6 — per-page codegen + minimal navigation wiring**:
     - `WidgetNode.nav_target_page_id: str | None = None` (new field,
       `design/model.py`) -- `None` by default so every pre-existing
       save loads correctly with no migration needed for this
       particular field (unlike the pages wrapper itself, this one
       needed no `migrate_project_data()` entry since `.get()` already
       degrades gracefully).
     - `codegen/python_generator.py`: `derive_page_class_name(page_name,
       used)` (a page's class name comes from the *page's own name*,
       not `derive_class_name(document)`'s `document.root.object_name`
       -- confirmed by inspection that literally every `DesignDocument`
       defaults its root to `"MainWindow"`, which would collide across
       every page in a project unless the user manually renamed each
       page's root widget, an unreasonable thing to require).
       `generate_ui_module()` gained two optional, non-breaking params:
       `class_name_override` (bypasses `derive_class_name()`) and
       `page_name_lookup` (page_id -> name, carried on `_GenContext` for
       `_property_statements()` to resolve a nav target into a name).
       `generate_page_registry_module()` (new, always-regenerated
       `ui/page_registry.py`: a `PAGE_CLASSES` dict + `START_PAGE`
       string, importing every page's logic class) and
       `generate_multipage_main_module()` (new, write-once, a generic
       `QStackedWidget`-in-`QMainWindow` host that reads the registry
       rather than hardcoding a page count or class name -- used for
       *every* new project going forward, including single-page ones,
       specifically so `main.py` never needs regenerating the first
       time a project grows from 1 page to 2; adding/renaming/removing
       a page only ever touches the always-regenerated registry file).
     - **The nav-target connection itself**: a "clicked"-capable widget
       (checked via `"clicked" in get_spec(wt).signals` -- deliberately
       narrow, only that one signal, not a general event system) with
       `nav_target_page_id` set gets one emitted line:
       `{ref}.clicked.connect(lambda: getattr(self, "_navigate", None)
       and self._navigate({target_name!r}))`. The `getattr(...) and
       ...` guard is load-bearing, not defensive style -- Live Preview
       (`ui/preview.py`) instantiates `Ui_{class}()` standalone,
       decoupled from any `MainWindow`-style host, so `self` never
       carries a `_navigate` attribute there and the guard makes it a
       silent no-op; the real generated app's `MainWindow` host (inside
       `generate_multipage_main_module()`'s template) sets
       `page._navigate = self.navigate_to` on each page right after
       constructing it, making the identical generated line a real page
       switch there. This only works because `self` inside a generated
       `Ui_{class}.setup_ui(self, form)` method is literally the *same
       object* as `form` in the real generated app -- `logic/<name>.py`'s
       `__init__` calls `self.setup_ui(self)` (multiple inheritance:
       `class {class_name}(QWidget, Ui_{class_name})`), so `self.some_button`
       inside `setup_ui` and the page instance the host later attaches
       `_navigate` to are the same object; confirmed by actually
       `exec()`-ing generated code and clicking a real wired button
       (`tests/test_multipage_codegen.py`'s
       `RealNavigationThroughGeneratedCode`), not just by reasoning
       about it, since this identity relationship is exactly the kind
       of thing that's easy to get subtly wrong and have look right in
       source-text assertions alone.
     - `codegen/service.py`: `generate_multipage_project_source(project,
       pages, start_page_id)` loops `generate_project_source()`'s
       per-page logic (ui/logic file pair, same `_atomic_write`/
       `_write_once` primitives, unchanged) across every page, then
       writes the registry (always) and the multi-page `main.py`
       (write-once). Each page's class name comes from a new standalone
       `resolve_page_class_names(pages) -> dict[page_id, class_name]` --
       split out from the generation loop specifically because
       `MainWindow.action_generate_event_handler()` (FR-014's AI
       handler wiring) needs to know which `logic/<name>.py` file the
       *currently active page* maps to **without** regenerating code
       first, and using `derive_class_name(document)` there (the old,
       pre-Phase-8 call) would always resolve to `"MainWindow"` and
       silently patch a different page's logic file, or fail to find
       any file at all. `resolve_page_class_names()` is deterministic
       given the same `pages` dict in the same (insertion) order, which
       Python dicts + the existing JSON round-trip already preserve, so
       calling it fresh from `project.data["pages"]` at handler-wiring
       time reproduces exactly what a real generation run last wrote to
       disk.
     - `pybeans/ui/panels/property_inspector.py` gained a "Navigation"
       group (`_build_navigation_group()`), shown only for widget types
       whose registry `signals` include `"clicked"`, with an "On Click,
       Go To:" combo populated via a new `set_page_choices(pages)`
       (called by `MainWindow` alongside `pages_panel.set_pages()`
       whenever the page list changes). Writes `node.nav_target_page_id`
       directly (a typed field, not a `PropertySpec`-driven property)
       and emits `node_changed(node_id, "navigation")` -- a fourth
       `kind` alongside the existing `"geometry"`/`"appearance"`/`"name"`;
       `MainWindow._on_property_changed()` needed no new branch for it,
       since its existing unconditional fall-through
       (`_schedule_preview_refresh()` + `_schedule_undo_commit()`)
       already covers "some non-visual node state changed, mark it
       dirty" correctly.
     - **Export/Package needed no changes**, confirmed by re-reading
       `export/service.py`: `EXPORTED_SUBDIRS` already `shutil.copytree()`s
       whole `ui/`/`logic/` directories, which sweeps up every page's
       files plus `page_registry.py` automatically; PyInstaller's
       normal import-graph analysis follows `main.py -> page_registry.py
       -> logic/<page>.py` like any other ordinary Python import, no
       `--add-data`/`--hidden-import` needed. `action_export_project`/
       `action_package_application` in `main_window.py` were changed
       only to call the new shared `_generate_all_pages_source()`
       helper instead of `generate_project_source()` on the single
       active-page document, so an export/package always reflects every
       page, not just whichever one happened to be open on canvas.
     - **Run Application now runs the full multi-page app**, not just
       the active page's document -- a deliberate change from the
       pre-Phase-8 behavior, made specifically so page-to-page
       navigation can actually be exercised end-to-end by a user
       clicking Run. Live Preview (`action_live_preview`) was left
       single-page/active-document on purpose, for fast dev-loop
       iteration on whichever page is currently being edited.
     - Verified with `tests/test_multipage_codegen.py` (generation
       mechanics: one ui/logic pair per page, registry contents,
       `main.py` written once across two generations with a different
       page set, duplicate-page-name dedup, migrated-page identity
       preservation, nav emitted only for "clicked"-capable types) and
       a scripted headless `MainWindow` walkthrough (same treatment as
       the original Phase-7 undo/export/package verification) exercising
       add/switch/rename/set-start/delete-page, per-page undo isolation
       across a page round-trip, and a full multi-page code generation
       with a real `_navigate(...)` call present in the output.
   - ✅ **Unit 3 — default polished visual theme**, built last and
     prompted by a direct exploratory question: the user suggested
     Python "wouldn't do good enough" for a polished look and floated
     dropping to C++. The pushback given (and agreed to): PySide6 *is*
     already the C++ layer -- Qt renders everything natively, Python is
     just the binding -- so there's no rendering ceiling to break
     through; what makes generated apps look plain is default widget
     styling, achievable entirely via QSS, and a compiled/custom
     rendering layer would break FR-018/M-038's "generated code stays
     plain, hand-editable Python" promise for no real gain. Built as a
     QSS-only pass on that basis.
     - `pybeans/design/theme.py` (new, pure data + QSS template
       strings, zero PySide6 imports -- same convention as
       `color_utils.py`/`alignment.py`): ONE default theme (confirmed
       with the user earlier in Phase 8: a preset picker was
       explicitly declined in favor of a single theme, keeping the
       data shape simple), flat and rounded (6px corners), accented
       with Python's own lighter logo blue (`ACCENT = "#4B8BBE"`,
       already used for selection color and dark-theme IDE chrome
       elsewhere -- keeps one consistent brand thread across the whole
       app rather than introducing a fourth color identity). Per-type
       QSS fragments (`WIDGET_QSS`, keyed by `widget_registry.py`
       `type_id`) cover 19 of 24 widget types -- buttons, every text/
       numeric field type, checkables, group boxes, frames, tabs,
       progress bars, sliders, list/table widgets, scroll areas.
       `QLabel`, `QLabel_Image`, `QDial`, `QCalendarWidget`, and
       `QSplitter` are deliberately left native: `QLabel`'s look is
       already fully governed by Unit 1's contrast logic, and a good
       QSS-only treatment for the other four wasn't worth the risk
       without dedicated visual verification of something more
       elaborate.
     - **Delivery mechanism, and why it's split three ways rather than
       one shared stylesheet**: (1) per-widget QSS is emitted directly
       into each widget's own `setStyleSheet()` call, in BOTH
       `widget_factory.apply_properties()` (canvas + Live Preview) and
       `python_generator.py`'s `_property_statements()` (generated
       source) -- mirroring exactly how Unit 1's readability fix
       already works, for the same reason: Live Preview execs the
       *same generated text* a real app would run, so styling it any
       other way would silently diverge from what codegen emits. (2)
       `FORM_QSS` (the form/window's own background) is one line
       (`form.setStyleSheet(...)`) emitted into `generate_ui_module()`'s
       body -- which is *also* what makes it reach Live Preview
       automatically, since `preview.py` execs that exact generated
       `setup_ui()` text against a real form widget; zero changes were
       needed in `preview.py` itself, confirmed by re-reading it rather
       than assumed. (3) `APP_QSS` (global chrome, e.g. `QToolTip`
       styling) is seeded once into every generated `main.py` --
       write-once, freely editable/removable, and deliberately baked
       as *literal text* rather than an `import pybeans.design.theme`
       in the generated file, since an exported/packaged app must
       never depend on the `pybeans` package being installed on the
       machine running it. A shared theme module the generated app
       imports at runtime was considered and rejected for the same
       reason Unit 1 rejected it: it would need a new export/package-
       bundled directory, and would make an already-generated project
       retroactively reskin the moment PyBeans' own default theme ever
       changes -- wrong per FR-019's "preserve what's already
       generated" philosophy.
     - **The override cascade**: an explicit `background_color`/
       `text_color` from the Property Inspector still has to win over
       the theme's defaults. The theme's base QSS is emitted first,
       then the override as a same-selector rule appended after it --
       standard CSS cascade rules (same selector, later declaration
       wins) let `color`/`background-color` be overridden while every
       other themed property (`border`, `border-radius`, `padding`,
       hover/pressed/disabled states) stays intact. The override is
       scoped to the widget's *real* Qt class specifically
       (`type(widget).__name__` in `widget_factory.py`,
       `_qt_class_name(wt)` in `python_generator.py` -- both already
       existed for exactly this purpose) rather than a bare/`*`
       selector, so it can never bleed into a differently-typed child
       widget sitting inside a themed container.
     - **A real regression, found by running the existing test suite,
       not by inspection**: `tests/test_canvas_geometry.py`'s
       `test_only_x_given_leaves_y_width_height` started failing --
       a themed `QPushButton`'s explicit 100px-wide test geometry
       silently became 110px on canvas. Root cause, found by isolating
       the exact mechanism in a standalone repro script rather than
       guessing from the stack trace: `QGraphicsProxyWidget.resize()`
       (what `canvas_items.py`'s `DesignWidgetItem.resize()` actually
       calls, since it *is* a `QGraphicsProxyWidget`) clamps up to
       `effectiveSizeHint(Qt::MinimumSize)` for the *embedded* widget --
       unlike a plain `QWidget.resize()`, which doesn't consult size
       hints at all for a widget outside a layout. The theme's QSS
       `padding` raises that embedded widget's `minimumSizeHint()`,
       and the proxy silently refuses to shrink below it. Two fixes
       were tried and one turned out to be a red herring, confirmed by
       an isolated repro rather than assumed from reasoning about Qt's
       docs alone: `widget.setMinimumSize(0, 0)` on the *wrapped*
       widget changed nothing, because `(0, 0)` is Qt's own "no
       minimum set" sentinel value -- calling it is indistinguishable
       from never calling it, so Qt keeps falling back to
       `minimumSizeHint()` regardless. `widget.setSizePolicy(Ignored,
       Ignored)` (the semantically "correct-sounding" fix, since
       `QSizePolicy::Ignored` docs literally say "the sizeHint() is
       ignored") *also* didn't work -- `QGraphicsProxyWidget`'s
       `effectiveSizeHint()` computation doesn't fully respect it
       either, confirmed empirically. The fix that actually worked:
       `self.setMinimumSize(0, 0)` called on the **proxy itself**
       (`DesignWidgetItem.__init__`, right after `setWidget()`) -- a
       `QGraphicsWidget`-level property, genuinely distinct from (and
       not subject to the same "0 is a no-op" ambiguity as) the
       wrapped `QWidget`'s own `minimumSize()`. Worth remembering for
       any future QSS or sizing-related change to any themed widget
       type: this tool's core WYSIWYG guarantee -- the exact geometry
       a `WidgetNode` holds is always what the canvas actually shows --
       can break silently from a stylesheet change alone, with no
       exception raised anywhere, and the fix belongs on the proxy
       item, not the wrapped widget.
     - Verified with `tests/test_theme.py` (pure -- every `WIDGET_QSS`
       key is a real registry `type_id`, every fragment has balanced
       braces, untouched types return `""` rather than raising),
       extended `tests/test_widget_factory.py`/`test_python_generator.py`
       (the override cascade, both directions), `tests/test_preview.py`
       (the form background reaches a real `PreviewWindow`), and
       `tests/test_codegen_service.py`/`test_multipage_codegen.py`
       (both `main.py` templates seed `APP_QSS`, both `ui_<name>.py`
       templates seed `FORM_QSS`) -- plus real `QWidget.grab()`
       screenshots of a canvas holding one of every themed widget type
       and of the matching Live Preview window, since (per this
       project's own established rule, re-confirmed here) passing
       tests alone don't prove a QSS/paint-related change actually
       looks right.

## Design decisions worth knowing (not obvious from code alone)

- **Project file format is plain JSON**, not pickle/binary — SRS 2.5
  requires project files stay human-readable and version-controllable.
  The `DesignDocument` tree serializes into `project.data["design"]`
  inside that same JSON file (see `main_window._sync_design_to_project`).
- **Widget geometry (x/y) is parent-relative**, matching Qt's
  `QGraphicsItem` parent-child coordinate model directly — a widget
  nested in a container has x/y relative to that container, not the
  canvas origin. This is why `DesignWidgetItem.setParentItem()` is
  used for nested widgets instead of flat scene placement.
- **Layout Management (FR-010) is editor-time, not live.** Setting a
  container's layout_mode runs `layout_engine.apply_layout()` once to
  reposition children immediately; it does not keep them live-relayouted
  as you drag. The Code Generation phase is what will emit a real
  `QVBoxLayout`/`QGridLayout`/etc. so the *generated app* re-flows live
  at runtime — don't try to make the canvas do live re-flow, that's
  the wrong layer for it.
- **AI provider API keys go through `keyring`** (OS credential manager),
  never written to disk in plaintext, and `CredentialStore` fails loudly
  (raises) rather than silently falling back to plaintext storage if
  `keyring` isn't installed — preserve that behavior in future providers.
- **`QGraphicsProxyWidget` does not chain up to `QGraphicsItem`'s own
  `ItemIsSelectable`/`ItemIsMovable` default click-to-select/drag-to-move
  behavior** — it overrides `mousePressEvent`/`mouseMoveEvent` to forward
  to the embedded widget hierarchy instead, and never calls the
  grandparent implementation, even when the embedded widget is fully
  `WA_TransparentForMouseEvents`. This silently broke plain click-select
  and click-drag-move on `DesignWidgetItem` from day one — resize still
  worked because it's entirely custom-implemented, and rubber-band
  selection still worked because that's handled by the scene directly,
  which is exactly why the bug read as "must rubber-band to select,
  clicking/dragging directly does nothing." Never caught by earlier
  tests because they all used `item.setSelected(True)` programmatically
  instead of real click events. Found by tracing real `QTest`-driven
  mouse events through the actual view pipeline after a user report.
  Fixed by implementing select-on-click and move-on-drag explicitly in
  `DesignWidgetItem` (`canvas_items.py`) instead of relying on `super()`.
  **Any new `QGraphicsProxyWidget` subclass added later needs the same
  explicit handling** — don't assume the base flags alone are enough.
- **`QGraphicsProxyWidget.shape()` returns only the embedded widget's
  native rect, not `boundingRect()`.** Qt's scene-level hit-testing
  (click delivery, `itemAt()`) uses `shape()`, not `boundingRect()` — so
  `DesignWidgetItem`'s resize-handle region, which is drawn outside the
  widget's actual rect (in `boundingRect()`'s `HANDLE_SIZE` margin), was
  only clickable in the sliver where a handle happened to overlap the
  widget's exact edge. `DesignWidgetItem.shape()` now explicitly returns
  `boundingRect()` to fix this. Same rule as above: any override that
  paints outside a `QGraphicsProxyWidget`'s native rect needs a matching
  `shape()` override, or that painted region will look interactive but
  never actually receive events.
- **`widget_factory.py`'s `apply_properties` is not a perfectly safe
  ground truth to copy verbatim** — found while building codegen and
  actually running the output: `QGroupBox` has no `setText()` in real
  Qt (it's `setTitle()`), so `apply_properties`' generic
  `hasattr(widget, "setText")` check silently no-ops for it, and the
  title only ever gets set via the `QGroupBox(text)` constructor arg.
  Codegen (`pybeans/codegen/python_generator.py`) special-cases this
  (`setTitle()` instead of `setText()`); `widget_factory.py` itself
  still relies on the constructor arg and hasn't been touched. If
  `widget_factory.py` ever changes how QGroupBox is constructed, this
  divergence needs revisiting.
- **`QLabel_Image`'s `image_path`/`scaled` properties are declared but
  dead** — `widget_factory.apply_properties` never reads them (no
  `QPixmap` is ever constructed despite being imported), so the canvas
  preview shows a static "[Image]" placeholder regardless of what's
  set. Codegen mirrors this faithfully rather than fixing it. A real
  gap worth fixing in a future pass (live preview + codegen both).
- **`MainWindow.closeEvent` shows a blocking `QMessageBox.question`**
  ("Save Before Closing?") whenever a project is active. Fine
  interactively, but a headless/scripted smoke test that calls
  `win.close()` on an active project will hang forever waiting for a
  click that never comes (found while writing an offscreen end-to-end
  walkthrough for the canvas UX pass) — don't call `.close()` in that
  kind of script; just let the process end, or patch `QMessageBox`
  first if you specifically need to exercise the close path.
- **`QGraphicsProxyWidget.resize()` silently clamps to the embedded
  widget's `minimumSizeHint()`** (e.g. ~92×21 for a default `QPushButton`
  with "Button" text) unless you call `.widget().setMinimumSize(1, 1)`
  first — bit several canvas tests during the UX pass before this was
  understood. Needed whenever a test asserts an exact small geometry on
  a `DesignWidgetItem` wrapping a real button/label.
- **`DesignCanvasPanel.document_changed` didn't actually cover everything
  its own docstring claimed** (found while wiring Live Preview's
  auto-refresh, Phase 4). Its comment says `# structural change:
  add/remove/reparent/layout`, but plain drag-move/resize
  (`_on_scene_mouse_release`) and keyboard nudge (`nudge_selected`)
  never emitted it at all, and the Object-Hierarchy-driven reparent path
  (`reparent_item`) didn't either despite the comment's claim. Fixed the
  reparent gap by adding the one missing `document_changed.emit()` call
  (it really is structural). Deliberately did **not** route drag/resize/
  nudge through `document_changed` too, even though they're also
  "changes" — that signal drives `object_hierarchy.refresh()`, a full
  tree rebuild, and firing it on every drag-release would regress
  hierarchy-panel scroll position/flicker for a signal that never
  changes tree structure. Added a separate `geometry_committed` signal
  instead, guarded to only fire when something actually moved (compares
  scene position at press vs. release). If you need "any design edit"
  in a future feature, listen to both signals — don't collapse them
  into one without re-checking this reasoning.
- **`QProcess.setCreateProcessArgumentsModifier()` is not guaranteed to
  exist on the installed PySide6 build** — confirmed absent on PySide6
  6.11.1 (`hasattr(QProcess(), "setCreateProcessArgumentsModifier")` is
  `False`) despite being real, documented Qt/C++ API for suppressing the
  console-window flash when spawning `python.exe` from a GUI app on
  Windows. `run_manager.py`'s `ApplicationRunner.start()` guards the call
  behind `hasattr(...)` rather than assuming it's there — on a PySide6
  build where it's missing, Run Application still works, it just may
  briefly flash a console window on Windows. Worth re-checking if the
  pinned PySide6 version ever changes.
- **`sqlite3.connect(path)` does not fail for a nonexistent path** — it
  silently creates a new, empty, valid SQLite file there. Found while
  implementing FR-022's "connect to existing" (Database module, Phase 5):
  a single, naive `connect()` would make the "informative failure
  message" acceptance criterion untestable, since there'd never *be* a
  failure for a missing file — it would just quietly manufacture a
  blank db instead. `database/manager.py`'s `DatabaseManager` therefore
  has two distinct internal connect paths (`_connect_new` /
  `_connect_existing`), not one — `_connect_existing` checks
  `db_path.is_file()` up front and additionally runs `PRAGMA
  schema_version` as a validity probe (SQLite otherwise validates the
  file header lazily on the first real statement, so an invalid/corrupt
  file's error would surface late, misattributed to whatever query
  happened to trigger it).
- **`PRAGMA table_info`'s `notnull` column only reflects an *explicit*
  `NOT NULL` in the DDL, not the fact that an `INTEGER PRIMARY KEY`
  column can conceptually never hold NULL.** `CREATE TABLE t ("id"
  INTEGER PRIMARY KEY)` round-trips through introspection as
  `nullable=True` unless `NOT NULL` is spelled out explicitly — found via
  a failing round-trip test (`test_database_manager.py`). Fixed by
  having `DatabaseManager._column_ddl` always emit `... PRIMARY KEY NOT
  NULL` for the PK column. This does **not** break the generated
  `create_<table>()` functions' reliance on SQLite auto-assigning a new
  rowid when the PK column is omitted from an `INSERT` — omitting a
  column is not the same as assigning it `NULL`, so the `NOT NULL`
  constraint never fires for that path.
- **`pragma_table_info(?)`, not `PRAGMA table_info(x)`, for introspecting
  an arbitrary table name.** The classic pragma *statement* syntax
  (`PRAGMA table_info(some_table)`) doesn't accept a bound `?`
  parameter at all — only the table-valued-*function* form
  (`SELECT ... FROM pragma_table_info(?)`, supported since SQLite 3.16)
  does. Using the function form in `DatabaseManager.list_tables` means
  introspecting a table name never needs manual quote-escaping, even
  for a table PyBeans didn't create itself (e.g. one with a name
  containing a `"`).
- **`DesignDocument.add_widget`'s `object_name` uniqueness check only
  runs on the auto-generate path.** `object_name = object_name or
  self._unique_object_name(widget_type)` — if a caller passes an
  explicit, non-empty name that happens to collide with an existing
  widget, it's used as-is, with **no** dedup check at all. Two
  `WidgetNode`s can end up silently sharing one `object_name`, and
  since generated `self.<object_name> = ...` assignments in codegen's
  UI module are unconditional, one of the two becomes unreachable in
  the generated app's code while still visible on the canvas — a real
  correctness bug, not cosmetic. Found while wiring FR-013 (an
  AI-suggested widget name is exactly this kind of externally-supplied
  name). Fixed by adding a public `ensure_unique_object_name()`
  alongside the existing private `_unique_object_name()`, used by any
  caller (like FR-013's wiring) that has an externally-suggested name
  it wants to keep when possible but can't otherwise guarantee is
  collision-free. `add_widget` itself is unchanged — this is opt-in for
  callers that need it, not a behavior change for existing ones.
- **`QGraphicsProxyWidget`-embedded canvas widgets are not discoverable
  via `QObject.findChild()` on the panel.** Unlike `PreviewWindow`
  (Phase 4), which constructs real `QPushButton(parent_widget)`
  instances directly (a genuine Qt object-tree parent-child
  relationship), the Design Canvas embeds widgets into a
  `QGraphicsScene` via `QGraphicsProxyWidget`/`DesignWidgetItem` — a
  fundamentally different, scene-graph-based parenting model that
  `findChild()`'s QObject-tree search doesn't traverse. Verifying an
  AI-generated (or any programmatically-added) widget actually landed
  on the canvas needs to go through `DesignCanvasPanel._node_items`
  (node_id → `DesignWidgetItem`) or the `DesignDocument` model itself,
  not `findChild()` — bit the Phase 6 smoke test before this was
  understood.
- **A `QMessageBox.warning/critical/information` call inside a Qt
  slot invoked from a headless (`QT_QPA_PLATFORM=offscreen`) script
  hangs forever**, same root cause as the already-documented
  `closeEvent`/`QMessageBox.question` gotcha from the Design Canvas UX
  pass — `.exec()` still opens a real local modal event loop waiting
  for a button click that will never come. Surfaced by Phase 6's
  `_ai_provider_ready()` check, which pops a warning dialog if
  `AIManager`'s active provider has no API key configured — a smoke
  test that injects a fake provider must give it a truthy `api_key`
  (or otherwise guarantee `is_configured()` is `True`) rather than
  routing through the real `CredentialStore`/OS keyring, or the script
  hangs with no error message at all. Worth monkeypatching
  `QMessageBox.warning`/`critical`/`information` to a loud
  no-op-and-log as a blanket safety net in any new headless
  `MainWindow` smoke script, not just patching the one dialog you
  expect to hit.
