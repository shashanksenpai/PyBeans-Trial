import { act, renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { DEFAULT_VIEWPORT, MAX_ZOOM } from '../lib/viewport'
import { useCanvasViewport } from './useCanvasViewport'

describe('useCanvasViewport', () => {
  it('starts at the default viewport (zoom=1, pan=(0,0)) -- a no-op transform, matching pre-3a rendering exactly', () => {
    const { result } = renderHook(() => useCanvasViewport())
    expect(result.current.zoom).toBe(DEFAULT_VIEWPORT.zoom)
    expect(result.current.pan).toEqual(DEFAULT_VIEWPORT.pan)
  })

  it('panBy accumulates pan deltas', () => {
    const { result } = renderHook(() => useCanvasViewport())
    act(() => result.current.panBy(10, 5))
    act(() => result.current.panBy(-3, 20))
    expect(result.current.pan).toEqual({ x: 7, y: 25 })
  })

  it('setPan replaces pan directly without touching zoom', () => {
    const { result } = renderHook(() => useCanvasViewport())
    act(() => result.current.zoomAtPoint(2, { x: 0, y: 0 }))
    act(() => result.current.setPan({ x: 99, y: -4 }))
    expect(result.current.pan).toEqual({ x: 99, y: -4 })
    expect(result.current.zoom).toBe(2)
  })

  it('zoomAtPoint with an explicit anchor keeps the document point under that anchor fixed', () => {
    const { result } = renderHook(() => useCanvasViewport())
    const anchor = { x: 150, y: 80 }
    act(() => result.current.zoomAtPoint(2, anchor))
    // document point under anchor before: (150-0)/1=150, (80-0)/1=80
    // after zoom=2: anchor == 150*2 + pan.x -> pan.x = 150 - 300 = -150
    expect(result.current.zoom).toBe(2)
    expect(result.current.pan.x).toBeCloseTo(-150)
    expect(result.current.pan.y).toBeCloseTo(-80)
  })

  it('zoomByFactor reads the current zoom fresh, so two calls in a row compound correctly', () => {
    const { result } = renderHook(() => useCanvasViewport())
    act(() => result.current.zoomByFactor(2, { x: 0, y: 0 }))
    act(() => result.current.zoomByFactor(2, { x: 0, y: 0 }))
    expect(result.current.zoom).toBe(4)
  })

  it('zoomAtPoint clamps to MAX_ZOOM', () => {
    const { result } = renderHook(() => useCanvasViewport())
    act(() => result.current.zoomAtPoint(999, { x: 0, y: 0 }))
    expect(result.current.zoom).toBe(MAX_ZOOM)
  })

  it('resetView restores both zoom and pan together', () => {
    const { result } = renderHook(() => useCanvasViewport())
    act(() => result.current.zoomAtPoint(3, { x: 50, y: 50 }))
    act(() => result.current.panBy(40, 40))
    act(() => result.current.resetView())
    expect(result.current.zoom).toBe(1)
    expect(result.current.pan).toEqual({ x: 0, y: 0 })
  })

  it('zoomIn/zoomOut change zoom by the step factor even without a mounted ref (falls back to a (0,0) anchor)', () => {
    const { result } = renderHook(() => useCanvasViewport())
    const before = result.current.zoom
    act(() => result.current.zoomIn())
    expect(result.current.zoom).toBeGreaterThan(before)
    act(() => result.current.zoomOut())
    act(() => result.current.zoomOut())
    expect(result.current.zoom).toBeLessThan(before)
  })

  it('fitToScreen is a no-op when the viewport ref is not mounted', () => {
    const { result } = renderHook(() => useCanvasViewport())
    act(() => result.current.fitToScreen(400, 300))
    expect(result.current.zoom).toBe(DEFAULT_VIEWPORT.zoom)
    expect(result.current.pan).toEqual(DEFAULT_VIEWPORT.pan)
  })
})
