# PyBeans

**An AI-powered, low-code GUI builder for Python (PySide6).** Design a
desktop UI visually, generate real, readable `.py` source from it, wire
up a SQLite backend, ask an LLM to draft event handlers, and export a
packaged app — from either a native PySide6 IDE or a browser-based
React canvas talking to the same Python core.

This README documents the technical shape of what's built. For the
requirements PyBeans is built against, see [`docs/SRS.md`](docs/SRS.md);
for the full build history (design decisions, bugs found and fixed, and
why), see [`docs/PROJECT_CONTEXT.md`](docs/PROJECT_CONTEXT.md) and the
forward-looking [`docs/ROADMAP.md`](docs/ROADMAP.md).

## What it is

PyBeans is two editing surfaces sharing one framework-agnostic Python
core:

1. **A PySide6 desktop IDE** (`pybeans/ui/` + `main.py`) — the
   original, full-featured application: project management, a
   drag-and-drop design canvas, code generation, live preview, a
   database/CRUD module, an AI assistant, export/packaging, and
   undo/redo.
2. **A browser-based design canvas** (`pybeans/server/` + `frontend/`)
   — a second, additive editing surface for the same project files,
   running as a FastAPI backend + React/TypeScript frontend. It reuses
   the desktop app's own design model, project lifecycle, and layout
   engine rather than reimplementing them, and has since grown its own
   "professional tooling" feature set (infinite canvas/zoom/pan,
   multi-select, grouping, rulers, a sectioned property inspector,
   auto-layout) beyond what the desktop canvas has.

Both surfaces edit the same on-disk project format and produce the
same generated PySide6 output — the browser canvas is not a rewrite,
it's a second client for the same model.

## Architecture

The core design is a strict boundary between framework-agnostic model
code and the UI/runtime layers that consume it:

```
pybeans/design/     Pure Python model — zero PySide6 imports.
                     WidgetNode/DesignDocument tree, widget_registry.py
                     (25 widget types), alignment.py (grid snap +
                     alignment guides), layout_engine.py (h/v/grid/form
                     auto-arrange), theme.py (default visual theme, QSS
                     as data), undo_stack.py (linear snapshot history),
                     color_utils.py (contrast-aware text color).

pybeans/core/        Project lifecycle: create/open/save/autosave/
                     recover, atomic writes, app-level SQLite (recents/
                     settings/AI config), multi-page schema + migration.

pybeans/codegen/     Pure Python — DesignDocument -> real .py source
                     text. Never imports PySide6 itself; only emits
                     PySide6 import statements as strings.

pybeans/database/    Pure Python sqlite3 wrapper + schema validation
                     for a *generated project's* own database
                     (distinct from core/'s IDE metadata store).

pybeans/ai/          Pluggable AIProvider interface + registry
                     (Anthropic/OpenAI), a framework-agnostic task
                     layer (prompt builders + response parsers) on top.

pybeans/export/      Pure Python — copies generated source into a
                     destination folder and computes a PyInstaller
                     command line (never runs it directly).

pybeans/ui/          PySide6 layer: turns the model above into a real,
                     interactive desktop IDE (canvas, panels, dialogs,
                     theming, the AI worker thread, the landing page).

pybeans/server/      FastAPI layer: turns the SAME model above into a
                     JSON API for a browser client. No PySide6 import.

frontend/            Vite + React + TypeScript client for that API —
                     a second UI on the same design model.
```

Everything under `design/`, `codegen/`, `database/`, `ai/`, and
`export/` is plain Python with no GUI dependency, which is what makes
it: (a) unit-testable without a display, (b) shared identically by both
the desktop and browser editing surfaces, and (c) reusable if PyBeans
ever targets a GUI toolkit other than PySide6.

## Major features

### 1. Project management & persistence

Projects are plain folders (`project.pybeans.json` + `ui/`/`logic/`/
`resources/`/`database/`/`.pybeans/`), not an opaque format. Saves are
always atomic (write to a temp file, then `Path.replace()`), autosave
runs on a timer, and a crash-recovery path detects and offers to
restore an autosave newer than the last real save. `pybeans/core/
project.py` raises one exception subclass per user-facing failure mode
(project already exists, invalid path, corrupt file, etc.) rather than
a generic catch-all, so the UI can show a specific, correct error.

A separate app-level SQLite database (`pybeans/core/app_database.py`)
tracks recent projects, IDE settings, and AI provider configuration —
independent of any individual project's own data.

### 2. The design model (`pybeans/design/`)

`WidgetNode` is a plain dataclass tree node (type, geometry, properties,
children); `DesignDocument` is the tree plus the operations every
editing surface needs: add/remove/move/resize/duplicate/reparent, with
reparent rejecting self- and descendant-cycles, and `set_object_name`
enforcing unique names across the whole document.

