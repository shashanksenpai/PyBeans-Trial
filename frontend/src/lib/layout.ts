/**
 * Phase 13 Unit 1: mirrors pybeans/design/layout_engine.py's
 * SUPPORTED_MODES -- a small, stable constant duplicated client-side
 * rather than fetched from a new endpoint, same convention as
 * Canvas.tsx's GRID_SIZE/MIN_WIDGET_SIZE already mirroring their own
 * Python-side counterparts.
 */
export const LAYOUT_MODES = ['vertical', 'horizontal', 'grid', 'form'] as const

export type LayoutMode = (typeof LAYOUT_MODES)[number]

export const LAYOUT_MODE_LABELS: Record<LayoutMode, string> = {
  vertical: 'Vertical',
  horizontal: 'Horizontal',
  grid: 'Grid',
  form: 'Form',
}

/** Phase 13 Unit 2: mirrors layout_engine.py's own DEFAULT_SPACING/
 * DEFAULT_MARGIN -- shown as placeholder text so an unset spacing/
 * margin field communicates "inherits this default" instead of
 * looking blank/broken. */
export const DEFAULT_LAYOUT_SPACING = 8
export const DEFAULT_LAYOUT_MARGIN = 12
