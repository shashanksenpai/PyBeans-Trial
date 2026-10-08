/**
 * Renders a DesignDocument tree as absolutely-positioned, draggable/
 * resizable boxes (react-rnd) -- the free-form canvas interaction
 * pybeans/ui/canvas_items.py's DesignWidgetItem implements on the
 * desktop side (NOT a sortable-list drag-and-drop; see the Phase 9
 * plan for why @dnd-kit/react-dnd were rejected for this half).
 *
 * WidgetNode.x/y are PARENT-relative, not document-absolute (confirmed
 * reading DesignDocument.absolute_position()'s own docstring) -- which
 * maps directly onto CSS position:absolute nested inside
 * position:relative containers, zero coordinate conversion needed.
 *
 * Snapping strategy (deliberately commit-time, not live-during-drag):
 * live guide LINES are shown during a drag by computing
 * computeAlignmentSnap() against sibling rects on every onDrag tick,
 * but the actually-dragged element's rendered position is NOT
 * overridden mid-gesture -- react-rnd/react-draggable track their own
 * internal delta state, and forcing a controlled-position jump away
 * from the cursor mid-drag is a well-known source of jittery/fighting
 * drag behavior. The real snap (grid + alignment) is applied once, at
 * onDragStop/onResizeStop, and committed to the server from there --
 * simpler and safer than fighting the library's own drag bookkeeping,
 * with only the choice of exactly-live-snapped-under-the-cursor vs.
 * snapped-on-release as the (minor, and reasonable) tradeoff.
 *
 * Phase 10: multi-select (shift-click), marquee/lasso select, and
 * keyboard arrow-key nudge.
 *
 * IMPORTANT event-ordering fact this file depends on (confirmed by
 * reading node_modules/react-draggable/build/cjs/Draggable.js):
 * react-draggable's mousedown handler has NO stopPropagation() and
 * fires onDragStart unconditionally on every mousedown, BEFORE
 * onClick ever runs (mousedown -> onDragStart -> mouseup -> click ->
 * onClick). That means selection-on-click must happen in onDragStart,
 * not onClick -- an onClick-only shift-click handler would be
 * silently pre-empted by onDragStart already having collapsed the
 * selection to one widget by the time onClick fires. The hit-area's
 * onClick only does stopPropagation() -- calling select() there too
 * used to be reasoned about as "harmless idempotent defense-in-depth"
 * and that was wrong (see docs/PROJECT_CONTEXT.md's Phase 10 entry):
 * select(id, true) toggles, so a second call for the same gesture
 * silently undid the first, breaking shift-click.
 *
 * Phase 10 Round 2 restores a *conditional* select() call in onClick,
 * gated on node.locked -- safe specifically because react-rnd's
 * disableDragging (wired to react-draggable's `disabled`) makes
 * onDragStart never fire at all when a widget is locked (confirmed by
 * reading Draggable.js's handleDragStart: it returns before calling
 * onStart when disabled), so there's no risk of the double-toggle bug
 * above -- a locked widget's onClick is the ONLY place selection can
 * happen for it.
 *
 * The same lack of stopPropagation is also why marquee-select's own
 * mousedown handler is gated on `event.target === event.currentTarget`
 * -- a mousedown that lands on a widget (or a resize handle, both
 * descendants of canvas-surface) bubbles up to the surface and must
 * NOT be mistaken for the start of a marquee drag.
 *
 * Phase 10 Round 3a: infinite canvas + zoom/pan (state/useCanvasViewport.ts,
 * lib/viewport.ts). `.canvas-surface` now sits inside a `.canvas-viewport`
 * wrapper and carries `transform: translate(pan) scale(zoom)` -- every
 * existing screen-space mouse computation in this file (marquee start/
 * track, toolbox drop) had a `/ zoom` added, since a live
 * getBoundingClientRect() on the (post-transform) surface already
 * encodes pan for free but not the zoom scale. `<Rnd scale={zoom}>` is
 * the one prop that keeps drag/resize/alignment-snap math correct
 * under the transform -- confirmed by reading react-draggable's/
 * re-resizable's own source that both already divide their delta math
 * by `scale`, so onDrag/onDragStop/onResizeStop bodies below are
 * UNCHANGED from Round 2. The alignment-snap threshold
 * (lib/alignment.ts's DEFAULT_THRESHOLD) is deliberately never scaled
 * by zoom, matching the desktop Qt canvas's own equivalent (a fixed
 * scene-unit threshold regardless of QGraphicsView zoom).
 *
 * Phase 10 Round 3b: rulers (lib/ruler.ts, the Ruler subcomponent below)
 * + a live drag/resize measurement overlay (lib/measurement.ts, the
 * MeasurementOverlay subcomponent) -- zero desktop precedent for either
 * (confirmed by exhaustive grep of pybeans/ui/). Also: an Alt modifier
 * that bypasses grid/alignment snap for one drag/resize gesture (the
 * Figma/Sketch/Illustrator convention, read via the new `altKeyOf()`
 * helper, a direct mirror of `shiftKeyOf()`), and a fix for
 * marquee-select, which previously could only start on a mousedown
 * landing exactly on `.canvas-surface`'s own empty background --
 * `handleMouseDown` is gone; its logic is merged into
 * `handleViewportMouseDown` (see that function's own comment for why
 * pan-start and marquee-start have to share one handler, and how the
 * target check distinguishes "click in the void", "click on the empty
 * form", and "click on an actual widget").
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { Rnd } from 'react-rnd'
import { api } from '../api/client'
import { computeAlignmentSnap, snapToGrid, type GuideLine, type Rect } from '../lib/alignment'
import { WIDGET_DRAG_MIME_TYPE } from '../lib/dnd'
import { rectFromPoints, rectsIntersect } from '../lib/geometry'
import { formatMeasurementLabel, type MeasurementState } from '../lib/measurement'
import { axisDocumentToScreen, generateRulerTicks } from '../lib/ruler'
import { clampSize, resizeBounds } from '../lib/sizeLimits'
import { findNode, findParent } from '../lib/tree'
import { screenToDocument } from '../lib/viewport'
import type { WidgetNode } from '../api/types'
import { useSelection } from '../state/SelectionContext'
import { useCanvasViewport } from '../state/useCanvasViewport'

// Matches canvas_items.py's MIN_WIDGET_SIZE (the live-drag UX floor --
// distinct from design/model.py::resize_widget's looser 8.0 server-side
// backstop, which should never actually bind if this is correct).
const MIN_WIDGET_SIZE = 16
const GRID_SIZE = 10
// Below this many px of mouse movement, a marquee gesture is treated
// as a plain click instead of a drag.
const MARQUEE_DRAG_THRESHOLD = 3
// Tunes how much wheel deltaY moves the zoom exponent -- a real
// tuning knob, not a proven-correct constant; flagged for a real-
// browser feel check (jsdom can't reproduce actual trackpad pinch).
const WHEEL_ZOOM_SENSITIVITY = 0.01

interface CanvasProps {
  document: { root: WidgetNode } | null
  onMoveWidget: (nodeId: string, x: number, y: number) => void
  onResizeWidget: (nodeId: string, width: number, height: number) => void
  onDropWidget: (typeId: string, x: number, y: number) => void
  onNudgeWidgets: (moves: { node_id: string; x: number; y: number }[]) => void
  // Phase 10 Round 2: multi-select copy/cut/paste/duplicate/delete/
  // z-order/group. The ones that create or free new nodes (paste,
  // duplicate, group, ungroup) return the new node ids as a Promise so
  // this component -- the only one with useSelection() in scope, see
  // the keyboard-nudge note above -- can select the result once the
  // request resolves.
  onRemoveWidgets: (nodeIds: string[]) => void
  onCopyWidgets: (nodeIds: string[]) => void
  onCutWidgets: (nodeIds: string[]) => void
  onPasteClipboard: () => Promise<string[]>
  onDuplicateWidgets: (nodeIds: string[]) => Promise<string[]>
  onGroupWidgets: (nodeIds: string[]) => Promise<string[]>
  onUngroupWidget: (nodeId: string) => Promise<string[]>
  onReparentWidget: (nodeId: string, newParentId: string, index: number | null) => void
}

function toRect(node: WidgetNode): Rect {
  return { x: node.x, y: node.y, width: node.width, height: node.height }
}

function isTextEntryElement(el: Element | null): boolean {
  if (el === null) return false
  const tag = el.tagName
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT'
}

/** react-rnd's drag/resize-start callbacks type their event as MouseEvent | TouchEvent (native or React-synthetic depending on call site) -- this reads `shiftKey` off whichever one it actually is, defaulting to false for touch (no shift-key concept there). */
function shiftKeyOf(event: unknown): boolean {
  return typeof event === 'object' && event !== null && (event as { shiftKey?: boolean }).shiftKey === true
}

