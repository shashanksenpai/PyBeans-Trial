import { act, renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { SelectionProvider, useSelection } from './SelectionContext'

function setup() {
  return renderHook(() => useSelection(), { wrapper: SelectionProvider })
}

describe('SelectionContext', () => {
  it('starts with an empty selection', () => {
    const { result } = setup()
    expect(result.current.selectedNodeIds.size).toBe(0)
    expect(result.current.isSelected('a')).toBe(false)
  })

  it('select(id, false) replaces the selection with just that id', () => {
    const { result } = setup()
    act(() => result.current.select('a', false))
    act(() => result.current.select('b', false))
    expect([...result.current.selectedNodeIds]).toEqual(['b'])
  })

  it('select(id, true) adds to the selection', () => {
    const { result } = setup()
    act(() => result.current.select('a', false))
    act(() => result.current.select('b', true))
    expect(new Set(result.current.selectedNodeIds)).toEqual(new Set(['a', 'b']))
  })

  it('select(id, true) on an already-selected id toggles it off', () => {
    const { result } = setup()
    act(() => result.current.select('a', false))
    act(() => result.current.select('a', true))
    expect(result.current.selectedNodeIds.size).toBe(0)
  })

  it('shift-toggling the sole-selected item deselects down to empty, unlike the desktop app', () => {
    // The desktop PropertyInspectorPanel/canvas_items.py has no way to
    // remove a single item from a multi-selection at all -- this is a
    // deliberate improvement, not something to match.
    const { result } = setup()
    act(() => result.current.select('only', false))
    act(() => result.current.select('only', true))
    expect(result.current.isSelected('only')).toBe(false)
  })

  it('selectMany(ids, false) replaces the whole selection', () => {
    const { result } = setup()
    act(() => result.current.select('z', false))
    act(() => result.current.selectMany(['a', 'b'], false))
    expect(new Set(result.current.selectedNodeIds)).toEqual(new Set(['a', 'b']))
  })

  it('selectMany(ids, true) adds to the existing selection', () => {
    const { result } = setup()
    act(() => result.current.select('z', false))
    act(() => result.current.selectMany(['a', 'b'], true))
    expect(new Set(result.current.selectedNodeIds)).toEqual(new Set(['z', 'a', 'b']))
  })

  it('clear() empties the selection', () => {
    const { result } = setup()
    act(() => result.current.selectMany(['a', 'b'], false))
    act(() => result.current.clear())
    expect(result.current.selectedNodeIds.size).toBe(0)
  })
})