`widget_registry.py` declares **25 widget types** (Label, Button, Line
Edit, Text Edit, Check Box, Radio Button, Combo Box, List Widget, Table
Widget, Frame, Group Box, Image Widget, Slider, Progress Bar, Dial,
Spin Box, Double Spin Box, Date/Time/DateTime Edit, Calendar, Tab
Widget, Splitter, Scroll Area — grown from the SRS's original 12-widget
MVP list), each with a declarative `WidgetTypeSpec`: its editable
property schema, available signals, and whether it's a container. This
registry is the single source of truth both the desktop canvas's
property inspector and the browser's `Toolbox`/`PropertyInspector`
render themselves from — neither UI hardcodes per-widget-type layout,
so a new widget type only has to be added once, in Python.

`alignment.py` and `layout_engine.py` are pure geometry: grid snapping,
edge/center alignment-guide detection, and four auto-arrange modes
(horizontal/vertical/grid/form) with resolvable per-container
spacing/margin overrides (`resolve_spacing()`/`resolve_margin()`,
falling back to module defaults) — used identically by desktop's
`apply_layout_to()` and the browser's `set_layout_mode()` endpoint.

### 3. Design canvas (desktop)

A `QGraphicsView`/`Scene` surface (`pybeans/ui/panels/design_canvas.py`)
where widgets are real `QWidget`s wrapped in `QGraphicsProxyWidget`
(`canvas_items.py`'s `DesignWidgetItem`, mouse-transparent inner widget
so drags hit the proxy) — meaning what you see on the canvas is the
actual widget rendering, not a mockup. Supports drag-drop placement
from a categorized toolbox, 8-handle resize, grid snap, alignment
guides, delete/duplicate/copy-paste, arrow-key nudge (batched into one
undo entry), and a per-container layout-mode selector. The Property
Inspector and Object Hierarchy panels are passive views driven entirely
by the same `DesignDocument`/registry data.

### 4. Code generation (`pybeans/codegen/`)

`python_generator.py` turns a `DesignDocument` into real, readable
PySide6 source — `generate_ui_module()` (a `setup_ui()` method mapping
every registry property to its real Qt setter call, verified against
the actual PySide6 API rather than assumed), `generate_logic_module()`
(a write-once file for hand-written event handlers, never
overwritten), and `generate_main_module()`. `service.py` orchestrates
this to disk: the UI module is atomically regenerated on every save;
`logic/` and `main.py` are written once and left alone, so hand edits
survive regeneration (FR-019).

Multi-page projects (see Feature 8) get their own codegen path:
`derive_page_class_name()` avoids a name collision every page's default
root name would otherwise cause, `generate_page_registry_module()`
emits an always-regenerated `PAGE_CLASSES`/`START_PAGE` registry, and
`generate_multipage_main_module()` emits a generic `QStackedWidget`-in-
`QMainWindow` host — used for *every* new project now, single-page or
not, so `main.py` never needs hand-editing again if a project later
grows a second page.

### 5. Live preview & run

Two deliberately different execution models: `pybeans/ui/preview.py`
instantiates the generated UI in-process with no disk I/O, for an
instant WYSIWYG check; `pybeans/ui/run_manager.py`'s `ApplicationRunner`
launches the real on-disk generated project as a genuine `QProcess`
subprocess, streaming stdout/stderr to the IDE's Output Console — the
actual "does the exported app run" check, not just an in-process
simulation.

### 6. Database / CRUD integration

`pybeans/database/manager.py` is a project-scoped `sqlite3` wrapper
(schema validation, table create/inspect) for databases a *generated
project* creates — distinct from the IDE's own metadata store.
`pybeans/codegen/crud_generator.py` mirrors the UI code generator to
emit a `data/<table>.py` module (write-once, since hand-written query
logic may build on it) with real CRUD functions per table, wired to a
`&Database` menu and dock in the desktop IDE.

### 7. AI assistant

A pluggable `AIProvider` interface + registry (`pybeans/ai/provider.py`,
Anthropic and OpenAI implementations) with SDKs imported lazily inside
`complete()` so installing PyBeans doesn't force every provider's SDK.
`assistant.py` is a framework-agnostic task layer — prompt builders and
response parsers for four features: Generate UI from a text
description, Generate Event Handlers, Explain Code, and Fix Errors —
calling through `AIManager.generate()` rather than any vendor SDK
directly. `logic_patcher.py` is a separate `ast`-based utility that
safely splices a generated method into an existing, possibly
hand-edited `.py` file without clobbering the rest of it. All network
calls run on one dedicated `QThread` (`ui/ai_worker.py`) shared by
every AI feature, so the GUI never blocks on a network round-trip.

### 8. Visual theming & multi-page support

