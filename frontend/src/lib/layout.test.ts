import { describe, expect, it } from 'vitest'
import {
  ALIGNABLE_LAYOUT_MODES,
  DEFAULT_LAYOUT_ALIGN,
  DEFAULT_LAYOUT_JUSTIFY,
  LAYOUT_ALIGN_VALUES,
  LAYOUT_JUSTIFY_VALUES,
  LAYOUT_MODES,
  alignmentLabels,
  isAlignableMode,
} from './layout'

describe('isAlignableMode', () => {
  it('is true only for the two linear modes', () => {
    expect(isAlignableMode('vertical')).toBe(true)
    expect(isAlignableMode('horizontal')).toBe(true)
    expect(isAlignableMode('grid')).toBe(false)
    expect(isAlignableMode('form')).toBe(false)
    expect(isAlignableMode(null)).toBe(false)
  })

  it('only names modes the layout-mode select can actually produce', () => {
    for (const mode of ALIGNABLE_LAYOUT_MODES) expect(LAYOUT_MODES).toContain(mode)
  })
})

describe('alignment defaults', () => {
  it('are members of their own value lists (mirrors layout_engine.py: stretch / start)', () => {
    expect(LAYOUT_ALIGN_VALUES).toContain(DEFAULT_LAYOUT_ALIGN)
    expect(LAYOUT_JUSTIFY_VALUES).toContain(DEFAULT_LAYOUT_JUSTIFY)
    expect([DEFAULT_LAYOUT_ALIGN, DEFAULT_LAYOUT_JUSTIFY]).toEqual(['stretch', 'start'])
  })
})

describe('alignmentLabels', () => {
  it('names the cross axis left/right and the main axis top/bottom for a vertical stack', () => {
    const { align, justify } = alignmentLabels('vertical')
    expect([align.start, align.end]).toEqual(['Left', 'Right'])
    expect([justify.start, justify.end]).toEqual(['Top', 'Bottom'])
  })

  it('swaps the axes for a horizontal stack', () => {
    const { align, justify } = alignmentLabels('horizontal')
    expect([align.start, align.end]).toEqual(['Top', 'Bottom'])
    expect([justify.start, justify.end]).toEqual(['Left', 'Right'])
  })

  it('labels every stored value in both modes, with direction-independent entries unchanged', () => {
    for (const mode of ALIGNABLE_LAYOUT_MODES) {
      const { align, justify } = alignmentLabels(mode)
      for (const value of LAYOUT_ALIGN_VALUES) expect(align[value]).toBeTruthy()
      for (const value of LAYOUT_JUSTIFY_VALUES) expect(justify[value]).toBeTruthy()
      expect(align.stretch).toBe('Stretch')
      expect(align.center).toBe('Center')
      expect(justify.center).toBe('Center')
      expect(justify.space_between).toBe('Space Between')
    }
  })
})
