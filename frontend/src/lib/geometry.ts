/**
 * Pure geometry helpers for the canvas -- no DOM/React types in or
 * out, same convention as lib/alignment.ts, for the same reason: this
 * is what marquee-select's mouseup handler calls to decide which
 * top-level widgets a drawn rectangle covers.
 */
import type { Rect } from './alignment'

/** Axis-aligned bounding-box intersection test (touching edges count as intersecting). */
export function rectsIntersect(a: Rect, b: Rect): boolean {
  return a.x <= b.x + b.width && a.x + a.width >= b.x && a.y <= b.y + b.height && a.y + a.height >= b.y
}

/** Normalizes two arbitrary corner points (a marquee drag can go in any direction) into a Rect with non-negative width/height. */
export function rectFromPoints(x1: number, y1: number, x2: number, y2: number): Rect {
  return {
    x: Math.min(x1, x2),
    y: Math.min(y1, y2),
    width: Math.abs(x2 - x1),
    height: Math.abs(y2 - y1),
  }
}
