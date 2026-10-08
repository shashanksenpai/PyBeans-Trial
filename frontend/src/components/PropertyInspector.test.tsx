import { useEffect } from 'react'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { PropertyInspector } from './PropertyInspector'
import { ApiError } from '../api/client'
import type { WidgetNode, WidgetTypeSpec } from '../api/types'
import { SelectionProvider, useSelection } from '../state/SelectionContext'

const { uploadAssetMock } = vi.hoisted(() => ({ uploadAssetMock: vi.fn() }))
vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { ...actual.api, uploadAsset: uploadAssetMock } }
})

function makeNode(overrides: Partial<WidgetNode> = {}): WidgetNode {
  return {
    node_id: 'n1',
    widget_type: 'QPushButton',
    object_name: 'button1',
    x: 0,
    y: 0,
    width: 100,
    height: 30,
    visible: true,
    layout_mode: null,
    layout_spacing: null,
    layout_margin: null,
    layout_align: null,
    layout_justify: null,
    min_width: null,
    max_width: null,
    min_height: null,
    max_height: null,
    locked: false,
    properties: { text: 'Click me' },
    children: [],
    nav_target_page_id: null,
    ...overrides,
  }
}

const REGISTRY: WidgetTypeSpec[] = [
  {
    type_id: 'QPushButton',
    display_name: 'Button',
    category: 'Input',
    default_size: [100, 30],
    is_container: false,
    property_specs: [
      { name: 'text', kind: 'text', default: 'Button', choices: [] },
      { name: 'enabled', kind: 'bool', default: true, choices: [] },
    ],
    signals: ['clicked'],
  },
]

// SelectionProvider starts with no selection -- this selects the given
// node as soon as it mounts, so PropertyInspector renders as if the
// user had already clicked it in the canvas/hierarchy.
function AutoSelect({ nodeId }: { nodeId: string }) {
  const { select } = useSelection()
  useEffect(() => select(nodeId, false), [nodeId, select])
  return null
}

function AutoSelectMany({ nodeIds }: { nodeIds: string[] }) {
  const { selectMany } = useSelection()
  useEffect(() => selectMany(nodeIds, false), [nodeIds, selectMany])
  return null
}

function renderWithSelection(node: WidgetNode, registry: WidgetTypeSpec[] = REGISTRY) {
  const document = { root: makeNode({ node_id: 'root', children: [node] }) }
  const onRename = vi.fn()
  const onSetProperty = vi.fn()
  const onMoveWidget = vi.fn()
  const onResizeWidget = vi.fn()
  const onSetLayoutMode = vi.fn()
  const onSetLayoutSpacing = vi.fn()
  const onSetLayoutMargin = vi.fn()
  const onSetLayoutAlign = vi.fn()
  const onSetLayoutJustify = vi.fn()
  const onSetSizeLimits = vi.fn()

  const { unmount } = render(
    <SelectionProvider>
      <AutoSelect nodeId={node.node_id} />
      <PropertyInspector
        document={document}
        registry={registry}
        onRename={onRename}
        onSetProperty={onSetProperty}
        onMoveWidget={onMoveWidget}
        onResizeWidget={onResizeWidget}
        onSetLayoutMode={onSetLayoutMode}
        onSetLayoutSpacing={onSetLayoutSpacing}
        onSetLayoutMargin={onSetLayoutMargin}
        onSetLayoutAlign={onSetLayoutAlign}
        onSetLayoutJustify={onSetLayoutJustify}
        onSetSizeLimits={onSetSizeLimits}
      />
    </SelectionProvider>,
  )
  return {
    unmount, onRename, onSetProperty, onMoveWidget, onResizeWidget,
    onSetLayoutMode, onSetLayoutSpacing, onSetLayoutMargin, onSetLayoutAlign, onSetLayoutJustify,
    onSetSizeLimits,
  }
}

