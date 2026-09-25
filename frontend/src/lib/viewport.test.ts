import { describe, expect, it } from 'vitest'
import {
  MAX_ZOOM,
  MIN_ZOOM,
  ZOOM_STEP_FACTOR,
  clampZoom,
  computeAnchoredZoomPan,
  computeFitToScreen,
  documentToScreen,
  screenToDocument,
  zoomIn,
  zoomOut,
  type Viewport,
} from './viewport'

describe('clampZoom', () => {
  it('clamps below MIN_ZOOM up to MIN_ZOOM', () => {
    expect(clampZoom(0.01)).toBe(MIN_ZOOM)
  })

  it('clamps above MAX_ZOOM down to MAX_ZOOM', () => {
    expect(clampZoom(999)).toBe(MAX_ZOOM)
  })

  it('passes an in-range value through unchanged', () => {
    expect(clampZoom(1.5)).toBe(1.5)
  })
})

describe('zoomIn/zoomOut', () => {
  it('multiplies/divides by ZOOM_STEP_FACTOR', () => {
    expect(zoomIn(1)).toBeCloseTo(ZOOM_STEP_FACTOR)
    expect(zoomOut(1)).toBeCloseTo(1 / ZOOM_STEP_FACTOR)
  })

  it('stays pinned at the boundary instead of drifting past it', () => {
    expect(zoomIn(MAX_ZOOM)).toBe(MAX_ZOOM)
    expect(zoomOut(MIN_ZOOM)).toBe(MIN_ZOOM)
  })
})

describe('screenToDocument / documentToScreen', () => {
  it('round-trips as identity at zoom=1, pan=(0,0) -- matches pre-3a behavior exactly', () => {
    const viewport: Viewport = { zoom: 1, pan: { x: 0, y: 0 } }
    expect(screenToDocument({ x: 42, y: 17 }, viewport)).toEqual({ x: 42, y: 17 })
    expect(documentToScreen({ x: 42, y: 17 }, viewport)).toEqual({ x: 42, y: 17 })
  })

  it('accounts for zoom and pan together', () => {
    const viewport: Viewport = { zoom: 2, pan: { x: 30, y: 40 } }
    // screen 130,140 -> document (130-30)/2, (140-40)/2 = 50,50
    expect(screenToDocument({ x: 130, y: 140 }, viewport)).toEqual({ x: 50, y: 50 })
    expect(documentToScreen({ x: 50, y: 50 }, viewport)).toEqual({ x: 130, y: 140 })
  })

  it('round-trips at a fractional zoom', () => {
    const viewport: Viewport = { zoom: 0.5, pan: { x: -10, y: 5 } }
    const doc = { x: 88, y: -12 }
    const screen = documentToScreen(doc, viewport)
    expect(screenToDocument(screen, viewport)).toEqual(doc)
  })
})

describe('computeAnchoredZoomPan', () => {
  it('matches a hand-computed case', () => {
    const viewport: Viewport = { zoom: 1, pan: { x: 0, y: 0 } }
    expect(computeAnchoredZoomPan(viewport, 2, { x: 100, y: 100 })).toEqual({ x: -100, y: -100 })
  })

  it('keeps the document-space point under the anchor fixed on screen (the actual contract)', () => {
    const viewport: Viewport = { zoom: 1.3, pan: { x: 12, y: -8 } }
    const anchor = { x: 240, y: 90 }
    const docPointUnderAnchorBefore = screenToDocument(anchor, viewport)

    const newZoom = 2.6
    const newPan = computeAnchoredZoomPan(viewport, newZoom, anchor)
    const docPointUnderAnchorAfter = screenToDocument(anchor, { zoom: newZoom, pan: newPan })

    expect(docPointUnderAnchorAfter.x).toBeCloseTo(docPointUnderAnchorBefore.x)
    expect(docPointUnderAnchorAfter.y).toBeCloseTo(docPointUnderAnchorBefore.y)
  })
})

describe('computeFitToScreen', () => {
  it('fits a form smaller than the viewport, zooming in and centering it', () => {
    const result = computeFitToScreen({ viewportWidth: 1000, viewportHeight: 800, formWidth: 400, formHeight: 300 })
    // availW=920, availH=720 -> ratios 2.3, 2.4 -> zoom = min = 2.3
    expect(result.zoom).toBeCloseTo(2.3)
    expect(result.pan.x).toBeCloseTo((1000 - 400 * result.zoom) / 2)
    expect(result.pan.y).toBeCloseTo((800 - 300 * result.zoom) / 2)
  })

  it('fits a form larger than the viewport, zooming out', () => {
    const result = computeFitToScreen({ viewportWidth: 500, viewportHeight: 400, formWidth: 2000, formHeight: 1000 })
    expect(result.zoom).toBeLessThan(1)
  })

  it('clamps to MAX_ZOOM for a tiny form in a huge viewport', () => {
    const result = computeFitToScreen({ viewportWidth: 4000, viewportHeight: 4000, formWidth: 10, formHeight: 10 })
    expect(result.zoom).toBe(MAX_ZOOM)
  })
})
