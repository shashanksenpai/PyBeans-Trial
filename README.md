# PyBeans — Phase 1 + 2: Core App Shell, Project Management, Design Canvas

## Phase 1 — Core App Shell + Project Management (FR-001–006)

- Project create/open/save/save-as/auto-save/crash recovery, asset management
- Main window shell: menus, toolbar, status bar, dockable panels
- App-level SQLite settings/recents database
- Pluggable AI provider architecture (Anthropic + OpenAI registered; no
  AI *features* yet — those need FR-013–016, a later phase)

## Phase 2 — Design Canvas (FR-007–012)

- **`pybeans/design/`** — framework-agnostic design model, no PySide6
  dependency:
  - `model.py`: `WidgetNode` tree + `DesignDocument` (add/remove/move/
    resize/duplicate/reparent widgets, unique naming, JSON round-trip)
  - `widget_registry.py`: the 12 MVP widget types (M-016–027) — Label,
    Button, Line Edit, Text Edit, Check Box, Radio Button, Combo Box,
    List Widget, Table Widget, Frame, Group Box, Image Widget — each
    with its editable-property schema and available signals
  - `alignment.py`: grid snapping (M-013) + alignment-guide detection
    (M-012), pure geometry math
  - `layout_engine.py`: horizontal/vertical/grid/form auto-arrange
    (FR-010)
- **Qt layer** (`pybeans/ui/`):
  - `widget_factory.py`: instantiates real `QWidget`s from the registry
    so the canvas shows the *actual* widget rendering, not a mockup
  - `canvas_items.py`: `DesignWidgetItem`, a `QGraphicsProxyWidget`
    with move/resize (8-handle)/selection, grid snap on drag
  - `panels/design_canvas.py`: the `QGraphicsView`/`Scene` surface —
    drag-drop placement from the toolbox, zoom, alignment guides,
    delete/duplicate/copy-paste, arrow-key nudge, per-container layout
    mode selector
  - `panels/widget_toolbox.py`: draggable, categorized widget list
  - `panels/property_inspector.py`: dynamically built per widget type
    — object name, geometry, visibility, type-specific properties
    (text/font/color/etc.), read-only signal list
  - `panels/object_hierarchy.py`: tree view with drag-to-reparent/reorder

Everything else (Code Generator, Live Preview, AI Assistant panel,
Database CRUD, Export/Packaging) remains a placeholder dock.

## Running it

```bash
pip install -r requirements.txt
python main.py
```

## What's been tested, and how

**No network or PySide6 access in the sandbox I built this in**, so I
could not launch the actual GUI. To compensate:

1. Every file passed `py_compile` and `ast.parse`.
2. Everything in `pybeans/design/` (zero Qt dependency, so where the
   real correctness risk lives) was actually run and asserted against:
   - `model.py`: full widget-tree lifecycle including nested containers,
     duplicate/remove, reparent + cycle rejection, rename + duplicate-name
     rejection, and JSON round-trips that preserve structure. **Caught
     and fixed a real bug here**: `duplicate_widget` wasn't registering
     the cloned node's parent link, so removing a duplicated widget
     later would fail — found by testing the actual duplicate→remove
     sequence, not by inspection.
   - `alignment.py`: grid snapping, edge/center alignment detection,
     and the "too far apart, no snap" case.
   - `layout_engine.py`: all four layout modes, container auto-growth
     when children overflow, and hidden widgets correctly excluded.
   - `widget_registry.py`: exact widget count/type match against
     M-016–027, container-type detection, property/signal defaults.

**What's *not* independently verified**: the Qt layer — `canvas_items.py`
(drag/resize/snap interaction), the four panels, and their wiring in
`main_window.py`. Written carefully against the PySide6 API and checked
structurally (imports resolve, signal signatures match on both ends),
but not run. When you try it, the areas most likely to need a fix are:
- Resize-handle hit-testing / cursor feedback while dragging
- Whether dropped widgets land in the right container when nested
- The Object Hierarchy drag-to-reparent interaction

**Known scope limitation**: alignment guides only work between
top-level widgets, not ones nested inside a Frame/Group Box — the
coordinate math for cross-container guides needs its own pass rather
than a rushed one here.

**Mid-build note**: partway through this phase the build sandbox reset
and lost the Phase 1 files; they were recovered from the zip already
delivered, so nothing should be missing, but worth knowing if anything
looks inconsistent.

## Project file format

```
MyProject/
├── project.pybeans.json   # now includes a "design" key: the DesignDocument tree
├── ui/            # generated interface code (Phase 3+)
├── logic/         # hand-written event handler / business logic
├── resources/     # images, icons, fonts (FR-006)
├── database/      # user project's own SQLite DB (FR-022, not this app's)
└── .pybeans/
    ├── autosave/
    └── logs/
```

## Next phases

1. Code Generation Engine (FR-017–019): DesignDocument -> Python source.
2. Live Preview + Run (FR-020–021).
3. Database/CRUD module (FR-022–023).
4. AI Assistant features (FR-013–016), built on the existing provider interface.
5. Export/packaging (FR-024–025), undo/redo (FR-026).