/** Mirrors shiftKeyOf exactly -- same event union, same reasoning. This
 * is the Phase 10 Round 3b "Alt disables snap for this gesture"
 * modifier (the Figma/Sketch/Illustrator convention -- no desktop
 * precedent exists to consult here), read off onDrag/onDragStop/
 * onResizeStop's event. */
function altKeyOf(event: unknown): boolean {
  return typeof event === 'object' && event !== null && (event as { altKey?: boolean }).altKey === true
}

export function Canvas({
  document: doc,
  onMoveWidget,
  onResizeWidget,
  onDropWidget,
  onNudgeWidgets,
  onRemoveWidgets,
  onCopyWidgets,
  onCutWidgets,
  onPasteClipboard,
  onDuplicateWidgets,
  onGroupWidgets,
  onUngroupWidget,
  onReparentWidget,
}: CanvasProps) {
  const { selectedNodeIds, isSelected, select, selectMany, clear } = useSelection()
  const [guides, setGuides] = useState<GuideLine[]>([])
  const [marqueeStart, setMarqueeStart] = useState<{ x: number; y: number } | null>(null)
  const [marqueeRect, setMarqueeRect] = useState<Rect | null>(null)
  // A ref, not a plain local variable: it's written in
  // handleViewportMouseDown (Round 3b merged marquee-start into it --
  // see that function's own comment) and read from the mousemove/
  // mouseup listeners set up by the effect
  // below, which runs on the NEXT render after setMarqueeStart -- a
  // plain `let` would have already been reset to its initial value by
  // then, since every render creates a fresh one.
  const surfaceOffsetRef = useRef({ x: 0, y: 0 })
  // Phase 10 Round 3b: .canvas-surface's own DOM node, needed so
  // handleViewportMouseDown (below) can tell "mousedown landed on the
  // form's empty background" apart from "landed in the void" without
  // relying on event.currentTarget, which is now .canvas-viewport for
  // both cases.
  const surfaceRef = useRef<HTMLDivElement>(null)

  // Phase 10 Round 3b: live drag/resize measurement overlay + ruler
  // cursor marker state.
  const [measurement, setMeasurement] = useState<MeasurementState | null>(null)
  const [pointerDocPosition, setPointerDocPosition] = useState<{ x: number; y: number } | null>(null)
  const [viewportSize, setViewportSize] = useState({ width: 0, height: 0 })

  // Phase 10 Round 3a: infinite canvas + zoom/pan. `hasDocument` (not
  // `doc` itself) is what the viewport-wiring effects below depend on
  // -- `doc` gets a fresh object identity from the server on every
  // single mutation (every widget move, etc.), which would otherwise
  // re-subscribe the wheel listener constantly; only the null <-> real
  // transition (project closed/opened) actually needs a re-attach,
  // since that's when .canvas-viewport itself mounts/unmounts.
  const hasDocument = doc !== null
  const { zoom, pan, viewportRef, zoomIn, zoomOut, resetView, fitToScreen, zoomByFactor, panBy, setPan } =
    useCanvasViewport()
  // Space held = pan mode, mirroring the desktop canvas's own
  // Space+drag -> ScrollHandDrag toggle (design_canvas.py) -- CSS has
  // no equivalent built-in mode, so this drives disableDragging/
  // enableResizing on every <Rnd> below plus a grab/grabbing cursor
  // class on .canvas-viewport.
  const [spaceHeld, setSpaceHeld] = useState(false)
  const [isPanning, setIsPanning] = useState(false)
  const panStartRef = useRef<{ clientX: number; clientY: number; pan: { x: number; y: number } } | null>(null)

  // Keyboard shortcuts (nudge, delete, copy/cut/paste/duplicate,
  // z-order, group/ungroup): lives here (not App.tsx) because App
  // itself renders <SelectionProvider>, so App's own body can't call
  // useSelection().
  useEffect(() => {
    function handleKeyDown(event: KeyboardEvent) {
      if (doc === null) return
      if (isTextEntryElement(window.document.activeElement)) return // `document` here is the WidgetNode-tree PROP, not the DOM global -- must say window.document

      const modifier = event.ctrlKey || event.metaKey

      // Arrow-key nudge (Phase 10 Round 1) -- no modifier.
      if (!modifier && event.key.startsWith('Arrow')) {
        if (selectedNodeIds.size === 0) return
        let dx = 0
        let dy = 0
        const step = event.shiftKey ? GRID_SIZE : 1
        if (event.key === 'ArrowLeft') dx = -step
        else if (event.key === 'ArrowRight') dx = step
        else if (event.key === 'ArrowUp') dy = -step
        else if (event.key === 'ArrowDown') dy = step
        else return

        event.preventDefault()
        const moves = [...selectedNodeIds]
          .map((nodeId) => {
            const node = findNode(doc.root, nodeId)
            return node ? { node_id: nodeId, x: node.x + dx, y: node.y + dy } : null
          })
          .filter((m): m is { node_id: string; x: number; y: number } => m !== null)
        if (moves.length > 0) onNudgeWidgets(moves)
        return
      }

      // Delete/Backspace -- no modifier.
      if (!modifier && (event.key === 'Delete' || event.key === 'Backspace')) {
        if (selectedNodeIds.size === 0) return
        event.preventDefault()
        onRemoveWidgets([...selectedNodeIds])
        clear()
        return
      }

      if (!modifier) return

      // Zoom: event.code (not event.key) for the same reason the
      // Bracket-key check below does -- a US layout doesn't change
      // which physical key "=" or "-" is regardless of Shift, but
      // event.key does ("=" -> "+" with Shift), so .code is the
      // stable check. NumpadAdd/NumpadSubtract/Numpad0 cover a
      // numeric-keypad "+"/"-"/"0" too.
      if (event.code === 'Equal' || event.code === 'NumpadAdd') {
        event.preventDefault()
        zoomIn()
        return
      }
      if (event.code === 'Minus' || event.code === 'NumpadSubtract') {
        event.preventDefault()
        zoomOut()
        return
      }
      if (event.code === 'Digit0' || event.code === 'Numpad0') {
        event.preventDefault()
        resetView()
        return
      }

      // Bring-forward/send-backward/front/back: event.key changes with
      // Shift on a US layout ("]" becomes "}"), so this has to check
      // event.code (constant regardless of Shift), unlike every letter
      // shortcut below where .toLowerCase() is enough.
      if (event.code === 'BracketRight' || event.code === 'BracketLeft') {
        event.preventDefault()
        if (selectedNodeIds.size !== 1) return
        const soleId = [...selectedNodeIds][0]
        const parent = findParent(doc.root, soleId)
        if (!parent) return
        const siblings = parent.children
        const currentIndex = siblings.findIndex((s) => s.node_id === soleId)
        if (currentIndex === -1) return
        const forward = event.code === 'BracketRight'
        let newIndex: number | null
        if (event.shiftKey) {
          // Front/back: index=null appends (front, topmost paint
          // order); index=0 is always "first" regardless of shrinkage
          // once the node is removed from its own old slot.
          newIndex = forward ? null : 0
          if (forward && currentIndex === siblings.length - 1) return
          if (!forward && currentIndex === 0) return
        } else {
          // One-step swap with the next/previous sibling -- passing
          // the ORIGINAL (pre-removal) neighbor index directly is
          // correct: reparent_widget removes the node from its old
          // slot before inserting at `index`, and removing from
          // *before* that neighbor position is exactly what shifts it
          // down by one, landing the node right where the neighbor
          // used to be (verified by hand-tracing model.py's
          // reparent_widget, and by tests/test_server_api.py).
          if (forward && currentIndex === siblings.length - 1) return
          if (!forward && currentIndex === 0) return
          newIndex = forward ? currentIndex + 1 : currentIndex - 1
        }
        onReparentWidget(soleId, parent.node_id, newIndex)
        return
      }

      const key = event.key.toLowerCase()

      if (key === 'c' && !event.shiftKey) {
        event.preventDefault()
        if (selectedNodeIds.size > 0) onCopyWidgets([...selectedNodeIds])
        return
      }
      if (key === 'x' && !event.shiftKey) {
        event.preventDefault()
        if (selectedNodeIds.size > 0) {
          onCutWidgets([...selectedNodeIds])
          clear()
        }
        return
      }
      if (key === 'v' && !event.shiftKey) {
        event.preventDefault()
        void onPasteClipboard().then((newIds) => {
          if (newIds.length > 0) selectMany(newIds, false)
        })
        return
      }
      if (key === 'd' && !event.shiftKey) {
        // Ctrl/Cmd+D is the browser's own bookmark shortcut --
        // preventDefault() unconditionally, even when there's nothing
        // selected to duplicate, or the browser's binding still fires.
        event.preventDefault()
        if (selectedNodeIds.size > 0) {
          void onDuplicateWidgets([...selectedNodeIds]).then((newIds) => {
            if (newIds.length > 0) selectMany(newIds, false)
          })
        }
        return
      }
      if (key === 'g' && !event.shiftKey) {
        event.preventDefault()
        if (selectedNodeIds.size >= 2) {
          void onGroupWidgets([...selectedNodeIds]).then((newIds) => {
            if (newIds.length > 0) selectMany(newIds, false)
          })
        }
        return
      }
      if (key === 'g' && event.shiftKey) {
        event.preventDefault()
        if (selectedNodeIds.size === 1) {
          void onUngroupWidget([...selectedNodeIds][0]).then((newIds) => {
            if (newIds.length > 0) selectMany(newIds, false)
          })
        }
        return
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [
    doc,
    selectedNodeIds,
    onNudgeWidgets,
    onRemoveWidgets,
    onCopyWidgets,
    onCutWidgets,
    onPasteClipboard,
    onDuplicateWidgets,
    onGroupWidgets,
    onUngroupWidget,
    onReparentWidget,
    clear,
    selectMany,
    zoomIn,
    zoomOut,
    resetView,
  ])

  // Space-hold tracking, a SEPARATE effect from the keydown handler
  // above (mirrors the desktop canvas's own separate Space handling in
  // design_canvas.py) -- event.repeat is the DOM equivalent of Qt's
  // event.isAutoRepeat(), so a held key doesn't keep re-toggling pan
  // mode on every OS key-repeat tick.
  useEffect(() => {
    function handleSpaceDown(event: KeyboardEvent) {
      if (event.code !== 'Space' || event.repeat) return
      if (isTextEntryElement(window.document.activeElement)) return
      event.preventDefault()
      setSpaceHeld(true)
    }
    function handleSpaceUp(event: KeyboardEvent) {
      if (event.code === 'Space') setSpaceHeld(false)
    }
    window.addEventListener('keydown', handleSpaceDown)
    window.addEventListener('keyup', handleSpaceUp)
    return () => {
      window.removeEventListener('keydown', handleSpaceDown)
      window.removeEventListener('keyup', handleSpaceUp)
    }
  }, [])

  // Pan-drag mousemove/mouseup: window-level, same shape as the
  // marquee effect below, so a fast drag past the viewport edge still
  // tracks. 1 screen px of mouse movement = 1 px of pan regardless of
  // zoom -- correct because `pan` is defined in raw/unscaled px in the
  // transform (transform: translate(pan) scale(zoom), in that order).
  useEffect(() => {
    if (!isPanning) return

    function handleMouseMove(event: MouseEvent) {
      const start = panStartRef.current
      if (!start) return
      setPan({ x: start.pan.x + (event.clientX - start.clientX), y: start.pan.y + (event.clientY - start.clientY) })
    }
    function handleMouseUp() {
      setIsPanning(false)
      panStartRef.current = null
    }

    window.addEventListener('mousemove', handleMouseMove)
    window.addEventListener('mouseup', handleMouseUp)
    return () => {
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
    }
  }, [isPanning, setPan])

  // Ctrl/Cmd+wheel zooms (cursor-anchored), plain wheel/trackpad-scroll
  // pans. A native (non-React) listener with { passive: false } --
  // unlike React's onWheel synthetic prop, this is unambiguously
  // guaranteed by the DOM spec to allow preventDefault(), which is
  // needed on every branch so the browser's own native page-zoom/
  // scroll never also fires. Depends on `hasDocument`, not `doc`
  // itself or `zoom` -- see the hasDocument comment above.
  useEffect(() => {
    const node = viewportRef.current
    if (!node) return

    function handleWheel(event: WheelEvent) {
      event.preventDefault()
      if (event.ctrlKey || event.metaKey) {
        const rect = node.getBoundingClientRect()
        const anchor = { x: event.clientX - rect.left, y: event.clientY - rect.top }
        zoomByFactor(Math.exp(-event.deltaY * WHEEL_ZOOM_SENSITIVITY), anchor)
      } else {
        panBy(-event.deltaX, -event.deltaY)
      }
    }

    node.addEventListener('wheel', handleWheel, { passive: false })
    return () => node.removeEventListener('wheel', handleWheel)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasDocument, zoomByFactor, panBy])

  // Marquee mousemove/mouseup: window-level so a fast drag past the
  // canvas edge still tracks (the surface's own onMouseMove would stop
  // firing once the pointer leaves it).
  useEffect(() => {
    if (marqueeStart === null) return

    function handleMouseMove(event: MouseEvent) {
      if (marqueeStart === null) return
      const offset = surfaceOffsetRef.current
      setMarqueeRect(
        rectFromPoints(marqueeStart.x, marqueeStart.y, (event.pageX - offset.x) / zoom, (event.pageY - offset.y) / zoom),
      )
    }

    function handleMouseUp(event: MouseEvent) {
      const offset = surfaceOffsetRef.current
      const finalRect =
        marqueeStart === null
          ? null
          : rectFromPoints(marqueeStart.x, marqueeStart.y, (event.pageX - offset.x) / zoom, (event.pageY - offset.y) / zoom)
      setMarqueeStart(null)
      setMarqueeRect(null)

      const additive = event.shiftKey
      if (finalRect === null || (finalRect.width < MARQUEE_DRAG_THRESHOLD && finalRect.height < MARQUEE_DRAG_THRESHOLD)) {
        // A click, not a drag -- additive (shift) leaves selection alone; plain click clears it.
        if (!additive) clear()
        return
      }
      if (doc === null) return
      const matches = doc.root.children.filter((child) => rectsIntersect(finalRect, toRect(child))).map((c) => c.node_id)
      selectMany(matches, additive)
    }

    window.addEventListener('mousemove', handleMouseMove)
    window.addEventListener('mouseup', handleMouseUp)
    return () => {
      window.removeEventListener('mousemove', handleMouseMove)
      window.removeEventListener('mouseup', handleMouseUp)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [marqueeStart, zoom])

  // Phase 10 Round 3b: measures .canvas-viewport's own rendered size
  // for the rulers (their length in px) and Fit to Screen already
  // needed the same measurement, just read fresh per-call instead of
  // cached in state -- rulers need it as state since they re-render on
  // their own schedule, not on demand). Reacts to window resize, not
  // arbitrary layout reflow of .canvas-viewport itself (e.g. a future
  // toggleable side panel) -- deliberately not a ResizeObserver, since
  // jsdom has no native implementation and this project has already
  // been burned once by chasing a native/bleeding-edge toolchain
  // dependency (vite@8/rolldown, see CLAUDE.md's Testing section) for
  // a case the current fixed-width side-panel layout doesn't actually
  // hit -- upgradeable later if a real need appears.
  useEffect(() => {
    const node = viewportRef.current
    if (!node) return
    const measure = () => {
      const rect = node.getBoundingClientRect()
      setViewportSize({ width: rect.width, height: rect.height })
    }
    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasDocument])

  if (doc === null) {
    return <div className="panel canvas canvas-empty">No page loaded.</div>
  }

  const handleDrop = (event: React.DragEvent<HTMLDivElement>) => {
    event.preventDefault()
    const typeId = event.dataTransfer.getData(WIDGET_DRAG_MIME_TYPE)
    if (!typeId) return
    const bounds = event.currentTarget.getBoundingClientRect()
    onDropWidget(typeId, (event.clientX - bounds.left) / zoom, (event.clientY - bounds.top) / zoom)
  }

  // Phase 10 Round 3b: pan-start AND marquee-start now share this one
  // handler on .canvas-viewport (JSX can't carry two onMouseDown props
  // on the same element). Previously marquee-start lived on
  // .canvas-surface's own onMouseDown, gated on
  // event.target === event.currentTarget -- which meant a mousedown in
  // the pannable void OUTSIDE the form never reached it at all, since
  // that click's target is .canvas-viewport (or the pointer-events:none
  // .canvas-grid-layer, which passes clicks straight through to it),
  // never .canvas-surface. Now that this handler lives on the
  // viewport, the equivalent check is against BOTH possible
  // "empty canvas" targets: the viewport itself (a true void click) or
  // .canvas-surface itself via surfaceRef (a click on the form's own
  // empty background) -- an actual widget's target is neither, so it's
  // still correctly excluded either way.
  const handleViewportMouseDown = (event: React.MouseEvent<HTMLDivElement>) => {
    if (event.target !== event.currentTarget && event.target !== surfaceRef.current) return
    if (spaceHeld) {
      event.preventDefault()
      panStartRef.current = { clientX: event.clientX, clientY: event.clientY, pan }
      setIsPanning(true)
      return
    }
    const surfaceEl = surfaceRef.current
    if (!surfaceEl) return
    const bounds = surfaceEl.getBoundingClientRect()
    // Captured once per gesture (on mousedown), not recomputed every
    // mousemove -- getBoundingClientRect() is cheap, but there's no
    // reason to call it on every tick when the surface itself doesn't
    // move during a drag.
    surfaceOffsetRef.current = { x: bounds.left + window.scrollX, y: bounds.top + window.scrollY }
    const offset = surfaceOffsetRef.current
    const x = (event.pageX - offset.x) / zoom
    const y = (event.pageY - offset.y) / zoom
    setMarqueeStart({ x, y })
    setMarqueeRect({ x, y, width: 0, height: 0 })
  }

  // Ruler cursor marker: tracked only while the pointer is over the
  // viewport, independent of any drag/pan/marquee gesture. Rounded to
  // the nearest document px before committing to state (via the
  // functional setState form, bailing out when unchanged) so a
  // sub-pixel mousemove doesn't re-render the whole CanvasNode tree for
  // no visible benefit -- ruler labels are integer document-px anyway.
  const handleCanvasPointerMove = (event: React.MouseEvent<HTMLDivElement>) => {
    const node = viewportRef.current
    if (!node) return
    const rect = node.getBoundingClientRect()
    const raw = screenToDocument({ x: event.clientX - rect.left, y: event.clientY - rect.top }, { zoom, pan })
    const next = { x: Math.round(raw.x), y: Math.round(raw.y) }
    setPointerDocPosition((prev) => (prev && prev.x === next.x && prev.y === next.y ? prev : next))
  }

  const handleCanvasPointerLeave = () => setPointerDocPosition(null)

  const viewportClassName = `canvas-viewport${
    isPanning ? ' canvas-viewport-grabbing' : spaceHeld ? ' canvas-viewport-grab' : ''
  }`

  return (
    <div className="panel canvas">
      <ZoomControls
        zoom={zoom}
        onZoomIn={zoomIn}
        onZoomOut={zoomOut}
        onReset={resetView}
        onFitToScreen={() => fitToScreen(doc.root.width, doc.root.height)}
      />
      <div className="canvas-ruler-grid">
        <div className="canvas-ruler-corner" />
        <Ruler axis="x" zoom={zoom} pan={pan} lengthPx={viewportSize.width} markerDocumentPosition={pointerDocPosition?.x ?? null} />
        <Ruler axis="y" zoom={zoom} pan={pan} lengthPx={viewportSize.height} markerDocumentPosition={pointerDocPosition?.y ?? null} />
        <div
          className={viewportClassName}
          ref={viewportRef}
          onMouseDown={handleViewportMouseDown}
          onMouseMove={handleCanvasPointerMove}
          onMouseLeave={handleCanvasPointerLeave}
        >
          <div
            className="canvas-grid-layer"
            style={{ backgroundSize: `${GRID_SIZE * zoom}px ${GRID_SIZE * zoom}px`, backgroundPosition: `${pan.x}px ${pan.y}px` }}
          />
          <div
            className="canvas-surface"
            ref={surfaceRef}
            style={{
              width: doc.root.width,
              height: doc.root.height,
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
              transformOrigin: '0 0',
            }}
            onDragOver={(event) => event.preventDefault()}
            onDrop={handleDrop}
          >
            {doc.root.children
              .filter((child) => child.visible)
              .map((child) => (
                <CanvasNode
                  key={child.node_id}
                  node={child}
                  siblings={doc.root.children}
                  isSelected={isSelected}
                  onSelect={select}
                  onMoveWidget={onMoveWidget}
                  onResizeWidget={onResizeWidget}
                  onGuidesChange={setGuides}
                  onMeasurementChange={setMeasurement}
                  zoom={zoom}
                  spaceHeld={spaceHeld}
                />
              ))}
            {guides.map((guide, index) => (
              <GuideLineOverlay key={index} guide={guide} />
            ))}
            {marqueeRect && <MarqueeOverlay rect={marqueeRect} />}
            {measurement && <MeasurementOverlay measurement={measurement} zoom={zoom} />}
          </div>
        </div>
      </div>
    </div>
  )
}

function ZoomControls({
  zoom,
  onZoomIn,
  onZoomOut,
  onReset,
  onFitToScreen,
}: {
  zoom: number
  onZoomIn: () => void
  onZoomOut: () => void
  onReset: () => void
  onFitToScreen: () => void
}) {
  return (
    <div className="zoom-controls">
      <button type="button" onClick={onZoomOut} title="Zoom Out (Ctrl/Cmd -)">
        −
      </button>
      <span className="zoom-controls-readout">{Math.round(zoom * 100)}%</span>
      <button type="button" onClick={onZoomIn} title="Zoom In (Ctrl/Cmd =)">
        +
      </button>
      <button type="button" onClick={onReset} title="Reset to 100% (Ctrl/Cmd 0)">
        100%
      </button>
      <button type="button" onClick={onFitToScreen} title="Fit to Screen">
        Fit
      </button>
    </div>
  )
}

/** Phase 10 Round 3b: a horizontal (top) or vertical (left) ruler along
 * .canvas-viewport's own edge, showing document-space tick marks that
 * adapt to zoom/pan (lib/ruler.ts's generateRulerTicks) plus a marker
 * for the current mouse position. Plain DOM divs, not Canvas2D/SVG --
 * matches this file's existing GuideLineOverlay/MarqueeOverlay
 * technique, keeps tick/label colors on the existing CSS custom-
 * property tokens with zero color-space conversion, and avoids adding
 * a native-binding dependency (the `canvas` package) in a project
 * that's already been burned once by exactly that class of failure
 * (vite@8/rolldown, see CLAUDE.md's Testing section). */
function Ruler({
  axis,
  zoom,
  pan,
  lengthPx,
  markerDocumentPosition,
}: {
  axis: 'x' | 'y'
  zoom: number
  pan: { x: number; y: number }
  lengthPx: number
  markerDocumentPosition: number | null
}) {
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const ticks = useMemo(() => generateRulerTicks(axis, { zoom, pan }, lengthPx), [axis, zoom, pan.x, pan.y, lengthPx])
  const markerScreenPosition =
    markerDocumentPosition === null ? null : axisDocumentToScreen(markerDocumentPosition, { zoom, pan }, axis)
  return (
    <div className={`canvas-ruler ${axis === 'x' ? 'canvas-ruler-horizontal' : 'canvas-ruler-vertical'}`}>
      {ticks.map((tick) => (
        <div
          key={tick.documentPosition}
          className="canvas-ruler-tick"
          style={axis === 'x' ? { left: tick.screenPosition } : { top: tick.screenPosition }}
        >
          <span className="canvas-ruler-tick-label">{tick.label}</span>
        </div>
      ))}
      {markerScreenPosition !== null && (
        <div className="canvas-ruler-marker" style={axis === 'x' ? { left: markerScreenPosition } : { top: markerScreenPosition }} />
      )}
    </div>
  )
}

function GuideLineOverlay({ guide }: { guide: GuideLine }) {
  const style: React.CSSProperties =
    guide.orientation === 'vertical'
      ? { position: 'absolute', left: guide.position, top: 0, bottom: 0, width: 1 }
      : { position: 'absolute', top: guide.position, left: 0, right: 0, height: 1 }
  return <div className="alignment-guide" style={style} />
}

/** QLabel_Image (M-027, widget_registry.py) content: a real <img> once
 * image_path points at an uploaded asset, falling back to the same
 * "[Image]" placeholder text the desktop app shows for an unset/broken
 * path -- keyed by imagePath at the call site so a changed path (e.g.
 * after a re-upload) gets a fresh mount instead of sticking with a
 * stale onError-triggered `broken` flag. */
function ImageWidgetContent({ imagePath, alt }: { imagePath: string | undefined; alt: string }) {
  const [broken, setBroken] = useState(false)
  if (!imagePath || broken) {
    return <span className="canvas-node-label">[Image]</span>
  }
  return (
    <img
      className="canvas-node-image"
      src={api.assetUrl(imagePath)}
      alt={alt}
      draggable={false}
      onError={() => setBroken(true)}
    />
  )
}

function MarqueeOverlay({ rect }: { rect: Rect }) {
  return (
    <div
      className="marquee-select"
      style={{ position: 'absolute', left: rect.x, top: rect.y, width: rect.width, height: rect.height }}
    />
  )
}

/** Live x,y (drag) or width×height (resize) readout, positioned in the
 * same document-space coordinate frame as GuideLineOverlay/MarqueeOverlay
 * (a child of .canvas-surface, so it inherits the pan/zoom transform for
 * free) -- but unlike a guide LINE, this has readable TEXT that must not
 * visually grow/shrink with zoom, so it counter-scales by 1/zoom,
 * anchored at its own top-left via transformOrigin so the counter-scale
 * pivots around the position left/top already placed it at. The `+6`
 * gap below the widget is likewise divided by zoom, for the same reason
 * -- a bare document-space `+6` would render as `6 * zoom` actual screen
 * px otherwise, growing/shrinking the gap instead of holding it at a
 * constant ~6 screen px.
 *
 * Inherits the same known nested-widget coordinate-frame limitation
 * GuideLineOverlay already has (documented in CLAUDE.md's Known gaps):
 * a nested node's x/y are parent-relative, not document-absolute, so
 * this is only correctly positioned for top-level widgets today. */
function MeasurementOverlay({ measurement, zoom }: { measurement: MeasurementState; zoom: number }) {
  return (
    <div
      className="measurement-overlay"
      style={{
        position: 'absolute',
        left: measurement.x,
        top: measurement.y + measurement.height + 6 / zoom,
        transform: `scale(${1 / zoom})`,
        transformOrigin: 'top left',
      }}
    >
      {formatMeasurementLabel(measurement)}
    </div>
  )
}

function CanvasNode({
  node,
  siblings,
  isSelected,
  onSelect,
  onMoveWidget,
  onResizeWidget,
  onGuidesChange,
  onMeasurementChange,
  zoom,
  spaceHeld,
}: {
  node: WidgetNode
  siblings: WidgetNode[]
  isSelected: (nodeId: string) => boolean
  onSelect: (nodeId: string, additive: boolean) => void
  onMoveWidget: (nodeId: string, x: number, y: number) => void
  onResizeWidget: (nodeId: string, width: number, height: number) => void
  onGuidesChange: (guides: GuideLine[]) => void
  onMeasurementChange: (measurement: MeasurementState | null) => void
  zoom: number
  spaceHeld: boolean
}) {
  const selected = isSelected(node.node_id)
  const siblingRects = siblings.filter((s) => s.node_id !== node.node_id).map(toRect)
  // Phase 13 Unit 4: live drag-resize stops at the widget's own min/max
  // (react-rnd supports maxWidth/maxHeight natively); see lib/sizeLimits.ts.
  const bounds = resizeBounds(node, MIN_WIDGET_SIZE)

  return (
    <Rnd
      className={`canvas-node${selected ? ' canvas-node-selected' : ''}${node.locked ? ' canvas-node-locked' : ''}`}
      position={{ x: node.x, y: node.y }}
      size={{ width: node.width, height: node.height }}
      scale={zoom}
      minWidth={bounds.minWidth}
      minHeight={bounds.minHeight}
      maxWidth={bounds.maxWidth}
      maxHeight={bounds.maxHeight}
      disableDragging={node.locked || spaceHeld}
      enableResizing={!node.locked && !spaceHeld}
      onDragStart={(e) => onSelect(node.node_id, shiftKeyOf(e))}
      onDrag={(event, data) => {
        onMeasurementChange({ nodeId: node.node_id, kind: 'move', x: data.x, y: data.y, width: node.width, height: node.height })
        if (altKeyOf(event)) {
          // Alt suppresses live guides too -- showing a guide that then
          // won't apply at drop (see onDragStop below) would be misleading.
          onGuidesChange([])
          return
        }
        const snap = computeAlignmentSnap({ x: data.x, y: data.y, width: node.width, height: node.height }, siblingRects)
        onGuidesChange(snap.guides)
      }}
      onDragStop={(event, data) => {
        onGuidesChange([])
        onMeasurementChange(null)
        if (altKeyOf(event)) {
          // Phase 10 Round 3b: Alt (Figma/Sketch/Illustrator convention
          // -- no desktop precedent exists) bypasses both grid snap and
          // alignment-guide snap for this one gesture, committing the
          // raw position for pixel-perfect freeform placement.
          onMoveWidget(node.node_id, data.x, data.y)
          return
        }
        const snap = computeAlignmentSnap({ x: data.x, y: data.y, width: node.width, height: node.height }, siblingRects)
        const finalX = snap.guides.some((g) => g.orientation === 'vertical') ? snap.x : snapToGrid(data.x, GRID_SIZE)
        const finalY = snap.guides.some((g) => g.orientation === 'horizontal') ? snap.y : snapToGrid(data.y, GRID_SIZE)
        onMoveWidget(node.node_id, finalX, finalY)
      }}
      onResizeStart={(e) => onSelect(node.node_id, shiftKeyOf(e))}
      onResize={(_event, _direction, elementRef, _delta, position) => {
        onMeasurementChange({
          nodeId: node.node_id,
          kind: 'resize',
          x: position.x,
          y: position.y,
          width: parseFloat(elementRef.style.width),
          height: parseFloat(elementRef.style.height),
        })
      }}
      onResizeStop={(event, _direction, elementRef, _delta, position) => {
        onMeasurementChange(null)
        const rawWidth = parseFloat(elementRef.style.width)
        const rawHeight = parseFloat(elementRef.style.height)
        // MIN_WIDGET_SIZE clamping stays unconditional even under Alt --
        // it's a UX floor against degenerate 0-size widgets, unrelated
        // to snapping, so Alt must not bypass it.
        const width = altKeyOf(event) ? rawWidth : snapToGrid(rawWidth, GRID_SIZE)
        const height = altKeyOf(event) ? rawHeight : snapToGrid(rawHeight, GRID_SIZE)
        // Phase 13 Unit 4: the widget's own min/max limits are re-applied
        // AFTER the grid snap (snapping 95 -> 100 could otherwise exceed a
        // max of 95), and likewise are not an Alt-bypassable snap rule.
        const clamped = clampSize(node, Math.max(MIN_WIDGET_SIZE, width), Math.max(MIN_WIDGET_SIZE, height))
        onResizeWidget(node.node_id, clamped.width, clamped.height)
        if (position.x !== node.x || position.y !== node.y) {
          onMoveWidget(node.node_id, position.x, position.y)
        }
      }}
    >
      <div
        className="canvas-node-hit-area"
        onClick={(event) => {
          // Selection normally already happened in onDragStart above,
          // which -- confirmed by reading react-draggable's source --
          // fires on every mousedown, before this onClick ever runs.
          // Calling onSelect() again here is NOT safely redundant for
          // the additive (shift) case: select(id, true) toggles, so a
          // second call for the same id would immediately undo the
          // first (found by an actual failing test, not reasoned
          // about in the abstract).
          //
          // EXCEPT when the widget is locked: react-rnd's
          // disableDragging means onDragStart never fires at all (see
          // this file's header comment), so onClick is the only place
          // a locked widget can ever get selected -- safe to call here
          // specifically because the double-toggle risk above requires
          // onDragStart to have already fired first, which it can't
          // for a locked widget.
          if (node.locked) onSelect(node.node_id, event.shiftKey)
          // Always still needed: stop the click from bubbling to
          // canvas-surface, where it would otherwise be read as an
          // empty-canvas click and clear the selection this gesture
          // just set (or, for a locked widget, is about to set).
          event.stopPropagation()
        }}
      >
        {node.widget_type === 'QLabel_Image' ? (
          <ImageWidgetContent
            key={node.properties.image_path as string}
            imagePath={node.properties.image_path as string | undefined}
            alt={node.object_name}
          />
        ) : (
          <span className="canvas-node-label">
            {(node.properties.text as string | undefined) ?? node.object_name}
          </span>
        )}
        {node.children
          .filter((child) => child.visible)
          .map((child) => (
            <CanvasNode
              key={child.node_id}
              node={child}
              siblings={node.children}
              isSelected={isSelected}
              onSelect={onSelect}
              onMoveWidget={onMoveWidget}
              onResizeWidget={onResizeWidget}
              onGuidesChange={onGuidesChange}
              onMeasurementChange={onMeasurementChange}
              zoom={zoom}
              spaceHeld={spaceHeld}
            />
          ))}
      </div>
    </Rnd>
  )
}
