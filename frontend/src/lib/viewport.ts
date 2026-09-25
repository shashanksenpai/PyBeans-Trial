/**
 * Pure zoom/pan math for the infinite canvas (Phase 10 Round 3a) -- no
 * DOM/React types in or out, same convention as lib/alignment.ts and
 * lib/geometry.ts. No desktop precedent exists for any of this (the
 * PySide6 canvas has no zoom bounds, no fit-to-screen, and its
 * cursor-anchored zoom relies on Qt's built-in
 * QGraphicsView.setTransformationAnchor(AnchorUnderMouse), which CSS
 * has no equivalent for -- computeAnchoredZoomPan below is the manual
 * replacement).
 *
 * "Screen space" throughout this file means relative to the pannable
 * `.canvas-viewport` element's own top-left corner (e.g.
 * clientX/clientY minus that element's getBoundingClientRect().left/
 * top) -- NOT relative to .canvas-surface, whose own rect already
 * moves with pan/zoom (so callers reading a live getBoundingClientRect
 * never need to separately account for pan themselves).
 *
 * "Document space" is the same coordinate system WidgetNode.x/y/width/
 * height and every existing pure function in this codebase (alignment.ts,
 * geometry.ts) already operate in.
 */

export interface Viewport {
  zoom: number
  pan: { x: number; y: number }
}

export const DEFAULT_VIEWPORT: Viewport = { zoom: 1, pan: { x: 0, y: 0 } }

// Desktop has no zoom bounds at all (confirmed by reading
// design_canvas.py's zoom_by/wheelEvent) -- deliberately not copied
// here. An unbounded CSS `scale` is a real footgun a Qt view doesn't
// have (blurry/huge DOM at extreme zoom), so these are a considered
// improvement, not an oversight.
export const MIN_ZOOM = 0.1
export const MAX_ZOOM = 4

// Desktop has two different, never-unified step constants (1.2x
// toolbar buttons, 1.15x Ctrl+wheel -- design_canvas.py:131,197,201).
// Deliberately unified into one here rather than reproducing that
// inconsistency.
export const ZOOM_STEP_FACTOR = 1.2

export function clampZoom(zoom: number): number {
  return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom))
}

export function zoomIn(zoom: number): number {
  return clampZoom(zoom * ZOOM_STEP_FACTOR)
}

export function zoomOut(zoom: number): number {
  return clampZoom(zoom / ZOOM_STEP_FACTOR)
}

export interface Point {
  x: number
  y: number
}

export function screenToDocument(point: Point, viewport: Viewport): Point {
  return {
    x: (point.x - viewport.pan.x) / viewport.zoom,
    y: (point.y - viewport.pan.y) / viewport.zoom,
  }
}

export function documentToScreen(point: Point, viewport: Viewport): Point {
  return {
    x: point.x * viewport.zoom + viewport.pan.x,
    y: point.y * viewport.zoom + viewport.pan.y,
  }
}

/**
 * The manual equivalent of Qt's setTransformationAnchor(AnchorUnderMouse):
 * given the viewport's current state, a new zoom factor, and a screen-space
 * anchor point (typically the cursor), returns the pan that keeps the
 * document-space point currently under the anchor still under it after
 * the zoom change.
 *
 * Derivation: the document point under `anchor` before the change is
 * docP = (anchor - pan) / zoom. Solving anchor == docP * newZoom + newPan
 * for newPan gives newPan = anchor - (anchor - pan) * (newZoom / zoom).
 */
export function computeAnchoredZoomPan(viewport: Viewport, newZoom: number, anchor: Point): Point {
  const ratio = newZoom / viewport.zoom
  return {
    x: anchor.x - (anchor.x - viewport.pan.x) * ratio,
    y: anchor.y - (anchor.y - viewport.pan.y) * ratio,
  }
}

export interface FitToScreenInput {
  viewportWidth: number
  viewportHeight: number
  formWidth: number
  formHeight: number
  padding?: number
}

const DEFAULT_FIT_PADDING = 40

/** No desktop precedent exists for this (grepped the whole pybeans/ui/
 * tree, zero matches) -- new territory. Deliberately allowed to zoom
 * in past 100% for a form smaller than the viewport, since that's
 * what "fit to screen" literally promises; still clamped by
 * MIN_ZOOM/MAX_ZOOM like every other zoom change. */
export function computeFitToScreen(input: FitToScreenInput): Viewport {
  const padding = input.padding ?? DEFAULT_FIT_PADDING
  const availableWidth = Math.max(input.viewportWidth - padding * 2, 1)
  const availableHeight = Math.max(input.viewportHeight - padding * 2, 1)
  const zoom = clampZoom(Math.min(availableWidth / input.formWidth, availableHeight / input.formHeight))
  return {
    zoom,
    pan: {
      x: (input.viewportWidth - input.formWidth * zoom) / 2,
      y: (input.viewportHeight - input.formHeight * zoom) / 2,
    },
  }
}
