import { describe, expect, it } from 'vitest'
import { computeAlignmentSnap, snapToGrid, type Rect } from './alignment'

describe('snapToGrid', () => {
  it('rounds to the nearest multiple of gridSize', () => {
    expect(snapToGrid(23, 10)).toBe(20)
    expect(snapToGrid(27, 10)).toBe(30)
  })

  it('returns the value unchanged when gridSize is zero or negative', () => {
    expect(snapToGrid(23.4, 0)).toBe(23.4)
    expect(snapToGrid(23.4, -5)).toBe(23.4)
  })
})

describe('computeAlignmentSnap', () => {
  const other: Rect = { x: 100, y: 100, width: 50, height: 20 } // left=100 centerX=125 right=150; top=100 centerY=110 bottom=120

  it('snaps to a nearby left edge within threshold', () => {
    // Narrow (width=10) so moving's own centerX/right stay far from
    // every one of other's landmarks -- left-left is the only viable match.
    const moving: Rect = { x: 104, y: 300, width: 10, height: 20 }
    const result = computeAlignmentSnap(moving, [other])
    expect(result.x).toBe(100)
    expect(result.guides).toContainEqual({ orientation: 'vertical', position: 100 })
  })

  it('does not snap when nothing is within threshold', () => {
    const moving: Rect = { x: 500, y: 500, width: 40, height: 20 }
    const result = computeAlignmentSnap(moving, [other])
    expect(result.x).toBe(500)
    expect(result.y).toBe(500)
    expect(result.guides).toEqual([])
  })

  it('resolves x and y independently, each from the single closest match', () => {
    const moving: Rect = { x: 103, y: 118, width: 10, height: 20 }
    const result = computeAlignmentSnap(moving, [other])
    expect(result.x).toBe(100) // snapped left-to-left (dx=-3, only candidate)
    expect(result.y).toBe(120) // snapped top-to-bottom (dx=+2, only candidate)
    expect(result.guides).toHaveLength(2)
  })

  it('picks the closest of multiple candidates on the same axis', () => {
    const nearer: Rect = { x: 100, y: 0, width: 10, height: 10 } // left=100
    const farther: Rect = { x: 97, y: 0, width: 10, height: 10 } // left=97
    const moving: Rect = { x: 99, y: 300, width: 20, height: 20 } // left=99, closer to 100 (dx=1) than 97 (dx=-2)
    const result = computeAlignmentSnap(moving, [nearer, farther])
    expect(result.x).toBe(100)
  })

  it('respects a custom threshold', () => {
    // A wide, single-landmark-per-axis "other" so only one match is
    // ever possible regardless of threshold -- isolates the threshold
    // behavior itself from which-edge-wins behavior.
    const wideOther: Rect = { x: 100, y: 0, width: 200, height: 10 } // left=100 centerX=200 right=300
    const moving: Rect = { x: 108, y: 300, width: 10, height: 20 } // left=108, dx=-8 from wideOther's left
    expect(computeAlignmentSnap(moving, [wideOther], 6).x).toBe(108) // outside a 6px threshold
    expect(computeAlignmentSnap(moving, [wideOther], 10).x).toBe(100) // within a wider threshold
  })
})
