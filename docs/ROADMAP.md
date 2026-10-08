# PyBeans Roadmap — Phase 10+ (Browser Canvas Professionalization)

## Context

On 2026-09-04, right after Phase 9 Units 1-3 landed (the browser-based
React design canvas — see `docs/PROJECT_CONTEXT.md`'s Phase 9 entry)
and the user tried it live ("so much more smoother"), the user pasted
a ChatGPT response cataloguing roughly 30 feature areas a
professional, Figma/Webflow-caliber drag-and-drop GUI/app builder
would need, and asked to scale PyBeans up to that bar. The full
response is preserved verbatim at the bottom of this file for
reference. This document turns it into an actual phased execution
plan — each phase gets a real `EnterPlanMode` design pass (same as
Phase 9 got) only when work on it actually begins, not all speculated
in detail up front.

**Scope note carried over from Phase 9 and still in force**: everything
below extends the *browser* editing surface (`frontend/` +
`pybeans/server/`). The desktop PySide6 app and its PySide6 code
generation stay untouched unless a phase explicitly says otherwise
(Phase 20 is the one that revisits code-gen targets).

## Prioritization

The user's own pasted text ends with a suggested MVP list of roughly
12 systems: canvas, component tree, property inspector, auto-layout,
reusable components, responsive design, interactions, state
management, AI generation/editing, live preview, code generation, and
project export. Phases 10-21 below are that list, in that order,
turned into named phases. The remaining ~18 categories from the full
wishlist are captured as an unordered backlog further down —
explicitly **not** scheduled yet.

## Phased plan

- [x] **Phase 10 — Canvas Power Tools** (complete as of Round 3b,
  2026-09-17): infinite canvas, zoom/pan,
  multi-select, marquee/lasso select, copy/cut/paste/duplicate,
  lock/hide, z-order (bring forward/send back/front/back), group/
  ungroup, smart guides + rulers + measurement overlays, keyboard
  nudge with Shift/Alt fine-movement modifiers. Extends
  `Canvas.tsx`/`react-rnd` and `lib/alignment.ts` from Phase 9 Unit 3.
  - [x] **Round 1 (2026-09-04)** — multi-select (shift-click),
    marquee/lasso select, and keyboard arrow-key nudge. Deliberately
    scoped as the foundational round; everything else in this phase
    needs multi-select first. New: `frontend/src/lib/geometry.ts`
    (`rectsIntersect`/`rectFromPoints`), a batched
    `POST /api/widgets/nudge` endpoint (`ProjectSession.nudge_widgets()`)
    so an N-widget nudge commits ONE undo entry, not N — mirrors the
    desktop `design_canvas.py::nudge_selected()`'s own already-shipped
    behavior, confirmed by reading it rather than assumed. `SelectionContext`
    is now `Set<string>`-based (`select(id, additive)`,
    `selectMany(ids, additive)`), a real improvement over the desktop
    app, which (confirmed reading `canvas_items.py`) has no way to
    remove a single item from a multi-selection at all.
    **Two real bugs found and fixed, neither by inspection alone**:
    (1) `react-draggable` has no `stopPropagation()` on its mousedown
    handler and fires `onDragStart` unconditionally before `onClick`
    ever runs (confirmed by reading `node_modules/react-draggable`
    directly) — an `onClick`-only shift-aware handler would have been
    silently pre-empted by `onDragStart` already collapsing the
    selection first; fixed by making `onDragStart` itself shift-aware.
    (2) the hit-area's `onClick` originally *also* called `select()`
    as "harmless redundant defense-in-depth" — actually not harmless:
    `select(id, true)` toggles, so firing it twice for the same
    gesture (once from `onDragStart`, once from `onClick`) silently
    cancelled itself out, breaking shift-click entirely. Found by a
    failing test, not caught in review — see
    `docs/PROJECT_CONTEXT.md`'s Phase 10 entry for the full story and
    why it's worth remembering for any future "duplicate call is
    surely idempotent" assumption involving toggle-shaped state.
  - [x] **Interstitial round — Browser workspace UX (2026-09-04)**:
    not a Phase 10 canvas feature, but a checkpoint the user asked for
    ahead of Round 2/Phase 11 after trying the browser app live and
    hitting four concrete usability gaps. Recent Projects + a
    remembered default location (`AppDatabase`/`AppSettings`, reused
    verbatim from the desktop app — same `pybeans.db`, so a project
    created in one app shows up as recent in the other); a
    server-backed directory picker (`GET /api/filesystem/browse`) since
    the browser's File System Access API can't hand a real OS path to
    a separate backend process; a "Close Project" button
    (`POST /api/projects/close`, which already existed but had no UI);
    and a real fix for the `QLabel_Image` widget — `image_path` had
    been a dead property since it was added (declared in
    `widget_registry.py`, never read anywhere, `ProjectManager.
    add_asset`/`list_assets` had zero UI callers on either app). New
    `POST/GET /api/projects/assets` (+ `add_asset_bytes` in
    `core/project.py`) let the browser actually upload into
    `<project>/resources/` and render the result. Browser-only this
    round — see `docs/PROJECT_CONTEXT.md`'s entry for why the desktop
    side (`widget_factory.py`/`python_generator.py`, both still
    hardcode `"[Image]"`) was deliberately deferred, not silently
    skipped.
  - [x] **Round 2 (2026-09-04)** — copy/cut/paste/duplicate, delete,
    lock/hide, z-order (bring forward/send backward/front/back), and
    group/ungroup. Delete was added too (not in the original wishlist
    wording) since the browser had zero way to delete a widget at all
    before this round. All keyboard-shortcut driven (Ctrl/Cmd+C/X/V/D/
    G/Shift+G/]/[), extending Round 1's keydown handler in
    `Canvas.tsx`; lock/hide are toggle icons on each `ObjectHierarchy`
    row instead (a state you look at, not a fire-and-forget verb).
    New `locked: bool` field on `WidgetNode`
    (`pybeans/design/model.py`) — no desktop equivalent exists to
    mirror, a genuinely new concept. Browser z-order needed **zero**
    new backend endpoints — it's 100% client-side sibling-index math
    (`lib/tree.ts`'s new `findParent`) feeding the *existing*
    `reparent_widget`, and persists (survives save/reload) unlike
    desktop's own z-order, which is deliberately documented as
    session-only `QGraphicsItem.setZValue()` state that's lost on
    reopen.
    **Three real, pre-existing bugs found while building this round,
    none by inspection alone** — every existing test before this round
    only ever exercised removing/duplicating/copying a *leaf* widget,
    so none of these were ever caught until Round 2's own multi-select
    delete/duplicate/group work first exercised a container that
    actually has children:
    (1) `DesignDocument._remove_subtree` double-deleted every child
    (`del self._index[child.node_id]` right after a recursive call
    whose own base case already popped that same entry) — raised
    `KeyError` on the first attempt to remove any container with a
    child.
    (2) `DesignDocument._instantiate_clone`'s recursive call embedded
    `WidgetNode` *objects* into `payload["children"]`, but
    `WidgetNode.from_dict()` expects plain dicts there — `TypeError`
    on the first attempt to duplicate/paste a container with a child.
    (3) A naive multi-select batch containing both a container and its
    own (visibly nested, perfectly selectable) child crashed
    `remove_widgets`/`cut_widgets`/`duplicate_widgets`/`copy_widgets`
    partway through, after some widgets were already mutated out of
    the live document but *before* the batch's undo commit — fixed
    with a new `ProjectSession._prune_descendants()` step shared by
    all four.
    A fourth, purely-designed-not-yet-shipped bug was also caught
    before it ever ran: a naive `group_widgets` always appended the
    new group last (topmost paint order) regardless of where the
    grouped members originally sat — silently inverting z-order
    against any untouched sibling that used to sit between two grouped
    members. Fixed by computing the group's (and, symmetrically,
    `ungroup`'s freed-children) insertion index from the topmost
    member's original slot — see `docs/PROJECT_CONTEXT.md`'s Phase 10
    entry for the full derivation, with a direct regression test for
    each of the four bugs, not just happy-path coverage.
  - [x] **Round 3a (2026-09-17)** — infinite canvas + zoom/pan, the
    viewport foundation Round 3b's rulers/measurement overlays build on
    top of. New `frontend/src/lib/viewport.ts` (pure: screen↔document
    conversion, zoom clamping 10%–400%, one unified zoom-step constant
    replacing desktop's two never-unified ones, cursor-anchored-zoom
    math as the manual equivalent of Qt's `setTransformationAnchor
    (AnchorUnderMouse)`, and a new `computeFitToScreen` with no desktop
    precedent at all) + `frontend/src/state/useCanvasViewport.ts` (a
    standalone hook, not a Context — only Canvas.tsx's own subtree
    needs zoom/pan, unlike SelectionContext). `.canvas-surface` now
    sits inside a `.canvas-viewport` wrapper carrying `transform:
    translate(pan) scale(zoom)`; a new `.canvas-grid-layer` behind it
    (reusing the existing `GRID_SIZE=10` constant, previously invisible
    since Round 1/2 only ever snapped to an unseen grid) is what gives
    the "infinite" canvas its visual anchor. Zoom triggers: a new
    `ZoomControls` toolbar (Zoom In/Out/100%/Fit), Ctrl/Cmd+`=`/`-`/`0`
    keyboard shortcuts, and Ctrl/Cmd+wheel (cursor-anchored, continuous/
    exponential so trackpad pinch doesn't feel jumpy). Pan triggers:
    Space+drag (mirroring the desktop canvas's own Space →
    `ScrollHandDrag` toggle, reimplemented manually since CSS has no
    equivalent built-in mode) and plain wheel/trackpad scroll.
    Confirmed by reading `node_modules/react-draggable`/`re-resizable`
    source directly that both already divide their delta math by a
    `scale` prop, so `<Rnd scale={zoom}>` was the only change needed to
    keep existing drag/resize/alignment-snap math correct — zero
    changes to `onDrag`/`onDragStop`/`onResizeStop` or to
    `lib/alignment.ts` (its snap threshold deliberately stays fixed
    document-space, never scaled by zoom, matching the desktop Qt
    canvas's own equivalent). Marquee-select deliberately stays scoped
    to the form (`.canvas-surface`'s own mousedown), not extended into
    the surrounding pannable void — a real, documented scope
    limitation, not an oversight. 22 new frontend tests (130 total):
    pure math in `viewport.test.ts`, hook behavior in
    `useCanvasViewport.test.ts`, and component-level keyboard-shortcut/
    button/discrete-wheel-event coverage in `Canvas.test.tsx` —
    deliberately NOT full mousedown→mousemove→mouseup gesture-sequence
    tests for marquee-at-zoom or pan-drag values, since this file's own
    header comment already flags that class of test as unreliable in
    jsdom; real pinch/wheel/trackpad feel and cursor-anchoring accuracy
    are left to the user's own real-browser check, same convention as
    every prior Canvas.tsx interaction.
  - [x] **Round 3b (2026-09-17)** — rulers, a live drag/resize
    measurement overlay, an Alt fine-movement modifier, and the
    marquee-in-the-void fix Round 3a deferred. New
    `frontend/src/lib/ruler.ts` (pure: `chooseTickInterval` picks a
    "nice" 1/2/5×10ⁿ document-space interval so on-screen tick spacing
    stays ≥50px regardless of zoom — deliberately independent of
    `GRID_SIZE`'s snap increment; `generateRulerTicks` pins ticks to
    fixed document multiples via integer index, so they don't get
    redefined relative to the visible edge when panning) +
    `frontend/src/lib/measurement.ts` (pure label formatting). Rulers
    render as plain DOM divs (`Ruler`, a new in-file `Canvas.tsx`
    subcomponent) rather than Canvas2D/SVG — avoids adding a
    native-binding dependency in a project already burned once by that
    exact failure mode (`vite@8`/rolldown), and reuses the existing CSS
    token system with zero color-space conversion. The measurement
    overlay (`MeasurementOverlay`) hooks into a live `onResize`
    react-rnd callback (confirmed to exist by reading
    `node_modules/react-rnd/lib/index.d.ts` — distinct from
    `onResizeStart`/`onResizeStop`, mirroring the live `onDrag` this
    file already used for guide lines) alongside a new use of the
    existing `onDrag`; its text counter-scales by `1/zoom` (with the
    gap offset also divided by zoom) so it doesn't visually grow/shrink
    at different zoom levels, unlike a guide *line*, which doesn't need
    that trick. Alt-drag bypasses grid/alignment snap for one gesture
    (a new `altKeyOf()`, a direct mirror of the existing `shiftKeyOf()`)
    — the Figma/Sketch/Illustrator convention, since no desktop
    precedent exists to consult; deliberately **no** Alt+Arrow keyboard
    binding, since plain arrow is already 1px, the finest unit this
    integer-pixel geometry model has. The marquee-in-the-void fix
    deletes the old `handleMouseDown` entirely and merges pan-start and
    marquee-start into one `handleViewportMouseDown` (JSX can't carry
    two `onMouseDown` props on one element) — a new `surfaceRef` lets
    the merged handler distinguish "click in the void"
    (`target === currentTarget`, since the grid layer's
    `pointer-events: none` lets a void click fall through to the
    viewport), "click on the form's own empty background"
    (`target === surfaceRef.current`), and "click on an actual widget"
    (neither), where only the third case is excluded. 24 new frontend
    tests (149 total across the suite) — see
    `docs/PROJECT_CONTEXT.md`'s Phase 10 entry for the full story,
    including two load-bearing claims spot-verified directly against
    `node_modules` source rather than trusted from the design pass
    alone. This closes out Phase 10 as originally scoped.
- [x] **Phase 11 — Component Tree Polish (2026-09-17)**: breadcrumb
  navigation for deeply nested trees, drag-to-reparent directly in the
  hierarchy panel, collapse/expand state. Extends `ObjectHierarchy.tsx`.
  No desktop precedent for collapse/expand or the breadcrumb (confirmed
  by reading `pybeans/ui/panels/object_hierarchy.py` directly: its own
  tree calls `expandAll()` unconditionally on every refresh, and has no
  breadcrumb code at all) — both new territory. Desktop DOES support
  drag-to-reparent via Qt's built-in `QTreeWidget` `InternalMove` mode;
  the browser has no native tree-widget primitive for that, so it's
  hand-rolled via plain HTML5 native drag events (the same convention
  `Toolbox.tsx` already established for toolbox→canvas drag, not a DnD
  library). Reuses the existing `reparentWidget` API end to end with
  zero backend changes — `pybeans/design/model.py`'s
  `reparent_widget()` already validates/rejects self- and
  descendant-cycle reparenting and already recomputes x/y so a moved
  widget stays visually in place, confirmed by reading it directly
  before relying on it. New `frontend/src/lib/tree.ts::findPath()`
  (root-to-node chain, a direct sibling of the existing `findNode`/
  `findParent`/`allNodes`) powers the breadcrumb; a new
  `HIERARCHY_NODE_DRAG_MIME_TYPE` (`frontend/src/lib/dnd.ts`) keeps a
  hierarchy-row drag from ever being misread by `Canvas.tsx`'s own
  toolbox-drop handler. Collapse/expand state and drag-hover
  highlighting are local `useState` in `ObjectHierarchy.tsx` itself,
  not a Context — nothing else needs them. **Deliberate v1 scope
  limit**: dropping a widget onto a row reparents it as that row's
  *last child* (`index: null`), not a precise before/after sibling
  position — sibling reordering is already covered by the existing
  Ctrl+]/[ z-order shortcuts (Phase 10 Round 2), so this only needed to
  close the "reparent" gap, not reimplement "reorder." A new "Page
  Root" pseudo-row is the only way to drag a nested widget back out to
  the top level. 15 new frontend tests (164 total) — see
  `docs/PROJECT_CONTEXT.md`'s Phase 11 entry for the full story.
- [x] **Phase 12 — Property Inspector Overhaul (2026-09-17)**: a
  sectioned panel (Layout / Appearance / Typography / Behavior /
  Responsive) matching the professional-tool mental model, replacing
  the current flat per-`PropertySpec` list. Extends
  `PropertyInspector.tsx`. No backend schema change — `PropertySpec`
  has no `section` field; a new `frontend/src/lib/propertySections.ts`
  (pure) maps every property name currently in
  `pybeans/design/widget_registry.py` (read and classified by hand,
  not a name-pattern heuristic) to Layout/Appearance/Typography/
  Behavior, falling back to Behavior for anything unclassified.
  **Layout also gained real x/y/width/height numeric fields** — a
  genuine gap found while reading the desktop equivalent (desktop's
  own "General" group already has them; the browser had no way to
  edit geometry except canvas drag/resize) — these guarantee Layout is
  never empty, disabled while the widget is locked (matching locked's
  documented "prevents drag/resize" semantics from Phase 10 Round 2,
  not a blanket lock-disables-everything rule). Sections are
  collapsible, reusing Phase 11's exact local-`useState<Set<string>>`
  collapse pattern from `ObjectHierarchy.tsx`, reset per newly-selected
  node via a `key`-remount trick. **Responsive is a static, honest,
  disabled placeholder** ("Per-breakpoint property overrides arrive
  with Phase 15") — no breakpoint data model exists anywhere in this
  codebase yet, so this mirrors desktop's own Signals-group treatment
  of a named-but-unbuilt feature rather than faking interactivity. 12
  new frontend tests (176 total) — see `docs/PROJECT_CONTEXT.md`'s
  Phase 12 entry for the full story.
- [~] **Phase 13 — Auto-Layout Engine** (in progress): flexbox/grid/stack
  container modes, padding/margin/gap, alignment/justification, min/max
  width-height, aspect-ratio locking — "horizontal, gap 16px, center
  vertically, distribute evenly" as a real editable container
  property, not manual per-widget x/y positioning. Large phase, will
  likely need its own sub-units when scoped for real.
  - [x] **Unit 1 (2026-09-17)** — wires the already-built (desktop-only
    until now) `layout_mode`/`apply_layout()` engine
    (`pybeans/design/layout_engine.py`, FR-010) into the browser for
    the first time. Confirmed by grepping the whole `frontend/src`
    tree before writing anything: the browser had *zero* references to
    `layout_mode`/`apply_layout` outside test fixtures and a bare type
    declaration — no server route, no `ProjectSession` method, no UI —
    despite the engine itself, and even real codegen'd `QVBoxLayout`/
    `QHBoxLayout`/`QGridLayout`/`QFormLayout` output, already existing.
    Scoped narrowly to *closing that gap* — zero new Python data-model
    fields, zero `layout_engine.py`/codegen changes, since both already
    fully support this; new `ProjectSession.set_layout_mode()` +
    `PATCH /widgets/{id}/layout-mode` mirror `set_locked`'s exact
    shape, gated to container widget types via the existing
    `WidgetTypeSpec.is_container` (mirrors desktop's own
    `design_canvas.py::apply_layout_to()` gate exactly — no root
    special case needed, since the browser's own "Page Root" row
    (Phase 11) isn't selectable). One-shot apply, not live reflow —
    matching the already-documented "editor-time, not live" design
    decision precisely; the frontend just re-fetches the document
    after the call, same as every other mutation. New
    `PropertyInspector.tsx` "Layout Mode" `<select>` in the Layout
    section (Phase 12), shown only for containers. 4 new Python tests
    (450 total) + 5 new frontend tests (181 total), plus a real
    end-to-end check against a live `uvicorn` process confirming
    `layout_mode` and the rearranged children's geometry both survive
    save/close/reopen. **Explicitly deferred to Unit 2+**: per-container
    spacing/margin/gap as real editable properties (needs new
    `WidgetNode` fields plus `layout_engine.py`/codegen changes to read
    them — confirmed nothing customizes these anywhere yet, not even on
    desktop, where `apply_layout()`'s spacing/margin are always called
    with the hardcoded module defaults), alignment/justification,
    min/max width-height, aspect-ratio locking, and any live/continuous
    canvas reflow. See `docs/PROJECT_CONTEXT.md`'s Phase 13 entry for
    the full story.
  - [x] **Unit 2 (2026-09-17)** — per-container `layout_spacing`/
    `layout_margin` as real, stored, editable values (`None` = "use
    `layout_engine.py`'s module default"), flowing through both the
    one-shot canvas rearrange *and* generated code. Shared
    `resolve_spacing()`/`resolve_margin()` helpers in `layout_engine.py`
    are the one piece of new shared logic, used by both `apply_layout()`
    itself (whose `spacing`/`margin` parameters became `int | None`,
    resolved from the container's own fields when left `None` — this
    made desktop's `apply_layout_to()` and the browser's Unit 1
    `set_layout_mode()` both start respecting per-container overrides
    with **zero call-site changes** at either location) and
    `python_generator.py`'s codegen (`_emit_layout_setup`'s
    `setContentsMargins`/`setSpacing` interpolation, plus the grid
    column-count math, previously two independent hardcoded-constant
    call sites that could have silently drifted apart). Two new
    single-field endpoints (`PATCH /widgets/{id}/layout-spacing`,
    `.../layout-margin`), matching this codebase's one-field-per-setter
    convention, each re-applying the layout immediately if a mode is
    already active. New "Spacing"/"Margin" fields in
    `PropertyInspector.tsx`, shown only once a layout mode is active,
    with placeholder text showing the live default. **UI stays
    browser-only** — desktop's own combo box is untouched, matching
    Unit 1's own scope boundary. Found and filled a real, pre-existing
    test-coverage gap along the way: `apply_layout()` itself had *zero*
    dedicated pure-Python tests before this unit (confirmed by
    grepping `tests/`) — new `tests/test_layout_engine.py` covers both
    the pre-existing default-arrangement behavior and this unit's new
    override behavior. 18 new Python tests (468 total) + 5 new frontend
    tests (186 total), plus a real Qt-instantiation spot-check (reading
    a live `QVBoxLayout.spacing()`/`.contentsMargins()` back from
    actually-executed generated code, confirming the values are correct
    beyond just the generated source text) and the usual live-`uvicorn`
    end-to-end check. See `docs/PROJECT_CONTEXT.md`'s Phase 13 entry
    for the full story.
  - [x] **Unit 3 (verified/documented 2026-10-08)** — flexbox-style
    cross-axis alignment (`layout_align`: stretch/start/center/end) and
    main-axis distribution (`layout_justify`: start/center/end/
    space_between) for vertical/horizontal containers, as real stored
    `WidgetNode` fields flowing through both the one-shot canvas
    rearrange (`layout_engine.py::_apply_linear`, shared by both linear
    modes) and generated code (`addStretch(1)` for justify,
    `Qt.AlignmentFlag` + fixed cross-axis size for align). Two new
    single-field endpoints, direction-aware "Align"/"Distribute"
    selects in the Property Inspector. Verified with a real-Qt parity
    test that execs generated code, a live-`uvicorn` check, and the
    suites growing 468 → 521 Python and 186 → 200 frontend tests. One pinned pre-existing gap: horizontal-container
    default stretch doesn't fill height in real Qt for fixed-height
    widgets like `QPushButton`. See `docs/PROJECT_CONTEXT.md`'s Phase 13
    entry.
  - [x] **Unit 4 (2026-10-08)** — per-widget min/max width-height
    (`min_width`/`max_width`/`min_height`/`max_height`, any widget type,
    `None` = no limit). One shared pure helper (`pybeans/design/
    size_limits.py`) used by `resize_widget`, `apply_layout()` (children
    clamped before measuring, stretch capped at max) and codegen (real
    `setMinimum*/setMaximum*`, which Qt layouts and `setGeometry` honor
    natively, so generated apps respect them too). One atomic endpoint
    (`PATCH /widgets/{id}/size-limits`, all four fields) because
    min <= max is a cross-field rule. `<Rnd>` gets the bounds for live
    resize, re-clamped after grid snap; four blank-means-none Inspector
    fields. Fixed a latent stale-Width/Height-input bug it exposed.
    **First real-browser verification of Phase 13** (headless, real mouse
    drags on the NW handle, with a control proving the gesture moves
    anything): max held at exactly 150, min held at exactly 50, invalid
    min > max rejected with no change, 0 console errors. Python 570 /
    frontend 216 tests. **Remaining for Phase 13**: aspect-ratio locking
    (Unit 5, editor-time only — Qt has no widget aspect property), live
    canvas reflow, desktop UI for the Unit 1-4 controls.
- [ ] **Phase 14 — Reusable Components**: master component + instances,
  variants, property overrides, slots — edit the master once, every
  instance updates.
- [ ] **Phase 15 — Responsive Design**: breakpoint presets (desktop/
  laptop/tablet/mobile) + custom breakpoints, per-breakpoint property
  overrides, hide/show/reorder by breakpoint, responsive preview.
- [ ] **Phase 16 — Interaction Builder**: a visual event → condition →
  action flow editor (on click → navigate / open modal / call API /
  set variable), the no-code layer above raw event handlers — a
  genuinely new capability class, distinct from (and eventually
  feeding into) the existing per-handler AI Assistant event-handler
  generation (FR-014, `ai/logic_patcher.py`).
- [ ] **Phase 17 — State Management & Data Binding**: named variables /
  app state, binding UI properties to them, binding to API/DB query
  results, form values, local storage.
- [ ] **Phase 18 — AI Generation & Conversational Editing**: "generate a
  cybersecurity dashboard with a dark theme and live alerts" from one
  prompt, and "make every card's radius 12px and increase spacing to
  24px" style bulk structural edits operating on the component tree
  directly — a new AI capability class beyond today's one-signal-at-a-
  time event-handler generation (this is the same gap identified in
  the calculator-app conversation before Phase 9 started; Phase 9 was
  prioritized ahead of it at the user's direction, not because it's
  less important).
- [ ] **Phase 19 — Live Preview Modes**: device-size preview presets,
  design vs. interactive preview, preview-from-selected-component,
  fullscreen preview.
- [ ] **Phase 20 — Multi-Target Code Generation**: a real second
  codegen backend (e.g. React/HTML) behind the same `WidgetNode` tree
  — the "what does the browser canvas actually generate" question
  Phase 9 deliberately deferred as a separate decision, now back on
  the table. `pybeans/codegen/python_generator.py`'s own structure
  (pure `DesignDocument -> str`, framework-agnostic input) is the
  existing precedent for how a second backend should be shaped.
- [ ] **Phase 21 — Project Export & Deployment**: download/zip project,
  GitHub export, production build configuration, platform-appropriate
  packaging for whatever Phase 20 ends up generating.

## Backlog (not yet scheduled — ordering not implied, not all of these will necessarily get built)

Desktop-specific components (window chrome, menu bar, tree view,
native dialogs, system tray, split panes, terminal/code-editor
widgets); a user-editable design-token/theming system for *generated*
apps (colors, type scale, spacing scale, component variants — distinct
from Phase 9's own IDE-only dark-mode toggle, which only reskins the
PyBeans browser UI itself, not anything it produces); a visual widget-
state editor (hover/active/focus/disabled/loading/error without
hand-written styling); an animation system + timeline editor; in-app
debugging tools (console, network monitor, state inspector, generated-
code error surfacing); version control (named versions, restore,
branches, draft/published states); real-time collaboration (multi-user
editing, live cursors, comments); an asset manager (images/icons/
fonts, drag-and-drop upload, optimization); accessibility tooling
(contrast checker, alt-text prompts, ARIA/semantic-HTML warnings); a
template gallery (dashboard/e-commerce/CRM/etc. starting points);
expanded database integration (visual query builder, relationships,
auth); a visual REST/GraphQL/WebSocket API client; a dedicated forms
system (validation rules, conditional fields, multi-step); a live/
read-only generated-code viewer pane alongside the canvas; a
command-palette (Ctrl+K) plus the full professional keyboard-shortcut
set.

## Full pasted reference (verbatim, from the user, 2026-09-04)

> If you're building a professional browser-based drag-and-drop GUI
> builder that can generate both web and desktop applications, you
> should think beyond "drag components onto a canvas." Designers will
> expect something closer to Figma + Webflow + a code generator + an
> app builder.
>
> For your PyBeans-style builder, I'd structure the feature set like
> this:

### 1. Canvas and layout system

These are the core features that make actual UI construction fast.

* Infinite canvas
* Zoom in/out and fit-to-screen
* Pan canvas
* Drag-and-drop components
* Multi-select components
* Marquee/lasso selection
* Copy, cut, paste, duplicate
* Undo/redo with deep history
* Lock/unlock elements
* Hide/show elements
* Bring forward/send backward
* Bring to front/send to back
* Group/ungroup
* Nested containers
* Component tree / hierarchy panel
* Breadcrumb navigation for deeply nested components
* Smart guides
* Snap-to-grid
* Snap-to-component
* Alignment guides
* Equal-spacing guides
* Pixel-perfect positioning
* Rulers
* Measurement overlays
* Keyboard movement with arrow keys
* Fine movement with Shift/Alt modifiers

### 2. Professional layout engine

This is especially important if the builder needs to produce real
applications rather than static mockups.

Support:

* Absolute positioning
* Flexbox
* CSS Grid
* Stack layouts
* Horizontal/vertical containers
* Auto-layout
* Responsive containers
* Percentage-based sizing
* Fixed dimensions
* Min/max width and height
* Padding
* Margin
* Gap
* Alignment
* Justification
* Aspect-ratio locking
* Overflow control
* Scroll containers
* Sticky elements
* Fixed elements
* Relative positioning

A designer should be able to select a container and say:

> "Horizontal, gap 16px, center vertically, distribute evenly."

rather than manually positioning five elements.

### 3. Responsive design

For web apps, this becomes essential.

Provide breakpoint presets such as:

* Desktop
* Laptop
* Tablet
* Mobile

And allow custom breakpoints.

Useful functionality:

* Responsive preview
* Device-size presets
* Per-breakpoint properties
* Hide/show by breakpoint
* Reorder components by breakpoint
* Responsive font sizes
* Responsive spacing
* Fluid widths
* Responsive grids
* Mobile navigation transformations
* Desktop → mobile layout preview

Ideally, the designer can drag the viewport width and watch the UI
adapt in real time.

### 4. Component library

Have a large searchable component palette.

Basic components:

* Button
* Text
* Heading
* Image
* Icon
* Link
* Input
* Textarea
* Checkbox
* Radio
* Switch
* Slider
* Dropdown
* Date picker
* File picker
* Search bar
* Progress bar
* Spinner

Advanced components:

* Navbar
* Sidebar
* Tabs
* Accordion
* Modal
* Drawer
* Tooltip
* Toast
* Breadcrumb
* Pagination
* Data table
* Card
* Avatar
* Badge
* Timeline
* Calendar
* Charts
* Statistics cards
* Command palette
* Login form
* Registration form
* Dashboard layouts

### 5. Desktop-specific components

Since you want desktop applications too, add components that don't
naturally exist in ordinary web builders.

For example:

* Window
* Menu bar
* Context menu
* Toolbar
* Status bar
* Tree view
* File explorer
* File picker
* Folder picker
* Native dialog
* Tabbed document interface
* System tray interface
* Dock/panel
* Keyboard shortcut handler
* Resizable panels
* Split panes
* Terminal
* Code editor
* Native notifications

You could have a platform selector:

`Web | Desktop | Both`

and show compatible components accordingly.

### 6. Design system / styling

A professional designer should not repeatedly configure individual
elements.

Provide:

* Global colors
* Typography system
* Font families
* Font sizes
* Font weights
* Line heights
* Letter spacing
* Spacing scale
* Border-radius tokens
* Shadow tokens
* Color tokens
* Design variables
* Light/dark themes
* Custom themes
* Component variants

For example:

`Primary Button`

could have:

`Default | Hover | Active | Disabled | Loading`

instead of creating five separate buttons.

### 7. Style inspector

Selecting an element should expose a powerful properties panel.

For example:

```text
LAYOUT
Width
Height
Position
Padding
Margin
Gap
Alignment

APPEARANCE
Background
Opacity
Border
Radius
Shadow

TYPOGRAPHY
Font
Size
Weight
Line height
Letter spacing
Alignment

BEHAVIOR
Cursor
Visibility
Interaction
Animation

RESPONSIVE
Desktop
Tablet
Mobile
```

The key is that designers shouldn't need to touch CSS manually for
common operations.

### 8. Visual state editor

This can dramatically improve application creation.

Allow designers to define:

* Hover
* Active
* Focus
* Disabled
* Selected
* Loading
* Error
* Success
* Empty
* Expanded
* Collapsed

For example:

`Button → Hover → Background = darker`

without writing CSS.

### 9. Interaction builder

This is where your product can become much more than a design tool.

Allow:

`On Click → Open Modal`

`On Click → Navigate to Page`

`On Click → Set Variable`

`On Click → Call API`

`On Submit → Validate Form`

`On Hover → Animate`

`On Load → Fetch Data`

`On Double Click → Open Window`

Use a visual flow editor similar to:

```text
EVENT
  ↓
CONDITION
  ↓
ACTION
  ↓
ACTION
  ↓
ACTION
```

This is particularly useful for users who don't know JavaScript/Python.

### 10. Application/page management

A professional application builder needs more than one canvas.

Include:

* Pages
* Routes
* Nested routes
* Page templates
* Navigation configuration
* 404 page
* Authentication pages
* Protected pages
* Global layouts
* Shared headers
* Shared sidebars
* Page-level variables

Example:

```text
Application
├── Dashboard
├── Users
│   ├── User List
│   └── User Details
├── Settings
└── Login
```

### 11. Reusable components

One of the biggest productivity features.

Allow designers to create:

`Create Component → UserCard`

Then reuse it 50 times.

Changing the master component should update all instances.

Support:

* Component variants
* Component properties
* Component slots
* Component overrides
* Nested components
* Shared components
* Component libraries

### 12. Data binding

For real applications, UI needs data.

Provide:

```text
Text → user.name
Image → user.avatar
Table → users[]
```

Support bindings to:

* Variables
* API responses
* JSON
* Local storage
* Databases
* Form values
* Application state

For example:

```text
GET /api/users
       ↓
users[]
       ↓
Data Table
```

### 13. API integration

A visual REST API client would be extremely useful.

Designer selects:

`API → Add Request`

Then:

```text
GET
https://api.example.com/users
```

Configure:

* Headers
* Query parameters
* Body
* Authentication
* Response mapping
* Error handling

Then visually connect the response to components.

Eventually you could support:

* REST
* GraphQL
* WebSockets
* Firebase
* Supabase

### 14. Database integration

For application builders:

* Database connections
* Tables
* CRUD generation
* Schema browser
* Query builder
* Data models
* Relationships
* Authentication
* File storage

A user could theoretically create:

`Database → users`

and generate:

`Create / Read / Update / Delete`

without manually implementing the backend.

### 15. Forms

Forms deserve their own system.

Include:

* Form builder
* Validation rules
* Required fields
* Regex validation
* Min/max
* Custom validation
* Error messages
* Conditional fields
* Multi-step forms
* Form submission actions
* API submission
* Success/error states

### 16. Animation system

For visually impressive applications:

* Fade
* Slide
* Scale
* Rotate
* Blur
* Bounce
* Spring
* Parallax
* Page transitions
* Hover animations
* Scroll animations
* Loading animations
* Staggered animations

And ideally a visual timeline:

```text
0ms       300ms       600ms
|-----------|-----------|
Opacity     ███████████
Scale       ███████████
Position    ███████████
```

### 17. AI-assisted design

This is one of the strongest differentiators for your project.

Instead of only:

> Drag button

allow:

> "Create a modern cybersecurity dashboard with a dark theme, sidebar,
> threat statistics, network topology and live alerts."

AI generates the initial UI.

Other useful AI commands:

* Generate page
* Generate component
* Improve layout
* Make responsive
* Convert screenshot → UI
* Convert Figma → UI
* Generate form
* Generate dashboard
* Generate color palette
* Generate design system
* Fix alignment
* Make UI accessible
* Explain component
* Generate interactions
* Generate backend
* Generate API integration
* Generate dummy data
* Convert desktop UI → web UI
* Convert web UI → desktop UI

### 18. AI conversational editing

This could be particularly powerful.

Instead of manually changing 20 elements:

> "Make all cards 12px rounded and increase their spacing to 24px."

AI modifies the canvas.

Or:

> "Make this dashboard responsive for mobile."

Or:

> "Replace every blue accent with purple."

The important part is that AI operates on the application's structured
component tree rather than merely generating HTML.

### 19. Code generation

Since your builder ultimately needs to produce applications, code
generation is critical.

Potential targets:

Web:

* HTML
* CSS
* JavaScript
* React
* Next.js
* Vue

Desktop:

* Python
* Tkinter
* PySide/PyQt
* Electron
* Tauri

Your architecture could have:

```text
Visual UI
    ↓
Intermediate UI Representation
    ↓
Code Generator
    ↓
React / HTML / Tkinter / PySide / Electron
```

This abstraction is extremely important if you want one visual design
to target multiple platforms.

### 20. Live code editor

Give advanced users a way to inspect the generated code.

Something like:

```text
┌──────────────┬──────────────────────┐
│ Canvas       │ Generated Code       │
│              │                      │
│              │ <Button>             │
│              │   Submit             │
│              │ </Button>            │
└──────────────┴──────────────────────┘
```

Support:

* Live code updates
* Syntax highlighting
* Search
* Go to component
* Code ↔ component mapping
* Read-only generated sections
* Custom code sections

### 21. Preview system

Have multiple preview modes:

* Design
* Interactive preview
* Web preview
* Desktop preview
* Mobile preview
* Tablet preview
* Fullscreen preview

And a very useful:

`Preview from selected component`

feature.

### 22. Debugging tools

This would separate a serious application builder from a simple UI
designer.

Include:

* Console
* Network monitor
* Event inspector
* State inspector
* Component tree
* Error panel
* API response viewer
* Performance monitor
* Layout inspector
* Generated-code errors
* Runtime errors

Essentially a simplified browser DevTools built into the application.

### 23. Version control

Professional users will expect this eventually.

Features:

* Version history
* Named versions
* Restore version
* Autosave
* Change history
* Component-level history
* Branches
* Draft/published states

Potentially:

```text
v1.0
 ↓
v1.1
 ↓
v1.2
 ↓
v2.0
```

### 24. Collaboration

For teams:

* Multi-user editing
* Live cursors
* Comments
* Mentions
* Design review
* Permissions
* Viewer/editor/admin roles
* Activity history
* Shareable preview links

### 25. Assets

Include an asset manager:

* Images
* SVGs
* Icons
* Fonts
* Videos
* Audio
* Documents

With:

* Drag-and-drop upload
* Search
* Folder organization
* Image optimization
* SVG editing
* Icon library

### 26. Accessibility

Professional builders should make accessibility explicit.

Include:

* Alt text
* ARIA labels
* Keyboard navigation
* Focus order
* Contrast checker
* Screen-reader preview
* Semantic HTML selection
* Accessibility warnings

For example:

```text
Accessibility
⚠ Image has no alt text
⚠ Button has insufficient contrast
✓ Heading hierarchy
✓ Keyboard accessible
```

### 27. Templates

Templates massively accelerate development.

Have templates for:

* SaaS dashboard
* Admin dashboard
* E-commerce
* Portfolio
* Blog
* CRM
* Chat application
* Analytics dashboard
* Cybersecurity dashboard
* Banking dashboard
* Project management
* File manager
* Desktop IDE
* Media player
* POS system
* Inventory management

Users should be able to start from:

`Blank Canvas`

or

`Generate from Template`.

### 28. Export and deployment

Eventually:

* Export source code
* Download project
* ZIP project
* GitHub export
* Docker configuration
* Web deployment
* Desktop executable build
* Windows installer
* Linux package
* macOS package
* Production build
* Environment variables
* Build configuration

### 29. Professional keyboard shortcuts

This sounds minor but matters enormously for experienced users.

Examples:

`Ctrl + Z` Undo
`Ctrl + Shift + Z` Redo
`Ctrl + D` Duplicate
`Ctrl + G` Group
`Ctrl + Shift + G` Ungroup
`Ctrl + C/V` Copy/Paste
`Delete` Delete
`Ctrl + S` Save
`Space + drag` Pan
`Ctrl + mouse wheel` Zoom

And a searchable command palette:

`Ctrl + K`

```text
Search commands...

> Create component
> Add button
> Toggle grid
> Export project
> Generate with AI
> Open API panel
```

### 30. A feature I would make central to your project: "Design → Application"

The most interesting architecture would be to avoid treating the
canvas as HTML.

Instead:

```text
             VISUAL EDITOR
                   ↓
          COMPONENT TREE
                   ↓
        APPLICATION IR / AST
                   ↓
       ┌───────────┼───────────┐
       ↓           ↓           ↓
      WEB        DESKTOP       MOBILE
       ↓           ↓
    React       PySide
    Next.js     Tkinter
    Vue         Electron
```

This means the same visual application can potentially be exported to
different technologies.

For example, the designer creates:

```text
Window
 ├── Sidebar
 │    ├── Logo
 │    ├── Dashboard Button
 │    └── Settings Button
 │
 └── Main Content
      ├── Header
      ├── Statistics
      └── Data Table
```

The builder's internal representation stores the structure,
properties, styles, states, events and bindings.

Then:

```text
IR
 ├── React Generator
 ├── HTML Generator
 ├── Tkinter Generator
 ├── PySide Generator
 └── Electron Generator
```

That is much more scalable than having the drag-and-drop editor
directly manipulate generated HTML/Python.

> If this is for your PyBeans project specifically, I would prioritize
> the MVP around roughly 12 systems: canvas, component tree, property
> inspector, auto-layout, reusable components, responsive design,
> interactions, state management, AI generation/editing, live preview,
> code generation, and project export. The rest can be layered on top.
