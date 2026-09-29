# PyBeans

**An AI-powered, low-code GUI builder for Python.** Design a desktop
UI visually, generate real, readable PySide6 source from it, wire up a
SQLite backend, ask an LLM to draft event handlers, and export a
packaged application — from either a native desktop IDE or a
browser-based canvas, both driving the *same* underlying project.

> **New here?** Jump to [§9 — Try It Yourself](#9-try-it-yourself) to
> run PyBeans in under five minutes, or [§10 — Worked Example: a real
> calculator app](#10-worked-example-customcalculator-desktop) to see
> exactly what it produces.

---

## Table of contents

1. [What this project is doing that hasn't been done before](#1-what-this-project-is-doing-that-hasnt-been-done-before)
2. [Project snapshot](#2-project-snapshot)
3. [Architecture](#3-architecture)
4. [Module reference](#4-module-reference)
5. [How data actually flows](#5-how-data-actually-flows)
6. [Feature matrix — desktop vs. browser](#6-feature-matrix--desktop-vs-browser)
7. [Requirements traceability (SRS → code)](#7-requirements-traceability-srs--code)
8. [The 12 widget-builder subsystems, and where PyBeans stands on each](#8-the-12-widget-builder-subsystems-and-where-pybeans-stands-on-each)
9. [Try it yourself](#9-try-it-yourself)
10. [Worked example: CustomCalculator (desktop)](#10-worked-example-customcalculator-desktop)
11. [Testing & verification](#11-testing--verification)
12. [Roadmap — phases 10 through 21](#12-roadmap--phases-10-through-21)
13. [Known limitations](#13-known-limitations)
14. [Repository layout](#14-repository-layout)
15. [Tech stack](#15-tech-stack)
16. [Further reading](#16-further-reading)

---

## 1. What this project is doing that hasn't been done before

Most tools in this space pick one lane. PyBeans is built around four
decisions that, together, are the actual novelty:

**1. One design model, two independent editors.** The visual editor
(`pybeans/design/`) has zero PySide6 imports and zero FastAPI/React
imports — it's a plain-Python tree (`WidgetNode`/`DesignDocument`) plus
pure geometry math. The desktop IDE (PySide6) and the browser canvas
(FastAPI + React) are both just *clients* of that same model, editing
the same on-disk project file. This is close to the "Design →
Application IR" architecture professional tools aspire to (see item
#30 of the feature list in [§12](#12-roadmap--phases-10-through-21)) —
PyBeans already has the framework-agnostic intermediate layer in
place, not as a diagram, as running code with a real second consumer.
A widget snapping to a grid in the browser and a widget snapping to a
grid on the desktop canvas run the *literal same alignment math*
(`frontend/src/lib/alignment.ts` is a line-for-line behavioral port of
`pybeans/design/alignment.py`).

**2. You own the output, not a runtime.** PyBeans doesn't ship an
interpreter or a proprietary component runtime you have to deploy
alongside your app. `pybeans/codegen/python_generator.py` emits plain,
readable, PEP-8 `.py` files that import only PySide6 — open
`ui/ui_main_page.py` in any editor and it's a normal Qt widget class
a Python developer would recognize immediately. Delete PyBeans from
your machine entirely and the generated app still runs.

**3. Hand-written code and generated code are structurally
separated, not just "regeneratable."** `ui/*.py` is regenerated on
every code-gen pass and is never meant to be hand-edited.
`logic/*.py` is written **once** and never touched again by the
generator — your event-handler code, business logic, and even
AI-generated methods spliced in later via `pybeans/ai/logic_patcher.py`
(an `ast`-based splicer, not a regex or string patch) survive every
future regeneration. This is a real, enforced boundary, not a
convention you have to remember.

**4. A shared visual theme that can't drift between the canvas and
the generated app.** `pybeans/design/theme.py` is QSS-as-data, keyed
by widget type, read by *both* the live canvas/preview renderer and
the code generator from the same source. What you see while designing
is provably what the generated app looks like — including a
contrast-aware text-color fix (`color_utils.py`) that fixes an entire
class of "invisible text on a dark background" bugs system-wide, from
one place, rather than per-widget.

On top of that shared core, the browser canvas has grown its own
professional-tool feature set — infinite canvas with cursor-anchored
zoom, marquee multi-select, rulers, a sectioned property inspector —
built and verified in the open, with every real bug found along the
way documented rather than hidden (see [`docs/PROJECT_CONTEXT.md`](docs/PROJECT_CONTEXT.md)).

---

## 2. Project snapshot

| | |
|---|---|
| **Editing surfaces** | PySide6 desktop IDE **and** a FastAPI + React browser canvas, sharing one project format |
| **Widget types** | 25, each declared once in a registry both UIs render themselves from |
| **Functional requirements built** | FR-001 through FR-026 of the [SRS](docs/SRS.md) (all seven original MVP phases + Phase 8 theming/multi-page) |
| **Phases complete beyond MVP** | Phase 8 (theming + multi-page), Phase 9 (browser canvas), Phase 10 (canvas power tools), Phase 11 (component tree), Phase 12 (property inspector), Phase 13 Units 1–2 (auto-layout) |
| **Automated tests** | **468** Python (`unittest`) + **186** TypeScript (Vitest/RTL) — counted directly from the test suite, not estimated |
| **Test files** | 42 Python test modules, 16 frontend test modules |
| **Generated code dependency** | Only PySide6 — no PyBeans runtime required to run a generated app |

---

## 3. Architecture

The whole system is built around one hard boundary: **model code that
knows nothing about a GUI framework**, versus **two separate UI layers
that render that model**.

```mermaid
flowchart TB
    subgraph CORE["Framework-agnostic core — zero PySide6/FastAPI/React imports"]
        DESIGN["pybeans/design/\nWidgetNode + DesignDocument\nwidget_registry (25 types)\nalignment · layout_engine\ntheme · undo_stack · color_utils"]
        COREPKG["pybeans/core/\nProjectManager · AppDatabase\npages.py (multi-page schema)"]
        CODEGEN["pybeans/codegen/\npython_generator · crud_generator\nservice.py (filesystem orchestration)"]
        DBPKG["pybeans/database/\nDatabaseManager · schema models"]
        AIPKG["pybeans/ai/\nAIProvider registry · assistant\nlogic_patcher (ast-based)"]
        EXPORTPKG["pybeans/export/\nservice.py (copy + PyInstaller cmd)"]
    end

    subgraph DESKTOP["Desktop surface — pybeans/ui/ (PySide6)"]
        MW["main_window.py"]
        CANVAS["panels/design_canvas.py\n(QGraphicsView + QGraphicsProxyWidget)"]
        PANELS["property_inspector · object_hierarchy\nwidget_toolbox · pages_panel\nai_assistant_panel · database_panel"]
    end

    subgraph BROWSERSRV["Browser backend — pybeans/server/ (FastAPI)"]
        SESSION["session.py\nProjectSession"]
        ROUTES["routes/\nprojects · pages · widgets\nundo · assets · filesystem"]
    end

    subgraph BROWSERFE["Browser frontend — frontend/src (React + TS)"]
        RCANVAS["Canvas.tsx (react-rnd)"]
        RPANELS["Toolbox · PropertyInspector\nObjectHierarchy"]
    end

    DESIGN --> MW
    COREPKG --> MW
    CODEGEN --> MW
    DBPKG --> MW
    AIPKG --> MW
    EXPORTPKG --> MW
    MW --> CANVAS --> PANELS

    DESIGN --> SESSION
    COREPKG --> SESSION
    SESSION --> ROUTES
    ROUTES <-->|JSON over HTTP, 127.0.0.1| RCANVAS
    RCANVAS --> RPANELS

    MW --> OUT["Generated PySide6 project\nui/*.py (regenerated) + logic/*.py (write-once) + main.py"]
    CANVAS -.saved to.-> PROJFILE[("project.pybeans.json")]
    SESSION -.saved to.-> PROJFILE
```

**Why this matters technically:** everything under `design/`,
`codegen/`, `database/`, `ai/`, and `export/` is unit-testable with no
display, no browser, and no network — and it's identical code whether
you're editing from the desktop app or the browser. The desktop UI
layer and the browser layer are the only two places PySide6-shaped or
HTTP-shaped concerns are allowed to exist.

---

## 4. Module reference

### `pybeans/design/` — the design model (pure Python)

| File | Responsibility |
|---|---|
| `model.py` | `WidgetNode` (tree node: type, geometry, properties, children, `locked`) and `DesignDocument` — add/remove/move/resize/duplicate/reparent/group/ungroup, unique object-name enforcement, cycle-safe reparenting, full JSON round-trip |
| `widget_registry.py` | Declares all 25 `WidgetTypeSpec` entries (property schema + signals + container flag) — the single source both UIs render their toolbox/inspector from |
| `alignment.py` | Grid snapping + edge/center alignment-guide detection (pure geometry) |
| `layout_engine.py` | Horizontal/vertical/grid/form auto-arrange, `resolve_spacing()`/`resolve_margin()` per-container overrides |
| `theme.py` | The default visual theme as QSS-as-data, keyed by widget type |
| `color_utils.py` | WCAG-luminance contrast picker (`readable_text_color()`) |
| `undo_stack.py` | Linear snapshot-based undo/redo history |

### `pybeans/core/` — project lifecycle

| File | Responsibility |
|---|---|
| `project.py` | Create/open/save/save-as/autosave/crash-recovery, atomic writes, one exception subclass per failure mode |
| `app_database.py` | App-level SQLite: recent projects, IDE settings, AI provider config |
| `pages.py` | Multi-page schema (`data["pages"]`/`data["start_page_id"]`) + `migrate_project_data()` (v1→v2 upgrade) |
| `settings.py` | `AppSettings` (theme, grid color, editor preferences) |

### `pybeans/codegen/` — DesignDocument → real `.py` source

| File | Responsibility |
|---|---|
| `python_generator.py` | `generate_ui_module()`/`generate_logic_module()`/`generate_main_module()`, plus multi-page variants (`derive_page_class_name()`, `generate_page_registry_module()`, `generate_multipage_main_module()`) — never imports PySide6 itself, only emits it as text |
| `crud_generator.py` | Mirrors `python_generator.py` to emit `data/<table>.py` CRUD functions for a database table |
| `service.py` | Filesystem orchestration: which files get overwritten every pass vs. written once |

### `pybeans/database/` — a *generated project's* own SQLite

| File | Responsibility |
|---|---|
| `manager.py` | `DatabaseManager`, project-scoped `sqlite3` wrapper |
| `models.py` | `ColumnSchema`/`TableSchema` + identifier/schema validation |

### `pybeans/ai/` — pluggable AI assistant

| File | Responsibility |
|---|---|
| `provider.py` | `AIProvider` interface + registry; SDKs imported lazily inside `complete()` |
| `providers/anthropic_provider.py`, `providers/openai_provider.py` | Concrete provider implementations |
| `assistant.py` | Prompt builders + response parsers for Generate UI, Generate Event Handler, Explain Code, Fix Errors |
| `logic_patcher.py` | `ast`-based safe method-splicing into an existing, possibly hand-edited `.py` file |

### `pybeans/export/` — packaging

| File | Responsibility |
|---|---|
| `service.py` | `export_project()` (copies runnable output only) + `build_packaging_command()` (computes, never runs, a PyInstaller command line) |

### `pybeans/ui/` — the PySide6 desktop IDE

| File / dir | Responsibility |
|---|---|
| `main_window.py` | Wires every panel together; owns every `action_*` menu handler |
| `widget_factory.py` | Registry `type_id` → real `QWidget` instance |
| `canvas_items.py` | `DesignWidgetItem` — a `QGraphicsProxyWidget` wrapping a real widget, with 8-handle resize |
| `panels/design_canvas.py` | The `QGraphicsView`/`Scene` surface: drag-drop, zoom, pan (Space+drag), rubber-band multi-select, alignment guides, layout-mode selector |
| `panels/widget_toolbox.py`, `panels/object_hierarchy.py`, `panels/property_inspector.py`, `panels/pages_panel.py`, `panels/database_panel.py`, `panels/ai_assistant_panel.py` | Passive-view dockable panels, each driven entirely by the model/registry |
| `preview.py` / `run_manager.py` | Two execution models: in-process instant preview vs. real `QProcess` subprocess run |
| `ai_worker.py` | The one `QThread` every AI feature's network call runs on |
| `ide_theme.py` / `canvas_theme.py` | Light/dark IDE chrome (forces Qt's `Fusion` style so QSS actually paints on Windows) |
| `welcome_screen.py`, `hover_glow.py`, `app_icon.py` | The landing page and its animated branding |

### `pybeans/server/` — the browser backend (FastAPI)

| File | Responsibility |
|---|---|
| `app.py` | `create_app()` — fresh app + session per call (test isolation), mounts built `frontend/dist/` last so it never shadows `/api/*` |
| `session.py` | `ProjectSession` — the non-UI counterpart to `MainWindow`'s project/page/undo lifecycle, calling the *same* `ProjectManager`/`DesignDocument`/`UndoStack` |
| `routes/projects.py`, `routes/assets.py` | Project create/open/save/close, recents, default location, asset upload |
| `routes/pages.py` | List/add/delete/rename/switch/set-start-page |
| `routes/widgets.py` | The full widget CRUD + mutation surface (see endpoint table below) |
| `routes/undo.py` | Undo/redo |
| `routes/filesystem.py` | Server-backed directory browsing (the browser can't hand a native OS path to a separate process) |

### `frontend/src/` — the browser client (React + TypeScript)

| File | Responsibility |
|---|---|
| `api/client.ts` / `api/types.ts` | Typed fetch wrappers 1:1 over every server route |
| `components/Canvas.tsx` | The design surface: `react-rnd` drag/resize, infinite canvas, zoom/pan, marquee select, rulers, measurement overlay |
| `components/Toolbox.tsx`, `components/PropertyInspector.tsx`, `components/ObjectHierarchy.tsx` | Registry-driven toolbox, sectioned property inspector, breadcrumb + drag-to-reparent hierarchy |
| `components/DirectoryPicker.tsx`, `components/ThemeToggle.tsx` | Server-backed folder browser; light/dark UI toggle |
| `lib/alignment.ts` | Behavior-identical port of `design/alignment.py` |
| `lib/viewport.ts`, `lib/ruler.ts`, `lib/measurement.ts`, `lib/geometry.ts`, `lib/tree.ts`, `lib/propertySections.ts`, `lib/dnd.ts` | Pure logic: zoom/pan math, ruler tick math, measurement labels, rect intersection, tree traversal, property→section mapping, drag MIME types |
| `state/SelectionContext.tsx`, `state/useCanvasViewport.ts`, `state/useTheme.ts` | Selection set, zoom/pan state, theme persistence |

---

## 5. How data actually flows

### 5.1 Editing on the desktop canvas

```mermaid
sequenceDiagram
    participant U as User
    participant Canvas as DesignCanvasPanel (Qt)
    participant Doc as DesignDocument
    participant Undo as UndoStack
    participant Insp as PropertyInspector

    U->>Canvas: drag a widget from the Toolbox onto the form
    Canvas->>Doc: add_widget(type_id, x, y, parent_id)
    Doc-->>Canvas: new WidgetNode (unique object_name assigned)
    U->>Canvas: drag/resize the widget
    Canvas->>Doc: move_widget() / resize_widget()
    Canvas->>Insp: geometry_committed signal
    Canvas->>Undo: schedule debounced snapshot (500ms)
    Undo->>Doc: document.to_dict() pushed to history
```

### 5.2 Generating real source code (desktop only, today)

```mermaid
sequenceDiagram
    participant U as User
    participant MW as MainWindow
    participant Svc as codegen/service.py
    participant Gen as python_generator.py
    participant FS as Project folder on disk

    U->>MW: Code → Generate Code (Ctrl+G)
    MW->>Svc: generate_multipage_project_source(project)
    loop every page
        Svc->>Gen: generate_ui_module(document)
        Gen-->>Svc: setup_ui() source text
        Svc->>FS: overwrite ui/ui_<page>.py (atomic write)
        alt logic/<page>.py does not exist yet
            Svc->>Gen: generate_logic_module(document)
            Svc->>FS: write logic/<page>.py (once, never again)
        end
    end
    Svc->>Gen: generate_page_registry_module()
    Svc->>FS: overwrite ui/page_registry.py
    alt main.py does not exist yet
        Svc->>FS: write main.py (once)
    end
    FS-->>U: a runnable, plain PySide6 project
```

### 5.3 Editing on the browser canvas

```mermaid
sequenceDiagram
    participant U as User (browser)
    participant FE as Canvas.tsx
    participant API as api/client.ts
    participant Rt as FastAPI route
    participant Sess as ProjectSession
    participant Doc as DesignDocument

    U->>FE: drag a widget from Toolbox onto canvas
    FE->>API: createWidget(type_id, x, y)
    API->>Rt: POST /api/widgets
    Rt->>Sess: session.add_widget(...)
    Sess->>Doc: add_widget(...)  — the SAME class the desktop app uses
    Doc-->>Sess: WidgetNode
    Sess-->>Rt: document.to_dict()
    Rt-->>API: 200 JSON
    API-->>FE: updated document
    FE-->>U: Canvas + ObjectHierarchy re-render
```

### 5.4 The AI assistant drafting an event handler (desktop only, today)

```mermaid
sequenceDiagram
    participant U as User
    participant Panel as AIAssistantPanel
    participant Worker as AIWorker (QThread)
    participant Mgr as AIManager
    participant Prov as AIProvider (Anthropic / OpenAI)
    participant Patch as logic_patcher.py

    U->>Panel: "Generate Event Handler" for a button's clicked signal
    Panel->>Worker: run task on a background thread
    Worker->>Mgr: generate(prompt)
    Mgr->>Prov: complete(prompt)  — SDK imported lazily
    Prov-->>Mgr: completion text
    Mgr-->>Worker: parsed handler code
    Worker-->>Panel: succeeded signal, delivered back on the GUI thread
    Panel->>Patch: splice method into logic/<page>.py (ast-based)
    Patch-->>U: file updated; every other hand-written line untouched
```

---

## 6. Feature matrix — desktop vs. browser

Both surfaces edit the same project files and share the same recent-
projects list (`pybeans.db`) — a project started in one opens
correctly in the other. What differs is which *tools* are wired up on
each surface today.

| Capability | Desktop (PySide6) | Browser (FastAPI + React) |
|---|:---:|:---:|
| Project create/open/save/autosave/recover | ✅ | ✅ |
| Design canvas — drag/drop, resize, grid snap | ✅ | ✅ |
| Widget palette | 25 types | 25 types (same registry) |
| Multi-select | Rubber-band drag (additive only — can't toggle a single item out of a selection) | Shift-click **and** marquee/lasso, per-item toggle (`Set`-based) |
| Zoom / pan | ✅ (unbounded zoom, Space+drag pan) | ✅ — bounded 10–400%, cursor-anchored, **Fit-to-screen** (no desktop equivalent) |
| Rulers + live measurement overlay | ❌ | ✅ |
| Alt-drag fine movement (bypass snap) | ❌ | ✅ |
| Lock widgets | ❌ (field doesn't exist on desktop) | ✅ |
| Hide/show widgets | ✅ (via Property Inspector's Visible field) | ✅ (icon toggle on each hierarchy row) |
| Z-order (bring forward/send back) | ✅ but **session-only** — lost on reopen | ✅ and **persists** through save/reload |
| Group / ungroup | Model supports it, but **not wired to any desktop UI action** | ✅ (Ctrl+G / Ctrl+Shift+G) |
| Copy/cut/paste/duplicate/delete | ✅ | ✅ |
| Object hierarchy | Tree view, always fully expanded, Qt-native drag-to-reparent | Breadcrumbs + collapse/expand + hand-rolled drag-to-reparent |
| Property inspector | Flat per-widget-type form | Sectioned (Layout/Appearance/Typography/Behavior/Responsive*), collapsible |
| Auto-layout (h/v/grid/form + spacing/margin) | ✅ | ✅ (Phase 13 Units 1–2) |
| Multi-page projects | ✅ full Pages panel: add/delete/rename/reorder/set start page, per-page undo | Page tab bar: add + switch only (rename/delete/set-start exist as API routes, not yet wired to UI) |
| Image widget (`QLabel_Image`) | Placeholder only (`"[Image]"` — a known, deliberately deferred gap) | ✅ real upload + render |
| **Code generation → real `.py` files** | ✅ | ❌ not yet wired (framework-agnostic core supports it; no browser route calls it yet) |
| **Live Preview / Run Application** | ✅ | ❌ |
| **Database / CRUD module** | ✅ | ❌ |
| **AI Assistant** (Generate UI, Generate Handler, Explain, Fix Errors) | ✅ | ❌ |
| **Export / Package Application** | ✅ | ❌ |
| Undo/redo | ✅ per-page stack | ✅ |
| Dark/light theme (of the *tool itself*, not generated apps) | ✅ (`ide_theme.py`) | ✅ (`useTheme.ts`, independent implementation, same token-based approach) |

\* *Responsive is an honest, disabled placeholder on the browser side — no breakpoint model exists yet (Phase 15).*

**Reading this table the right way**: the browser canvas is not
behind the desktop app — it's ahead of it on raw *canvas editing*
ergonomics (multi-select, zoom bounds, rulers, persistent z-order,
group/ungroup) precisely because those were rebuilt from scratch with
the lessons of the desktop version already known. It's behind on the
*production pipeline* — turning a design into a runnable, packaged
Python app — because that pipeline hasn't been wired to the browser
yet; see [§12](#12-roadmap--phases-10-through-21) for that plan.

---

## 7. Requirements traceability (SRS → code)

PyBeans is built against a written [Software Requirements
Specification](docs/SRS.md) (FR-001–028, NFR-001–029). Every
requirement-driven module/method in the codebase carries a docstring
citing the FR/M/UC ID it implements — traceability is checkable by
reading the code, not just this table.

| SRS module | Requirements | Primary implementation |
|---|---|---|
| Project Management | FR-001–006 | `pybeans/core/project.py`, `app_database.py` |
| Visual GUI Designer | FR-007–012 | `pybeans/design/model.py`, `alignment.py`, `layout_engine.py`; `pybeans/ui/panels/design_canvas.py`, `property_inspector.py`, `object_hierarchy.py` |
| AI Assistant | FR-013–016 | `pybeans/ai/assistant.py`, `logic_patcher.py`; `pybeans/ui/ai_worker.py`, `panels/ai_assistant_panel.py` |
| Code Generation Engine | FR-017–019 | `pybeans/codegen/python_generator.py`, `service.py` |
| Live Preview Module | FR-020–021 | `pybeans/ui/preview.py`, `run_manager.py` |
| Database Integration | FR-022–023 | `pybeans/database/`, `pybeans/codegen/crud_generator.py` |
| Export and Deployment | FR-024–025 | `pybeans/export/service.py` |
| System Services (Undo/Redo, Settings) | FR-026–027 | `pybeans/design/undo_stack.py`, `pybeans/core/settings.py` |

Every M-series MVP acceptance requirement (M-001–050) has a built,
tested code path — see the requirement map in
[`docs/PROJECT_CONTEXT.md`](docs/PROJECT_CONTEXT.md). Two post-MVP
scope extensions (visual theming + multi-page support, and the entire
browser canvas) are documented separately in that same file and in
[`docs/ROADMAP.md`](docs/ROADMAP.md), since they postdate the original
SRS.

---

## 8. The 12 widget-builder subsystems, and where PyBeans stands on each

On 2026-09-04, after the first browser canvas checkpoint, a
professional Figma/Webflow-caliber feature catalogue (30 categories)
was used to set PyBeans' own roadmap, narrowed to a **12-system MVP
priority order** (the full text is preserved verbatim at the bottom of
[`docs/ROADMAP.md`](docs/ROADMAP.md)). That list is the actual task
list this project is being built against — here's the current status
against each of the 12:

| # | System | Status |
|---|---|---|
| 1 | **Canvas & layout system** — infinite canvas, zoom/pan, multi-select, marquee, copy/paste, lock/hide, z-order, group/ungroup, guides, rulers | ✅ **Done** (Phase 10) |
| 2 | **Component tree / hierarchy panel** — breadcrumbs, drag-to-reparent, collapse/expand | ✅ **Done** (Phase 11) |
| 3 | **Property inspector** — sectioned (Layout/Appearance/Typography/Behavior/Responsive) | ✅ **Done** (Phase 12) |
| 4 | **Auto-layout engine** — flexbox/grid/stack container modes, padding/margin/gap | 🟡 **In progress** (Phase 13 Units 1–2 done: layout modes + per-container spacing/margin; alignment/justification/min-max/aspect-ratio still open) |
| 5 | **Reusable components** — master + instances, variants, slots | ⬜ Planned (Phase 14) |
| 6 | **Responsive design** — breakpoints, per-breakpoint overrides | ⬜ Planned (Phase 15) — placeholder already visible, disabled, in the Property Inspector |
| 7 | **Interactions** — visual event→condition→action flow editor | ⬜ Planned (Phase 16) |
| 8 | **State management & data binding** | ⬜ Planned (Phase 17) |
| 9 | **AI generation & conversational editing** on the *browser* canvas | ⬜ Planned (Phase 18) — note the desktop app already has AI-assisted UI/handler generation (FR-013–016); this phase is about bringing an equivalent, and a bulk conversational-edit capability, to the browser |
| 10 | **Live preview** (browser) | ⬜ Planned (Phase 19) |
| 11 | **Code generation** (browser) | ⬜ Planned (Phase 20) — targets a second, React/HTML-shaped codegen backend behind the same `WidgetNode` tree |
| 12 | **Project export** (browser) | ⬜ Planned (Phase 21) |

The remaining ~18 categories from the full 30-category wishlist
(desktop-native components, a design-token system for *generated*
apps, a visual state editor, animation/timeline tooling, in-app
debugging tools, version control, real-time collaboration, an asset
manager, accessibility tooling, a template gallery, a visual API
client, a forms system, and more) are captured as an explicitly
**unscheduled backlog** in `docs/ROADMAP.md` — real candidates, not
forgotten, just not yet turned into a phase.

---

## 9. Try it yourself

### 9.1 Prerequisites

- Python 3.12+
- Node.js 18+ (only if you want the browser canvas)
- Optional: an Anthropic or OpenAI API key (for the AI Assistant),
  PyInstaller (for Package Application)

### 9.2 Desktop IDE

```bash
git clone https://github.com/shashanksenpai/PyBeans-Trial.git
cd PyBeans-Trial
pip install -r requirements.txt
python main.py
```

You'll land on the welcome screen. From there:

1. **New Project…** (`Ctrl+N`) — fill in *Project name*, *Location*
   (Browse… for a folder picker), optionally *Author*/*Description*
   (*Target framework* is locked to PySide6 — the only target v1
   supports). Click **Create**.
2. **Drag a widget** from the Widget Toolbox dock onto the canvas —
   try a Label, a Button, a Line Edit. Widgets snap to the grid as you
   drop and drag them.
3. **Select a widget** and use the Property Inspector to change its
   object name, geometry, text, colors, and (for containers) a
   Layout Mode.
4. **Code ▸ Generate Code** (`Ctrl+G`) — writes `ui/ui_<page>.py`
   (always regenerated) and `logic/<page>.py` (written once) into your
   project folder. Open them in any editor.
5. **Run ▸ Live Preview** (`Ctrl+R`) — an instant, in-process render of
   the current design, no files touched.
6. **Run ▸ Run Application** (`F5`) — launches the real generated
   project as a subprocess, output streamed to the Output Console.
   **`Shift+F5`** stops it.
7. **Database ▸ New Database…** / **New Table…** / **Generate CRUD** —
   adds a project-scoped SQLite database and generates
   `data/<table>.py` CRUD functions.
8. **The AI Assistant dock** (configure a provider first via **File ▸
   Settings…**) — Generate UI from a text prompt, Generate an Event
   Handler for a selected widget's signal, Explain Code, or get help
   fixing an error.
9. **Export ▸ Export Project…** / **Package Application** — copies the
   runnable output to a folder, or invokes PyInstaller for a
   standalone executable.

### 9.3 Browser canvas

```bash
# one-time frontend build, then a single process serves everything:
cd frontend
npm install
npm run build
cd ..
python -m pybeans.server        # binds 127.0.0.1:8000 by default
```

Open the printed local URL in a browser. You'll see the same kind of
landing gate as the desktop app (Recent Projects / New Project / Open
Project — via a server-backed folder picker, since a browser tab can't
hand a real OS path to a separate backend process). From there:

1. Create or open a project — it shows up as a recent project in the
   **desktop app too**, since both share `pybeans.db`.
2. Drag widgets from the Toolbox onto the canvas.
3. **Shift-click** to add to a selection, or **drag a marquee** over
   empty canvas space to select several widgets at once.
4. **Ctrl/Cmd + `=`/`-`/`0`** to zoom, **Space + drag** or trackpad
   scroll to pan, the **Zoom Controls** toolbar for buttons including
   **Fit**.
5. Select a container and set a **Layout Mode** (Layout section of the
   Property Inspector) plus optional Spacing/Margin overrides.
6. **Ctrl/Cmd+G** to group a multi-selection, **Ctrl/Cmd+Shift+G** to
   ungroup, **`]`**/**`[`** to bring forward/send backward.
7. Drag rows directly in the **Object Hierarchy** panel to reparent a
   widget; click a breadcrumb segment to jump to any ancestor.

For live frontend development instead of the built-static path, run
`python -m pybeans.server` in one terminal and `npm run dev` (from
`frontend/`) in another — Vite proxies API calls to the backend.

### 9.4 Optional developer setup

```bash
pip install anthropic          # or: pip install openai — for the AI Assistant
pip install pyinstaller        # for Export ▸ Package Application
```

---

## 10. Worked example: CustomCalculator (desktop)

To validate the code generator end-to-end and answer a direct request
to "build a custom calculator with all basic math operations," a real
project — **CustomCalculator** — was built entirely through PyBeans'
own API layer (the exact same calls the desktop UI makes when you
drag widgets and click Generate Code). This section walks through what
it actually contains, as evidence of what a generated app really looks
like — not a mockup description.

### 10.1 What was built

A single-page calculator with a 4-column button grid. The design tree
holds **19 widgets**: the page root, one `QFrame` container
(`calc_frame`), a read-only `QLineEdit` (`SCREEN`), and 17
`QPushButton`s — digits `0`–`9`, the four operators (`+`, `−`, `×`,
`÷`), `CLEAR`, a decimal point, and `=`.

```
CustomCalculator/
├── project.pybeans.json      # the DesignDocument tree, as saved by PyBeans
├── main.py                   # generated once — QStackedWidget host + page registry
├── ui/
│   ├── page_registry.py      # always regenerated — PAGE_CLASSES / START_PAGE
│   └── ui_main_page.py       # always regenerated — setup_ui(), the widget layout
├── logic/
│   └── main_page.py          # written once — 100% hand-written calculator behavior
├── data/                     # (no tables — this project has no database)
└── resources/
```

### 10.2 The generated layout (`ui/ui_main_page.py`, excerpt)

Every widget maps its registry properties straight onto real Qt
setter calls — this is the actual generated file, not a
paraphrase:

```python
class Ui_Main_Page:
    def setup_ui(self, form: QWidget) -> None:
        form.setObjectName('MainWindow')
        form.resize(420, 560)
        form.setStyleSheet('background-color: #f5f6f8;')

        self.calc_frame = QFrame(form)
        self.calc_frame.setFrameShape(QFrame.Shape.Box)
        self.calc_frame.setStyleSheet(
            'QFrame {\n    border: 1px solid #c9ced6;\n    border-radius: 6px;\n}'
        )

        self.SCREEN = QLineEdit(self.calc_frame)
        self.SCREEN.setText('')
        self.SCREEN.setReadOnly(True)
        self.SCREEN.setGeometry(0, 20, 363, 66)

        self.btn_7 = QPushButton(self.calc_frame)
        self.btn_7.setText('7')
        self.btn_7.setGeometry(0, 120, 66, 33)
        # ... btn_8 at x=99, btn_9 at x=198, btn_div at x=297 — same row
        # ... four more rows follow the same 99px-column / 33px-tall pattern
        self.btn_equals.setGeometry(0, 396, 363, 33)   # full-width row
```

The button grid is a direct, literal encoding of what was dragged and
positioned on the canvas: four columns at `x = 0, 99, 198, 297`, five
rows at `y = 120, 186, 252, 318` plus the full-width `=` row at `396`
— every button `66×33`, every column gap `33px`. Each widget also
carries the shared theme's QSS (`pybeans/design/theme.py`) — Python-
blue buttons with hover/pressed/disabled states, contrast-checked
text — generated identically to what the canvas already showed while
designing it.

### 10.3 The hand-written logic (`logic/main_page.py`)

This file is created once (`ProjectManager` + `generate_logic_module()`
write it the first time only) and is never touched again by
regeneration — everything below survives a "Generate Code" re-run:

```python
class Main_Page(QWidget, Ui_Main_Page):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setup_ui(self)
        self._current_operand = ""
        self._stored_value: float | None = None
        self._pending_operator: str | None = None
        self._just_computed = False        # True right after "=" —
        self._connect_signals()            # next digit starts fresh
        self._refresh_display()
```

The whole calculator is a small explicit state machine over three
fields — `_current_operand` (what's being typed), `_stored_value` (the
left-hand operand once an operator is pressed), and
`_pending_operator`:

- **Digits & decimal** append to `_current_operand`, with a
  leading-zero fix (typing `0` then `5` produces `"5"`, not `"05"`).
- **An operator** (`+ − × ÷`) evaluates any already-pending operation
  first (so `5 + 3 + 2` chains correctly, left-to-right, no operator
  precedence — a standard 4-function calculator's behavior), then
  stores the new pending operator.
- **`=`** evaluates the pending operation and marks `_just_computed`,
  so the *next* digit typed starts a new number instead of appending
  to the result still shown.
- **Divide by zero** is guarded explicitly — it resets state and shows
  `Error: div by 0` on the screen instead of raising.
- **`SCREEN`** is always rebuilt from scratch by one function,
  `_refresh_display()`, from the three state fields — deliberately not
  written to from multiple call sites, which is what caused (and then
  fixed) a real bug where a `"12+"` prefix silently disappeared the
  moment a second operand's first digit was typed.

### 10.4 How this was verified

Twelve direct assertions on `SCREEN.text()` after simulated button
clicks — not just "it runs" — covering: each of the four operations,
a decimal result, a chained expression (`5 + 3 + 2` → `10`), the
divide-by-zero recovery path, `CLEAR`, and the leading-zero edge case
above (found and fixed *during* this same verification pass).

### 10.5 Reproduce it yourself

Follow [§9.2](#92-desktop-ide)'s steps: create a project, drag one
`Line Edit` (rename to `SCREEN`, set Read Only) and sixteen `Button`s
into a 4-column grid inside a `Frame`, hit **Ctrl+G**, then open
`logic/<page>.py` and write handlers connecting each button's
`clicked` signal — or use the **AI Assistant**'s Generate Event
Handler feature on each button instead of writing it by hand.

---

## 11. Testing & verification

```bash
python -m unittest discover tests     # 468 tests — design/core/codegen/database/ai/export/server + Qt layer
cd frontend && npm test                # 186 tests — Vitest + React Testing Library
```

Testing conventions actually followed in this codebase, worth knowing
before extending it:

- **Framework-agnostic packages** (`design/`, `core/`, `codegen/`,
  `database/`, `ai/`, `export/`) are verified with real assertions —
  no display, no network, no mocked business logic. This layer has
  already caught real bugs this way (e.g. a `duplicate_widget` parent-
  link bug, a `_remove_subtree` double-delete, a `_instantiate_clone`
  type mismatch — each with its own regression test).
- **The Qt layer** runs headlessly via `QT_QPA_PLATFORM=offscreen`
  where possible, but two classes of bug are *documented as
  unverifiable that way*: (1) native-Windows-style-vs-Fusion QSS
  rendering differences (the offscreen platform's default style is
  already Fusion, so it can't see the bug it fixed), and (2) the
  offscreen platform has zero registered fonts, so any screenshot
  taken under it renders text as tofu boxes — geometry checks are
  still valid, text-rendering checks are not.
- **The browser backend** is tested via `fastapi.testclient.TestClient`
  (no real Uvicorn process needed), plus real end-to-end checks against
  an actual running `python -m pybeans.server` process for anything
  disk-I/O- or static-file-serving-related.
- **The browser frontend** uses Vitest + React Testing Library;
  `npx tsc -b` and `npm run build` are both fast, real checks worth
  running after any change. Real drag/resize *feel* (not just that it
  renders and typechecks) needs an actual browser — jsdom doesn't
  faithfully simulate `react-draggable`/`re-resizable`'s mouse-event
  sequencing.
- See [`CLAUDE.md`](CLAUDE.md)'s "Testing" and "Known gaps" sections
  for the complete, currently-maintained list of what's verified vs.
  what's flagged as needing a human check.

---

## 12. Roadmap — phases 10 through 21

The full, phase-by-phase plan (each phase gets its own real design
pass when work on it begins) lives in
[`docs/ROADMAP.md`](docs/ROADMAP.md), including the complete 30-item
feature catalogue it was derived from, preserved verbatim. Summary:

| Phase | Scope | Status |
|---|---|---|
| 10 | Canvas power tools — infinite canvas, zoom/pan, multi-select, marquee, copy/cut/paste/duplicate, lock/hide, z-order, group/ungroup, guides, rulers, measurement overlays, keyboard nudge | ✅ Done |
| 11 | Component tree polish — breadcrumbs, drag-to-reparent, collapse/expand | ✅ Done |
| 12 | Property inspector overhaul — sectioned panel, real x/y/width/height fields | ✅ Done |
| 13 | Auto-layout engine — flexbox/grid/stack modes, padding/margin/gap, alignment, min/max, aspect-ratio | 🟡 Units 1–2 done (layout modes; spacing/margin); alignment/justification/min-max/aspect-ratio open |
| 14 | Reusable components — master + instances, variants, slots, overrides | ⬜ Planned |
| 15 | Responsive design — breakpoints, per-breakpoint overrides, responsive preview | ⬜ Planned |
| 16 | Interaction builder — visual event→condition→action flow editor | ⬜ Planned |
| 17 | State management & data binding | ⬜ Planned |
| 18 | AI generation & conversational editing (browser) | ⬜ Planned |
| 19 | Live preview modes (browser) | ⬜ Planned |
| 20 | Multi-target code generation — a second codegen backend (e.g. React/HTML) behind the same `WidgetNode` tree | ⬜ Planned |
| 21 | Project export & deployment (browser) | ⬜ Planned |

**Backlog** (real candidates, explicitly not yet scheduled or ordered):
desktop-native components (window chrome, menu bar, native dialogs,
system tray, terminal/code-editor widgets); a design-token/theming
system for *generated* apps; a visual widget-state editor; an
animation/timeline system; in-app debugging tools; version control;
real-time collaboration; an asset manager; accessibility tooling; a
template gallery; a visual REST/GraphQL/WebSocket client; a dedicated
forms system; a live generated-code viewer pane; a command palette.

---

## 13. Known limitations

- Alignment guides and the browser canvas's measurement overlay only
  work correctly between **top-level** widgets, not ones nested inside
  a container — both compute in parent-relative space.
- Browser canvas resize handles keep a fixed CSS pixel size regardless
  of zoom level (the delta *math* is scale-corrected; the handle's
  rendered size is not) — a flagged polish item, not fixed yet.
- Undo/redo covers the design tree only (widget add/remove/move/
  resize/reparent/duplicate/property edits) — not project-level
  actions like Save As, asset management, or database schema changes,
  and it does not persist across closing and reopening a project.
- The desktop `QLabel_Image` widget still renders/generates a static
  `"[Image]"` placeholder — the property exists in the registry but is
  dead in `widget_factory.py`/`python_generator.py` (deliberately
  deferred; the browser side's equivalent is real, see [§6](#6-feature-matrix--desktop-vs-browser)).
- `SettingsDialog`'s AI provider section doesn't pre-fill an
  already-stored key on reopen and has no "test connection" button —
  real gaps, not required by the current acceptance criteria.
- See [`CLAUDE.md`](CLAUDE.md)'s "Known gaps / likely bug locations"
  section for the complete, actively-maintained list, including two
  documented Qt-theming edge cases that can only be confirmed on a
  real window (never headlessly).

---

## 14. Repository layout

```
pybeans/                Python package
├── design/              framework-agnostic design model
├── core/                project lifecycle + app database
├── codegen/              DesignDocument -> .py source
├── database/             generated-project SQLite support
├── ai/                    pluggable AI provider + assistant
├── export/                export/packaging
├── ui/                    PySide6 desktop IDE
└── server/                FastAPI browser backend
frontend/                Vite + React + TypeScript browser client (sibling to pybeans/, not packaged with it)
docs/
├── SRS.md                the requirements spec (FR-001-028, NFR-001-029)
├── PROJECT_CONTEXT.md     full phase-by-phase build narrative
└── ROADMAP.md             Phase 10+ plan, incl. the verbatim 30-item feature catalogue
tests/                    unittest suite for the Python package (468 tests)
main.py                  Desktop app entry point
CLAUDE.md                 Terse architecture map + up-to-date phase status
```

---

## 15. Tech stack

| Layer | Stack |
|---|---|
| Desktop IDE | Python 3.12+, PySide6 ≥ 6.7 |
| Browser backend | FastAPI ≥ 0.115, Uvicorn ≥ 0.30 |
| Browser frontend | React 19, TypeScript ~5.7, Vite 5, react-rnd |
| Persistence | Plain JSON project files + SQLite (`sqlite3`, `keyring` for AI API keys) |
| AI providers | Anthropic / OpenAI SDKs (optional, imported lazily) |
| Packaging | PyInstaller (optional, invoked as a subprocess, never a hard dependency) |
| Testing | stdlib `unittest` (Python), Vitest + React Testing Library (frontend) |

---

## 16. Further reading

- [`docs/SRS.md`](docs/SRS.md) — the original functional/non-functional
  requirements specification.
- [`docs/PROJECT_CONTEXT.md`](docs/PROJECT_CONTEXT.md) — a detailed,
  phase-by-phase build narrative: real bugs found, how they were
  diagnosed, and the reasoning behind non-obvious design decisions
  (including the full CustomCalculator build log this README's §10
  summarizes).
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — the phased plan for scaling
  the browser canvas toward a professional-grade tool, plus the
  verbatim 30-category feature catalogue it's derived from.
- [`CLAUDE.md`](CLAUDE.md) — the terse, actively-maintained
  architecture map and current status; the single best starting point
  for picking this project back up.
