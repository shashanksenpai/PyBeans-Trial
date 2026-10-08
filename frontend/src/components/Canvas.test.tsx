import { useEffect } from 'react'
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Canvas } from './Canvas'
import type { WidgetNode } from '../api/types'
import { SelectionProvider, useSelection } from '../state/SelectionContext'

// Actual drag/resize/marquee-drag gestures (react-rnd -> react-draggable/
// re-resizable, and the raw window mousemove/mouseup marquee tracking)
// depend on real browser mouse-event sequencing that jsdom doesn't
// faithfully simulate -- per the Phase 9/10 plans, that half is verified
// by hand in a real browser, not here. What's reliably testable in
// jsdom is rendering, plain/shift click-to-select, click-to-clear (a
// real click IS a full mousedown+mouseup sequence userEvent simulates
// faithfully), and keyboard nudge.

function makeNode(overrides: Partial<WidgetNode> = {}): WidgetNode {
  return {
    node_id: 'n1',
    widget_type: 'QPushButton',
    object_name: 'button1',
    x: 10,
    y: 10,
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
    properties: {},
    children: [],
    nav_target_page_id: null,
    ...overrides,
  }
}

function AutoSelect({ nodeId }: { nodeId: string }) {
  const { select } = useSelection()
  useEffect(() => select(nodeId, false), [nodeId, select])
  return null
}

function SelectionProbe() {
  const { selectedNodeIds } = useSelection()
  return <div data-testid="probe">{selectedNodeIds.size === 0 ? 'none' : [...selectedNodeIds].sort().join(',')}</div>
}

const noopHandlers = {
  onMoveWidget: vi.fn(),
  onResizeWidget: vi.fn(),
  onDropWidget: vi.fn(),
  onNudgeWidgets: vi.fn(),
  onRemoveWidgets: vi.fn(),
  onCopyWidgets: vi.fn(),
  onCutWidgets: vi.fn(),
  onPasteClipboard: vi.fn().mockResolvedValue([]),
  onDuplicateWidgets: vi.fn().mockResolvedValue([]),
  onGroupWidgets: vi.fn().mockResolvedValue([]),
  onUngroupWidget: vi.fn().mockResolvedValue([]),
  onReparentWidget: vi.fn(),
}

