import { describe, expect, it } from 'vitest'
import { formatMeasurementLabel, type MeasurementState } from './measurement'

function makeMeasurement(overrides: Partial<MeasurementState> = {}): MeasurementState {
  return { nodeId: 'n1', kind: 'move', x: 0, y: 0, width: 0, height: 0, ...overrides }
}

describe('formatMeasurementLabel', () => {
  it('formats a move measurement as "x, y"', () => {
    expect(formatMeasurementLabel(makeMeasurement({ kind: 'move', x: 42, y: 17 }))).toBe('42, 17')
  })

  it('formats a resize measurement as "width × height"', () => {
    expect(formatMeasurementLabel(makeMeasurement({ kind: 'resize', width: 120, height: 40 }))).toBe('120 × 40')
  })

  it('rounds fractional values', () => {
    expect(formatMeasurementLabel(makeMeasurement({ kind: 'move', x: 42.6, y: 17.4 }))).toBe('43, 17')
    expect(formatMeasurementLabel(makeMeasurement({ kind: 'resize', width: 120.5, height: 39.5 }))).toBe('121 × 40')
  })

  it('handles negative coordinates', () => {
    expect(formatMeasurementLabel(makeMeasurement({ kind: 'move', x: -5, y: -12 }))).toBe('-5, -12')
  })
})
