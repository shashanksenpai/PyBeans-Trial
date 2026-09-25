import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Toolbox } from './Toolbox'
import type { WidgetTypeSpec } from '../api/types'

function makeSpec(overrides: Partial<WidgetTypeSpec> = {}): WidgetTypeSpec {
  return {
    type_id: 'QPushButton',
    display_name: 'Button',
    category: 'Input',
    default_size: [100, 30],
    is_container: false,
    property_specs: [],
    signals: ['clicked'],
    ...overrides,
  }
}

describe('Toolbox', () => {
  it('groups widget types by category', () => {
    const registry = [
      makeSpec({ type_id: 'QPushButton', display_name: 'Button', category: 'Input' }),
      makeSpec({ type_id: 'QLabel', display_name: 'Label', category: 'Display' }),
    ]
    render(<Toolbox registry={registry} onAddWidget={vi.fn()} />)

    expect(screen.getByText('Input')).toBeInTheDocument()
    expect(screen.getByText('Display')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Button' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Label' })).toBeInTheDocument()
  })

  it('clicking a widget type calls onAddWidget with its type_id', async () => {
    const onAddWidget = vi.fn()
    const registry = [makeSpec({ type_id: 'QCheckBox', display_name: 'Check Box' })]
    render(<Toolbox registry={registry} onAddWidget={onAddWidget} />)

    await userEvent.click(screen.getByRole('button', { name: 'Check Box' }))

    expect(onAddWidget).toHaveBeenCalledWith('QCheckBox')
  })

  it('marks every toolbox button draggable, for the palette-to-canvas drop gesture', () => {
    render(<Toolbox registry={[makeSpec()]} onAddWidget={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Button' })).toHaveAttribute('draggable', 'true')
  })
})
