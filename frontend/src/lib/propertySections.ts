/**
 * Maps a PropertySpec.name to which of the Property Inspector's
 * semantic sections (Phase 12) it belongs under -- Layout / Appearance
 * / Typography / Behavior. Pure, no DOM/React types, same convention
 * as alignment.ts/geometry.ts/tree.ts/ruler.ts/measurement.ts.
 *
 * PropertySpec has no `section` field on the Python side (no backend
 * change for this phase) -- every property name currently in
 * pybeans/design/widget_registry.py was read and individually
 * classified by hand to build this table, not inferred from a
 * name-pattern heuristic that could misclassify an oddly-named future
 * property. Anything not in the table falls back to 'behavior', the
 * least-wrong catch-all bucket (see sectionOf's own doc comment).
 */

export type PropertySection = 'layout' | 'appearance' | 'typography' | 'behavior'

export const SECTION_LABELS: Record<PropertySection, string> = {
  layout: 'Layout',
  appearance: 'Appearance',
  typography: 'Typography',
  behavior: 'Behavior',
}

// Every widget type's own display order in widget_registry.py flows
// through unchanged for properties that land in the same section --
// this table only decides WHICH section, never the order within it.
const SECTION_BY_PROPERTY_NAME: Record<string, PropertySection> = {
  // Layout: structural/arrangement properties. (x/y/width/height are
  // NOT PropertySpec-driven -- they're first-class WidgetNode fields,
  // rendered unconditionally at the top of the Layout section by
  // PropertyInspector.tsx itself, not looked up here.)
  rows: 'layout',
  columns: 'layout',
  orientation: 'layout',

  // Appearance: visual styling.
  text_color: 'appearance',
  background_color: 'appearance',
  frame_shape: 'appearance',
  scaled: 'appearance',

  // Typography: font + text presentation.
  font_family: 'typography',
  font_size: 'typography',
  alignment: 'typography',

  // Behavior: content + interactive state + value semantics -- the
  // roadmap's four named sections have no "Content" bucket, and a
  // widget's displayed text/items/dates are fundamentally about its
  // runtime state/content, same category as its enabled/checked state.
  text: 'behavior',
  enabled: 'behavior',
  placeholder_text: 'behavior',
  read_only: 'behavior',
  max_length: 'behavior',
  checked: 'behavior',
  items: 'behavior',
  editable: 'behavior',
  checkable: 'behavior',
  image_path: 'behavior',
  minimum: 'behavior',
  maximum: 'behavior',
  value: 'behavior',
  step: 'behavior',
  decimals: 'behavior',
  date: 'behavior',
  time: 'behavior',
  datetime: 'behavior',
  display_format: 'behavior',
  selected_date: 'behavior',
  tabs: 'behavior',
  h_scrollbar_policy: 'behavior',
  v_scrollbar_policy: 'behavior',
}

/** Falls back to 'behavior' for any property name not in the table
 * above (e.g. a brand-new property added to the registry before this
 * table is updated) -- Behavior is the most general of the four
 * buckets, so an unclassified property still lands somewhere
 * reasonable rather than being silently dropped. */
export function sectionOf(propertyName: string): PropertySection {
  return SECTION_BY_PROPERTY_NAME[propertyName] ?? 'behavior'
}
