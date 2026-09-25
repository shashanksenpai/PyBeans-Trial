/**
 * Zoom/pan state for the infinite canvas (Phase 10 Round 3a) -- a
 * standalone hook, not a Context, same shape as ./useTheme.ts.
 * Deliberately NOT a Context: unlike SelectionContext (read by
 * Canvas/ObjectHierarchy/PropertyInspector alike), only Canvas.tsx's
 * own subtree ever needs zoom/pan -- introducing a Context here would
 * be a new architectural layer for a sharing problem that doesn't
 * exist yet.
 *
 * Owns state + pure transforms only; Canvas.tsx keeps owning all DOM
 * event wiring (wheel listener, space-key tracking, pan-drag mouse
 * handlers) that call into these setters, exactly like it already
 * owns its own marquee/keyboard listeners.
 */
import { useCallback, useRef, useState } from 'react'
import {
  DEFAULT_VIEWPORT,
  clampZoom,
  computeAnchoredZoomPan,
  computeFitToScreen,
  zoomIn as stepZoomIn,
  zoomOut as stepZoomOut,
  type Point,
  type Viewport,
} from '../lib/viewport'

export interface UseCanvasViewportResult {
  zoom: number
  pan: { x: number; y: number }
  viewportRef: React.RefObject<HTMLDivElement>
  zoomIn: () => void
  zoomOut: () => void
  resetView: () => void
  fitToScreen: (formWidth: number, formHeight: number) => void
  zoomAtPoint: (newZoom: number, anchor: Point) => void
  /** Multiplies the CURRENT zoom by `factor` (read via the setState
   * updater, so it's always fresh -- unlike zoomAtPoint, callers never
   * need their own closure-captured zoom value). This is what the
   * continuous Ctrl/Cmd+wheel handler uses, specifically so its effect
   * doesn't need `zoom` in its dependency array and re-subscribe its
   * native listener on every tick of a zoom gesture. */
  zoomByFactor: (factor: number, anchor: Point) => void
  panBy: (dx: number, dy: number) => void
  setPan: (pan: { x: number; y: number }) => void
}

export function useCanvasViewport(): UseCanvasViewportResult {
  const [viewport, setViewport] = useState<Viewport>(DEFAULT_VIEWPORT)
  const viewportRef = useRef<HTMLDivElement>(null)

  // Falls back to (0,0) if the ref isn't mounted yet -- zoomIn/zoomOut
  // still change the zoom correctly, just without centering, which
  // only matters before the first paint.
  const centerAnchor = useCallback((): Point => {
    const rect = viewportRef.current?.getBoundingClientRect()
    return rect ? { x: rect.width / 2, y: rect.height / 2 } : { x: 0, y: 0 }
  }, [])

  const zoomAtPoint = useCallback((newZoom: number, anchor: Point) => {
    setViewport((current) => {
      const zoom = clampZoom(newZoom)
      return { zoom, pan: computeAnchoredZoomPan(current, zoom, anchor) }
    })
  }, [])

  const zoomByFactor = useCallback((factor: number, anchor: Point) => {
    setViewport((current) => {
      const zoom = clampZoom(current.zoom * factor)
      return { zoom, pan: computeAnchoredZoomPan(current, zoom, anchor) }
    })
  }, [])

  const zoomIn = useCallback(() => {
    setViewport((current) => {
      const zoom = stepZoomIn(current.zoom)
      return { zoom, pan: computeAnchoredZoomPan(current, zoom, centerAnchor()) }
    })
  }, [centerAnchor])

  const zoomOut = useCallback(() => {
    setViewport((current) => {
      const zoom = stepZoomOut(current.zoom)
      return { zoom, pan: computeAnchoredZoomPan(current, zoom, centerAnchor()) }
    })
  }, [centerAnchor])

  // Resets zoom AND pan together, not zoom alone -- a zoom-only reset
  // could still leave the form scrolled out of view, defeating the
  // point of a "get me back to sane" shortcut.
  const resetView = useCallback(() => setViewport(DEFAULT_VIEWPORT), [])

  const fitToScreen = useCallback((formWidth: number, formHeight: number) => {
    const rect = viewportRef.current?.getBoundingClientRect()
    if (!rect) return
    setViewport(computeFitToScreen({ viewportWidth: rect.width, viewportHeight: rect.height, formWidth, formHeight }))
  }, [])

  const panBy = useCallback((dx: number, dy: number) => {
    setViewport((current) => ({ ...current, pan: { x: current.pan.x + dx, y: current.pan.y + dy } }))
  }, [])

  const setPan = useCallback((pan: { x: number; y: number }) => {
    setViewport((current) => ({ ...current, pan }))
  }, [])

  return {
    zoom: viewport.zoom,
    pan: viewport.pan,
    viewportRef,
    zoomIn,
    zoomOut,
    resetView,
    fitToScreen,
    zoomAtPoint,
    zoomByFactor,
    panBy,
    setPan,
  }
}
