import { describe, expect, it } from 'vitest'
import { clampDimension, clampSize, resizeBounds, resolveLimits } from './sizeLimits'

const none = { min_width: null, max_width: null, min_height: null, max_height: null }

describe('resolveLimits', () => {
  it('treats a node without limits as unconstrained', () => {
    expect(resolveLimits(none)).toEqual({ minWidth: null, maxWidth: null, minHeight: null, maxHeight: null })
  })

  it('passes valid limits through', () => {
    expect(resolveLimits({ min_width: 50, max_width: 200, min_height: 10, max_height: 80 })).toEqual({
      minWidth: 50,
      maxWidth: 200,
      minHeight: 10,
      maxHeight: 80,
    })
  })

  it('degrades unusable values to no limit, like the Python helper', () => {
    const bad = { min_width: 0, max_width: -5, min_height: Number.NaN, max_height: Infinity }
    expect(resolveLimits(bad)).toEqual({ minWidth: null, maxWidth: null, minHeight: null, maxHeight: null })
  })

  it('resolves min > max with the minimum winning (the max is raised to meet it)', () => {
    const got = resolveLimits({ ...none, min_width: 200, max_width: 100 })
    expect([got.minWidth, got.maxWidth]).toEqual([200, 200])
  })
})

describe('clampDimension / clampSize', () => {
  it('bounds a value to [min, max] and skips null bounds', () => {
    expect(clampDimension(50, 60, 100)).toBe(60)
    expect(clampDimension(150, 60, 100)).toBe(100)
    expect(clampDimension(80, 60, 100)).toBe(80)
    expect(clampDimension(150, null, null)).toBe(150)
  })

  it('clamps each axis independently and leaves an unconstrained node alone', () => {
    expect(clampSize({ ...none, max_width: 120, min_height: 40 }, 500, 10)).toEqual({ width: 120, height: 40 })
    expect(clampSize(none, 500, 10)).toEqual({ width: 500, height: 10 })
  })
})

describe('resizeBounds', () => {
  it('uses just the canvas floor when there are no limits, with no max', () => {
    expect(resizeBounds(none, 16)).toEqual({ minWidth: 16, minHeight: 16, maxWidth: undefined, maxHeight: undefined })
  })

  it('lets a min limit raise the floor and passes the max through', () => {
    expect(resizeBounds({ ...none, min_width: 80, max_width: 200, max_height: 90 }, 16)).toEqual({
      minWidth: 80,
      minHeight: 16,
      maxWidth: 200,
      maxHeight: 90,
    })
  })

  it('never hands react-rnd a min larger than the max: a max below the floor wins', () => {
    const bounds = resizeBounds({ ...none, max_width: 10, max_height: 8 }, 16)
    expect([bounds.minWidth, bounds.maxWidth]).toEqual([10, 10])
    expect([bounds.minHeight, bounds.maxHeight]).toEqual([8, 8])
  })
})