describe('PropertyInspector', () => {
  it('shows a hint when nothing is selected', () => {
    render(
      <SelectionProvider>
        <PropertyInspector
          document={null}
          registry={REGISTRY}
          onRename={vi.fn()}
          onSetProperty={vi.fn()}
          onMoveWidget={vi.fn()}
          onResizeWidget={vi.fn()}
          onSetLayoutMode={vi.fn()}
          onSetLayoutSpacing={vi.fn()}
          onSetLayoutMargin={vi.fn()}
          onSetLayoutAlign={vi.fn()}
          onSetLayoutJustify={vi.fn()}
          onSetSizeLimits={vi.fn()}
        />
      </SelectionProvider>,
    )
    expect(screen.getByText('No widget selected.')).toBeInTheDocument()
  })

  it('renders the object name field and every property_spec as a control', () => {
    renderWithSelection(makeNode())
    expect(screen.getByDisplayValue('button1')).toBeInTheDocument() // object name
    expect(screen.getByDisplayValue('Click me')).toBeInTheDocument() // text property
    expect(screen.getByRole('checkbox')).toBeInTheDocument() // bool property
  })

  it('commits a text property on blur, not on every keystroke', async () => {
    const { onSetProperty } = renderWithSelection(makeNode())
    const textField = screen.getByDisplayValue('Click me')

    await userEvent.type(textField, '!')
    expect(onSetProperty).not.toHaveBeenCalled()

    await userEvent.tab() // blur
    expect(onSetProperty).toHaveBeenCalledWith('n1', 'text', 'Click me!')
  })

  it('commits a bool property immediately on change, not on blur', async () => {
    const { onSetProperty } = renderWithSelection(makeNode({ properties: { text: 'Click me', enabled: true } }))
    await userEvent.click(screen.getByRole('checkbox'))
    expect(onSetProperty).toHaveBeenCalledWith('n1', 'enabled', false)
  })

  it('renaming the object name field calls onRename', async () => {
    const { onRename } = renderWithSelection(makeNode())
    const nameField = screen.getByDisplayValue('button1')
    await userEvent.clear(nameField)
    await userEvent.type(nameField, 'save_btn')
    await userEvent.tab()
    expect(onRename).toHaveBeenCalledWith('n1', 'save_btn')
  })

  it('image_path gets an Upload Image control that fills the field with the returned path', async () => {
    uploadAssetMock.mockResolvedValueOnce({ path: 'pic.png' })
    const registry: WidgetTypeSpec[] = [
      {
        type_id: 'QLabel_Image', display_name: 'Image Widget', category: 'Display',
        default_size: [160, 120], is_container: false,
        property_specs: [{ name: 'image_path', kind: 'text', default: '', choices: [] }],
        signals: [],
      },
    ]
    const node = makeNode({ widget_type: 'QLabel_Image', properties: { image_path: '' } })
    const { onSetProperty } = renderWithSelection(node, registry)

    const file = new File(['bytes'], 'pic.png', { type: 'image/png' })
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement
    expect(fileInput).not.toBeNull()
    await userEvent.upload(fileInput, file)

    expect(uploadAssetMock).toHaveBeenCalledWith(file)
    expect(onSetProperty).toHaveBeenCalledWith('n1', 'image_path', 'pic.png')
  })

  it('shows the upload error message when the upload fails', async () => {
    uploadAssetMock.mockRejectedValueOnce(new ApiError(400, "An asset named 'pic.png' already exists."))
    const registry: WidgetTypeSpec[] = [
      {
        type_id: 'QLabel_Image', display_name: 'Image Widget', category: 'Display',
        default_size: [160, 120], is_container: false,
        property_specs: [{ name: 'image_path', kind: 'text', default: '', choices: [] }],
        signals: [],
      },
    ]
    const node = makeNode({ widget_type: 'QLabel_Image', properties: { image_path: '' } })
    renderWithSelection(node, registry)

    const file = new File(['bytes'], 'pic.png', { type: 'image/png' })
    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement
    await userEvent.upload(fileInput, file)

    expect(await screen.findByText("An asset named 'pic.png' already exists.")).toBeInTheDocument()
  })

  it('shows a count and no editable fields when multiple widgets are selected', () => {
    const a = makeNode({ node_id: 'a' })
    const b = makeNode({ node_id: 'b' })
    const root = makeNode({ node_id: 'root', children: [a, b] })
    render(
      <SelectionProvider>
        <AutoSelectMany nodeIds={['a', 'b']} />
        <PropertyInspector
          document={{ root }}
          registry={REGISTRY}
          onRename={vi.fn()}
          onSetProperty={vi.fn()}
          onMoveWidget={vi.fn()}
          onResizeWidget={vi.fn()}
          onSetLayoutMode={vi.fn()}
          onSetLayoutSpacing={vi.fn()}
          onSetLayoutMargin={vi.fn()}
          onSetLayoutAlign={vi.fn()}
          onSetLayoutJustify={vi.fn()}
          onSetSizeLimits={vi.fn()}
        />
      </SelectionProvider>,
    )
    expect(screen.getByText('2 widgets selected.')).toBeInTheDocument()
    expect(screen.queryByDisplayValue('button1')).not.toBeInTheDocument()
  })

  // Phase 12: sectioned panel (Layout/Appearance/Typography/Behavior)
  // + real x/y/width/height fields + a static Responsive placeholder.
  describe('sections', () => {
    // Exercises all four real sections at once: rows -> layout,
    // background_color -> appearance, font_size -> typography,
    // text -> behavior (per lib/propertySections.ts's table).
    const ALL_SECTIONS_REGISTRY: WidgetTypeSpec[] = [
      {
        type_id: 'QTableWidget',
        display_name: 'Table Widget',
        category: 'Display',
        default_size: [240, 140],
        is_container: false,
        property_specs: [
          { name: 'rows', kind: 'int', default: 3, choices: [] },
          { name: 'background_color', kind: 'color', default: '', choices: [] },
          { name: 'font_size', kind: 'int', default: 10, choices: [] },
          { name: 'text', kind: 'text', default: '', choices: [] },
        ],
        signals: [],
      },
    ]

    it('renders x/y/width/height fields with the node\'s current geometry', () => {
      renderWithSelection(makeNode({ x: 12, y: 34, width: 100, height: 30 }))
      expect(screen.getByLabelText('X')).toHaveValue(12)
      expect(screen.getByLabelText('Y')).toHaveValue(34)
      expect(screen.getByLabelText('Width')).toHaveValue(100)
      expect(screen.getByLabelText('Height')).toHaveValue(30)
    })

    it('commits x/y changes via onMoveWidget on blur, not per-keystroke', async () => {
      const { onMoveWidget } = renderWithSelection(makeNode({ x: 12, y: 34 }))
      const xField = screen.getByLabelText('X')
      await userEvent.clear(xField)
      await userEvent.type(xField, '99')
      expect(onMoveWidget).not.toHaveBeenCalled()
      await userEvent.tab()
      expect(onMoveWidget).toHaveBeenCalledWith('n1', 99, 34)
    })

    it('commits width/height changes via onResizeWidget on blur', async () => {
      const { onResizeWidget } = renderWithSelection(makeNode({ width: 100, height: 30 }))
      const widthField = screen.getByLabelText('Width')
      await userEvent.clear(widthField)
      await userEvent.type(widthField, '150')
      await userEvent.tab()
      expect(onResizeWidget).toHaveBeenCalledWith('n1', 150, 30)
    })

    it('disables geometry fields for a locked widget but leaves other properties editable', () => {
      renderWithSelection(makeNode({ locked: true }))
      expect(screen.getByLabelText('X')).toBeDisabled()
      expect(screen.getByLabelText('Y')).toBeDisabled()
      expect(screen.getByLabelText('Width')).toBeDisabled()
      expect(screen.getByLabelText('Height')).toBeDisabled()
      expect(screen.getByDisplayValue('Click me')).not.toBeDisabled() // the "text" property, unrelated to lock
    })

    it('groups properties under the correct section headers', () => {
      const node = makeNode({
        widget_type: 'QTableWidget',
        properties: { rows: 3, background_color: '#ffffff', font_size: 12, text: 'hi' },
      })
      renderWithSelection(node, ALL_SECTIONS_REGISTRY)

      const layoutBody = screen.getByText('Layout').closest('.property-section') as HTMLElement
      expect(within(layoutBody).getByText('rows')).toBeInTheDocument()

      const appearanceBody = screen.getByText('Appearance').closest('.property-section') as HTMLElement
      expect(within(appearanceBody).getByText('background color')).toBeInTheDocument()

      const typographyBody = screen.getByText('Typography').closest('.property-section') as HTMLElement
      expect(within(typographyBody).getByText('font size')).toBeInTheDocument()

      const behaviorBody = screen.getByText('Behavior').closest('.property-section') as HTMLElement
      expect(within(behaviorBody).getByText('text')).toBeInTheDocument()
    })

    it('does not render a section header for a widget type with no matching properties', () => {
      // The default REGISTRY fixture (QPushButton) only has "text" and
      // "enabled" -- both Behavior -- so Appearance/Typography have
      // nothing to show.
      renderWithSelection(makeNode())
      expect(screen.queryByText('Appearance')).not.toBeInTheDocument()
      expect(screen.queryByText('Typography')).not.toBeInTheDocument()
      expect(screen.getByText('Layout')).toBeInTheDocument() // always present (geometry fields)
      expect(screen.getByText('Behavior')).toBeInTheDocument()
    })

    it('clicking a section header collapses and re-expands its fields', async () => {
      renderWithSelection(makeNode())
      expect(screen.getByDisplayValue('Click me')).toBeInTheDocument() // the "text" field, under Behavior

      await userEvent.click(screen.getByText('Behavior'))
      expect(screen.queryByDisplayValue('Click me')).not.toBeInTheDocument()

      await userEvent.click(screen.getByText('Behavior'))
      expect(screen.getByDisplayValue('Click me')).toBeInTheDocument()
    })

    it('always renders a non-interactive Responsive placeholder', () => {
      renderWithSelection(makeNode())
      const responsiveSection = screen.getByText('Responsive').closest('.property-section') as HTMLElement
      expect(within(responsiveSection).getByText(/Phase 15/)).toBeInTheDocument()
      expect(within(responsiveSection).queryByRole('button')).not.toBeInTheDocument()
      expect(within(responsiveSection).queryByRole('textbox')).not.toBeInTheDocument()
    })
  })

  // Phase 13 Unit 1: layout mode (FR-010, previously desktop-only).
  describe('layout mode', () => {
    const CONTAINER_REGISTRY: WidgetTypeSpec[] = [
      {
        type_id: 'QFrame',
        display_name: 'Frame',
        category: 'Container',
        default_size: [220, 160],
        is_container: true,
        property_specs: [],
        signals: [],
      },
    ]

    it('renders a Layout Mode select for a container widget type, defaulting to None', () => {
      const node = makeNode({ widget_type: 'QFrame', layout_mode: null, properties: {} })
      renderWithSelection(node, CONTAINER_REGISTRY)
      expect(screen.getByLabelText('Layout Mode')).toHaveValue('')
    })

    it('reflects the node\'s current layout_mode', () => {
      const node = makeNode({ widget_type: 'QFrame', layout_mode: 'grid', properties: {} })
      renderWithSelection(node, CONTAINER_REGISTRY)
      expect(screen.getByLabelText('Layout Mode')).toHaveValue('grid')
    })

    it('selecting a mode calls onSetLayoutMode immediately, not on blur', async () => {
      const node = makeNode({ widget_type: 'QFrame', layout_mode: null, properties: {} })
      const { onSetLayoutMode } = renderWithSelection(node, CONTAINER_REGISTRY)
      await userEvent.selectOptions(screen.getByLabelText('Layout Mode'), 'horizontal')
      expect(onSetLayoutMode).toHaveBeenCalledWith('n1', 'horizontal')
    })

    it('selecting "None" calls onSetLayoutMode with null', async () => {
      const node = makeNode({ widget_type: 'QFrame', layout_mode: 'vertical', properties: {} })
      const { onSetLayoutMode } = renderWithSelection(node, CONTAINER_REGISTRY)
      await userEvent.selectOptions(screen.getByLabelText('Layout Mode'), 'None')
      expect(onSetLayoutMode).toHaveBeenCalledWith('n1', null)
    })

    it('does not render for a non-container widget type', () => {
      // The default REGISTRY fixture (QPushButton) has is_container unset (false).
      renderWithSelection(makeNode())
      expect(screen.queryByLabelText('Layout Mode')).not.toBeInTheDocument()
    })
  })

  // Phase 13 Unit 2: per-container layout spacing/margin.
  describe('layout spacing/margin', () => {
    const CONTAINER_REGISTRY: WidgetTypeSpec[] = [
      {
        type_id: 'QFrame',
        display_name: 'Frame',
        category: 'Container',
        default_size: [220, 160],
        is_container: true,
        property_specs: [],
        signals: [],
      },
    ]

    it('does not render when the container has no active layout mode', () => {
      const node = makeNode({ widget_type: 'QFrame', layout_mode: null, properties: {} })
      renderWithSelection(node, CONTAINER_REGISTRY)
      expect(screen.queryByLabelText('Spacing')).not.toBeInTheDocument()
      expect(screen.queryByLabelText('Margin')).not.toBeInTheDocument()
    })

    it('renders Spacing/Margin fields once a layout mode is active, reflecting current values', () => {
      const node = makeNode({ widget_type: 'QFrame', layout_mode: 'vertical', layout_spacing: 20, layout_margin: 30, properties: {} })
      renderWithSelection(node, CONTAINER_REGISTRY)
      expect(screen.getByLabelText('Spacing')).toHaveValue(20)
      expect(screen.getByLabelText('Margin')).toHaveValue(30)
    })

    it('an unset spacing/margin shows the module default as a placeholder, not a value', () => {
      const node = makeNode({ widget_type: 'QFrame', layout_mode: 'vertical', layout_spacing: null, layout_margin: null, properties: {} })
      renderWithSelection(node, CONTAINER_REGISTRY)
      expect(screen.getByLabelText('Spacing')).toHaveValue(null)
      expect(screen.getByLabelText('Spacing')).toHaveAttribute('placeholder', '8 (default)')
      expect(screen.getByLabelText('Margin')).toHaveAttribute('placeholder', '12 (default)')
    })

    it('commits a spacing change via onSetLayoutSpacing on blur', async () => {
      const node = makeNode({ widget_type: 'QFrame', layout_mode: 'vertical', layout_spacing: null, properties: {} })
      const { onSetLayoutSpacing } = renderWithSelection(node, CONTAINER_REGISTRY)
      const field = screen.getByLabelText('Spacing')
      await userEvent.type(field, '25')
      expect(onSetLayoutSpacing).not.toHaveBeenCalled()
      await userEvent.tab()
      expect(onSetLayoutSpacing).toHaveBeenCalledWith('n1', 25)
    })

    it('clearing the margin field commits null (revert to default)', async () => {
      const node = makeNode({ widget_type: 'QFrame', layout_mode: 'vertical', layout_margin: 30, properties: {} })
      const { onSetLayoutMargin } = renderWithSelection(node, CONTAINER_REGISTRY)
      const field = screen.getByLabelText('Margin')
      await userEvent.clear(field)
      await userEvent.tab()
      expect(onSetLayoutMargin).toHaveBeenCalledWith('n1', null)
    })
  })

  // Phase 13 Unit 3: per-container alignment (Align = cross axis,
  // Distribute = main axis), vertical/horizontal containers only.
  describe('layout alignment', () => {
    const CONTAINER_REGISTRY: WidgetTypeSpec[] = [
      {
        type_id: 'QFrame',
        display_name: 'Frame',
        category: 'Container',
        default_size: [220, 160],
        is_container: true,
        property_specs: [],
        signals: [],
      },
    ]
    const containerWith = (overrides: Partial<WidgetNode>) =>
      makeNode({ widget_type: 'QFrame', properties: {}, ...overrides })
    const optionLabels = (select: HTMLElement) =>
      within(select).getAllByRole('option').map((option) => option.textContent)

    it('does not render with no layout mode, or for grid/form (no single main/cross axis)', () => {
      for (const layout_mode of [null, 'grid', 'form']) {
        const { unmount } = renderWithSelection(containerWith({ layout_mode }), CONTAINER_REGISTRY)
        expect(screen.queryByLabelText('Align')).not.toBeInTheDocument()
        expect(screen.queryByLabelText('Distribute')).not.toBeInTheDocument()
        unmount()
      }
    })

    it('does not render for a non-container widget type', () => {
      renderWithSelection(makeNode({ layout_mode: 'vertical' }))
      expect(screen.queryByLabelText('Align')).not.toBeInTheDocument()
    })

    it('renders for vertical and horizontal containers, showing the defaults when unset', () => {
      for (const layout_mode of ['vertical', 'horizontal']) {
        const { unmount } = renderWithSelection(containerWith({ layout_mode }), CONTAINER_REGISTRY)
        expect(screen.getByLabelText('Align')).toHaveValue('stretch')
        expect(screen.getByLabelText('Distribute')).toHaveValue('start')
        unmount()
      }
    })

    it('reflects the node\'s stored values', () => {
      renderWithSelection(containerWith({ layout_mode: 'vertical', layout_align: 'center', layout_justify: 'space_between' }), CONTAINER_REGISTRY)
      expect(screen.getByLabelText('Align')).toHaveValue('center')
      expect(screen.getByLabelText('Distribute')).toHaveValue('space_between')
    })

    it('labels the options by direction -- Top/Bottom for a vertical stack, Left/Right for a horizontal one', () => {
      const { unmount } = renderWithSelection(containerWith({ layout_mode: 'vertical' }), CONTAINER_REGISTRY)
      expect(optionLabels(screen.getByLabelText('Align'))).toEqual(['Stretch', 'Left', 'Center', 'Right'])
      expect(optionLabels(screen.getByLabelText('Distribute'))).toEqual(['Top', 'Center', 'Bottom', 'Space Between'])
      unmount()

      renderWithSelection(containerWith({ layout_mode: 'horizontal' }), CONTAINER_REGISTRY)
      expect(optionLabels(screen.getByLabelText('Align'))).toEqual(['Stretch', 'Top', 'Center', 'Bottom'])
      expect(optionLabels(screen.getByLabelText('Distribute'))).toEqual(['Left', 'Center', 'Right', 'Space Between'])
    })

    it('picking an Align option commits the stored (axis-relative) value immediately', async () => {
      const { onSetLayoutAlign } = renderWithSelection(containerWith({ layout_mode: 'vertical' }), CONTAINER_REGISTRY)
      await userEvent.selectOptions(screen.getByLabelText('Align'), 'Right')
      expect(onSetLayoutAlign).toHaveBeenCalledWith('n1', 'end')
    })

    it('picking a Distribute option commits the stored value immediately', async () => {
      const { onSetLayoutJustify } = renderWithSelection(containerWith({ layout_mode: 'horizontal' }), CONTAINER_REGISTRY)
      await userEvent.selectOptions(screen.getByLabelText('Distribute'), 'Space Between')
      expect(onSetLayoutJustify).toHaveBeenCalledWith('n1', 'space_between')
    })

    it('picking the default option commits null, so an untouched container stays unset in the file', async () => {
      const { onSetLayoutAlign, onSetLayoutJustify } = renderWithSelection(
        containerWith({ layout_mode: 'vertical', layout_align: 'center', layout_justify: 'end' }), CONTAINER_REGISTRY,
      )
      await userEvent.selectOptions(screen.getByLabelText('Align'), 'Stretch')
      await userEvent.selectOptions(screen.getByLabelText('Distribute'), 'Top')
      expect(onSetLayoutAlign).toHaveBeenCalledWith('n1', null)
      expect(onSetLayoutJustify).toHaveBeenCalledWith('n1', null)
    })
  })

  // Phase 13 Unit 4: optional min/max width-height for ANY widget type.
  describe('size limits', () => {
    const LABELS = ['Min Width', 'Max Width', 'Min Height', 'Max Height']

    it('renders four blank "none" fields for any widget, container or not', () => {
      renderWithSelection(makeNode()) // a plain button
      for (const label of LABELS) {
        const field = screen.getByLabelText(label)
        expect(field).toHaveValue(null)
        expect(field).toHaveAttribute('placeholder', 'none')
      }
    })

    it('reflects the stored limits', () => {
      renderWithSelection(makeNode({ min_width: 50, max_width: 200, min_height: 20, max_height: 80 }))
      expect(LABELS.map((label) => (screen.getByLabelText(label) as HTMLInputElement).value)).toEqual(['50', '200', '20', '80'])
    })

    it('committing one field sends all four values, with only the edited one changed (a full replace)', async () => {
      const { onSetSizeLimits } = renderWithSelection(makeNode({ min_width: 50, max_height: 80 }))
      const field = screen.getByLabelText('Max Width')
      await userEvent.type(field, '200')
      expect(onSetSizeLimits).not.toHaveBeenCalled() // commits on blur, not per keystroke
      await userEvent.tab()
      expect(onSetSizeLimits).toHaveBeenCalledWith('n1', {
        min_width: 50, max_width: 200, min_height: null, max_height: 80,
      })
    })

    it('clearing a field commits null for that side only', async () => {
      const { onSetSizeLimits } = renderWithSelection(makeNode({ min_width: 50, max_width: 200 }))
      await userEvent.clear(screen.getByLabelText('Min Width'))
      await userEvent.tab()
      expect(onSetSizeLimits).toHaveBeenCalledWith('n1', {
        min_width: null, max_width: 200, min_height: null, max_height: null,
      })
    })

    it('blurring a field without changing it commits nothing', async () => {
      const { onSetSizeLimits } = renderWithSelection(makeNode({ max_width: 200 }))
      await userEvent.click(screen.getByLabelText('Max Width'))
      await userEvent.tab()
      expect(onSetSizeLimits).not.toHaveBeenCalled()
    })

    it('stays editable while the widget is locked (locked only blocks drag/resize), unlike Width/Height', () => {
      renderWithSelection(makeNode({ locked: true }))
      expect(screen.getByLabelText('Max Width')).toBeEnabled()
      expect(screen.getByLabelText('Width')).toBeDisabled()
    })

    it('the Width/Height fields follow a size the server changed underneath them', () => {
      // Setting a max re-clamps the selected widget's own size server-side;
      // the uncontrolled Width input must show the new value, not the stale one.
      const render1 = makeNode({ width: 300 })
      const doc1 = { root: makeNode({ node_id: 'root', children: [render1] }) }
      const props = {
        registry: REGISTRY,
        onRename: vi.fn(), onSetProperty: vi.fn(), onMoveWidget: vi.fn(), onResizeWidget: vi.fn(),
        onSetLayoutMode: vi.fn(), onSetLayoutSpacing: vi.fn(), onSetLayoutMargin: vi.fn(),
        onSetLayoutAlign: vi.fn(), onSetLayoutJustify: vi.fn(), onSetSizeLimits: vi.fn(),
      }
      const view = render(
        <SelectionProvider>
          <AutoSelect nodeId="n1" />
          <PropertyInspector document={doc1} {...props} />
        </SelectionProvider>,
      )
      expect(screen.getByLabelText('Width')).toHaveValue(300)

      const doc2 = { root: makeNode({ node_id: 'root', children: [makeNode({ width: 150, max_width: 150 })] }) }
      view.rerender(
        <SelectionProvider>
          <AutoSelect nodeId="n1" />
          <PropertyInspector document={doc2} {...props} />
        </SelectionProvider>,
      )
      expect(screen.getByLabelText('Width')).toHaveValue(150)
    })
  })
})