A single, deliberately un-configurable default visual theme
(`pybeans/design/theme.py`, pure QSS-as-data) — flat, rounded,
Python-blue-accented — keyed by registry widget type and read from the
*same place* by both the live canvas/preview and the code generator, so
they can never visually diverge; explicit per-widget color overrides
from the Property Inspector still win via normal CSS cascade order.
Separately, the IDE chrome itself (`pybeans/ui/ide_theme.py` +
`canvas_theme.py`) has an independent light/dark mode, forcing Qt's
`"Fusion"` style so QSS color rules actually paint on Windows (the
native style silently ignores most of them).

Multi-page support (`pybeans/core/pages.py`) upgrades a project's
schema from a single `data["design"]` tree to `data["pages"]` +
`data["start_page_id"]`, migrated automatically and losslessly on open.
A `Pages` panel adds/deletes/renames pages and sets the start page; each
page gets its **own** undo stack (a shared one would let undo after a
page switch restore the wrong page), and a widget's "On Click, Go To:"
navigation target is wired through generated code via a guarded
`self._navigate(...)` call that's a safe no-op in Live Preview and real
navigation in the generated app.

### 9. Export & packaging, undo/redo

`pybeans/export/service.py` copies the generated project's runnable
files (`main.py`, `ui/`, `logic/`, `data/`, `database/`, `resources/`, a
fresh `requirements.txt`) into a destination folder, deliberately
excluding PyBeans' own authoring metadata, and separately computes (but
never itself runs) a PyInstaller command line for one-file/windowed
packaging — reusing `run_manager.py`'s subprocess runner so packaging
progress streams to the same Output Console as Run.

`pybeans/design/undo_stack.py` is a linear history of whole
`DesignDocument` snapshots (not per-operation commands), debounced
500ms so rapid edits coalesce into one undo entry, with a guard flag so
programmatic loads (undo/redo itself, opening a project) never get
recorded as new edits.

### 10. Browser-based design canvas (FastAPI + React)

`pybeans/server/` exposes the same `pybeans.design`/`pybeans.core`
modules the desktop app uses over a local-only (`127.0.0.1`, no auth)
JSON API. `session.py`'s `ProjectSession` is a non-UI counterpart to
`MainWindow`'s project/page/undo lifecycle — a parallel implementation
calling the same `ProjectManager`/`DesignDocument`/`UndoStack` code,
not a reimplementation of it. `routes/*.py` are thin per-resource
wrappers (projects, pages, widgets, assets, undo, filesystem browsing)
over that session. `create_app()` builds a fresh app + session per call
for test isolation, and mounts a built `frontend/dist/` last so static
files never shadow `/api/*` — meaning `python -m pybeans.server` alone
can serve the whole app with no Node.js needed at runtime.

`frontend/` is a Vite + React + TypeScript client. `api/client.ts` is
typed fetch wrappers 1:1 over the server routes; `lib/alignment.ts` is
a direct, behavior-identical port of `design/alignment.py` so the
browser canvas's snapping matches the desktop canvas exactly.
`Toolbox`/`PropertyInspector` render entirely off the same
`WidgetTypeSpec`/`PropertySpec` JSON the registry endpoint serves —
zero per-widget-type frontend code, same principle as the desktop side.
`Canvas.tsx` uses `react-rnd` for move/resize (a free-form
absolute-position surface, not a sortable list — ruled out
`@dnd-kit`/`react-dnd` as the wrong abstraction) and plain HTML5 drag
events for toolbox-to-canvas placement, with snapping applied at
drag/resize commit time rather than live during the drag.

### 11. Browser canvas power tools

Built on top of the base browser canvas: multi-select (shift-click) and
marquee/lasso select; copy/cut/paste/duplicate and delete; lock/hide
per widget; z-order (bring-forward/send-back) and group/ungroup —
implemented as pure client-side sibling-index math over the existing
reparent endpoint, so it needed zero new backend routes; an infinite,
zoomable/pannable canvas (`lib/viewport.ts`, cursor-anchored zoom,
Space+drag pan, bounded 10%–400%); rulers (`lib/ruler.ts`, "nice
number" tick math rendered as plain DOM, deliberately avoiding a
Canvas2D/SVG dependency); a live drag/resize measurement overlay; and
an Alt-drag fine-movement modifier that bypasses grid snap. Keyboard
nudge and other multi-widget edits are batched server-side
(`POST /api/widgets/nudge`) into one undo entry per key event, mirroring
the desktop canvas's own batching.

### 12. Component tree & property inspector overhaul

