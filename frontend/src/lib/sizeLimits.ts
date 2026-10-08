/**
 * Phase 13 Unit 4: per-widget min/max width-height -- the client-side
 * mirror of pybeans/design/size_limits.py. Kept behaviorally identical to
 * the Python helper (same sanitizing, same "min wins" resolution of a
 * min > max pair) so the browser canvas stops a drag exactly where the
 * server would clamp it; the server stays authoritative either way.
 *
 * Pure -- no DOM, no React -- like alignment.ts/viewport.ts.
 */
import type { WidgetNode } from '../api/types'

export interface ResolvedLimits {
  minWidth: number | null
  maxWidth: number | null
  minHeight: number | null
  maxHeight: number | null
}

/** A usable limit is a finite number > 0; anything else is "no limit". */
function positive(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) && value > 0 ? value : null
}

function ordered(min: number | null, max: number | null): [number | null, number | null] {
  return min !== null && max !== null && min > max ? [min, min] : [min, max]
}

export function resolveLimits(
  node: Pick<WidgetNode, 'min_width' | 'max_width' | 'min_height' | 'max_height'>,
): ResolvedLimits {
  const [minWidth, maxWidth] = ordered(positive(node.min_width), positive(node.max_width))
  const [minHeight, maxHeight] = ordered(positive(node.min_height), positive(node.max_height))
  return { minWidth, maxWidth, minHeight, maxHeight }
}

export function clampDimension(value: number, min: number | null, max: number | null): number {
  let result = value
  if (max !== null && result > max) result = max
  if (min !== null && result < min) result = min
  return result
}

/** (width, height) bounded by the node's limits; unconstrained values pass through untouched. */
export function clampSize(
  node: Pick<WidgetNode, 'min_width' | 'max_width' | 'min_height' | 'max_height'>,
  width: number,
  height: number,
): { width: number; height: number } {
  const limits = resolveLimits(node)
  return {
    width: clampDimension(width, limits.minWidth, limits.maxWidth),
    height: clampDimension(height, limits.minHeight, limits.maxHeight),
  }
}

/**
 * The bounds to hand react-rnd for a live drag-resize. `floor` is the
 * canvas's own degenerate-size UX floor (MIN_WIDGET_SIZE): the widget's
 * min limit can raise it, and a max limit below it wins (matching the
 * server, where limits are applied after the floor) so react-rnd is never
 * given min > max.
 */
export function resizeBounds(
  node: Pick<WidgetNode, 'min_width' | 'max_width' | 'min_height' | 'max_height'>,
  floor: number,
): { minWidth: number; minHeight: number; maxWidth: number | undefined; maxHeight: number | undefined } {
  const limits = resolveLimits(node)
  const minWidth = Math.max(floor, limits.minWidth ?? 0)
  const minHeight = Math.max(floor, limits.minHeight ?? 0)
  return {
    minWidth: limits.maxWidth !== null ? Math.min(minWidth, limits.maxWidth) : minWidth,
    minHeight: limits.maxHeight !== null ? Math.min(minHeight, limits.maxHeight) : minHeight,
    maxWidth: limits.maxWidth ?? undefined,
    maxHeight: limits.maxHeight ?? undefined,
  }
}
