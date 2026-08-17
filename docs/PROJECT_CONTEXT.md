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
| Code Generation | FR-017–019 | M-036–039 | ✅ Done (export/packaging split out to Phase 7) |
| AI Features | FR-013–016 | M-040–043 | ✅ Done |
| Preview | FR-020–021 | M-044–045 | ✅ Done |
| Database | FR-022–023 | M-046–047 | ✅ Done |
| Reliability (autosave/undo/crash recovery) | FR-004–005, FR-026 | M-048–050 | Autosave+recovery ✅, Undo/Redo ⬜ |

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
7. ⬜ Export/packaging (FR-024–025), Undo/Redo (FR-026).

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
