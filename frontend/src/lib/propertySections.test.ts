import { describe, expect, it } from 'vitest'
import { SECTION_LABELS, sectionOf, type PropertySection } from './propertySections'

describe('sectionOf', () => {
  it('classifies a representative property from each section', () => {
    expect(sectionOf('rows')).toBe('layout')
    expect(sectionOf('text_color')).toBe('appearance')
    expect(sectionOf('font_family')).toBe('typography')
    expect(sectionOf('text')).toBe('behavior')
  })

  it('classifies every property name currently used in widget_registry.py', () => {
    const expected: Record<string, PropertySection> = {
      rows: 'layout',
      columns: 'layout',
      orientation: 'layout',
      text_color: 'appearance',
      background_color: 'appearance',
      frame_shape: 'appearance',
      scaled: 'appearance',
      font_family: 'typography',
      font_size: 'typography',
      alignment: 'typography',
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
    for (const [name, section] of Object.entries(expected)) {
      expect(sectionOf(name)).toBe(section)
    }
  })

  it('falls back to behavior for an unknown property name', () => {
    expect(sectionOf('some_brand_new_property')).toBe('behavior')
  })
})

describe('SECTION_LABELS', () => {
  it('has a display label for all four sections', () => {
    expect(SECTION_LABELS.layout).toBe('Layout')
    expect(SECTION_LABELS.appearance).toBe('Appearance')
    expect(SECTION_LABELS.typography).toBe('Typography')
    expect(SECTION_LABELS.behavior).toBe('Behavior')
  })
})
