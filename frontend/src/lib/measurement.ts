/**
 * Pure formatting for the canvas's live drag/resize measurement
 * overlay (Phase 10 Round 3b) -- separated out so the exact label text
 * is unit-testable without a real react-rnd gesture, which jsdom can't
 * reliably simulate (see Canvas.test.tsx's own header comment).
 */
export interface MeasurementState {
  nodeId: string
  kind: 'move' | 'resize'
  x: number
  y: number
  width: number
  height: number
}

export function formatMeasurementLabel(measurement: MeasurementState): string {
  return measurement.kind === 'move'
    ? `${Math.round(measurement.x)}, ${Math.round(measurement.y)}`
    : `${Math.round(measurement.width)} × ${Math.round(measurement.height)}`
}
