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

/**
 * Phase 13 Unit 3: mirrors layout_engine.py's ALIGN_VALUES/
 * JUSTIFY_VALUES/ALIGNABLE_MODES, same duplicate-a-small-stable-
 * constant convention as the values above. Only the two linear modes
 * have a main/cross axis, so only they get alignment controls.
 */
export const LAYOUT_ALIGN_VALUES = ['stretch', 'start', 'center', 'end'] as const
export const LAYOUT_JUSTIFY_VALUES = ['start', 'center', 'end', 'space_between'] as const
export const ALIGNABLE_LAYOUT_MODES = ['vertical', 'horizontal'] as const

export type LayoutAlign = (typeof LAYOUT_ALIGN_VALUES)[number]
export type LayoutJustify = (typeof LAYOUT_JUSTIFY_VALUES)[number]
export type AlignableLayoutMode = (typeof ALIGNABLE_LAYOUT_MODES)[number]

export const DEFAULT_LAYOUT_ALIGN: LayoutAlign = 'stretch'
export const DEFAULT_LAYOUT_JUSTIFY: LayoutJustify = 'start'

export function isAlignableMode(mode: string | null): mode is AlignableLayoutMode {
  return (ALIGNABLE_LAYOUT_MODES as readonly (string | null)[]).includes(mode)
}

/**
 * The stored values (`start`/`center`/`end`) are axis-relative; what a
 * designer actually picks is a direction, which depends on the mode --
 * "start" is Top in a vertical container but Left in a horizontal one.
 * `align` is the cross axis, `justify` the main axis.
 */
export function alignmentLabels(mode: AlignableLayoutMode): {
  align: Record<LayoutAlign, string>
  justify: Record<LayoutJustify, string>
} {
  return mode === 'vertical'
    ? {
        align: { stretch: 'Stretch', start: 'Left', center: 'Center', end: 'Right' },
        justify: { start: 'Top', center: 'Center', end: 'Bottom', space_between: 'Space Between' },
      }
    : {
        align: { stretch: 'Stretch', start: 'Top', center: 'Center', end: 'Bottom' },
        justify: { start: 'Left', center: 'Center', end: 'Right', space_between: 'Space Between' },
      }
}