`ObjectHierarchy.tsx` gained breadcrumb navigation, drag-to-reparent
(hand-rolled HTML5 drag events, matching the toolbox's own convention),
and collapse/expand state. `PropertyInspector.tsx` was restructured
from a flat property list into collapsible sections (Layout/Appearance/
Typography/Behavior/Responsive) driven by a hand-classified property→
section map (`lib/propertySections.ts`); Layout also gained direct
numeric x/y/width/height fields — previously only canvas drag/resize
could edit geometry at all.

### 13. Auto-layout in the browser

Wires the previously desktop-only `layout_engine.py` into the browser
canvas for the first time: a `PATCH /widgets/{id}/layout-mode` endpoint
plus a "Layout Mode" selector (shown only for container widgets) apply
one of the four layout modes on demand (editor-time, not a live/
continuous reflow). Per-container spacing/margin overrides are editable
the same way, sharing `resolve_spacing()`/`resolve_margin()` with the
desktop code path — so this closed a real, pre-existing gap where
`apply_layout()` itself had no dedicated tests until this unit added
`tests/test_layout_engine.py`.

## Tech stack

| Layer | Stack |
|---|---|
| Desktop IDE | Python 3.12+, PySide6 ≥ 6.7 |
| Browser backend | FastAPI ≥ 0.115, Uvicorn ≥ 0.30 |
| Browser frontend | React 19, TypeScript ~5.7, Vite 5, react-rnd |
| Persistence | Plain JSON project files + SQLite (`sqlite3`, `keyring` for AI API keys) |
| AI providers | Anthropic / OpenAI SDKs (optional, installed and imported lazily) |
| Packaging | PyInstaller (optional, invoked as a subprocess) |
| Testing | stdlib `unittest` (Python), Vitest + React Testing Library (frontend) |

## Repository layout

```
pybeans/            Python package (design/core/codegen/database/ai/export/ui/server)
frontend/            Vite + React + TypeScript browser client (sibling to pybeans/, not packaged with it)
docs/                SRS.md (requirements), PROJECT_CONTEXT.md (build history), ROADMAP.md (Phase 10+ plan)
tests/               unittest test suite for the Python package
main.py              Desktop app entry point
CLAUDE.md            Terse architecture map + up-to-date phase status (the project's own source of truth)
```

## Getting started

### Desktop IDE

```bash
pip install -r requirements.txt
python main.py
```

Optional extras: `pip install anthropic` / `pip install openai` for AI
features, `pip install pyinstaller` for Export ▸ Package Application.

### Browser design canvas

```bash
# one-time frontend build, served by the same Python process:
cd frontend && npm install && npm run build && cd ..
python -m pybeans.server        # binds 127.0.0.1, serves API + built frontend

# or, for live frontend development against the backend:
python -m pybeans.server        # terminal 1
cd frontend && npm run dev      # terminal 2, proxied to the backend
```

The browser canvas shares the desktop app's own project files and
recent-projects list (`pybeans.db`) — a project can be opened from
either surface interchangeably.

## Testing

```bash
python -m unittest discover tests     # Python: design/core/codegen/database/ai/export/server + Qt-layer tests
cd frontend && npm test                # TypeScript: Vitest + React Testing Library
```

Qt-layer tests run headlessly via `QT_QPA_PLATFORM=offscreen` where
possible; some visual/native-style behavior genuinely can't be verified
without a real window (see `CLAUDE.md`'s "Testing" and "Known gaps"
sections for the specific, documented exceptions). As of the last
recorded checkpoint in `CLAUDE.md`, the suite stands at roughly 468
Python tests and 186 frontend tests, growing with each phase.

## Known limitations

- Alignment guides and the browser canvas's measurement overlay only
  work correctly between top-level widgets, not ones nested inside a
  container.
- Undo/redo covers the design tree only — not project-level actions
  like Save As, asset management, or database schema changes — and
  does not persist across closing and reopening a project.
- The browser canvas's auto-layout, code generation/Run/Export, and AI
  Assistant are not yet wired up (browser editing currently covers
  design + layout, not the full desktop feature set) — see
  `docs/ROADMAP.md` for the planned order.
- See `CLAUDE.md`'s "Known gaps / likely bug locations" section for the
  full, current list, including a couple of documented Qt-theming edge
  cases that can only be confirmed on a real window.

## Further reading

- [`docs/SRS.md`](docs/SRS.md) — the original functional/non-functional
  requirements spec PyBeans is built against.
- [`docs/PROJECT_CONTEXT.md`](docs/PROJECT_CONTEXT.md) — a detailed,
  phase-by-phase build narrative: real bugs found, how they were
  diagnosed, and the reasoning behind non-obvious design decisions.
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — the phased plan for scaling the
  browser canvas toward a professional-grade tool (Phase 10 onward).
- [`CLAUDE.md`](CLAUDE.md) — the terse, actively-maintained architecture
  map and current status; the single best starting point for picking
  this project back up.
