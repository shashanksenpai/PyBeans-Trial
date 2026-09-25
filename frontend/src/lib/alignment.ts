/**
 * Grid snapping (M-013) and alignment guide detection (M-012).
 *
 * Direct TS port of pybeans/design/alignment.py -- kept byte-for-byte
 * equivalent in behavior (not just "similar") so the browser canvas's
 * live drag/resize feedback matches the desktop canvas exactly. Pure
 * geometry, no DOM/React types in or out, same reason the Python
 * original stays framework-agnostic: testable directly, called into
 * by the canvas component during a drag (see components/Canvas.tsx,
 * Phase 9 Unit 3).
 */

export function snapToGrid(value: number, gridSize: number): number {
  if (gridSize <= 0) return value
  return Math.round(value / gridSize) * gridSize
}

export interface Rect {
  x: number
  y: number
  width: number
  height: number
}

export function left(r: Rect): number {
  return r.x
}
export function right(r: Rect): number {
  return r.x + r.width
}
export function top(r: Rect): number {
  return r.y
}
export function bottom(r: Rect): number {
  return r.y + r.height
}
export function centerX(r: Rect): number {
  return r.x + r.width / 2
}
export function centerY(r: Rect): number {
  return r.y + r.height / 2
}

export interface GuideLine {
  orientation: 'vertical' | 'horizontal'
  position: number
}

export interface SnapResult {
  x: number
  y: number
  guides: GuideLine[]
}

const DEFAULT_THRESHOLD = 6.0

/**
 * Checks `moving`'s edges/centers against every rect in `others`.
 * Returns an adjusted (x, y) that aligns with the nearest match within
 * `threshold` px on each axis independently, plus the guide lines to
 * draw for whichever alignments were used.
 *
 * Horizontal and vertical snapping are resolved independently, and
 * only the single closest match per axis wins (mirrors the familiar
 * Qt Designer / slide-editor alignment-guide behaviour) -- exactly
 * mirroring pybeans/design/alignment.py::compute_alignment_snap.
 */
export function computeAlignmentSnap(
  moving: Rect,
  others: Rect[],
  threshold: number = DEFAULT_THRESHOLD,
): SnapResult {
  let bestDx: number | null = null
  let bestDxGuide: GuideLine | null = null
  let bestDy: number | null = null
  let bestDyGuide: GuideLine | null = null

  const movingEdgesX = [left(moving), centerX(moving), right(moving)]
  const movingEdgesY = [top(moving), centerY(moving), bottom(moving)]

  for (const other of others) {
    const otherEdgesX = [left(other), centerX(other), right(other)]
    const otherEdgesY = [top(other), centerY(other), bottom(other)]

    for (const mVal of movingEdgesX) {
      for (const oVal of otherEdgesX) {
        const dx = oVal - mVal
        if (Math.abs(dx) <= threshold && (bestDx === null || Math.abs(dx) < Math.abs(bestDx))) {
          bestDx = dx
          bestDxGuide = { orientation: 'vertical', position: oVal }
        }
      }
    }

    for (const mVal of movingEdgesY) {
      for (const oVal of otherEdgesY) {
        const dy = oVal - mVal
        if (Math.abs(dy) <= threshold && (bestDy === null || Math.abs(dy) < Math.abs(bestDy))) {
          bestDy = dy
          bestDyGuide = { orientation: 'horizontal', position: oVal }
        }
      }
    }
  }

  const newX = moving.x + (bestDx ?? 0)
  const newY = moving.y + (bestDy ?? 0)
  const guides = [bestDxGuide, bestDyGuide].filter((g): g is GuideLine => g !== null)
  return { x: newX, y: newY, guides }
}