describe('Canvas', () => {
  it('shows a placeholder when no page is loaded', () => {
    render(
      <SelectionProvider>
        <Canvas document={null} {...noopHandlers} />
      </SelectionProvider>,
    )
    expect(screen.getByText('No page loaded.')).toBeInTheDocument()
  })

  it('renders a label for each top-level and nested widget', () => {
    const nested = makeNode({ node_id: 'child1', object_name: 'inner_label', properties: { text: 'Nested' } })
    const container = makeNode({ node_id: 'n1', object_name: 'button1', children: [nested] })
    const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [container] })
    render(
      <SelectionProvider>
        <Canvas document={{ root }} {...noopHandlers} />
      </SelectionProvider>,
    )
    expect(screen.getByText('button1')).toBeInTheDocument() // no text property -> falls back to object_name
    expect(screen.getByText('Nested')).toBeInTheDocument() // has a text property -> shown instead
  })

  it('clicking a node selects it', async () => {
    const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode()] })

    render(
      <SelectionProvider>
        <Canvas document={{ root }} {...noopHandlers} />
        <SelectionProbe />
      </SelectionProvider>,
    )

    await userEvent.click(screen.getByText('button1'))
    expect(screen.getByTestId('probe')).toHaveTextContent('n1')
  })

  it('shift-clicking a second node adds to the selection instead of replacing it', async () => {
    const root = makeNode({
      node_id: 'root',
      object_name: 'MainWindow',
      children: [makeNode({ node_id: 'n1', object_name: 'button1' }), makeNode({ node_id: 'n2', object_name: 'button2' })],
    })

    render(
      <SelectionProvider>
        <Canvas document={{ root }} {...noopHandlers} />
        <SelectionProbe />
      </SelectionProvider>,
    )

    await userEvent.click(screen.getByText('button1'))
    // Direct-API calls (bare `userEvent.click(...)`) don't share
    // input-device state across calls by default -- {Shift>} held in
    // one call wouldn't be seen by a separate click() call unless the
    // same `keyboardState` session is threaded through explicitly.
    const keyboardState = await userEvent.keyboard('{Shift>}') // press and hold Shift
    await userEvent.click(screen.getByText('button2'), { keyboardState })
    await userEvent.keyboard('{/Shift}', { keyboardState }) // release Shift
    expect(screen.getByTestId('probe')).toHaveTextContent('n1,n2')
  })

  it('clicking empty canvas clears the selection', async () => {
    const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode()] })

    render(
      <SelectionProvider>
        <AutoSelect nodeId="n1" />
        <Canvas document={{ root }} {...noopHandlers} />
        <SelectionProbe />
      </SelectionProvider>,
    )

    expect(screen.getByTestId('probe')).toHaveTextContent('n1')
    const surface = document.querySelector('.canvas-surface')
    expect(surface).not.toBeNull()
    await userEvent.click(surface as Element)
    expect(screen.getByTestId('probe')).toHaveTextContent('none')
  })

  it('a widget already selected elsewhere is rendered with the selected style', () => {
    const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode()] })
    render(
      <SelectionProvider>
        <AutoSelect nodeId="n1" />
        <Canvas document={{ root }} {...noopHandlers} />
      </SelectionProvider>,
    )
    expect(screen.getByText('button1').closest('.canvas-node')).toHaveClass('canvas-node-selected')
  })

  describe('QLabel_Image widget', () => {
    it('shows the [Image] placeholder when image_path is empty', () => {
      const image = makeNode({ node_id: 'img1', widget_type: 'QLabel_Image', properties: { image_path: '' } })
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [image] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      expect(screen.getByText('[Image]')).toBeInTheDocument()
      expect(screen.queryByRole('img')).not.toBeInTheDocument()
    })

    it('renders a real <img> pointed at the asset endpoint when image_path is set', () => {
      const image = makeNode({
        node_id: 'img1', widget_type: 'QLabel_Image', properties: { image_path: 'pic.png' },
      })
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [image] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      const img = screen.getByRole('img')
      expect(img).toHaveAttribute('src', '/api/projects/assets/pic.png')
    })

    it('falls back to the placeholder if the image fails to load', () => {
      const image = makeNode({
        node_id: 'img1', widget_type: 'QLabel_Image', properties: { image_path: 'broken.png' },
      })
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [image] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      const img = screen.getByRole('img')
      fireEvent.error(img)
      expect(screen.getByText('[Image]')).toBeInTheDocument()
      expect(screen.queryByRole('img')).not.toBeInTheDocument()
    })
  })

  describe('keyboard nudge', () => {
    function renderWithSelection() {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode({ node_id: 'n1', x: 50, y: 50 })] })
      const onNudgeWidgets = vi.fn()
      render(
        <SelectionProvider>
          <AutoSelect nodeId="n1" />
          <Canvas document={{ root }} {...noopHandlers} onNudgeWidgets={onNudgeWidgets} />
        </SelectionProvider>,
      )
      return onNudgeWidgets
    }

    it('ArrowRight nudges the selected widget by 1px', async () => {
      const onNudgeWidgets = renderWithSelection()
      await userEvent.keyboard('{ArrowRight}')
      expect(onNudgeWidgets).toHaveBeenCalledWith([{ node_id: 'n1', x: 51, y: 50 }])
    })

    it('Shift+ArrowDown nudges by the grid size (10px), not 1px', async () => {
      const onNudgeWidgets = renderWithSelection()
      await userEvent.keyboard('{Shift>}{ArrowDown}{/Shift}')
      expect(onNudgeWidgets).toHaveBeenCalledWith([{ node_id: 'n1', x: 50, y: 60 }])
    })

    it('does not nudge while a text field is focused', async () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode({ node_id: 'n1', x: 50, y: 50 })] })
      const onNudgeWidgets = vi.fn()
      render(
        <SelectionProvider>
          <AutoSelect nodeId="n1" />
          <Canvas document={{ root }} {...noopHandlers} onNudgeWidgets={onNudgeWidgets} />
          <input aria-label="some field" />
        </SelectionProvider>,
      )

      await userEvent.click(screen.getByLabelText('some field'))
      await userEvent.keyboard('{ArrowRight}')
      expect(onNudgeWidgets).not.toHaveBeenCalled()
    })

    it('does nothing when nothing is selected', async () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode({ node_id: 'n1' })] })
      const onNudgeWidgets = vi.fn()
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} onNudgeWidgets={onNudgeWidgets} />
        </SelectionProvider>,
      )
      await userEvent.keyboard('{ArrowRight}')
      expect(onNudgeWidgets).not.toHaveBeenCalled()
    })
  })

  describe('delete', () => {
    function renderWithSelection(nodeIds: string[]) {
      const children = nodeIds.map((id) => makeNode({ node_id: id }))
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children })
      const onRemoveWidgets = vi.fn()
      render(
        <SelectionProvider>
          {nodeIds.map((id) => (
            <AutoSelect key={id} nodeId={id} />
          ))}
          <Canvas document={{ root }} {...noopHandlers} onRemoveWidgets={onRemoveWidgets} />
          <SelectionProbe />
        </SelectionProvider>,
      )
      return onRemoveWidgets
    }

    it('Delete removes every selected widget and clears the selection', async () => {
      const onRemoveWidgets = renderWithSelection(['n1'])
      await userEvent.keyboard('{Delete}')
      expect(onRemoveWidgets).toHaveBeenCalledWith(['n1'])
      expect(screen.getByTestId('probe')).toHaveTextContent('none')
    })

    it('Backspace does the same as Delete', async () => {
      const onRemoveWidgets = renderWithSelection(['n1'])
      await userEvent.keyboard('{Backspace}')
      expect(onRemoveWidgets).toHaveBeenCalledWith(['n1'])
    })

    it('does nothing when nothing is selected', async () => {
      const onRemoveWidgets = renderWithSelection([])
      await userEvent.keyboard('{Delete}')
      expect(onRemoveWidgets).not.toHaveBeenCalled()
    })
  })

  describe('copy/cut/paste/duplicate', () => {
    function renderWithSelection(handlers: Partial<typeof noopHandlers> = {}) {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode({ node_id: 'n1' })] })
      render(
        <SelectionProvider>
          <AutoSelect nodeId="n1" />
          <Canvas document={{ root }} {...noopHandlers} {...handlers} />
          <SelectionProbe />
        </SelectionProvider>,
      )
    }

    it('Ctrl+C copies the selection', async () => {
      const onCopyWidgets = vi.fn()
      renderWithSelection({ onCopyWidgets })
      await userEvent.keyboard('{Control>}c{/Control}')
      expect(onCopyWidgets).toHaveBeenCalledWith(['n1'])
    })

    it('Ctrl+X cuts the selection and clears it', async () => {
      const onCutWidgets = vi.fn()
      renderWithSelection({ onCutWidgets })
      await userEvent.keyboard('{Control>}x{/Control}')
      expect(onCutWidgets).toHaveBeenCalledWith(['n1'])
      expect(screen.getByTestId('probe')).toHaveTextContent('none')
    })

    it('Ctrl+V pastes and selects the newly created widgets', async () => {
      const onPasteClipboard = vi.fn().mockResolvedValue(['new1', 'new2'])
      renderWithSelection({ onPasteClipboard })
      await userEvent.keyboard('{Control>}v{/Control}')
      expect(onPasteClipboard).toHaveBeenCalled()
      expect(await screen.findByTestId('probe')).toHaveTextContent('new1,new2')
    })

    it('Ctrl+V with nothing on the clipboard leaves the selection alone', async () => {
      const onPasteClipboard = vi.fn().mockResolvedValue([])
      renderWithSelection({ onPasteClipboard })
      await userEvent.keyboard('{Control>}v{/Control}')
      expect(screen.getByTestId('probe')).toHaveTextContent('n1')
    })

    it('Ctrl+D duplicates the selection and selects the clone', async () => {
      const onDuplicateWidgets = vi.fn().mockResolvedValue(['clone1'])
      renderWithSelection({ onDuplicateWidgets })
      await userEvent.keyboard('{Control>}d{/Control}')
      expect(onDuplicateWidgets).toHaveBeenCalledWith(['n1'])
      expect(await screen.findByTestId('probe')).toHaveTextContent('clone1')
    })

    it('Ctrl+D with nothing selected does not call onDuplicateWidgets', async () => {
      const onDuplicateWidgets = vi.fn().mockResolvedValue([])
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode({ node_id: 'n1' })] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} onDuplicateWidgets={onDuplicateWidgets} />
        </SelectionProvider>,
      )
      await userEvent.keyboard('{Control>}d{/Control}')
      expect(onDuplicateWidgets).not.toHaveBeenCalled()
    })
  })

  describe('group/ungroup', () => {
    it('Ctrl+G groups 2+ selected widgets and selects the new group', async () => {
      const onGroupWidgets = vi.fn().mockResolvedValue(['group1'])
      const root = makeNode({
        node_id: 'root', object_name: 'MainWindow',
        children: [
          makeNode({ node_id: 'n1', object_name: 'button1' }),
          makeNode({ node_id: 'n2', object_name: 'button2' }),
        ],
      })
      render(
        <SelectionProvider>
          <AutoSelect nodeId="n1" />
          <Canvas document={{ root }} {...noopHandlers} onGroupWidgets={onGroupWidgets} />
          <SelectionProbe />
        </SelectionProvider>,
      )
      const keyboardState = await userEvent.keyboard('{Shift>}')
      await userEvent.click(screen.getByText('button2'), { keyboardState })
      await userEvent.keyboard('{/Shift}', { keyboardState })
      await userEvent.keyboard('{Control>}g{/Control}')
      expect(onGroupWidgets).toHaveBeenCalledWith(expect.arrayContaining(['n1', 'n2']))
      expect(await screen.findByTestId('probe')).toHaveTextContent('group1')
    })

    it('Ctrl+G with only one widget selected does not call onGroupWidgets', async () => {
      const onGroupWidgets = vi.fn().mockResolvedValue([])
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode({ node_id: 'n1' })] })
      render(
        <SelectionProvider>
          <AutoSelect nodeId="n1" />
          <Canvas document={{ root }} {...noopHandlers} onGroupWidgets={onGroupWidgets} />
        </SelectionProvider>,
      )
      await userEvent.keyboard('{Control>}g{/Control}')
      expect(onGroupWidgets).not.toHaveBeenCalled()
    })

    it('Ctrl+Shift+G ungroups the sole selected widget and selects the freed children', async () => {
      const onUngroupWidget = vi.fn().mockResolvedValue(['child1', 'child2'])
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode({ node_id: 'group1' })] })
      render(
        <SelectionProvider>
          <AutoSelect nodeId="group1" />
          <Canvas document={{ root }} {...noopHandlers} onUngroupWidget={onUngroupWidget} />
          <SelectionProbe />
        </SelectionProvider>,
      )
      await userEvent.keyboard('{Control>}{Shift>}g{/Shift}{/Control}')
      expect(onUngroupWidget).toHaveBeenCalledWith('group1')
      expect(await screen.findByTestId('probe')).toHaveTextContent('child1,child2')
    })
  })

  describe('z-order (bring forward/send backward/front/back)', () => {
    function renderWithThreeSiblings() {
      const root = makeNode({
        node_id: 'root', object_name: 'MainWindow',
        children: [makeNode({ node_id: 'a' }), makeNode({ node_id: 'b' }), makeNode({ node_id: 'c' })],
      })
      const onReparentWidget = vi.fn()
      render(
        <SelectionProvider>
          <AutoSelect nodeId="b" />
          <Canvas document={{ root }} {...noopHandlers} onReparentWidget={onReparentWidget} />
        </SelectionProvider>,
      )
      return onReparentWidget
    }

    it('Ctrl+] brings the sole selected widget forward by one', async () => {
      const onReparentWidget = renderWithThreeSiblings()
      await userEvent.keyboard('{Control>}]{/Control}')
      expect(onReparentWidget).toHaveBeenCalledWith('b', 'root', 2)
    })

    it('Ctrl+[ sends the sole selected widget backward by one', async () => {
      const onReparentWidget = renderWithThreeSiblings()
      // "[" is itself a meta-character in userEvent's keyboard DSL
      // (opens a KeyboardEvent.code descriptor) -- "{[}" is how you
      // escape it to mean the literal character.
      await userEvent.keyboard('{Control>}{[}{/Control}')
      expect(onReparentWidget).toHaveBeenCalledWith('b', 'root', 0)
    })

    it('Ctrl+Shift+] brings the sole selected widget all the way to the front', async () => {
      const onReparentWidget = renderWithThreeSiblings()
      await userEvent.keyboard('{Control>}{Shift>}]{/Shift}{/Control}')
      expect(onReparentWidget).toHaveBeenCalledWith('b', 'root', null)
    })

    it('Ctrl+Shift+[ sends the sole selected widget all the way to the back', async () => {
      const onReparentWidget = renderWithThreeSiblings()
      await userEvent.keyboard('{Control>}{Shift>}{[}{/Shift}{/Control}')
      expect(onReparentWidget).toHaveBeenCalledWith('b', 'root', 0)
    })

    it('does nothing when the widget is already at the front', async () => {
      const root = makeNode({
        node_id: 'root', object_name: 'MainWindow',
        children: [makeNode({ node_id: 'a' }), makeNode({ node_id: 'b' })],
      })
      const onReparentWidget = vi.fn()
      render(
        <SelectionProvider>
          <AutoSelect nodeId="b" />
          <Canvas document={{ root }} {...noopHandlers} onReparentWidget={onReparentWidget} />
        </SelectionProvider>,
      )
      await userEvent.keyboard('{Control>}]{/Control}')
      expect(onReparentWidget).not.toHaveBeenCalled()
    })

    it('does nothing with more than one widget selected', async () => {
      const root = makeNode({
        node_id: 'root', object_name: 'MainWindow',
        children: [
          makeNode({ node_id: 'a', object_name: 'button1' }),
          makeNode({ node_id: 'b', object_name: 'button2' }),
        ],
      })
      const onReparentWidget = vi.fn()
      render(
        <SelectionProvider>
          <AutoSelect nodeId="a" />
          <Canvas document={{ root }} {...noopHandlers} onReparentWidget={onReparentWidget} />
          <SelectionProbe />
        </SelectionProvider>,
      )
      const keyboardState = await userEvent.keyboard('{Shift>}')
      await userEvent.click(screen.getByText('button2'), { keyboardState })
      await userEvent.keyboard('{/Shift}', { keyboardState })
      await userEvent.keyboard('{Control>}]{/Control}')
      expect(onReparentWidget).not.toHaveBeenCalled()
    })
  })

  describe('locked and hidden widgets', () => {
    it('a locked widget is still selectable by clicking it', async () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode({ node_id: 'n1', locked: true })] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
          <SelectionProbe />
        </SelectionProvider>,
      )
      await userEvent.click(screen.getByText('button1'))
      expect(screen.getByTestId('probe')).toHaveTextContent('n1')
    })

    it('a locked widget is rendered with the locked style', () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode({ node_id: 'n1', locked: true })] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      expect(screen.getByText('button1').closest('.canvas-node')).toHaveClass('canvas-node-locked')
    })

    it('a hidden top-level widget is not rendered on the canvas at all', () => {
      const root = makeNode({
        node_id: 'root', object_name: 'MainWindow',
        children: [makeNode({ node_id: 'n1', object_name: 'hidden_one', visible: false }), makeNode({ node_id: 'n2', object_name: 'shown_one' })],
      })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      expect(screen.queryByText('hidden_one')).not.toBeInTheDocument()
      expect(screen.getByText('shown_one')).toBeInTheDocument()
    })

    it('a hidden nested widget is not rendered either', () => {
      const hiddenChild = makeNode({ node_id: 'child1', object_name: 'hidden_child', visible: false })
      const container = makeNode({ node_id: 'n1', object_name: 'container1', children: [hiddenChild] })
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [container] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      expect(screen.queryByText('hidden_child')).not.toBeInTheDocument()
    })
  })

  // Phase 10 Round 3a: infinite canvas + zoom/pan. Per this file's own
  // header comment, real mouse-gesture sequences (drag/resize/marquee)
  // aren't reliably testable in jsdom -- these cases stick to what IS
  // reliable: keyboard shortcuts, button clicks, and discrete synthetic
  // events (a single fireEvent.wheel/keyDown/keyUp), the same category
  // as the existing keyboard-nudge tests above. Full pan-drag gesture
  // feel (mousedown->mousemove->mouseup while space is held) is left to
  // real-browser verification, same as marquee/drag/resize already are.
  describe('zoom/pan', () => {
    function makeSoleRoot() {
      return makeNode({ node_id: 'root', object_name: 'MainWindow', children: [] })
    }

    function readout() {
      return document.querySelector('.zoom-controls-readout')!.textContent
    }

    it('Ctrl+= zooms in and Ctrl+0 resets, reflected in the readout', async () => {
      render(
        <SelectionProvider>
          <Canvas document={{ root: makeSoleRoot() }} {...noopHandlers} />
        </SelectionProvider>,
      )
      expect(readout()).toBe('100%')
      // "=" and "-" aren't in userEvent's default US-104-QWERTY keymap
      // (confirmed by reading keyboard/keyMap.js -- it has no Equal/
      // Minus entries), so the `[code]` physical-location syntax is
      // used to set KeyboardEvent.code directly rather than relying on
      // character-to-code lookup.
      await userEvent.keyboard('{Control>}[Equal]{/Control}')
      expect(readout()).toBe('120%') // ZOOM_STEP_FACTOR = 1.2
      await userEvent.keyboard('{Control>}[Digit0]{/Control}')
      expect(readout()).toBe('100%')
    })

    it('Ctrl+- zooms out, reflected in the readout', async () => {
      render(
        <SelectionProvider>
          <Canvas document={{ root: makeSoleRoot() }} {...noopHandlers} />
        </SelectionProvider>,
      )
      await userEvent.keyboard('{Control>}[Minus]{/Control}')
      expect(readout()).toBe('83%') // round(100/1.2)
    })

    it('the Zoom In/Out/100% buttons drive the same state as the keyboard shortcuts', async () => {
      render(
        <SelectionProvider>
          <Canvas document={{ root: makeSoleRoot() }} {...noopHandlers} />
        </SelectionProvider>,
      )
      await userEvent.click(screen.getByTitle('Zoom In (Ctrl/Cmd =)'))
      expect(readout()).toBe('120%')
      await userEvent.click(screen.getByTitle('Reset to 100% (Ctrl/Cmd 0)'))
      expect(readout()).toBe('100%')
      await userEvent.click(screen.getByTitle('Zoom Out (Ctrl/Cmd -)'))
      expect(readout()).toBe('83%')
    })

    it('Fit to Screen computes zoom from the real viewport element size', async () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', width: 400, height: 300, children: [] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      const viewportEl = document.querySelector('.canvas-viewport') as HTMLElement
      vi.spyOn(viewportEl, 'getBoundingClientRect').mockReturnValue({
        width: 1000,
        height: 800,
        left: 0,
        top: 0,
        right: 1000,
        bottom: 800,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      })
      await userEvent.click(screen.getByTitle('Fit to Screen'))
      // availW=920, availH=720 -> ratios 2.3, 2.4 -> zoom = min = 2.3 -> 230%
      expect(readout()).toBe('230%')
    })

    it('Ctrl+wheel zooms toward the cursor and blocks the browser default', () => {
      render(
        <SelectionProvider>
          <Canvas document={{ root: makeSoleRoot() }} {...noopHandlers} />
        </SelectionProvider>,
      )
      const viewportEl = document.querySelector('.canvas-viewport') as HTMLElement
      const notCancelled = fireEvent.wheel(viewportEl, { ctrlKey: true, deltaY: -100, clientX: 50, clientY: 50, cancelable: true })
      expect(notCancelled).toBe(false) // dispatchEvent returns false when preventDefault() was called
      // factor = exp(-(-100)*0.01) = e^1 ~= 2.71828 -> 272%
      expect(readout()).toBe('272%')
    })

    it('plain wheel pans instead of zooming', () => {
      render(
        <SelectionProvider>
          <Canvas document={{ root: makeSoleRoot() }} {...noopHandlers} />
        </SelectionProvider>,
      )
      const viewportEl = document.querySelector('.canvas-viewport') as HTMLElement
      fireEvent.wheel(viewportEl, { deltaX: 15, deltaY: 25, cancelable: true })
      expect(readout()).toBe('100%') // zoom untouched
      const surface = document.querySelector('.canvas-surface') as HTMLElement
      expect(surface.style.transform).toContain('translate(-15px, -25px)')
    })

    it('holding Space shows a grab cursor, guarded by the text-input-focus check', async () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [] })
      render(
        <div>
          <input aria-label="unrelated field" />
          <SelectionProvider>
            <Canvas document={{ root }} {...noopHandlers} />
          </SelectionProvider>
        </div>,
      )
      const viewportEl = document.querySelector('.canvas-viewport') as HTMLElement
      expect(viewportEl).not.toHaveClass('canvas-viewport-grab')

      fireEvent.keyDown(window, { code: 'Space' })
      expect(viewportEl).toHaveClass('canvas-viewport-grab')
      fireEvent.keyUp(window, { code: 'Space' })
      expect(viewportEl).not.toHaveClass('canvas-viewport-grab')

      // Typing a space into a text field must not trigger pan mode.
      screen.getByLabelText('unrelated field').focus()
      fireEvent.keyDown(window, { code: 'Space' })
      expect(viewportEl).not.toHaveClass('canvas-viewport-grab')
    })

    it('space-held suppresses marquee-start on the empty surface', () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      fireEvent.keyDown(window, { code: 'Space' })
      const surface = document.querySelector('.canvas-surface') as HTMLElement
      fireEvent.mouseDown(surface, { target: surface })
      fireEvent.mouseMove(window, { clientX: 40, clientY: 40 })
      expect(document.querySelector('.marquee-select')).toBeNull()
    })

    it('arrow-key nudge still produces raw, un-scaled deltas after zooming in', async () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode({ x: 10, y: 10 })] })
      render(
        <SelectionProvider>
          <AutoSelect nodeId="n1" />
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      await userEvent.keyboard('{Control>}[Equal]{/Control}') // zoom to 120% -- should not affect nudge math
      await userEvent.keyboard('{ArrowRight}')
      expect(noopHandlers.onNudgeWidgets).toHaveBeenCalledWith([{ node_id: 'n1', x: 11, y: 10 }])
    })
  })

  // Phase 10 Round 3b: rulers + the ruler cursor marker. Per this file's
  // own established discipline, single discrete synthetic events only
  // (mouseMove/mouseLeave/resize), never a multi-event drag sequence.
  describe('rulers', () => {
    function mockViewportRect(width: number, height: number) {
      const viewportEl = document.querySelector('.canvas-viewport') as HTMLElement
      vi.spyOn(viewportEl, 'getBoundingClientRect').mockReturnValue({
        width,
        height,
        left: 0,
        top: 0,
        right: width,
        bottom: height,
        x: 0,
        y: 0,
        toJSON: () => ({}),
      })
      return viewportEl
    }

    it('renders tick labels reflecting the viewport size at 100% zoom', () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      mockViewportRect(300, 200)
      fireEvent(window, new Event('resize')) // re-runs the viewportSize-measuring effect against the now-mocked rect

      const horizontal = document.querySelector('.canvas-ruler-horizontal') as HTMLElement
      const vertical = document.querySelector('.canvas-ruler-vertical') as HTMLElement
      // chooseTickInterval(1) === 50 (see lib/ruler.test.ts) -- a
      // 300px-wide viewport at zoom=1/pan=0 shows document ticks 0..300.
      expect(within(horizontal).getByText('150')).toBeInTheDocument()
      expect(within(vertical).getByText('150')).toBeInTheDocument()
      expect(within(horizontal).queryByText('350')).not.toBeInTheDocument()
    })

    it('one mousemove over the canvas shows a marker on both rulers; mouseleave clears it', () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      const viewportEl = mockViewportRect(300, 200)
      expect(document.querySelectorAll('.canvas-ruler-marker')).toHaveLength(0)

      fireEvent.mouseMove(viewportEl, { clientX: 40, clientY: 25 })
      expect(document.querySelectorAll('.canvas-ruler-marker')).toHaveLength(2)

      fireEvent.mouseLeave(viewportEl)
      expect(document.querySelectorAll('.canvas-ruler-marker')).toHaveLength(0)
    })
  })

  // Phase 10 Round 3b: marquee-select now also starts from a mousedown
  // in the pannable void, not just directly on .canvas-surface's own
  // empty background -- handleViewportMouseDown merges both cases (see
  // its own comment in Canvas.tsx). One mousedown + one mousemove per
  // case, asserting presence/absence of .marquee-select -- a gate
  // check, not a geometry-correctness check, matching this file's own
  // established discipline for marquee-adjacent tests.
  describe('marquee-select in the pannable void', () => {
    it('a mousedown directly on the viewport (the void) now starts a marquee', () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      const viewportEl = document.querySelector('.canvas-viewport') as HTMLElement
      fireEvent.mouseDown(viewportEl, { target: viewportEl })
      fireEvent.mouseMove(window, { clientX: 40, clientY: 40 })
      expect(document.querySelector('.marquee-select')).not.toBeNull()
    })

    it('a mousedown on the form\'s own empty background still starts a marquee (the pre-existing case)', () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      const surface = document.querySelector('.canvas-surface') as HTMLElement
      fireEvent.mouseDown(surface, { target: surface })
      fireEvent.mouseMove(window, { clientX: 40, clientY: 40 })
      expect(document.querySelector('.marquee-select')).not.toBeNull()
    })

    it('a mousedown on an actual widget never starts a marquee', () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [makeNode()] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      const widgetEl = screen.getByText('button1')
      fireEvent.mouseDown(widgetEl, { target: widgetEl })
      fireEvent.mouseMove(window, { clientX: 40, clientY: 40 })
      expect(document.querySelector('.marquee-select')).toBeNull()
    })

    it('space-held still pans instead of starting a marquee for a void mousedown', () => {
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [] })
      render(
        <SelectionProvider>
          <Canvas document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      fireEvent.keyDown(window, { code: 'Space' })
      const viewportEl = document.querySelector('.canvas-viewport') as HTMLElement
      fireEvent.mouseDown(viewportEl, { target: viewportEl })
      fireEvent.mouseMove(window, { clientX: 40, clientY: 40 })
      expect(document.querySelector('.marquee-select')).toBeNull()
      expect(viewportEl).toHaveClass('canvas-viewport-grabbing')
    })
  })
})
