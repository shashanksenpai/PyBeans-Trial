import { describe, expect, it } from 'vitest'
import { rectFromPoints, rectsIntersect } from './geometry'

describe('rectsIntersect', () => {
  const base = { x: 100, y: 100, width: 50, height: 50 } // 100-150, 100-150

  it('detects overlapping rects', () => {
    expect(rectsIntersect(base, { x: 120, y: 120, width: 50, height: 50 })).toBe(true)
  })

  it('detects non-overlapping rects', () => {
    expect(rectsIntersect(base, { x: 300, y: 300, width: 10, height: 10 })).toBe(false)
  })

  it('treats exactly-touching edges as intersecting', () => {
    expect(rectsIntersect(base, { x: 150, y: 100, width: 20, height: 20 })).toBe(true)
  })

  it('detects one rect fully containing another', () => {
    const big = { x: 0, y: 0, width: 1000, height: 1000 }
    expect(rectsIntersect(big, base)).toBe(true)
    expect(rectsIntersect(base, big)).toBe(true)
  })

  it('is symmetric', () => {
    const other = { x: 120, y: 120, width: 50, height: 50 }
    expect(rectsIntersect(base, other)).toBe(rectsIntersect(other, base))
  })
})

describe('rectFromPoints', () => {
  it('normalizes points dragged top-left to bottom-right', () => {
    expect(rectFromPoints(10, 10, 60, 40)).toEqual({ x: 10, y: 10, width: 50, height: 30 })
  })

  it('normalizes points dragged bottom-right to top-left', () => {
    expect(rectFromPoints(60, 40, 10, 10)).toEqual({ x: 10, y: 10, width: 50, height: 30 })
  })

  it('normalizes points dragged in the other two diagonal directions', () => {
    expect(rectFromPoints(60, 10, 10, 40)).toEqual({ x: 10, y: 10, width: 50, height: 30 })
    expect(rectFromPoints(10, 40, 60, 10)).toEqual({ x: 10, y: 10, width: 50, height: 30 })
  })

  it('returns a zero-size rect for a click with no movement', () => {
    expect(rectFromPoints(5, 5, 5, 5)).toEqual({ x: 5, y: 5, width: 0, height: 0 })
  })
})
