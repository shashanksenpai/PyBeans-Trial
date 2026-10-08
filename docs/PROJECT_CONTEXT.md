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

9. 🚧 **Browser-Based React Design Canvas** -- a **second scope
   extension**, decided directly by the user after an exploratory
   exchange about "leveling up" PyBeans for professional use. The
   user first floated dropping to C++ for a more polished visual
   theme; the pushback given (and accepted) was that PySide6 already
   *is* the C++ layer, so Unit 3 above was built as a QSS-only pass
   instead of any native-code work. The user then separately floated
   extending "design support" to a browser using React, explicitly
   "overriding" the project's pure-Python stance. Two things were
   clarified with the user (via `AskUserQuestion`) before any design
   work started, since the blast radius of guessing wrong here was
   large: (1) scope is rebuilding the **drag-and-drop design canvas
   itself** in React/the browser -- not (yet) a new code-generation
   *output* target, which stays a deliberately separate, later
   decision; (2) the existing PySide6 desktop builder and its PySide6
   output must stay **completely unaffected** -- this is additive, a
   second editing surface for the same project file format, not a
   replacement.

   This is tractable specifically because `pybeans/design/`,
   `pybeans/core/`, `pybeans/codegen/`, `pybeans/database/`, and
   `pybeans/ai/` were already framework-agnostic (zero PySide6
   imports) -- built that way on purpose across Phases 1-8,
   anticipating exactly this kind of extension (`design/model.py`'s own
   docstring cites SRS 2.1's "accommodate additional GUI frameworks").
   Only `pybeans/ui/*` is PySide6-coupled, and none of it needed to be
   touched or reused.

   A `Plan` subagent was used to firm up the architecture before
   writing any code (stateful vs. stateless backend session,
   `react-rnd` vs. `@dnd-kit`/`react-dnd`, dev-vs-shipped run story,
   phasing) -- its recommendations were spot-checked against the real
   source (exact constant values, exact package versions already
   present) before being trusted, consistent with this project's
   "verify, don't just accept an agent's summary" discipline.

   - ✅ **Unit 1 -- backend API skeleton** (`pybeans/server/`, new,
     zero PySide6 imports): `session.py`'s `ProjectSession` is the
     non-UI counterpart to `MainWindow`'s project/page/undo lifecycle
     -- a **parallel** implementation, not a shared one, so
     `main_window.py` itself needed zero changes and the desktop app's
     own wiring couldn't be destabilized by this work. `ProjectSession`
     holds `project_manager: ProjectManager`, `documents: dict[page_id,
     DesignDocument]` (lazy-loaded via `core/pages.py`'s
     `pages_from_data`), `undo_stacks: dict[page_id, UndoStack]`
     (per-page, same as desktop), and `current_page_id`.
     - **Stateful, not stateless** -- the server holds live
       `DesignDocument` instances across requests, mutated in place,
       rather than round-tripping the entire tree through
       `to_dict()`/`from_dict()` on every single click. Reasoning
       (confirmed by re-reading `design/model.py`): its mutation API
       (`add_widget`/`move_widget`/etc.) is already imperative/in-place,
       not a pure reducer over an immutable snapshot, and
       `UndoStack`'s own docstring already assumes one canonical living
       document ("callers must not push() after restoring a snapshot").
       Single local user (no multi-tenancy) means there's no reason to
       pay statelessness's complexity tax for a benefit (safe
       concurrent access from multiple clients) nothing here needs.
     - **Undo commit granularity falls out for free** from this
       architecture, not from a server-side debounce timer: the
       desktop app needs `_undo_commit_timer` (500ms) specifically
       because Qt fires continuous signals during a drag; in the
       browser, continuous drag feedback (`react-rnd`'s `onDrag`)
       never touches the network at all -- only the commit
       (`onDragStop`) does. So most mutation endpoints are naturally
       "one request = one undo step" by construction. `ProjectSession`'s
       widget-mutation methods (`add_widget`, `move_widget`, etc.) each
       call `commit_undo_snapshot()` immediately after mutating,
       reflecting this. The one place it doesn't fall out for free:
       text property fields, which must commit on blur/debounce
       client-side rather than firing a request per keystroke (see
       Unit 2).
     - Routes (`routes/{projects,pages,widgets,undo}.py`) are thin
       wrappers -- responses return the existing `.to_dict()`/
       `dataclasses.asdict()` shapes directly rather than a parallel
       Pydantic response schema (no separate schema to keep in sync
       with `WidgetNode`'s recursive `children` field); small Pydantic
       `BaseModel`s are used only for request bodies, where validation
       earns its keep. `GET /api/widgets/registry` is the entire
       widget catalog as JSON in one call
       (`[dataclasses.asdict(s) for s in WIDGET_REGISTRY.values()]`) --
       confirmed `WidgetTypeSpec`/`PropertySpec` are frozen dataclasses
       with no custom serialization needed, so this is the seam that
       lets the frontend render a toolbox/property-inspector with zero
       per-widget-type code (see Unit 2).
     - `app.py`'s `create_app()` builds a fresh app + fresh
       `ProjectSession` on every call (not a module-level singleton),
       so `tests/test_server_api.py` gets full isolation per test via
       `fastapi.testclient.TestClient` with no shared state to reset
       between tests -- 17 tests covering project create/open/save/
       close, page add/switch/rename/delete/set-start (including the
       "can't delete the last page" and "deleting the current page
       falls back to the start page" edge cases), the full widget
       mutation set, undo/redo (including that undo history really is
       independent per page), and a real on-disk save round trip.
     - `__main__.py` binds `127.0.0.1` only, not `0.0.0.0` -- no
       authentication is needed (single local user, same machine as
       the desktop app), but only if the server is actually
       unreachable from the rest of the LAN; binding every interface
       would let any other device on the network read/write the
       user's project.
     - `AIManager`/`CredentialStore` are reused completely as-is, no
       changes -- confirmed by reading `ai/provider.py` that
       `CredentialStore` is already a thin, Qt-free wrapper around the
       OS keyring, and since the server runs on the same machine/OS
       user session as the desktop app, a key saved via one is
       immediately visible to the other with zero extra plumbing.
     - Verified beyond `TestClient`: `fastapi`/`uvicorn`/`httpx` were
       added to `requirements.txt` (all three happened to already be
       present in the dev environment but weren't declared -- fixed
       rather than relying on that coincidence), then a real
       `python -m pybeans.server` process was started and hit directly
       with `curl` -- create project, add a widget, confirm it's in
       `GET /widgets/document`, save, and confirm the widget actually
       landed in `project.pybeans.json` on disk. This caught a real
       Windows-path gotcha the automated tests didn't exercise
       (a forward-slash path works fine through `pathlib`; a raw
       backslash path passed through a shell's JSON string needs care
       with escaping -- not a PyBeans bug, but worth remembering when
       hand-testing any Windows-path-accepting endpoint this way again).
   - ✅ **Unit 2 -- React frontend skeleton** (`frontend/`, new, Vite +
     React + TypeScript, sibling to `pybeans/` so `node_modules` never
     touches Python packaging): scaffolded via `npm create vite@latest
     -- --template react-ts`, then the auto-installed "latest"
     toolchain (`vite@8` / its new Rust "rolldown" bundler, `jsdom@30`)
     **failed outright** on this machine -- a real npm optional-
     dependency native-binding resolution bug (rolldown's platform-
     specific binary didn't get installed even after the officially
     suggested clean-reinstall fix; had to be installed by exact
     package name directly) stacked with an ESM/CJS interop break in
     `jsdom`'s own dependency chain against the installed Node version
     (20.16, itself slightly behind what the bleeding-edge packages
     now expect). Fixed by deliberately pinning back to a well-
     established, stable combination (`vite@^5`, `vitest@^2`,
     `jsdom@^25`, `@vitejs/plugin-react@^4`, `typescript@~5.7`) rather
     than chasing newer versions -- confirmed working with a clean
     reinstall and a real `npm test` run before writing any real
     component code, exactly the "verify the environment works before
     building on top of it" discipline this project already applies
     to Python dependencies.
     - `src/api/types.ts` + `src/api/client.ts`: types mirroring the
       exact JSON shapes `pybeans/server/` returns (which are
       themselves `design/model.py`'s `to_dict()` output, not a
       hand-designed API schema of their own), and one typed fetch
       wrapper function per backend route, so a change on either side
       is easy to keep in sync by inspection.
     - `src/lib/alignment.ts`: a **direct** port of
       `design/alignment.py`'s `snap_to_grid`/`compute_alignment_snap`
       -- kept behaviorally identical, not just "similar in spirit,"
       specifically so the browser canvas's snap/guide behavior
       matches the desktop canvas exactly rather than drifting into a
       second, subtly-different implementation. Verified with a
       dedicated Vitest suite (`alignment.test.ts`) -- three of the
       first-draft test cases were themselves wrong (hand-computed
       expected values that didn't account for an unintended second
       edge/center landing within threshold in the chosen fixture
       rects), caught by actually running the tests rather than
       trusting the hand math, then fixed by recomputing by hand and
       redesigning the fixtures to isolate exactly one candidate match
       per assertion.
     - `Toolbox`/`PropertyInspector` render entirely off the
       `WidgetTypeSpec`/`PropertySpec` JSON the registry endpoint
       serves -- `PropertySpec.kind` (7 values) maps to 7 generic HTML
       controls in `PropertyInspector.tsx`, zero per-widget-type
       frontend code, mirroring how the desktop
       `PropertyInspectorPanel` already works off the same registry.
       Text-like fields commit `onBlur`, not per-keystroke -- the
       browser-side reason the desktop's undo-commit debounce timer
       exists, applied client-side here instead of via a server timer
       (see Unit 1's undo-granularity note).
     - `Canvas.tsx` renders a `DesignDocument` tree as absolutely-
       positioned boxes. `WidgetNode.x/y` are **parent-relative, not
       document-absolute** (confirmed reading
       `DesignDocument.absolute_position()`'s own docstring: "geometry
       is parent-relative... containers can nest arbitrarily deep") --
       which maps directly onto CSS `position: absolute` nested inside
       `position: relative` containers with **zero coordinate
       conversion code needed**, since that's exactly how CSS absolute
       positioning already resolves relative to the nearest positioned
       ancestor. A genuinely lucky/clean alignment between the existing
       data model and the new rendering target, not something that had
       to be engineered.
     - Selection (`state/SelectionContext.tsx`) is client-only, never
       sent to the backend -- confirmed `WidgetNode` has no "selected"
       field on the Python side either; on desktop it's pure UI state
       converging on `MainWindow` from three panels. One React context
       holding `selectedNodeId`, read by Canvas/ObjectHierarchy/
       PropertyInspector alike, single-selection only for now
       (mirroring `PropertyInspectorPanel`'s own documented v1 scope).
   - ✅ **Unit 3 -- real drag/resize interactions**:
     - **Toolbox -> canvas "add"**: plain HTML5
       `draggable`/`dragstart`/`dragover`/`drop` (a shared
       `WIDGET_DRAG_MIME_TYPE` constant between `Toolbox.tsx` and
       `Canvas.tsx`, to avoid the two ends of the gesture drifting out
       of sync) -- confirmed this really is classic drag-and-drop, no
       library needed.
     - **Move/resize an existing widget**: confirmed (by reading
       `ui/canvas_items.py`'s `DesignWidgetItem`) this is genuinely
       **not** a list-reorder interaction -- `@dnd-kit/core`/
       `react-dnd` were rejected for this half specifically because
       both are built around sortable-list abstractions (drag overlays,
       slot collision detection) that would fight a free-form absolute
       x/y/width/height canvas rather than fit it naturally.
       `react-rnd` (Resizable + Draggable) was used instead --
       purpose-built for exactly this "controlled box with 8 resize
       handles" case. `minWidth`/`minHeight` set to **16** to match
       `canvas_items.py`'s `MIN_WIDGET_SIZE` (the live-drag UX floor --
       confirmed distinct from `design/model.py::resize_widget`'s
       looser 8.0 server-side backstop, which should never actually
       bind if the client-side floor is doing its job).
     - **Snapping is commit-time, not live-during-drag** -- a
       deliberate, conservative scope decision made specifically
       because this environment has no real browser to verify
       interactive drag *feel* in. Live guide **lines** ARE shown
       during a drag (`onDrag` computes `computeAlignmentSnap()`
       against sibling rects on every tick and renders the resulting
       guide lines as an overlay), but the actively-dragged element's
       own rendered position is deliberately **not** overridden
       mid-gesture. Reasoning: `react-rnd`/`react-draggable` track
       their own internal delta/lastX/lastY state, and forcing a
       controlled-position jump away from the literal cursor position
       mid-drag is a well-documented source of jittery/fighting drag
       behavior in libraries built this way -- a risk that's
       especially unwise to take on blind, without a real browser
       available to feel out whether it's actually janky. The real
       snap (alignment-guide match if one fired within threshold, else
       plain grid-snap) is computed once, at `onDragStop`/
       `onResizeStop`, and committed to the server from there. The
       (minor, and reasonable) tradeoff versus a more polished editor
       is: the widget snaps into place on release rather than visibly
       sliding under the cursor during the drag itself.
     - Component tests (`Toolbox.test.tsx`, `Canvas.test.tsx`,
       `ObjectHierarchy.test.tsx`, `PropertyInspector.test.tsx`, 18
       tests) cover every **click-based** interaction (add-by-click,
       select/deselect, rename-on-blur, bool-property-on-change,
       text-property-on-blur-not-per-keystroke) via React Testing
       Library -- deliberately **not** attempting to simulate real
       drag gestures through `userEvent`, since jsdom doesn't
       faithfully reproduce the real mouse-event sequencing
       `react-draggable`/`re-resizable` depend on; a test that "passed"
       there would be false confidence, not real coverage. One real
       setup bug was caught and fixed while writing these: RTL's
       automatic cross-test DOM cleanup depends on detecting a global
       `afterEach`, which this project's Vitest config doesn't provide
       (`test.globals` isn't set) -- without it, a widget rendered by
       one test was still present in the DOM for the next test in the
       same file, causing spurious "multiple elements found" failures
       that looked at first like real component bugs. Fixed with an
       explicit `afterEach(() => cleanup())` in `test-setup.ts` rather
       than flipping on global test globals project-wide.
     - Full-stack verification beyond `TestClient`/Vitest: `npx tsc -b`
       (typecheck) and `npm run build` (production bundle) both run
       clean; the real `python -m pybeans.server` process was started
       with the built `frontend/dist/` present and confirmed serving
       the real `index.html` at `/` (not just the API), and a full
       `curl` round trip (create project -> add widget -> save ->
       verify on disk) was re-run against that same real process
       after Unit 3's changes, alongside the existing 414-test Python
       suite staying green with zero changes required to any existing
       file -- the hard constraint proving the "additive, not
       disruptive" scope was actually held, not just intended.

   **Checkpoint, per the plan**: this is intentionally where Phase 9
   pauses for a check-in before committing to further scope. Not yet
   built: undo/redo wiring in the browser UI (the backend already
   supports it end to end, Unit 1's `/api/undo` routes -- just no
   Ctrl+Z keyboard handling or enabled/disabled button state wired up
   yet), code generation + Run/Export/Package from the browser, AI
   Assistant in the browser, and multi-page (Pages panel equivalent) +
   Database Integration panel equivalent. Real drag/resize *feel* (not
   just that it renders, typechecks, and the click-based tests pass)
   still needs the user to actually try it in a real browser --
   flagged the same way every prior Qt-layer visual-only change in
   this project has been flagged, since this sandbox genuinely cannot
   verify it any other way.

10. ✅ **Phase 10 — Canvas Power Tools** (complete as of Round 3b,
    2026-09-17 — see the "10d" entry below; `docs/ROADMAP.md`, Round 1 of
    an open-ended phase): the user tried the Phase 9 checkpoint live
    ("so much more smoother"), then asked to scale toward "professional
    designer" tooling and pasted a large feature wishlist (now
    `docs/ROADMAP.md`, Phase 10-21). Round 1 scoped to the foundational
    piece only -- multi-select, marquee/lasso select, keyboard nudge --
    since everything else in Phase 10 (copy/paste, lock/hide, z-order,
    group/ungroup) needs multi-select as a prerequisite anyway, and this
    project's own "small units + checkpoint" pattern has proven itself
    twice already (Phase 8, Phase 9).
    - **`SelectionContext` -> `Set<string>`-based multi-select**: one
      `select(nodeId, additive)` function, not two -- every call site
      already has the modifier flag sitting right there as
      `event.shiftKey`. Deliberately does NOT match the desktop app's
      own multi-select behavior in one respect: shift-clicking the
      sole-selected item toggles it off to empty, whereas
      `canvas_items.py` (confirmed by reading it) has no way to remove
      a single item from a multi-selection at all -- a real gap there,
      not a precedent worth copying into the browser.
    - **Marquee/lasso select**: `onMouseDown` on `.canvas-surface`,
      gated on `event.target === event.currentTarget` so a mousedown
      landing on a widget or resize handle (which bubbles up with no
      `stopPropagation()` -- see the `react-draggable` finding below)
      never starts a marquee. `window`-level `mousemove`/`mouseup`
      listeners (not the surface's own, so a fast drag past the canvas
      edge still tracks) update/finalize a drag rectangle, intersected
      against **top-level widgets only** via a new pure
      `rectsIntersect()` (`frontend/src/lib/geometry.ts`) -- since
      `WidgetNode.x/y` are parent-relative, top-level x/y already equal
      canvas-absolute coordinates with zero conversion, while nested
      children would need a TS port of `absolute_position()`, deferred
      rather than built speculatively. A `useRef` (not a plain local
      variable) holds the canvas surface's page-offset captured at
      mousedown -- a plain `let` would already have been reset to its
      initial value by the time the `mousemove`/`mouseup` listeners'
      closures (set up by a `useEffect` that reruns on the *next*
      render after `setMarqueeStart`) actually read it, since every
      render creates a fresh one; a real bug caught while writing the
      code, not by a failing test.
    - **Keyboard nudge, batched server-side**: confirmed reading
      `pybeans/server/session.py` that every mutation method commits
      one undo snapshot inline, with no apply/commit split to reuse
      client-side for a multi-widget nudge -- and confirmed reading the
      desktop precedent (`design_canvas.py::nudge_selected()` +
      `main_window.py`'s `_schedule_undo_commit` docstring +
      `undo_stack.py`'s `max_depth=100`) that the desktop app already
      treats "multi-widget nudge flooding the undo stack" as a real bug
      to engineer around (one `geometry_committed` emit per key event,
      covering every selected widget, not one per widget). Rather than
      reproduce that with client-side debouncing, added one small
      endpoint mirroring the existing shape exactly:
      `ProjectSession.nudge_widgets()` (loops `move_widget` for every
      `(node_id, x, y)` in the batch, commits ONE undo snapshot at the
      end) + `POST /api/widgets/nudge`. Verified precisely: a Python
      test nudges two widgets in one call, then asserts a *single*
      `POST /undo/undo` reverts *both*, not just the last one moved --
      re-confirmed against the real running server with `curl`, not
      just the `TestClient`. Plain arrow = 1px, Shift+arrow = grid size
      (10px) -- a **raw**, non-grid-snapped delta, matching the
      desktop's own `nudge_selected(..., snap=False)` exactly (found by
      reading it, not assumed).
    - **Two real bugs found by an actual failing test, not caught in
      design review or by inspection** -- worth remembering in detail
      since both are the kind of thing that looks correct reading each
      piece in isolation:
      1. `react-draggable`'s `handleDragStart` (confirmed by reading
         `node_modules/react-draggable/build/cjs/Draggable.js` directly)
         has **no `stopPropagation()`** and calls `onDragStart`
         **unconditionally on every mousedown**, strictly *before*
         `onClick` ever fires (`mousedown -> onDragStart -> mouseup ->
         click -> onClick`). `Canvas.tsx`'s pre-existing
         `onDragStart={() => onSelect(node.node_id)}` already relied on
         this ordering without anyone having spelled it out. Only making
         the hit-area's `onClick` shift-aware (the "obvious" place to
         add it) would have shift-click silently collapsing the
         selection to one widget on mousedown, before the shift-aware
         logic ever got a chance to run -- fixed by making
         `onDragStart` itself shift-aware instead
         (`onDragStart={(e) => select(node.node_id, shiftKeyOf(e))}`).
      2. Once (1) was fixed, the hit-area's `onClick` still *also*
         called `select()`, reasoned about at the time as "harmless
         redundant defense-in-depth" since `select` is idempotent for
         the replace case. It is **not** idempotent for the additive
         (shift) case: `select(id, true)` *toggles* membership, so
         firing it twice for one gesture (once from the now-fixed
         `onDragStart`, once from `onClick`) added the widget to the
         selection and then immediately removed it again, silently
         breaking shift-click entirely -- a genuinely counterintuitive
         failure mode ("I added a defensive extra call and it broke the
         feature") that only surfaced because a real `userEvent.click()`
         test asserted the resulting selection set and got `{n1}`
         instead of `{n1, n2}`. Fixed by deleting the redundant
         `select()` call from `onClick`, keeping only the
         `stopPropagation()` it was also doing (still needed, so a
         plain click on a widget doesn't bubble to `.canvas-surface`
         and get read as an empty-canvas click that clears the
         selection this same gesture just set). General lesson worth
         carrying forward: "calling the same function twice is
         harmless" is only true when that function is idempotent for
         *every* code path it can take, not just the one you're
         picturing -- verify against a real test for toggle-shaped
         state specifically, don't reason about it in the abstract.
    - Testing split, same convention as Phase 9 Unit 3: reliably
      testable in jsdom (Vitest + RTL + `@testing-library/user-event`)
      -- `SelectionContext`'s toggle/additive logic as a standalone
      hook test, `rectsIntersect`/`rectFromPoints` as pure functions
      (mirroring `alignment.test.ts`'s own style), shift-click
      multi-select (using `userEvent.keyboard('{Shift>}')` to hold the
      modifier plus an explicit `keyboardState` threaded into the
      subsequent `.click()` call -- the *direct* API's separate calls
      don't share input-device state by default, only a shared
      `keyboardState`/`pointerState` object does), keyboard nudge
      calling the handler with the right deltas and respecting the
      text-input-focus guard. Left to real-browser verification: the
      actual marquee mousedown-mousemove-mouseup pointer sequence and
      its visual overlay -- jsdom's synthetic events don't faithfully
      replicate the real browser event dispatch/bubbling
      `react-draggable` (and the marquee's own propagation guard)
      depend on, same reason drag/resize itself was left to manual
      checking in Phase 9 Unit 3.
    - Round 2+ (copy/cut/paste/duplicate, lock/hide, z-order,
      group/ungroup, infinite canvas/zoom/pan/rulers) not yet built --
      see `docs/ROADMAP.md`'s Phase 10 entry.

### 10a. ✅ Interstitial round — Browser workspace UX (2026-09-04)

Not a Phase 10 canvas feature. After trying Round 1 live, the user hit
four concrete usability gaps in the browser app and asked for them
before continuing to Round 2/Phase 11: no way to avoid hand-typing a
full project path, no UI file/folder picker, no way back to the
landing page from the workspace, and a broken image widget. Scoped and
delivered as one checkpoint, explicitly not silently reordering the
user's "round 2 and the next phase" ask -- those are still next.

- **Recent Projects + remembered default location**: `ProjectSession`
  (`pybeans/server/session.py`) now owns an `AppDatabase`/`AppSettings`
  pair, pointed at the exact same `app_data_dir()/pybeans.db` the
  desktop app already reads and writes -- a deliberate reuse, not a
  new store: a project created in the desktop app shows up as
  "recent" in the browser and vice versa. `_activate()` (the single
  choke point both `create_project`/`open_project` already funnelled
  through) gained one line, `self.app_db.add_recent_project(...)`,
  mirroring desktop `main_window.py`'s `_on_project_activated` exactly.
  New `GET /projects/recent`, `GET`/`PATCH /projects/default-location`.
  **A real near-miss caught before it happened**: `ProjectSession`'s
  constructor originally would have called `AppDatabase()` with no
  path override -- CLAUDE.md already documents this *exact* mistake
  happening to desktop smoke scripts across three earlier phases
  (9 stale entries polluting the real Recent Projects list, found and
  cleaned during the Phase 8 welcome-screen redesign). Fixed by making
  `ProjectSession.__init__`/`create_app()` both accept an injectable
  `app_db`, with `tests/test_server_api.py`'s `setUp` passing a
  tempdir-backed one -- never the real per-user database. The
  real-process verification for this round (see below) used the same
  injectable override via a throwaway script, deleted afterward, with
  the real `pybeans.db` checked before and after to confirm nothing
  leaked in.
- **Server-backed directory picker, not a native browser one**: the
  File System Access API deliberately never exposes a real OS path
  string to JS -- no way to hand the FastAPI backend (separate process,
  same machine) something it can open. `GET /api/filesystem/browse`
  lists a directory's immediate subdirectories instead (falling back to
  the default location or `Path.home()`, skipping permission-denied
  entries, flagging `is_project` via a free extra `(entry /
  PROJECT_FILE_NAME).is_file()` stat per row so "Open Project" browsing
  can visually mark real PyBeans folders -- a UX hint only, never
  trusted over the real `ProjectLoadError` -> 400 path). New
  `frontend/src/components/DirectoryPicker.tsx` re-queries it as the
  user clicks into folders. `App.tsx`'s create-only `NewProjectForm`
  became `LandingGate`: Recent Projects (one click, no browsing at
  all), New Project (directory picker instead of a raw text field),
  and a first-ever "Open Project" flow for the browser app.
- **Back to landing page**: `POST /api/projects/close` and
  `ProjectSession.close_project()` already fully worked -- the gap was
  purely that no button called them. Wiring only.
- **Image widget, browser-only this round**: `QLabel_Image`'s
  `image_path` (`widget_registry.py`) had been dead since it was added
  -- a plain text field with nothing behind it, since
  `ProjectManager.add_asset`/`list_assets` (`core/project.py`, FR-006)
  had zero UI callers anywhere in the app, desktop or browser,
  confirmed by exhaustive grep before this round started. New
  `ProjectManager.add_asset_bytes()` (bytes already in memory --
  `add_asset` requires an on-disk source file, not what an `UploadFile`
  gives you) backs `POST/GET /api/projects/assets` and
  `GET /api/projects/assets/{path:path}`. The serving route resolves
  and checks `Path.is_relative_to()` against `<project>/resources/`
  *before* constructing a `FileResponse` -- confirmed by reading
  Starlette's source that an unchecked missing path raises a bare
  `RuntimeError` at send time (an unhandled 500), not the clean 404 a
  missing/escaping asset should return; `SessionError` from a failed
  resolve is caught in the route and re-raised as `HTTPException(404)`
  specifically so this doesn't fall through to the generic 400
  `SessionError` otherwise maps to. `Canvas.tsx` renders a real `<img>`
  for `QLabel_Image` nodes (keyed by `image_path` so a re-upload's new
  path forces a remount instead of reusing a stale `onError`-tripped
  `broken` flag), falling back to the same `"[Image]"` placeholder text
  desktop already shows for consistency. `PropertyInspector.tsx` adds
  an "Upload Image..." file input next to `image_path`'s existing text
  field. **Deliberately not touched**: desktop's own
  `widget_factory.py`/`python_generator.py` still hardcode `"[Image]"`
  -- fixing those safely needs project-root context threaded into
  code that has none today, and codegen's emitted path resolution also
  has to not break Live Preview (which `exec`s generated source under
  a synthetic `"<preview>"` filename, so a `__file__`-relative path
  trick in generated code would silently work in a real exported app
  but silently break in Preview) -- named here as a follow-up, not
  silently skipped.
- **Verification**: 11 new Python tests (`tests/test_server_api.py`,
  428 total) cover recent-projects upsert-not-duplicate, default-
  location round-trip, `/filesystem/browse`'s subdirectory listing +
  `is_project` flag + drive-root `parent_path: null` case + fallback
  on a nonexistent path, and the full asset upload -> list -> serve
  round trip including a same-name collision rejection and a `../`
  traversal attempt (confirmed to reach the route and return 404, not
  silently normalized away by the HTTP client -- checked by actually
  running the test, not assumed). 18 new frontend tests (`DirectoryPicker.
  test.tsx`, `App.test.tsx` for `LandingGate`, plus additions to
  `Canvas.test.tsx`/`PropertyInspector.test.tsx`, 68 total) --
  `fireEvent.error()` from RTL was needed for the broken-image
  fallback test since a raw `img.dispatchEvent(new Event('error'))`
  doesn't flush React's state update before the next synchronous
  assertion the way `fireEvent` (which wraps in `act()`) does. Real
  end-to-end verification beyond `TestClient`, per this project's own
  established convention: a throwaway script ran the actual FastAPI
  app under real `uvicorn` on an isolated `AppDatabase`, exercised via
  real `curl` -- create project, recent-projects, default-location,
  directory browse with `is_project` flagging, asset upload/list/serve
  with a byte-for-byte match, the traversal 404, and close/reopen --
  then was torn down and deleted. `npx tsc -b` and `npm run build` both
  clean. Left for the user's own real-browser check (jsdom can't
  faithfully exercise actual folder-picker clicking or a real file
  upload dialog): the picker's visual navigation feel and confirming
  an uploaded image actually renders on the canvas.

### 10b. ✅ Phase 10 Round 2 — copy/cut/paste/duplicate, delete, lock/hide, z-order, group/ungroup (2026-09-04)

The user asked to proceed with Round 2 (per `docs/ROADMAP.md`'s own
listing) right after verifying the interstitial round live. Delete was
added on top of the original list — the browser had no way to delete a
widget at all before this round, and it shares all the same batching
machinery as everything else here, so leaving it out would have been a
gap for no real reason.

**Design choices worth remembering:**
- **All of copy/cut/paste/duplicate/delete/z-order/group/ungroup are
  keyboard shortcuts** (Ctrl/Cmd+C/X/V/D/G/Shift+G/]/[), extending
  Round 1's single keydown `useEffect` in `Canvas.tsx` rather than
  adding any new toolbar/context-menu UI — matches how Round 1's own
  arrow-key nudge worked, and the user's own pasted feature-wishlist
  in `docs/ROADMAP.md` already specifies this exact shortcut set.
  **Lock/hide are the one exception** — icon toggles on each
  `ObjectHierarchy` row instead, since they're a *state* you look at
  and flip, not a fire-and-forget verb, and a row-icon works
  regardless of how many widgets are selected (unlike
  `PropertyInspector`, which renders nothing for a multi-select).
- **Z-order needed zero new backend endpoints.** `children` array
  order already *is* paint order in the browser (confirmed: no
  z-index CSS anywhere) — bring-forward/send-backward/front/back are
  100% client-side sibling-index math (a new `findParent` in
  `lib/tree.ts`) feeding the *existing*, already-tested
  `reparent_widget`. This makes browser z-order **persist** (survives
  save/reload) — a real improvement over desktop, whose own z-order is
  explicitly documented in `design_canvas.py` as session-only
  `QGraphicsItem.setZValue()` state, lost on reopen, deliberately not
  ported here.
- **Copy/cut/paste is an app-internal clipboard**, not OS clipboard
  integration — `ProjectSession._clipboard` stores serialized
  `WidgetNode.to_dict()` snapshots (not live node references) plus
  each entry's *source parent id*, session-lifetime only. Storing
  snapshots rather than ids is what lets paste work after the
  original was cut (deleted), or across a page switch; the stored
  parent id is looked up fresh at paste time with a fallback to
  `"root"` if it's gone (e.g. the container that held the copied
  widget was itself deleted in between).
- **`group_widgets` tags its container** with `properties["is_group"]
  = True` specifically so `ungroup` only ever acts on synthetic
  groups — a hand-nested `QFrame`/`QGroupBox` the user built and put
  real widgets in on purpose is never silently dissolved by
  Ctrl+Shift+G just because it happens to share a widget type with an
  auto-created group.

**Four real bugs found while designing/building this round, three of
them pre-existing and never caught before** — worth reading in full
since the *pattern* (every existing test only ever exercised leaf
widgets) is a real blind spot worth remembering when adding the next
feature that touches container removal/cloning:

1. **`DesignDocument._remove_subtree` double-deleted every child.**
   The old body did `self._remove_subtree(child)` immediately followed
   by `del self._index[child.node_id]` — but that recursive call's own
   base case (`self._index.pop(node.node_id, None)`) already removes
   `child`'s own entry before returning, so the explicit `del` right
   after it always raised `KeyError`. This has been broken since the
   method was written; it was never hit because every existing test
   and every existing UI action only ever removed a *leaf* widget (no
   children → the loop body, and so this bug, never ran). Round 2's
   own multi-select delete is what first removed a container that
   still had a child. Fixed by removing the redundant `del`s — each
   node's own base-case pop is already sufficient.
2. **`DesignDocument._instantiate_clone` embedded `WidgetNode` objects
   where `from_dict()` expects dicts.** The recursive call built
   `payload["children"]` from its own return values (`WidgetNode`
   instances), but `WidgetNode.from_dict()` — called on the assembled
   payload at the end — does `cls.from_dict(c)` per child, which
   subscripts `c` as a dict. `TypeError: 'WidgetNode' object is not
   subscriptable` on the first attempt to duplicate or paste a
   container that has children. Same blind spot as bug 1: every
   existing caller only ever cloned a leaf widget. Fixed by converting
   each recursive clone back to a dict (`.to_dict()`) before embedding
   it in the parent payload.
3. **A batch containing both a container and its own visibly-nested,
   perfectly-selectable child crashed mid-loop.** Nothing in
   `SelectionContext` filters ancestor/descendant pairs out of a
   selection (shift-clicking a `QFrame` then a button nested inside it
   is a completely ordinary gesture), and a naive
   `remove_widgets`/`cut_widgets`/`duplicate_widgets`/`copy_widgets`
   loop over such a batch would either crash outright (the child's
   `remove_widget` call raising once its ancestor's removal already
   deleted it) or silently double-clone the child — in the delete
   case, the crash happens **after** some widgets in the batch were
   already mutated out of the live document but **before** the batch's
   one `commit_undo_snapshot()`, leaving the document desynced from
   the undo stack. Fixed with a new `ProjectSession._prune_descendants()`
   step (drops any id whose ancestor is also in the same batch) shared
   by all four operations — direct regression tests cover both the
   crash-avoidance (delete) and the double-clone-avoidance
   (duplicate/copy) shapes, not just that pruning happens.
4. **`group_widgets` naively always appended the new group last,
   silently inverting z-order.** Caught by hand-tracing before it ever
   ran, not by a failing test: `add_widget` always appends, and
   `reparent_widget` only removes the *grouped members* from the old
   parent's children, never repositions the group itself — so grouping
   two non-adjacent widgets would always paint the whole group over
   every sibling, even ones that used to sit above part of the
   selection. Fixed by computing the group's insertion index from the
   position the *topmost* selected member originally held among the
   untouched siblings (and, symmetrically, restoring `ungroup`'s freed
   children starting at the group's own former slot rather than
   appending them). `tests/test_server_api.py`'s
   `test_group_preserves_z_order_relative_to_an_untouched_sibling_between_members`
   is a direct regression test for exactly this — three widgets, group
   the two outer ones, assert the untouched middle one stays painted
   *below* the group, not above it.

**Verification**: 17 new Python tests (`tests/test_server_api.py`, 48
in that file, 445 total across the whole suite) including direct
regression tests for all four bugs above
(not just happy-path coverage), copy/paste surviving a cut original
and a since-deleted parent, batched-duplicate proving one undo entry
reverts every clone, and locked/visible round-tripping through
save/reload. 25 new frontend tests (99 total) covering every keyboard
shortcut via real `userEvent.keyboard()` sequences (including the
`{[}`/`{]}` escaping `[`/`]` need in userEvent's DSL, since those
characters are meta-syntax there), the restored-conditional-`onClick`
selection fix for locked widgets specifically, and hidden widgets not
rendering on canvas at all. Real end-to-end verification beyond
`TestClient`, same convention as every prior round: a throwaway script
ran the actual server under real `uvicorn` on an isolated
`AppDatabase`, exercised via real `curl` for copy/paste, batched-
duplicate-then-undo, lock/hide surviving save/close/reopen, group
z-order, ungroup restoration, and the ancestor+descendant batch-delete
fix — then torn down and deleted, with the real per-user `pybeans.db`
checked before and after to confirm nothing leaked in. `npx tsc -b`
and `npm run build` both clean. Left for the user's own real-browser
check (jsdom can't faithfully exercise real keyboard-shortcut feel or
drag-lock visual behavior): actually using every shortcut and
confirming locked/hidden widgets behave as expected while dragging.

### 10c. ✅ Phase 10 Round 3a — infinite canvas + zoom/pan (2026-09-17)

Round 3 of the original Phase 10 roadmap entry ("infinite canvas,
zoom/pan, smart guides + rulers + measurement overlays, keyboard nudge
with Shift/Alt fine-movement modifiers") was too large for one round —
split into 3a (the viewport foundation: infinite canvas, zoom, pan)
and 3b (rulers, measurement overlays, fine-movement modifiers,
marquee-from-the-void), mirroring how Round 1 was deliberately scoped
as the foundational round ahead of Round 2. 3b needs 3a's zoom/pan
state to exist first (rulers read it), so this is dependency order,
not just a size-based cut.

Researched via two parallel `Explore` passes before any design work —
the desktop PySide6 canvas's own zoom/pan/grid precedent
(`pybeans/ui/panels/design_canvas.py`, `canvas_items.py`) and the
current frontend's utility libraries/CSS — followed by a `Plan` pass,
then spot-verified directly rather than trusted blind: confirmed by
grepping `node_modules/react-draggable/build/cjs/Draggable.js` and
`node_modules/re-resizable/lib/index.js` myself that both already
divide their drag/resize delta math by a `scale` prop, which is why
`<Rnd scale={zoom}>` was the only change `CanvasNode`'s `onDrag`/
`onDragStop`/`onResizeStop` needed — those bodies are byte-for-byte
unchanged from Round 2.

**Desktop precedent, and where this deliberately improves on it
rather than copying it**: `design_canvas.py`'s `zoom_by()`/
`wheelEvent()` has no zoom bounds at all and two different,
never-unified step constants (1.2× toolbar buttons, 1.15× Ctrl+wheel);
no fit-to-screen exists anywhere (confirmed by grep, zero matches);
and the canvas isn't actually infinite — a fixed
`QGraphicsScene.setSceneRect(-40, -40, form.width+400, form.height+400)`
margin. The browser canvas deliberately does all four differently:
bounded zoom (10%–400%, since an unbounded CSS `scale` is a real
footgun — blurry/huge DOM — a Qt view transform doesn't have), one
unified `ZOOM_STEP_FACTOR = 1.2`, a new `computeFitToScreen` (genuinely
new territory, no desktop equivalent to consult), and truly unbounded
pan (no scene-rect clamp at all). The one thing kept identical on
purpose: `lib/alignment.ts`'s snap threshold stays a fixed
document-space value, never scaled by zoom — confirmed this matches
`design_canvas.py:531`'s own equivalent, which is likewise
zoom-independent, so `lib/alignment.ts` itself needed zero changes.

**Rulers/measurement overlays/smart guides have no desktop precedent
at all** — grepped the entire `pybeans/ui/` tree for `ruler`,
`measurement`, `smart.?guide`, `equal.?spac`; zero matches anywhere.
This confirmed 3b is genuinely new design territory, not something to
port, and is exactly why it was deferred rather than guessed at
alongside 3a.

**New files**: `frontend/src/lib/viewport.ts` (pure, mirrors
`alignment.ts`/`geometry.ts`'s no-DOM-types convention) — screen↔
document conversion (`screenToDocument`/`documentToScreen`), zoom
clamp/step (`clampZoom`/`zoomIn`/`zoomOut`, `MIN_ZOOM=0.1`/
`MAX_ZOOM=4`/`ZOOM_STEP_FACTOR=1.2`), and `computeAnchoredZoomPan` —
the manual equivalent of Qt's `setTransformationAnchor
(AnchorUnderMouse)`, which CSS has no built-in for: derived from
solving `anchor == docP * newZoom + newPan` for `newPan` given the
document point under the anchor before the change. `frontend/src/
state/useCanvasViewport.ts` — a **standalone hook, not a Context**,
decided deliberately: unlike `SelectionContext` (read by Canvas/
ObjectHierarchy/PropertyInspector alike), only `Canvas.tsx`'s own
subtree needs zoom/pan today, so a Context would be a new
architectural layer solving a sharing problem that doesn't exist yet —
mirrors the existing `useTheme.ts` precedent (standalone hook, no
Context) instead. Exposes `zoomIn`/`zoomOut`/`resetView`/
`fitToScreen`/`zoomAtPoint`/`zoomByFactor`/`panBy`/`setPan`.
`zoomByFactor` (not just `zoomAtPoint`) exists specifically so the
continuous Ctrl/Cmd+wheel handler never needs `zoom` in its `useEffect`
dependency array (it reads the current zoom fresh via the `setState`
updater), avoiding a native-listener resubscribe on every tick of a
zoom gesture.

**`Canvas.tsx` changes**: `.canvas-surface` now sits inside a new
`.canvas-viewport` wrapper carrying `transform: translate(pan.x,
pan.y) scale(zoom)`, `transformOrigin: '0 0'`. A new
`.canvas-grid-layer` sits behind it (reusing the existing
`GRID_SIZE=10` constant already driving snap-to-grid since Round 1 —
the grid was invisible until now, Round 1/2 only ever snapped to an
unseen grid) — this is what gives the "infinite" canvas its visual
anchor; `backgroundSize`/`backgroundPosition` are computed from
`zoom`/`pan` in JS, so lines are drawn once in document space and
appear denser/sparser as zoom changes, matching the desktop grid's own
non-adaptive rendering. Every existing screen-space mouse computation
(marquee start/track in `handleMouseDown` and the mousemove/mouseup
effect, toolbox-drop in `handleDrop`) got a `/ zoom` added — a live
`getBoundingClientRect()` on the transformed surface already encodes
pan for free (the rect moves with the element), just not the zoom
scale, since `getBoundingClientRect()` reports rendered/visual size.
`GuideLineOverlay`/`MarqueeOverlay` needed **zero** coordinate changes
— confirmed they're already children of `.canvas-surface`, so they
inherit the transform for free.

Zoom triggers: a new `ZoomControls` in-file subcomponent (Zoom Out/
live `%` readout/Zoom In/100%/Fit, styled off the existing
`.theme-toggle` template) above the canvas; Ctrl/Cmd+`=`/`-`/`0`
keyboard shortcuts slotted into the existing `handleKeyDown`'s
`modifier` branch (checked via `event.code`, same `Equal`/`Minus`/
`Digit0`/Numpad-equivalent reasoning the existing Bracket-key check
already uses, for the same reason — `event.key` changes with Shift on
a US layout, `event.code` doesn't); and a native (non-React, `{passive:
false}`) `wheel` listener attached via `useEffect` — deliberately not
React's `onWheel` synthetic prop, for guaranteed `preventDefault()`
behavior, matching this file's existing convention of native
`window.addEventListener` for anything needing precise event control.
Ctrl/Cmd+wheel zooms (cursor-anchored, `Math.exp(-deltaY *
WHEEL_ZOOM_SENSITIVITY)` so trackpad pinch feels continuous rather than
jumpy per fixed-step tick); plain wheel/trackpad scroll pans
(`panBy(-deltaX, -deltaY)`). Both branches call `preventDefault()` so
the browser's own native page-zoom/scroll never also fires.

Pan triggers: Space+drag, mirroring the desktop canvas's own Space →
`ScrollHandDrag` toggle (`design_canvas.py:136-157`) — CSS has no
built-in equivalent mode, so this is reimplemented by hand: a
dedicated `keydown`/`keyup` `useEffect` (separate from the main
keyboard-shortcut handler, mirroring desktop's own separate Space
handling) tracks `spaceHeld`, gated on `event.repeat` (the DOM
equivalent of Qt's `event.isAutoRepeat()`) and the existing
`isTextEntryElement` focus guard. `spaceHeld` drives
`disableDragging`/`enableResizing` on every `<Rnd>` (so react-draggable/
re-resizable never fight a pan-drag) and a `canvas-viewport-grab`/
`-grabbing` CSS class (`!important`, deliberate — ties in specificity
against `.canvas-node-locked`'s own selector). A new
`handleViewportMouseDown` (on `.canvas-viewport`, not
`.canvas-surface`) starts a pan-drag from **anywhere** in the
pannable viewport, including the void outside the form — deliberately
broader than marquee-select's own mousedown handler, which stays
scoped to `.canvas-surface` alone (see the scope-limitation note
below).

**Deliberate scope limitation, not an oversight**: marquee-select
still only starts from within `.canvas-surface`'s own bounds, not the
surrounding void. Moving the marquee mousedown handler up to the
viewport level (so it could also start in the void) would break the
existing `event.target === event.currentTarget` empty-click check for
the common case of starting a marquee inside the form's own empty
space — widgets nested inside `.canvas-surface` would need the target
check to distinguish "clicked the surface itself" from "clicked a
widget," which stops working cleanly once the handler's own
`currentTarget` is the much larger viewport instead. Deferred to
Round 3b rather than fixed blind.

**Testing**: 22 new frontend tests (130 total) — `viewport.test.ts`
(pure function cases mirroring `alignment.test.ts`'s style, including
a `computeAnchoredZoomPan` property assertion that the document point
under the anchor is provably unchanged before/after, not just one
hand-computed number), `useCanvasViewport.test.ts` (`renderHook`/`act`,
mirroring `useTheme.test.ts`), and new `Canvas.test.tsx` cases.
**Deliberately excluded**: full mousedown→mousemove→mouseup
gesture-sequence tests asserting exact marquee-at-zoom rectangles or
pan-drag pan values — this file's own header comment already
documents that class of test as unreliable in jsdom (confirmed by
reading it before writing any new test), so that coverage instead
comes from `viewport.test.ts`'s already-thorough pure-math tests (the
Canvas.tsx handlers are thin wrappers around the same conversion math)
plus real-browser verification. What *is* covered: keyboard shortcuts
and button clicks changing the `%` readout, a `fireEvent.wheel` case
for Ctrl+wheel (asserting both the resulting zoom **and** that
`dispatchEvent`'s return value is `false`, proving `preventDefault()`
fired) and for plain wheel (asserting the resulting pan by reading
`.canvas-surface`'s own `style.transform` string), Fit to Screen (via
a mocked `getBoundingClientRect()` on the real viewport element,
cross-checking the wiring against `computeFitToScreen`'s own math, not
re-proving the math), Space keydown/keyup toggling the grab-cursor
class (with the same text-input-focus guard the existing nudge tests
already check), a boolean gate check that space-held suppresses
marquee-start, and a regression check that arrow-key nudge still
produces raw, un-scaled deltas after zooming in. One real gotcha found
while writing the keyboard-shortcut tests, not by inspection: userEvent's
default US-104-QWERTY `keyMap.js` has **no entries at all** for `=`/
`Equal` or `-`/`Minus` (confirmed by reading the file directly) — typing
`{Control>}={/Control}` silently did nothing rather than erroring,
so the tests use userEvent's `[code]` physical-location syntax
(`[Equal]`/`[Minus]`/`[Digit0]`) instead, which sets `KeyboardEvent.code`
directly regardless of whether the character exists in the keymap.

Full verification: `npx tsc -b` and `npm run build` both clean; full
446-test Python suite re-run and confirmed unaffected (this round is
entirely frontend). Left for the user's own real-browser check, same
convention as every prior Canvas.tsx visual/gesture change in this
project: actual trackpad pinch/wheel zoom feel and whether
`WHEEL_ZOOM_SENSITIVITY = 0.01` is tuned right, cursor-anchoring
accuracy in a real layout, Space+drag pan gesture feel and grab/
grabbing cursor feedback, grid legibility in both themes across the
zoom range, resize-handle usability at extreme zoom (re-resizable's
`scale` prop corrects delta math but not the handles' own fixed-px
CSS size — flagged, not fixed, a polish item), and the zoom-controls
toolbar's overall layout.

### 10d. ✅ Phase 10 Round 3b — rulers, measurement overlays, Alt fine-movement, marquee-in-the-void (2026-09-17)

The last piece of Phase 10's original roadmap line item. Round 3a
deliberately deferred four things: rulers, a live drag/resize
measurement overlay, an Alt fine-movement modifier, and fixing
marquee-select to also work in the pannable void outside the form
(3a's own `event.target === event.currentTarget` check on
`.canvas-surface` made that impossible without breaking the "click
inside the empty form" case). This round builds all four, closing out
Phase 10 as scoped.

Researched via a `Plan` agent given full first-hand context of the
just-written Round 3a code, then two load-bearing claims were
spot-verified directly against `node_modules` source rather than
trusted from the design pass alone — the same "verify, don't just
accept an agent's summary" discipline this project applies throughout:
confirmed `node_modules/react-rnd/lib/index.d.ts` exposes a live
`onResize?: RndResizeCallback` prop (distinct from `onResizeStart`/
`onResizeStop`, mirroring the live `onDrag` this file already uses for
guide lines) — this is what the resize half of the measurement overlay
hooks into; and confirmed `.canvas-grid-layer` already has
`pointer-events: none` (`index.css`, set during Round 3a), which is
what makes a true void-area click fall through cleanly to
`.canvas-viewport` as `event.target`.

**No desktop precedent for rulers, measurement overlays, or Alt
fine-movement** — confirmed by exhaustive grep of `pybeans/ui/`
(zero matches for "ruler"/"measurement", and `nudge_selected()` only
ever reads `ShiftModifier`, never Alt). All three are new design
territory this round had to invent from scratch, not port.

**New files**: `frontend/src/lib/ruler.ts` (pure, mirrors
`alignment.ts`/`viewport.ts`) — `chooseTickInterval(zoom, minSpacing?)`
picks the smallest "nice" 1/2/5×10ⁿ document-space interval whose
on-screen spacing stays ≥50px at the given zoom, deliberately
independent of `GRID_SIZE`'s snap increment (a ruler label of "37" has
no relation to whether 37 is grid-aligned, matching how Figma/
Illustrator's ruler and snap-grid are already independent settings);
`generateRulerTicks()` pins ticks to fixed document-space multiples of
that interval via integer index (`i * interval`, not accumulated by
`+=`, so float drift can't creep in across many ticks) — a ruler's
"100" tick always sits over document x=100 regardless of pan, only its
on-screen position moves; `axisScreenToDocument`/`axisDocumentToScreen`
are thin per-axis wrappers reusing `lib/viewport.ts`'s
`screenToDocument`/`documentToScreen` rather than reimplementing
zoom/pan math. `frontend/src/lib/measurement.ts` (pure):
`formatMeasurementLabel()` — `"x, y"` for a move, `"width × height"`
for a resize, both rounded.

**Rulers render as plain DOM `<div>`s, not Canvas2D or SVG** — a
deliberate, considered choice: matches this file's own existing
`GuideLineOverlay`/`MarqueeOverlay` technique (already absolutely-
positioned divs), keeps tick/label colors on the existing CSS
custom-property tokens with zero color-space conversion, and avoids
adding a native-binding dependency (the `canvas` npm package) in a
project that has already been burned once by exactly that failure mode
(`vite@8`/rolldown's native-binding resolution bug, `CLAUDE.md`'s
Testing section). A new `Ruler` in-file subcomponent (mirroring
`ZoomControls`/`GuideLineOverlay`/`MarqueeOverlay`'s existing
convention of small presentational subcomponents living in
`Canvas.tsx` itself) renders tick divs plus a marker div for the
current mouse position; a new `.canvas-ruler-grid` (CSS grid: corner
spacer, two `Ruler`s, `.canvas-viewport` in the bottom-right cell)
wraps the existing viewport. Deliberately no minor (unlabeled)
sub-ticks this round — a single labeled tier keeps DOM node count low
and scope tight; flagged as an easy follow-up, not an oversight.

**The measurement overlay** (`MeasurementOverlay`, another new in-file
subcomponent) shows a live `"x, y"` tooltip while dragging and
`"width × height"` while resizing, positioned in the same
document-space coordinate frame as `GuideLineOverlay`/`MarqueeOverlay`
(a child of `.canvas-surface`, inheriting its pan/zoom transform for
free) — but unlike a guide *line*, this has readable *text* that must
not visually grow/shrink with zoom, so it counter-scales by `1/zoom`
with `transformOrigin: 'top left'` (pivoting the counter-scale around
the same point `left`/`top` already placed it at), and its `+6px` gap
below the widget is likewise divided by zoom — a bare document-space
`+6` would otherwise render as `6 × zoom` actual screen px, growing/
shrinking the gap instead of holding it at a constant ~6 screen px.
`CanvasNode`'s `<Rnd>` gained a live `onResize` callback alongside the
existing `onResizeStart`/`onResizeStop`, and `onDrag` (already used for
live alignment-guide computation) now also reports a live measurement.
A new `onMeasurementChange` prop threads through both `CanvasNode`
call sites exactly like `onGuidesChange` already does — including
inheriting the *same* known nested-widget coordinate-frame limitation
`onGuidesChange` already has (parent-relative geometry, only correctly
anchored for top-level widgets — already documented in `CLAUDE.md`'s
Known gaps).

**Alt fine-movement**: holding Alt during a drag or resize bypasses
both grid snap and alignment-guide snap for that one gesture,
committing the raw position/size for pixel-perfect freeform placement
— the Figma/Sketch/Illustrator convention, chosen deliberately since no
desktop precedent exists to consult. A new `altKeyOf(event)` helper is
a direct sibling of the existing `shiftKeyOf()` (same event-union
reasoning — `.altKey` is equally reachable on the same
`MouseEvent | TouchEvent` union `onDrag`/`onDragStop`/`onResizeStop`
already receive). `onDrag` also suppresses live guide lines under Alt
(showing a guide that then won't apply at drop would be misleading).
`MIN_WIDGET_SIZE` clamping stays unconditional even under Alt in
`onResizeStop` — that floor is a UX guard against degenerate 0-size
widgets, unrelated to snapping, so Alt must not bypass it. **Decision:
no Alt+Arrow keyboard binding** — plain arrow-key nudge is already 1px,
the finest increment this integer-pixel geometry model has
(`GRID_SIZE=10`, `MIN_WIDGET_SIZE=16` — no fractional-pixel precedent
anywhere), so there's nothing "finer" for Alt+Arrow to do; the
roadmap's original "Shift/Alt fine-movement modifiers" wording is read
as two separate bindings across two separate gesture types (Shift on
keyboard nudge, already shipped in Round 1; Alt on mouse drag, this
round), not two keyboard bindings — a considered, cited deviation from
a literal reading, not an omission.

**Marquee-in-the-void**: the old `handleMouseDown` (bound to
`.canvas-surface`'s own `onMouseDown`, gated on
`event.target === event.currentTarget`) is deleted entirely. Its logic
is merged into a rewritten `handleViewportMouseDown` (bound to
`.canvas-viewport`, which already owned pan-start) — JSX can't carry
two `onMouseDown` props on the same element, so pan-start and
marquee-start had to share one handler regardless. A new `surfaceRef`
(alongside the existing `surfaceOffsetRef`) lets the merged handler
distinguish three cases via one check,
`event.target !== event.currentTarget && event.target !== surfaceRef.current`:
a true void click (`target === currentTarget`, since
`.canvas-grid-layer`'s pre-existing `pointer-events: none` lets it
fall straight through to the viewport), a click on the form's own
empty background (`target === surfaceRef.current`), or a click on an
actual widget (neither) — only the third case is excluded, so both of
the first two now correctly start a marquee where previously only the
second did. Zero changes were needed to the marquee mousemove/mouseup
effect itself — it only reads `surfaceOffsetRef.current`/
`marqueeStart`/`zoom`/`doc`, all unchanged in shape.

**Testing**: 24 new frontend tests (149 total) — `lib/ruler.test.ts`
(pure, mirrors `alignment.test.ts`'s style: `chooseTickInterval` at
representative zooms with hand-computed values plus a property check
that `chooseTickInterval(zoom) * zoom >= DEFAULT_MIN_TICK_SPACING_PX`
holds across the full `MIN_ZOOM`..`MAX_ZOOM` range, mirroring Round
3a's own property-style `computeAnchoredZoomPan` test;
`generateRulerTicks` confirming ticks stay pinned to fixed document
multiples after panning, an explicit named invariant, not just
incidentally true — one test's initial "empty array for a zero-length
viewport" assumption was itself wrong, caught by actually running it:
`startDoc === endDoc === 0` means `firstIndex === lastIndex === 0`, so
the real, correct behavior is a single boundary tick, not an empty
array — fixed by asserting the real behavior instead of the
assumption), `lib/measurement.test.ts` (pure), and new
`Canvas.test.tsx` cases following this file's own established
discipline (single synthetic events / click-based interactions only,
never a multi-event drag-gesture sequence, per its own header comment
and Round 3a's precedent) — ruler tick-label rendering and the
mouse-position marker (both via the same `getBoundingClientRect`
mocking + a `window` `resize` event to re-trigger the viewport-size-
measuring effect against the mock), and four marquee-in-the-void cases
(void mousedown now starts a marquee — the literal bug fixed;
surface-empty-background mousedown still does — the pre-existing case
must keep working; an actual widget mousedown never does — regression
guard; space-held void mousedown pans instead — extends Round 3a's
existing space-wins-over-marquee coverage to this new code path). All
50 tests in `Canvas.test.tsx` passed on the first real run after
implementation, a signal the design's two spot-verified claims (react-
rnd's `onResize`, the grid layer's `pointer-events: none`) held up in
practice, not just on paper.

Left for the user's own real-browser check, same discipline as every
prior visual/gesture change in this project: Alt-drag-disables-snap's
actual behavior (only reachable through `<Rnd>`'s real internal mouse
sequencing, which jsdom can't simulate — `altKeyOf` itself is trivial
enough not to need its own unit test, mirroring `shiftKeyOf`'s own
untested status); the full marquee-from-the-void drag-to-selection
result; ruler tick legibility/density and marker-tracking smoothness
across the real zoom range; and whether the measurement overlay's
counter-scale reads correctly at extreme zoom.

Full verification: `npx tsc -b` and `npm run build` both clean; full
446-test Python suite re-run and confirmed unaffected (this round is
entirely frontend, no Python changes).

### Bug fix — dark-mode invisible text in every generated app (2026-09-04)

Not a Phase 10 browser-canvas item — a real, product-wide bug in
`pybeans/design/theme.py`, found while helping the user debug a
separate generated project ("CALCI", a calculator app) that reported
button/field text "wouldn't be visible." Root-caused by actually
running a generated app for real and grabbing a `QWidget.grab()`
screenshot (twice — the first attempt used `QT_QPA_PLATFORM=offscreen`
for a quick headless check, which turned out to have **zero fonts
registered at all** in this sandbox, a dead end that had to be ruled
out before trusting any further screenshot; the real repro needed the
native `windows` Qt platform, which has 286 real fonts).

**The bug**: `theme.py`'s `_field_qss()` — the shared QSS template for
`QLineEdit`, `QTextEdit`, `QComboBox`, and every `QSpinBox`/
`QDateEdit`/`QTimeEdit`/`QDateTimeEdit` — set `background-color:
#ffffff` but never set `color` in the same (enabled, non-`:disabled`)
rule. In Qt's QSS engine, a widget that gets *any* explicit
`background-color` from a stylesheet is "opted in" to stylesheet
painting for that property, but properties the stylesheet doesn't
mention still fall back to the ambient `QApplication` palette — and
on a dark-mode Windows machine (confirmed via the
`AppsUseLightTheme` registry value being `0` on the machine this was
found on) that ambient text color is light/white. White text on an
explicitly-white background = completely invisible, even though the
widget's `.text()` value was always correct the whole time (this is
purely a paint-layer bug, not a data/logic bug — confirmed by reading
`SCREEN.text()` alongside every screenshot). The same gap existed in
`_LISTWIDGET_QSS`, `_TABLEWIDGET_QSS` (+ its `QHeaderView::section`),
`_PROGRESSBAR_QSS`, and `QTabBar::tab`'s unselected-tab rule.

**Why this was never caught before**: `theme.py`'s own docstring says
it's the *single* source of truth for both the live Design Canvas
(`widget_factory.py`) and every generated app (`python_generator.py`)
— but nothing in this project's test suite renders real pixels and
inspects them; `tests/test_theme.py` only checked brace-balance and
registry-key validity, never that a background implies a matching
text color. This is exactly the kind of bug that requires the "real
screenshot, not just a passing test" verification discipline this
project has leaned on repeatedly (Phase 8's welcome-screen gradient,
Phase 9/10's canvas rounds) — a `QWidget.grab()` on a light-mode
machine, or any test that only reads `.text()`/`.styleSheet()` instead
of actual rendered pixels, would never have surfaced this.

**Fix**: added a new `FIELD_TEXT = "#1a1a1a"` constant and an explicit
`color: {FIELD_TEXT}` line to every affected rule
(`pybeans/design/theme.py`). Because `theme.py` is the shared source
for both surfaces, this one fix reaches the live Design Canvas *and*
every future generated app simultaneously — no separate
`widget_factory.py` change needed. New regression test in
`tests/test_theme.py` (`test_text_bearing_widgets_set_an_explicit_
color_alongside_their_background`) asserts every text-rendering
widget's base rule carries both `background-color` and `color`
together, so this specific bug class can't silently return; deliberately
exempts `:hover`/`:pressed`/`:focus` pseudo-state overlays, which
correctly rely on QSS cascade to inherit `color` from their
un-pseudo-classed base rule rather than needing their own.

**Verification**: existing `ui/ui_main_page.py` files in two
already-generated projects (CALCI, and a newly-built "CustomCalculator"
test project — see below) were regenerated by calling
`codegen.service.generate_multipage_project_source()` directly against
the already-saved `project.pybeans.json` (the same call the desktop
app's own "Regenerate Code" action makes), then re-run for real and
re-screenshotted — text visibly present after, confirmed absent
before, on the same dark-mode machine. Full Python suite (446 tests)
stays green.

**Built alongside this fix, to validate it and to answer the user's
own request to "build a custom calculator with all basic math
operations"**: a new project, `CustomCalculator` (sibling to CALCI in
`~/Downloads`), built entirely through PyBeans' own real API layer —
`ProjectManager.create_project()` + `DesignDocument.add_widget()` (16
widgets: a read-only `SCREEN` QLineEdit + digit/operator/CLEAR/equals
buttons in a standard 4-column calculator grid) + `ProjectManager.
save_project()` + `generate_multipage_project_source()` — the exact
same call sequence the desktop `MainWindow`/property inspector drive,
just scripted instead of clicked through, since driving the actual
Qt GUI interactively isn't available in this environment. Hand-written
`logic/main_page.py` supports all four basic operations (+, −, ×, ÷)
plus decimal input, sequential (no-precedence) chaining, CLEAR, and a
divide-by-zero guard that shows an error and resets instead of raising
— verified via 12 direct assertions on `SCREEN.text()` after simulated
button clicks (not just "it runs"): every operation, a decimal result,
a chained expression, divide-by-zero recovery, CLEAR, and a
leading-zero-replacement edge case that was itself found and fixed
during this same verification pass (typing `0` then `5` produced `"05"`
before the fix, `"5"` after).

11. ✅ **Phase 11 — Component Tree Polish** (2026-09-17): the next
    named phase on `docs/ROADMAP.md` once Phase 10 closed out —
    breadcrumb navigation, drag-to-reparent, and collapse/expand state
    for `frontend/src/components/ObjectHierarchy.tsx`. A single,
    self-contained component (unlike Phase 10's canvas work, which
    touched coordinate math across the whole file), so this round was
    explored directly rather than via `Explore`/`Plan` subagents —
    every relevant file was read first-hand before any design decision
    was made.

    **Desktop precedent checked directly**
    (`pybeans/ui/panels/object_hierarchy.py`) before designing anything
    — useful context, not a mandate to copy: desktop's own tree is
    *also* always fully expanded (`refresh()` calls `self._tree.
    expandAll()` unconditionally, no collapse state persists anywhere)
    and has *no* breadcrumb at all (confirmed, no such code exists) —
    both genuinely new territory for either surface, not something to
    port. Desktop *does* support drag-to-reparent, via Qt's built-in
    `QTreeWidget.DragDropMode.InternalMove` — after Qt's own internal
    reorder, the code reads back each dragged item's new parent/index
    and calls `document.reparent_widget()`. No browser equivalent
    exists for that Qt-internal mechanism, so the browser side is
    hand-rolled via plain HTML5 native `draggable`/`dragstart`/
    `dragover`/`drop` events — the same convention `Toolbox.tsx`
    already established for toolbox→canvas drag, not a DnD library.

    **Zero backend changes needed** — `pybeans/design/model.py`'s
    `reparent_widget(node_id, new_parent_id, index)` was already
    exposed via `api.reparentWidget()` (`frontend/src/api/client.ts`)
    and already wired into `App.tsx`'s `handleReparentWidget` for
    `Canvas.tsx`'s Phase 10 z-order feature — this phase just threads
    that *same* existing handler to a second consumer. Confirmed by
    reading `model.py` directly before relying on it: `reparent_widget`
    already raises `DesignError` for self-reparenting and any
    descendant-cycle case (`node_id == new_parent_id or self.
    _is_descendant(new_parent_id, node_id)`), and already recomputes a
    moved widget's x/y so it stays visually in the same absolute
    position when it changes containers. This is why no client-side
    cycle-detection was built — duplicating that validation client-side
    would just be logic to keep in sync with the server's own, and
    `App.tsx`'s existing `runAction` wrapper already surfaces any
    `ApiError` through the existing `error-banner` UI. The only
    client-side guard is the free one: skip the API call entirely when
    a drop target is the same node as the one being dragged.

    **New `frontend/src/lib/tree.ts::findPath(root, nodeId)`**
    (root-to-node inclusive chain, a direct sibling of the existing
    `findNode`/`findParent`/`allNodes`, same recursive-DFS style,
    returns `null` for an unknown id mirroring `findNode`'s own
    contract) powers the breadcrumb. **New
    `HIERARCHY_NODE_DRAG_MIME_TYPE`** (`frontend/src/lib/dnd.ts`,
    alongside the existing `WIDGET_DRAG_MIME_TYPE`) — deliberately a
    *different* MIME type from the toolbox's own: the toolbox's type
    carries a `widget_type` id (create a new widget), a hierarchy-row
    drag carries a `node_id` (move an existing one) — reusing the same
    type would risk `Canvas.tsx`'s `handleDrop` misinterpreting a stray
    hierarchy-row drag as "create a new widget of type `<node_id>`" if
    it ever landed over the canvas.

    **Collapse/expand state and drag-hover highlighting are local
    `useState` inside `ObjectHierarchy` itself, not a Context** — the
    same "no Context without a concrete cross-component need" reasoning
    Phase 10 Round 3a used for `useCanvasViewport`; nothing outside
    this component needs to know which nodes are collapsed. Clicking a
    breadcrumb segment both selects that node and un-collapses *that
    node's own* ancestors (removes their ids from the `collapsed` set)
    — this is what makes the breadcrumb and collapse features actually
    cooperate: selecting a node via its breadcrumb is only useful if
    the newly-selected row is guaranteed visible afterward, not still
    hidden behind a collapsed ancestor.

    **Deliberate v1 scope limit**: dropping a widget onto a hierarchy
    row reparents it as that row's *last child* (`index: null`, which
    the existing API already treats as "append" — confirmed via
    `model.py`'s own `reparent_widget` body), not a precise before/
    after sibling position. Precise sibling ordering via a drop-
    indicator line needs cursor-position tracking within a row plus a
    rendered insertion marker — real, separable complexity — and
    sibling reordering is *already* covered by the existing Ctrl+]/[
    z-order shortcuts (Phase 10 Round 2). The literal gap this phase's
    roadmap wording names is "reparent," not "reorder," so this was
    scoped to close exactly that gap. A new "Page Root" pseudo-row
    (labelled from `document.root.object_name`, rendered above the
    top-level list) is both a visual anchor and the *only* way to drag
    a nested widget back out to the top level — every other drop target
    is itself nested, so without it there'd be no "drop into nothing"
    gesture available in a tree view at all. A locked widget's row is
    not draggable (`draggable={!node.locked}`), consistent with locked
    already preventing canvas drag/resize.

    **CSS note**: `.hierarchy-row > button:first-child`'s old
    `:first-child`-based selector (targeting the row's name button to
    give it `flex: 1`) broke once a collapse-toggle button (or a
    same-width spacer, for a leaf node) started coming first in the
    row — fixed by giving the name button its own `.hierarchy-node-name`
    class and re-targeting the CSS rule at that instead, more robust
    against DOM-order changes than a positional selector regardless.

    **Testing**: 15 new frontend tests (164 total) — 3 new `findPath`
    cases in `lib/tree.test.ts`, 12 new `ObjectHierarchy.test.tsx`
    cases (collapse/expand toggling, breadcrumb rendering for a single
    vs. no/multi selection, drag-to-reparent onto another row/the Page
    Root row/itself, and the locked-row-not-draggable guard). The
    drag-to-reparent tests use a **shared, hand-built `dataTransfer`
    stub object** (a plain `{setData, getData}` implementation) passed
    to *both* a `fireEvent.dragStart` and a subsequent `fireEvent.drop`
    call — jsdom's own native `DataTransfer` is incomplete, but a real
    HTML5 drag operation carries exactly one `DataTransfer` instance
    from `dragstart` through to `drop`, so supplying the same stub
    object to both synthetic events faithfully reproduces that data
    path regardless of what jsdom itself implements; this is a
    genuinely reliable technique (unlike a real mouse-drag *gesture*
    sequence, which this project has repeatedly flagged as unreliable
    in jsdom) since native HTML5 DnD events are discrete, individually-
    dispatchable DOM events, not a library's own internal multi-event
    mouse tracking. Two real test-authoring mistakes were caught by
    actually running the tests, not assumed correct: (1) an initial
    3-level-deep test tried `getByTitle('Collapse')`/`getByRole(
    'button', {name: /^level1/})` unscoped and hit "multiple elements
    found" — the breadcrumb renders its *own* same-named segments
    (e.g. a "level1" button) independent of what the tree itself shows,
    so a query has to be scoped to `.hierarchy-node-name` specifically
    to mean "the tree's own row," not "anything on the page with this
    text"; (2) asserting a collapsed node's row was gone via a bare
    `screen.queryByText(...)` initially failed for the *opposite*
    reason — the breadcrumb keeps showing a node's name regardless of
    whatever the tree's own collapse state is doing, since it's derived
    from the current selection, not from what's currently rendered in
    the tree — so "is this text gone from the page" and "is this row
    gone from the tree" are two different, easily-conflated questions
    whenever a breadcrumb and a tree can both mention the same node's
    name at once.

    Full verification: `npx tsc -b` and `npm run build` both clean;
    full 446-test Python suite re-run and confirmed unaffected (this
    phase is entirely frontend, reusing an already-tested, already-wired
    backend endpoint — no Python changes at all). Left for the user's
    own real-browser check, same discipline as every prior round: actual
    drag-and-drop *feel* in the hierarchy panel (jsdom's `dataTransfer`
    simulation is a reliable proxy for the data path, not for cursor/
    drop-indicator feel), and whether the Page Root drop target and the
    drag-over highlight read clearly.

12. ✅ **Phase 12 — Property Inspector Overhaul** (2026-09-17): the
    next named phase after Phase 11 closed out — a sectioned panel
    (Layout/Appearance/Typography/Behavior/Responsive) replacing
    `frontend/src/components/PropertyInspector.tsx`'s flat
    per-`PropertySpec` list. Explored directly again (full reads of
    the current component, its test file, the desktop equivalent, and
    every `PropertySpec` currently registered in
    `pybeans/design/widget_registry.py`), no `Explore`/`Plan`
    subagents needed for a single-component change this size.

    **Desktop precedent checked directly**
    (`pybeans/ui/panels/property_inspector.py`) — informs the design,
    not copied wholesale: desktop already groups fields into
    `QGroupBox`es, but its grouping is *structural* (General = name +
    x/y/width/height + visible; Properties = the same flat list this
    phase replaces; Navigation = the click-to-page combo; Signals = a
    disabled, informational list with an explanatory note for a
    not-yet-built feature), not the *semantic-by-purpose* grouping the
    roadmap asks for here. Two things carried over directly regardless:
    (1) desktop's General group already has x/y/width/height fields —
    a real, separate gap found while reading it, since the **browser**
    Property Inspector had no geometry fields at all before this phase
    (only canvas drag/resize could move/resize a widget); closing that
    gap is what makes the new Layout section non-empty for every widget
    type, not just the few whose registered properties happen to be
    layout-ish. (2) desktop's Signals group's honest "not yet
    functional, here's when it arrives" treatment is the model for this
    phase's own **Responsive** section — no breakpoint/responsive data
    model exists anywhere in this codebase yet (that's Phase 15), so
    Responsive is a static, disabled placeholder with an explanatory
    note, not a section that looks interactive but silently does
    nothing.

    **No backend schema change** — `PropertySpec` (Python and
    `frontend/src/api/types.ts` alike) gained no `section` field. New
    `frontend/src/lib/propertySections.ts` (pure, mirrors the
    established `alignment.ts`/`geometry.ts`/`tree.ts`/`ruler.ts`/
    `measurement.ts` convention): a `Record<string, PropertySection>`
    lookup table built by reading `widget_registry.py` in full and
    individually classifying **every** property name currently
    registered across all 24 widget types — not a name-pattern
    heuristic that could misclassify an oddly-named future property —
    with `sectionOf()` falling back to `'behavior'` for anything not
    yet in the table (the least-wrong bucket: a widget's displayed
    text/items/dates and its enabled/checked state are both
    fundamentally about runtime content/state, and the roadmap's four
    named sections have no separate "Content" bucket to put them in
    instead).

    **`PropertyForm`, a new inner component keyed by `node.node_id`**:
    the outer `PropertyInspector` component's own `useState` hooks
    would NOT reset just because a `key` prop changes on JSX it
    *returns* (a `key` only affects reconciliation of the subtree a
    *parent* renders, and `PropertyInspector`'s own instance never
    unmounts just by changing what it returns) — confirmed by reasoning
    through React's reconciliation model before writing the code, not
    assumed. So the section-collapse `useState<Set<string>>` had to
    live in a genuinely separate child component,
    `PropertyForm`, rendered as `<PropertyForm key={node.node_id}
    .../>` *from* `PropertyInspector`, which is what makes React
    actually discard and recreate it (and its local state) on every
    newly-selected node — this also subsumed the existing Object Name
    field's own pre-existing `key`-remount trick for its uncontrolled
    `defaultValue`, so both concerns (fresh uncontrolled inputs, fresh
    collapse state) now reset together via the same mechanism instead
    of needing a separate effect to keep them in sync.

    **New Layout fields, not `PropertySpec`-driven**: `x`/`y`/`width`/
    `height` are first-class `WidgetNode` fields, rendered
    unconditionally by a new `GeometryFields` subcomponent ahead of any
    registry-driven Layout properties. Two new props,
    `onMoveWidget`/`onResizeWidget` — `App.tsx` already had
    `handleMoveWidget`/`handleResizeWidget` defined and passed to
    `Canvas.tsx`; this phase just threads the *same* existing handlers
    to a second consumer, exactly like Phase 11 threaded
    `handleReparentWidget` to `ObjectHierarchy`. Committed onBlur,
    matching the existing `int` `PropertyField` control's own
    convention (not per-keystroke). Disabled
    (`disabled={node.locked}`) specifically because locked's documented
    meaning (Phase 10 Round 2) is "prevents drag/resize" — not a
    blanket "locked disables every property," so a locked button's
    *text* stays editable, only its geometry doesn't.

    **Section visibility**: Layout always renders (the geometry fields
    guarantee it); Appearance/Typography/Behavior render only when the
    current widget type has ≥1 matching property (verified directly:
    the existing `QPushButton` test fixture has only `text`/`enabled`,
    both Behavior, so Appearance/Typography correctly render nothing
    for it) — a `QCalendarWidget`-shaped widget with only
    `selected_date` would otherwise show two empty section headers for
    no reason. `PropertyField`'s own per-`PropertyKind` rendering
    (7 kinds → 7 HTML controls) is completely unchanged — this phase
    only reorganizes *which header* a property renders under, never
    *how* it renders.

    **Testing**: 12 new frontend tests (176 total) —
    `lib/propertySections.test.ts` (every currently-registered property
    name classified as expected, plus the unknown-name fallback) and 8
    new `PropertyInspector.test.tsx` cases (geometry fields render/
    commit on blur, locked disables only geometry, a fixture spanning
    all four sections lands each property under the right header, a
    section with nothing to show doesn't render its header, section
    collapse/expand, and the Responsive placeholder having zero
    interactive controls). All 16 tests in the file — the 8 pre-existing
    plus the 8 new — passed on the very first real test run after
    implementation, a signal the `PropertyForm`-remount reasoning above
    held up in practice, not just on paper.

    Full verification: `npx tsc -b` and `npm run build` both clean;
    full 446-test Python suite re-run and confirmed unaffected (this
    phase is entirely frontend, reusing `onMoveWidget`/`onResizeWidget`
    handlers already exercised by `Canvas.tsx` — no Python changes at
    all). Left for the user's own real-browser check, same discipline
    as every prior round: whether the section grouping and collapse/
    expand interaction actually reads well visually, and whether the
    Responsive placeholder's muted styling reads as clearly
    non-interactive rather than just "not filled in yet."

13. 🚧 **Phase 13 — Auto-Layout Engine** (Units 1-4; Units 1-2 2026-09-17, Unit 3 verified/documented and Unit 4 built 2026-10-08): the next
    named phase after Phase 12, explicitly flagged on `docs/ROADMAP.md`
    as large ("will likely need its own sub-units when scoped for
    real"). This entry covers Unit 1 only — the smallest coherent,
    checkpoint-able slice, the same shape as Phase 9's own Unit 1
    ("just the backend skeleton") or Phase 10 Round 1 ("just
    multi-select").

    **What already existed, checked directly before writing anything
    — this reshaped the scope significantly from a blank-slate reading
    of the roadmap line**: `WidgetNode.layout_mode: str | None`
    (`pybeans/design/model.py`) was already a first-class, already-
    serialized field. `pybeans/design/layout_engine.py`'s
    `apply_layout(container, spacing=8, margin=12)` already implemented
    all four modes (`horizontal`/`vertical`/`grid`/`form`) as a
    one-shot, editor-time rearrange — confirmed against this project's
    own already-documented design decision ("Layout Management (FR-010)
    is editor-time, not live... don't try to make the canvas do live
    re-flow, that's the wrong layer for it"), not a live/continuous
    reflow to build. `pybeans/codegen/python_generator.py` already
    emitted real `QVBoxLayout`/`QHBoxLayout`/`QGridLayout`/
    `QFormLayout` code for any container with `layout_mode` set — the
    *generated app* already re-flows live at runtime, exactly what
    SRS 2.1 wants, with zero changes needed here. Desktop already had a
    UI for this: `design_canvas.py`'s `apply_layout_to(node_id, mode)`
    (a layout-mode combo box, gated to `CONTAINER_TYPES` widgets or the
    root). **The browser had none of this wired up at all** — confirmed
    by grepping the whole `frontend/src` tree: zero references to
    `layout_mode`/`apply_layout` anywhere outside test fixtures and the
    bare type declaration in `api/types.ts`. This was the actual gap
    Unit 1 closes — not a new capability, the same "close the desktop/
    browser gap" shape as most of Phase 11/12's own scope.

    **Also confirmed, and why it's explicitly deferred rather than
    attempted this round**: no per-container spacing/margin/gap/
    alignment/justification/min-max/aspect-ratio customization exists
    *anywhere* yet — not even on desktop. `apply_layout()`'s `spacing`/
    `margin` are call-site parameters, but every real caller
    (`design_canvas.py`, `python_generator.py`) always invokes it with
    the hardcoded module defaults (`DEFAULT_SPACING=8`,
    `DEFAULT_MARGIN=12`); nothing exposes these as user-editable values
    in either surface. This is the literal novel part of the roadmap's
    Phase 13 line ("padding/margin/gap... as a real editable container
    property") and needs new work on the Python model *and* both UIs —
    genuinely bigger than Unit 1, correctly identified as its own
    follow-on unit rather than folded in here.

    **New `ProjectSession.set_layout_mode(node_id, mode)`**
    (`pybeans/server/session.py`) mirrors `set_locked`/`set_visible`'s
    exact shape (find node, mutate, commit undo snapshot, return the
    node) — find-mutate-commit-return, not a new pattern. Validates via
    `get_spec(node.widget_type).is_container`, raising `SessionError`
    for a non-container target (mirroring desktop's own
    `CONTAINER_TYPES` gate — no root special case needed here, since
    the browser's "Page Root" pseudo-row from Phase 11 is a drop target
    only, never a selectable/inspectable node) and for an unsupported
    mode string (`apply_layout()`'s own `ValueError`, caught and
    re-raised as `SessionError`, matching the existing `raise
    SessionError(str(exc)) from exc` pattern already used elsewhere in
    this file). New `PATCH /widgets/{node_id}/layout-mode`
    (`pybeans/server/routes/widgets.py`), same shape as `set_locked`/
    `set_visible`'s routes immediately above it in the file.

    **Frontend**: new `frontend/src/lib/layout.ts` (`LAYOUT_MODES`,
    duplicating `layout_engine.py`'s `SUPPORTED_MODES` client-side as a
    small stable constant — the same convention `GRID_SIZE`/
    `MIN_WIDGET_SIZE` already established, not a new endpoint just to
    fetch a 4-item enum). New `LayoutModeField` in
    `PropertyInspector.tsx`, rendered first inside the Layout section
    (Phase 12) — the section already existed and was exactly the right
    conceptual home — shown only when `spec?.is_container`, committing
    immediately on change (matches the existing `choice`-kind
    `PropertyField` convention; a `<select>` has no per-keystroke
    concern an `onBlur` text field has). `App.tsx`'s new
    `handleSetLayoutMode` follows the same call-then-`refreshDocument()`
    shape every other mutation handler already uses — **no new
    `Canvas.tsx` rendering logic was needed at all**: since layout
    application is one-shot server-side, the canvas just re-renders
    with the already-recomputed x/y/width/height like any other
    document update.

    **Testing**: 4 new Python tests (450 total,
    `tests/test_server_api.py`) — a container's children actually
    rearrange (asserted via real x/y comparison, not just that the
    call succeeds), `mode: null` clears without moving anything, a
    non-container target and an unsupported mode string both return a
    clean 400. 5 new frontend tests (181 total,
    `PropertyInspector.test.tsx`) — the select renders/reflects
    `layout_mode` only for a container fixture, selecting a mode or
    "None" calls `onSetLayoutMode` with the right value immediately
    (not debounced), and it's absent entirely for a non-container
    fixture. All new tests in both languages passed on the first real
    run after implementation. Beyond the automated suites: a real
    end-to-end check against a live `uvicorn` process (this project's
    own established convention whenever a new server route ships) —
    created a container with two children via real HTTP calls, set its
    layout mode, confirmed the children's x/y actually rearranged in
    the response, then confirmed `layout_mode` and the rearranged
    geometry both survive a real save → close → reopen round trip
    reading the actual saved `project.pybeans.json`. Run against an
    isolated `AppDatabase` in a tempdir, never the real per-user one,
    and the tempdir was deleted afterward.

    **Unit 2 (same day)**: per-container `layout_spacing`/
    `layout_margin` as real, stored, editable values — the literal
    novel part of the roadmap's Phase 13 line ("padding/margin/gap...
    as a real editable container property"), confirmed at the start of
    Unit 1 to not exist anywhere yet, not even on desktop (every real
    `apply_layout()` caller always invoked it with the hardcoded module
    defaults).

    **New shared helpers, `layout_engine.py::resolve_spacing()`/
    `resolve_margin()`**: fall back to `DEFAULT_SPACING`/`DEFAULT_MARGIN`
    when a container's own `layout_spacing`/`layout_margin` field is
    `None` — used by *both* `apply_layout()` itself and
    `python_generator.py`'s codegen, the one piece of genuinely new
    shared logic this unit needed; everything else is call-site
    plumbing reusing it. `apply_layout()`'s own `spacing`/`margin`
    parameters changed from `int = DEFAULT_SPACING/DEFAULT_MARGIN` to
    `int | None = None`, resolved via the new helpers only when left
    `None` — explicit values passed by a caller (like
    `stack_below_existing`'s internal shim, confirmed by reading it
    that it always passes concrete ints from its own signature
    defaults) still override, unaffected by any of this. The payoff:
    desktop's own `design_canvas.py::apply_layout_to()` and the
    browser's own Unit 1 `set_layout_mode()` **both** started
    respecting per-container overrides with **zero changes to either
    call site** — they already call `apply_layout()` without passing
    explicit `spacing`/`margin`, so the new fallback-to-container-fields
    behavior activates automatically.

    **Codegen** (`pybeans/codegen/python_generator.py`): confirmed two
    independent call sites both hardcoded the bare `DEFAULT_MARGIN`/
    `DEFAULT_SPACING` constants directly into generated source text at
    codegen time (not a runtime import in the generated file) —
    `_emit_layout_setup`'s `setContentsMargins`/`setSpacing` emission,
    and, separately, `_emit_children`'s grid column-count math. Both
    needed the same per-node resolution via the new helpers, or the
    grid's emitted `addWidget(row, col)` placement would have silently
    drifted out of sync with its own emitted `setSpacing()`/
    `setContentsMargins()` values for the same container.
    `_emit_layout_setup`'s signature changed from taking a bare `mode:
    str` to the whole `node: WidgetNode`, so it can resolve the node's
    own fields directly; both call sites (`_emit_subtree`'s per-
    container call and `generate_ui_module`'s root-level call) updated
    to pass the real node through. A **pre-existing** test,
    `GridColumnFormulaParity` (confirmed by reading it — asserts the
    codegen's emitted grid row/col placement matches
    `layout_engine.py`'s own column-count formula for the *default*
    spacing/margin case), still passed unchanged after this refactor —
    real confirmation the resolution logic stayed consistent between
    the two languages' worth of call sites, not just an assumption.

    **Server**: `ProjectSession.set_layout_spacing()`/
    `set_layout_margin()` (`pybeans/server/session.py`) mirror
    `set_layout_mode`'s exact shape — find node, validate
    `is_container`, mutate the field, re-run `apply_layout(node)` only
    if a `layout_mode` is already active (so changing spacing while a
    layout is live visibly rearranges children right away, matching
    `set_layout_mode`'s own "one-shot apply on set" semantics — a
    no-op rearrange, value stored only, when no layout mode is active
    yet, since there's nothing to rearrange). Two new single-field
    routes, `PATCH /widgets/{id}/layout-spacing` / `.../layout-margin`
    — deliberately two, not one combined endpoint, matching this
    codebase's own established one-field-per-setter convention
    (`set_locked`/`set_visible`/Unit 1's `set_layout_mode`, never a
    combined multi-field body anywhere in `routes/widgets.py`).

    **Frontend**: new "Spacing"/"Margin" numeric fields in
    `PropertyInspector.tsx`, rendered directly after the Layout Mode
    select, gated on `node.layout_mode !== null` (unlike the mode
    selector itself, shown for any container regardless of whether a
    mode is active — spacing/margin are meaningless without one).
    Committed onBlur, matching `GeometryFields`' own convention; an
    empty input commits `null` (revert to the module default), and the
    placeholder text shows what that default actually is (`8
    (default)`/`12 (default)`) so an unset field communicates
    "inherits this" rather than looking blank/broken. New
    `frontend/src/lib/layout.ts` constants
    (`DEFAULT_LAYOUT_SPACING`/`DEFAULT_LAYOUT_MARGIN = 8/12`) mirror
    `layout_engine.py`'s own module constants for that placeholder
    text, same "duplicate a small stable constant across the language
    boundary" convention `GRID_SIZE`/`MIN_WIDGET_SIZE`/`LAYOUT_MODES`
    already established. **UI stays browser-only** — desktop's own
    layout combo box is untouched, matching Unit 1's own explicit scope
    boundary ("this unit only closes the browser's gap").

    **A real, pre-existing test-coverage gap found and filled along
    the way**: grepping the whole `tests/` tree turned up *zero* direct
    pure-Python tests for `apply_layout()` itself before this unit —
    only `test_layout_engine_stacking.py` for the separate
    `stack_below_existing()`, plus indirect coverage via
    `test_server_api.py`. New `tests/test_layout_engine.py` fills this
    for the first time: one case per mode's default arrangement
    (vertical/horizontal/grid/form), the `None`-mode no-op and
    unsupported-mode-raises paths, `resolve_spacing`/`resolve_margin`'s
    fallback behavior (including a dedicated test that `0` is treated
    as a real, explicitly-set value and not accidentally coerced to the
    default via a naive truthiness check — the kind of `or
    DEFAULT_SPACING` bug a less careful implementation could have had),
    and this unit's own custom-spacing/margin arrangement behavior.

    **Testing overall**: 18 new Python tests (468 total) — 12 in the
    new `test_layout_engine.py`, 2 in `test_python_generator.py`
    (custom spacing/margin reach generated source; a container without
    a custom value still emits the untouched defaults — a regression
    guard, not just the new-behavior case), 4 in `test_server_api.py`
    (spacing change on an active layout rearranges immediately with a
    real x/y comparison; margin change with no active layout mode only
    stores the value; a non-container target is rejected; both persist
    through save/close/reopen). 5 new frontend tests (186 total,
    `PropertyInspector.test.tsx`) — fields absent with no active layout
    mode, rendering/reflecting current values once one is active, the
    default-value placeholder (not a value) when unset, committing on
    blur, and clearing a field committing `null`. All new tests in both
    languages passed on the first real run after implementation.

    Beyond the automated suites, two manual checks matching this
    project's "don't just trust compile()/the response JSON" habit for
    codegen and server changes: (1) actually instantiated generated
    code under a real Qt platform (`QApplication` + `exec()`-ing the
    generated `Ui_MainWindow` class, not just asserting on source text)
    and read back the **real** `QVBoxLayout.spacing()`/
    `.contentsMargins()` — confirmed `25`/`(35,35,35,35)` for a
    `layout_spacing=25, layout_margin=35` container, matching exactly.
    (2) A real end-to-end check against a live `uvicorn` process (Unit
    1's own established convention) — set spacing to 40 via a real
    HTTP `PATCH`, confirmed the actual gap between two real sibling
    children's `y` values was exactly 40, then set margin to 60, saved,
    closed, reopened, and confirmed both the stored `layout_spacing`/
    `layout_margin` values and the first child's `x` (60, matching the
    new margin) survived the round trip. Run against an isolated
    `AppDatabase` in a tempdir, never the real per-user one, deleted
    afterward.

    **Unit 3 — flexbox-style alignment and distribution** (code written
    in an earlier session; this entry records it after re-verifying the
    whole thing from scratch on 2026-10-08, because the docs had stopped
    at Unit 2 while the working tree held a finished, uncommitted Unit
    3). Two new optional `WidgetNode` fields, `layout_align` (cross axis:
    `stretch` | `start` | `center` | `end`) and `layout_justify` (main
    axis: `start` | `center` | `end` | `space_between`), where `None`
    means the default (stretch / start) — exactly what the engine did
    before this unit, so every existing project's geometry is
    unchanged (a `DefaultsAreUnchangedByUnit3` test pins the old
    arrangement numerically). Only `vertical`/`horizontal` honor them
    (`ALIGNABLE_MODES`); grid/form have no single main/cross axis, so
    they store the value but ignore it, and `apply_layout()` does not
    validate values it will not use.

    **Engine**: `_apply_vertical`/`_apply_horizontal` were near-identical
    mirrors, so they were folded into one `_apply_linear(vertical=...)`
    rather than implementing alignment twice. The container grows first
    if its content cannot fit (the pre-Unit-3 formula), so justification
    only ever distributes non-negative free space and an overflowing
    container behaves as `start` whatever the justify value. `stretch`
    keeps the old grow-only fill (never shrinks a wider child); the
    other three leave the child's size alone and only choose where it
    sits, clamped so a child wider than the container hugs the margin
    instead of going negative. `space_between` gives each child its
    cumulative share of the free space, which keeps the last child
    exactly flush; a lone child falls back to `start`, as in CSS.
    `resolve_align()`/`resolve_justify()` are shared by `apply_layout()`
    and codegen — the same "one resolution helper, two consumers" shape
    as Unit 2's `resolve_spacing()`/`resolve_margin()`.
    `stack_below_existing()` (FR-013's AI placement) deliberately never
    picks up a container's own alignment fields.

    **Codegen** (`_emit_linear_placement()`): Qt's box layouts have no
    space-between mode, so justify is expressed with `addStretch(1)`
    calls (leading for center/end, between children for space_between,
    trailing for start/center). Cross-axis align emits a
    `Qt.AlignmentFlag` *and* `setFixedWidth`/`setFixedHeight` on the
    child, because an aligned child is otherwise sized by Qt's size hint
    rather than the width/height the designer set — which would break
    WYSIWYG for exactly the children the user chose to align. An unknown
    stored value (hand-edited or corrupt file) degrades to the default
    instead of crashing codegen. **Behavior change for existing
    projects**: a trailing `addStretch(1)` is now emitted even for the
    default `start` justify. This was found by probing a real
    `QVBoxLayout`: with no stretch, Qt spreads non-expanding children
    across the spare room instead of packing them at the top the way the
    canvas shows them, so the old default output already disagreed with
    the canvas for any container taller than its content. A regenerated
    `ui/ui_*.py` therefore now packs children like the canvas does;
    `logic/*.py` is write-once and untouched.

    **Server and UI**: `ProjectSession.set_layout_align()`/
    `set_layout_justify()` share `_set_layout_alignment()`, which gates
    on `is_container`, validates *before* mutating (a rejected value
    changes nothing — asserted by a test), stores, re-applies the layout
    only if an alignable mode is active, and commits one undo snapshot.
    Two single-field endpoints (`PATCH /widgets/{id}/layout-align`,
    `.../layout-justify`), matching the one-field-per-setter convention.
    `PropertyInspector.tsx`'s `LayoutAlignmentFields` renders "Align" and
    "Distribute" selects for vertical/horizontal containers only. The
    stored values are axis-relative (`start`/`end`), but a designer picks
    a direction, so `lib/layout.ts::alignmentLabels()` labels them
    Top/Bottom for a vertical stack and Left/Right for a horizontal one.
    Picking the default option sends `null`, not the literal default, so
    an untouched container stays byte-identical in the project file.
    `lib/layout.ts` mirrors the Python value lists (same
    duplicate-a-small-stable-constant convention as Units 1-2). UI is
    browser-only, as in Units 1-2.

    **Verification beyond the usual suites**:
    `tests/test_layout_alignment_qt.py` execs the generated `Ui_<Name>`
    under `QT_QPA_PLATFORM=offscreen`, shows the form so the real layout
    activates, and reads each child's real geometry back — the
    convention for codegen changes. It is explicit about what can be
    compared exactly: on the *cross* axis the generated code pins the
    child's size, so a root container's real x/width (or y/height)
    matches the engine pixel for pixel; on the *main* axis codegen never
    sets geometry for laid-out children, so Qt sizes them by size hint (a
    themed button is 25px tall, not the designed 30) and exact offsets
    legitimately differ — there the test asserts the meaningful claim
    ("flush to the margin", "equal gaps", "centered") for both the engine
    and real Qt. Nested checks allow 1px of slack for a themed `QFrame`'s
    1px QSS border, a pre-existing offset that also shows up with plain
    stretch. Geometry only, since the offscreen platform has no fonts.
    The Python suite went 468 → 521 and the frontend 186 → 200, all
    passing, `tsc -b` clean. On 2026-10-08 a live `uvicorn` process on an
    isolated `AppDatabase` also confirmed, over real HTTP: default
    stretch geometry, `space_between` flush to both margins with equal
    gaps, `end` flush to the bottom margin, a bad align/justify value
    and a non-container target both returning 400 without mutating
    anything, grid mode storing but ignoring the fields, `null` reverting
    to the default, one undo/redo step per change, and both fields
    persisting in the saved `project.pybeans.json`. (One assertion in
    that check — "align=center" — was weak, since the children were
    already stretched to full width and so nothing visibly moved; the
    centering itself is covered by the engine tests and the Qt parity
    test, not by that script.)

    **One pinned known gap, not introduced by this unit**: in a
    *horizontal* container the engine's default `stretch` fills the full
    container height, but real Qt only does that for widgets whose
    vertical size policy can grow; `QPushButton`'s is Fixed, so the
    generated app keeps its ~25px size-hint height and sits vertically
    centered. Vertical containers are unaffected (buttons expand
    horizontally). The parity test surfaced it, and it is recorded as an
    `expectedFailure` in `KnownGaps` — fixing it flips that test to an
    "unexpected success", which forces this note to be updated. Fixing it
    means emitting a size policy for default-stretch output, which
    changes existing apps' generated code, so it was left as a deliberate
    follow-up rather than folded in here.

    (Min/max width-height came next, as Unit 4 below.)

    **Unit 4 — per-widget min/max width-height (2026-10-08)**. Planned
    first (plan mode, then approved), because it touches the data model,
    the engine, codegen, the server and the canvas, and has a genuine
    design question: which of these can the *generated app* honor?
    Min/max can — Qt layouts and `setGeometry()` both respect
    `setMinimum*/setMaximum*` natively — so the generated code gets real
    limits. (Aspect ratio cannot: Qt has no widget-level aspect
    property, which is why it is a separate, editor-time-only Unit 5 and
    was deliberately not built here.)

    **Data model and the shared helper**: four optional `WidgetNode`
    fields, `None` = no limit, valid for any widget type (not just
    containers). `pybeans/design/size_limits.py` is the one definition of
    "this widget's limits" — `resolve_limits()` (sanitizing, for values
    already on disk), `validate_limits()` (strict, for new values from the
    API), `clamp_dimension()`/`clamp_size()`. Two deliberate asymmetries:
    values read from a file are *forgiven* (non-positive, NaN, bool or
    string degrade to "no limit"; a min > max pair resolves with the
    minimum winning, i.e. the max is raised to meet it) because the
    callers sit deep in resize/layout/codegen paths that must never crash
    on a hand-edited file, while values arriving from the API are
    *rejected*. `clamp_dimension()` returns an unconstrained value
    untouched (same object and type) so a widget without limits keeps
    byte-identical geometry. It must not import `model.py` at runtime,
    because `model.py` imports it for `resize_widget()` — the `WidgetNode`
    import is `TYPE_CHECKING`-only and every function is duck-typed.

    **Consumers**: `DesignDocument.resize_widget()` clamps after the
    existing 8px backstop floor, and the limits win over that floor (a max
    of 5 is honored, not silently ignored). `layout_engine.apply_layout()`
    clamps every visible child to its limits *before* measuring anything,
    so the main-axis content math, the grid cell size and the container's
    grow-to-fit all see the sizes the generated Qt layout will actually
    use; `stretch` growth is capped at the child's max (the child keeps
    the position stretch chose — the margin — which is where Qt puts a
    size-capped widget with no alignment flag) and the form-mode label
    column/stretched field widths are bounded too. Codegen's
    `_size_limit_statements()` emits `setMinimumWidth/Height` and
    `setMaximumWidth/Height` only for fields that are set, right after the
    widget's own properties — so it comes *before* Unit 3's per-child
    `setFixedWidth/Height` pin, which therefore wins for an
    explicitly-aligned child (such a child is fixed at its design size,
    which the model already keeps inside its limits).

    **Server**: one endpoint, `PATCH /widgets/{id}/size-limits`, body =
    all four nullable fields, a full replace (a missing key is `null`, not
    "leave unchanged"). This is a *deliberate deviation* from this
    codebase's one-field-per-setter convention (`set_locked`,
    `set_layout_*`): min <= max is a cross-field rule, so only a single
    atomic request can validate the pair before anything is mutated. A
    rejected request changes nothing (asserted by a test).
    `ProjectSession.set_size_limits()`: validate → store → re-clamp the
    widget's own current size → re-apply the *parent's* layout if the
    parent has a mode (this widget's size just changed, so its siblings'
    positions may need to move) → one undo snapshot. Unknown widget → 404.

    **Frontend**: `lib/sizeLimits.ts` mirrors the Python helper
    behaviorally (same sanitizing, same min-wins resolution) so the canvas
    stops a drag exactly where the server would clamp it; the server stays
    authoritative. `resizeBounds()` hands react-rnd
    `minWidth/minHeight/maxWidth/maxHeight` and never gives it a min
    greater than its max (a max below the 16px canvas floor wins, matching
    the server). `Canvas.tsx` re-clamps in `onResizeStop` *after* the grid
    snap — snapping 95 → 100 could otherwise exceed a max of 95 — and the
    limits are not Alt-bypassable (Alt bypasses snapping, not limits).
    `PropertyInspector.tsx` gains `SizeLimitFields`: four numeric inputs
    ("Min Width" etc., placeholder "none"), committed on blur, where blank
    commits `null`; each commit sends all four stored values with just the
    edited one changed. They stay editable while the widget is locked
    (locked means "prevents canvas drag/resize"; these are properties, not
    a gesture).

    **A latent bug this exposed**: the Inspector's Width/Height inputs are
    uncontrolled (`defaultValue`), so they kept displaying a stale number
    whenever the server changed the size underneath them. Nothing hit that
    before; setting a max re-clamps the selected widget's own size, so now
    it would show on the very first use. Fixed by keying those inputs by
    value. A regression test re-renders with a server-changed size, and
    was mutation-checked: removing the key makes it fail.

    **Verification**:
    - Python: `tests/test_size_limits.py` (helper, serialization, model
      clamp, engine), emission tests in `tests/test_python_generator.py`,
      server tests in `tests/test_server_api.py`, and
      `tests/test_size_limits_qt.py`, which execs generated code under real
      Qt (stretch stops growing at the max; min height/width applied; a
      free-placed `setGeometry` widget forced past its limits is clamped by
      real Qt in both directions) with a no-limit control. Mutation checks:
      with the engine's clamping disabled in memory 8 of 9 engine tests
      fail (the 9th is the "no limits => unchanged" guard), and with
      codegen emission disabled 5 of 6 Qt tests fail (the 6th is the
      control). The suite went 521 → 570. Frontend 200 → 216.
    - **Real browser — the first time any Phase 13 UI was seen in one.**
      Using the `browser-automation` skill (headless; a scratch server on
      an isolated temp `AppDatabase` serving the built `frontend/dist`):
      Units 1-3's Layout Mode/Spacing/Align/Distribute controls render
      with direction-aware labels and behave (a vertical space-between
      stack gave 155/258/361 with equal 73px gaps), and Unit 4 with *real
      mouse gestures*. Result: on the unconstrained control widget a NW-
      handle drag grew 336×30 → 380×50; on a `max_width=150` widget the
      same kind of drag left the width at exactly 150 while the height
      grew 30 → 70 and x did not slide; on a `min_height=50` widget a
      drag toward smaller left the height at exactly 50 while the width
      shrank 336 → 280. Setting a max through the Inspector re-clamped
      276 → 150 and the Width field followed (the stale-input fix, in a
      real browser). An invalid min > max returned 400, showed the
      server's message in the error banner and changed nothing. 0
      unexpected console errors (the one 400 was that deliberate
      rejection).
    - **How the first attempt went wrong, worth remembering**: the
      first drags used the SE handle, and the "control" drag did not move
      the control widget at all — it had grabbed the *container's* handle
      (the child's corner coincides with the container's) and widened the
      container by 60, which then made a later layout re-apply stretch a
      child to 336. A result like "it stayed at the max after a drag"
      would have been meaningless with a failed control. The fix was a
      self-checking design: a diagonal drag where only one axis is
      constrained, so the free axis moving proves the gesture worked in
      the same motion that shows the limit held. Also check
      `document.elementFromPoint()` at the handle before trusting a
      synthetic drag.
    - **Observed but not diagnosed (headless only)**: for small nested
      widgets the right/bottom resize handles were not hit-testable while
      the top/left ones were — the same for widgets with no limits, so it
      predates Unit 4. `.canvas-node { overflow: hidden }` clipping the
      half of each handle that sticks out is the suspect, unconfirmed. It
      is recorded in CLAUDE.md's Known gaps with the instruction to check
      on a real display first; the user reported drag-resize as smooth in
      Phase 9.

    **Still deferred for Phase 13**: aspect-ratio locking (planned as Unit
    5: a `lock_aspect_ratio` bool with the ratio taken from the widget's
    *current* w/h at each edit — matching desktop's Shift-drag lock — and
    editor-time only, documented as such), live/continuous canvas reflow,
    and desktop UI for the Unit 1-4 controls.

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
