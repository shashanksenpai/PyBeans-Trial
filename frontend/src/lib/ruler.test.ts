import { describe, expect, it } from 'vitest'
import { MAX_ZOOM, MIN_ZOOM, type Viewport } from './viewport'
import {
  DEFAULT_MIN_TICK_SPACING_PX,
  axisDocumentToScreen,
  axisScreenToDocument,
  chooseTickInterval,
  generateRulerTicks,
} from './ruler'

describe('chooseTickInterval', () => {
  it('picks a nice 1/2/5 x 10^n interval at 100% zoom', () => {
    // rawInterval = 50/1 = 50 -> magnitude 10 -> candidates 10,20,50 -> first >= 50 is 50
    expect(chooseTickInterval(1)).toBe(50)
  })

  it('picks a larger interval when zoomed out', () => {
    // rawInterval = 50/0.1 = 500 -> magnitude 100 -> candidates 100,200,500 -> 500
    expect(chooseTickInterval(0.1)).toBe(500)
  })

  it('picks a smaller interval when zoomed in', () => {
    // rawInterval = 50/4 = 12.5 -> magnitude 10 -> candidates 10,20,50 -> first >= 12.5 is 20
    expect(chooseTickInterval(4)).toBe(20)
  })

  it('holds chosen_interval * zoom >= minScreenSpacingPx across the full zoom range', () => {
    for (let zoom = MIN_ZOOM; zoom <= MAX_ZOOM; zoom += 0.13) {
      const interval = chooseTickInterval(zoom)
      expect(interval * zoom).toBeGreaterThanOrEqual(DEFAULT_MIN_TICK_SPACING_PX - 1e-9)
    }
  })
})

describe('axisScreenToDocument / axisDocumentToScreen', () => {
  it('round-trips on the x axis', () => {
    const viewport: Viewport = { zoom: 1.5, pan: { x: 20, y: -30 } }
    const screen = axisDocumentToScreen(88, viewport, 'x')
    expect(axisScreenToDocument(screen, viewport, 'x')).toBeCloseTo(88)
  })

  it('round-trips on the y axis independently of x pan', () => {
    const viewport: Viewport = { zoom: 0.5, pan: { x: 999, y: 10 } }
    const screen = axisDocumentToScreen(40, viewport, 'y')
    expect(axisScreenToDocument(screen, viewport, 'y')).toBeCloseTo(40)
  })
})

describe('generateRulerTicks', () => {
  it('generates ticks pinned to fixed document multiples at zoom=1, pan=0', () => {
    const viewport: Viewport = { zoom: 1, pan: { x: 0, y: 0 } }
    const ticks = generateRulerTicks('x', viewport, 200)
    expect(ticks.length).toBeGreaterThan(0)
    for (const tick of ticks) {
      expect(tick.documentPosition % 50).toBe(0)
      expect(tick.screenPosition).toBe(tick.documentPosition) // zoom=1, pan=0 -> identity
    }
  })

  it('keeps ticks pinned to the same document multiples after panning (only screen position moves)', () => {
    const base: Viewport = { zoom: 1, pan: { x: 0, y: 0 } }
    const panned: Viewport = { zoom: 1, pan: { x: 37, y: 0 } }
    const baseTicks = generateRulerTicks('x', base, 300).map((t) => t.documentPosition)
    const pannedTicks = generateRulerTicks('x', panned, 300).map((t) => t.documentPosition)
    // The panned viewport shows a shifted document range, but any
    // document multiple of 50 visible in both must be the SAME value
    // in both lists -- ticks don't get redefined relative to the
    // visible edge.
    const overlap = baseTicks.filter((v) => pannedTicks.includes(v))
    expect(overlap.length).toBeGreaterThan(0)
  })

  it('returns exactly the single boundary tick for a degenerate (zero) viewport length', () => {
    // startDoc === endDoc === 0 here, so firstIndex === lastIndex === 0 --
    // one tick at the single visible document point, not an empty array.
    const viewport: Viewport = { zoom: 1, pan: { x: 0, y: 0 } }
    expect(generateRulerTicks('x', viewport, 0)).toEqual([{ documentPosition: 0, screenPosition: 0, label: '0' }])
  })
})
