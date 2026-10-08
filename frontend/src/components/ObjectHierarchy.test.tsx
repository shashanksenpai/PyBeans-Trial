import { useEffect } from 'react'
import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ObjectHierarchy } from './ObjectHierarchy'
import type { WidgetNode } from '../api/types'
import { SelectionProvider, useSelection } from '../state/SelectionContext'

const noopHandlers = { onSetLocked: vi.fn(), onSetVisible: vi.fn(), onReparentWidget: vi.fn() }

// jsdom's own DataTransfer is incomplete -- a plain object standing in
// for the ONE DataTransfer instance a real drag operation carries from
// dragstart through to drop, so setData() during dragstart is visible
// to getData() during drop (matching real browser DnD semantics).
function makeDataTransfer() {
  const store: Record<string, string> = {}
  return {
    setData: (type: string, value: string) => {
      store[type] = value
    },
    getData: (type: string) => store[type] ?? '',
    effectAllowed: 'none',
  } as unknown as DataTransfer
}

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
    properties: {},
    children: [],
    nav_target_page_id: null,
    ...overrides,
  }
}

function SelectedNodeIdProbe() {
  const { selectedNodeIds } = useSelection()
  return <div data-testid="selected-probe">{selectedNodeIds.size === 0 ? 'none' : [...selectedNodeIds].sort().join(',')}</div>
}

function AutoSelect({ nodeId }: { nodeId: string }) {
  const { select } = useSelection()
  useEffect(() => select(nodeId, false), [nodeId, select])
  return null
}

describe('ObjectHierarchy', () => {
  it('shows a hint when the document has no widgets', () => {
    render(
      <SelectionProvider>
        <ObjectHierarchy document={{ root: makeNode({ node_id: 'root', children: [] }) }} {...noopHandlers} />
      </SelectionProvider>,
    )
    expect(screen.getByText('No widgets yet.')).toBeInTheDocument()
  })

  it('lists top-level and nested widgets with their type', () => {
    const child = makeNode({ node_id: 'child1', object_name: 'label1', widget_type: 'QLabel' })
    const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [child] })
    render(
      <SelectionProvider>
        <ObjectHierarchy document={{ root }} {...noopHandlers} />
      </SelectionProvider>,
    )
    expect(screen.getByText(/label1/)).toBeInTheDocument()
    expect(screen.getByText('(QLabel)')).toBeInTheDocument()
  })

  it('clicking a node updates the shared selection', async () => {
    const child = makeNode({ node_id: 'child1', object_name: 'label1' })
    const root = makeNode({ node_id: 'root', children: [child] })
    render(
      <SelectionProvider>
        <ObjectHierarchy document={{ root }} {...noopHandlers} />
        <SelectedNodeIdProbe />
      </SelectionProvider>,
    )

    expect(screen.getByTestId('selected-probe')).toHaveTextContent('none')
    await userEvent.click(screen.getByText(/label1/))
    expect(screen.getByTestId('selected-probe')).toHaveTextContent('child1')
  })

  it('shift-clicking a second node adds to the selection instead of replacing it', async () => {
    const a = makeNode({ node_id: 'a', object_name: 'label_a' })
    const b = makeNode({ node_id: 'b', object_name: 'label_b' })
    const root = makeNode({ node_id: 'root', children: [a, b] })
    render(
      <SelectionProvider>
        <ObjectHierarchy document={{ root }} {...noopHandlers} />
        <SelectedNodeIdProbe />
      </SelectionProvider>,
    )

    await userEvent.click(screen.getByText(/label_a/))
    // Direct-API calls don't share input-device state across calls by
    // default -- {Shift>} held in one call wouldn't be seen by a
    // separate click() call unless the same `keyboardState` session is
    // threaded through explicitly.
    const keyboardState = await userEvent.keyboard('{Shift>}') // press and hold Shift
    await userEvent.click(screen.getByText(/label_b/), { keyboardState })
    await userEvent.keyboard('{/Shift}', { keyboardState }) // release Shift
    expect(screen.getByTestId('selected-probe')).toHaveTextContent('a,b')
  })

  describe('lock/hide row icons', () => {
    it('clicking the hide icon calls onSetVisible with the toggled value', async () => {
      const child = makeNode({ node_id: 'child1', object_name: 'label1', visible: true })
      const root = makeNode({ node_id: 'root', children: [child] })
      const onSetVisible = vi.fn()
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} onSetLocked={vi.fn()} onSetVisible={onSetVisible} onReparentWidget={vi.fn()} />
        </SelectionProvider>,
      )
      await userEvent.click(screen.getByTitle('Hide'))
      expect(onSetVisible).toHaveBeenCalledWith('child1', false)
    })

    it('clicking the lock icon calls onSetLocked with the toggled value', async () => {
      const child = makeNode({ node_id: 'child1', object_name: 'label1', locked: false })
      const root = makeNode({ node_id: 'root', children: [child] })
      const onSetLocked = vi.fn()
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} onSetLocked={onSetLocked} onSetVisible={vi.fn()} onReparentWidget={vi.fn()} />
        </SelectionProvider>,
      )
      await userEvent.click(screen.getByTitle('Lock'))
      expect(onSetLocked).toHaveBeenCalledWith('child1', true)
    })

    it('clicking a lock/hide icon does not also select the row (sibling buttons, not nested)', async () => {
      const child = makeNode({ node_id: 'child1', object_name: 'label1' })
      const root = makeNode({ node_id: 'root', children: [child] })
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} {...noopHandlers} />
          <SelectedNodeIdProbe />
        </SelectionProvider>,
      )
      await userEvent.click(screen.getByTitle('Lock'))
      expect(screen.getByTestId('selected-probe')).toHaveTextContent('none')
    })
  })

  // Phase 11: collapse/expand state.
  describe('collapse/expand', () => {
    it('a container\'s children are visible by default', () => {
      const child = makeNode({ node_id: 'child1', object_name: 'label1' })
      const container = makeNode({ node_id: 'container1', object_name: 'container1', children: [child] })
      const root = makeNode({ node_id: 'root', children: [container] })
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      expect(screen.getByText(/label1/)).toBeInTheDocument()
    })

    it('clicking the collapse toggle hides children; clicking again shows them', async () => {
      const child = makeNode({ node_id: 'child1', object_name: 'label1' })
      const container = makeNode({ node_id: 'container1', object_name: 'container1', children: [child] })
      const root = makeNode({ node_id: 'root', children: [container] })
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      await userEvent.click(screen.getByTitle('Collapse'))
      expect(screen.queryByText(/label1/)).not.toBeInTheDocument()

      await userEvent.click(screen.getByTitle('Expand'))
      expect(screen.getByText(/label1/)).toBeInTheDocument()
    })

    it('a leaf node (no children) has no collapse toggle', () => {
      const root = makeNode({ node_id: 'root', children: [makeNode({ node_id: 'child1', object_name: 'label1' })] })
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      expect(screen.queryByTitle('Collapse')).not.toBeInTheDocument()
      expect(screen.queryByTitle('Expand')).not.toBeInTheDocument()
    })
  })

  // Phase 11: breadcrumb navigation.
  describe('breadcrumb', () => {
    function renderNested() {
      const grandchild = makeNode({ node_id: 'grandchild', object_name: 'inner_button' })
      const child = makeNode({ node_id: 'child1', object_name: 'container1', children: [grandchild] })
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [child] })
      render(
        <SelectionProvider>
          <AutoSelect nodeId="grandchild" />
          <ObjectHierarchy document={{ root }} {...noopHandlers} />
          <SelectedNodeIdProbe />
        </SelectionProvider>,
      )
      return { root, child, grandchild }
    }

    // Three levels deep specifically so there's a collapsible ancestor
    // (level1) whose collapse hides a CLICKABLE breadcrumb segment
    // (level2, an ancestor of the selection, not the current node
    // itself -- the current/last segment is deliberately non-clickable,
    // see the "renders the ancestor chain" test below) -- with only two
    // levels, the only node a collapse can hide is the current
    // selection itself, which can't be re-selected via the breadcrumb
    // by design, so that shape can't actually exercise re-expansion.
    function renderThreeLevelsDeep() {
      const target = makeNode({ node_id: 'target', object_name: 'target_button' })
      const level2 = makeNode({ node_id: 'level2', object_name: 'level2', children: [target] })
      const level1 = makeNode({ node_id: 'level1', object_name: 'level1', children: [level2] })
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [level1] })
      render(
        <SelectionProvider>
          <AutoSelect nodeId="target" />
          <ObjectHierarchy document={{ root }} {...noopHandlers} />
          <SelectedNodeIdProbe />
        </SelectionProvider>,
      )
    }

    it('renders the ancestor chain for a single selection', () => {
      renderNested()
      const breadcrumb = document.querySelector('.hierarchy-breadcrumb') as HTMLElement
      expect(breadcrumb).not.toBeNull()
      expect(breadcrumb.textContent).toContain('MainWindow')
      expect(breadcrumb.textContent).toContain('container1')
      expect(breadcrumb.textContent).toContain('inner_button')
    })

    it('renders nothing when there is no selection', () => {
      const root = makeNode({ node_id: 'root', children: [makeNode({ node_id: 'child1' })] })
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      expect(document.querySelector('.hierarchy-breadcrumb')).toBeNull()
    })

    it('renders nothing for a multi-select', async () => {
      const a = makeNode({ node_id: 'a', object_name: 'label_a' })
      const b = makeNode({ node_id: 'b', object_name: 'label_b' })
      const root = makeNode({ node_id: 'root', children: [a, b] })
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      await userEvent.click(screen.getByText(/label_a/))
      const keyboardState = await userEvent.keyboard('{Shift>}')
      await userEvent.click(screen.getByText(/label_b/), { keyboardState })
      await userEvent.keyboard('{/Shift}', { keyboardState })
      expect(document.querySelector('.hierarchy-breadcrumb')).toBeNull()
    })

    it('clicking an ancestor breadcrumb segment selects it', async () => {
      renderNested()
      expect(screen.getByTestId('selected-probe')).toHaveTextContent('grandchild')

      const breadcrumb = document.querySelector('.hierarchy-breadcrumb') as HTMLElement
      const containerSegment = within(breadcrumb).getByText('container1')
      await userEvent.click(containerSegment)
      expect(screen.getByTestId('selected-probe')).toHaveTextContent('child1')
    })

    it('collapsing an ancestor hides a deeper node, and selecting an intermediate ancestor via the breadcrumb re-expands it', async () => {
      renderThreeLevelsDeep()
      // Collapse "level1" -- its child "level2" (and everything under
      // it, including "target_button") disappears from the DOM. Scoped
      // to level1's own TREE row specifically via .hierarchy-node-name
      // (not a bare role/text query): both level1 and level2 have
      // chevrons here (level2 also has a child), AND the breadcrumb
      // itself already shows a "level1" segment of its own (a separate
      // clickable button), so anything less specific is ambiguous.
      const level1NameButton = Array.from(document.querySelectorAll('.hierarchy-node-name')).find((el) =>
        el.textContent?.startsWith('level1'),
      )!
      const level1Row = level1NameButton.closest('.hierarchy-row') as HTMLElement
      await userEvent.click(within(level1Row).getByTitle('Collapse'))
      // Scoped to .hierarchy-node-name (the TREE's own row names), not
      // a bare screen-wide text query -- the breadcrumb keeps showing
      // "level2" regardless of collapse state (it's derived from the
      // current selection, not from what the tree happens to render),
      // so an unscoped query would find that and pass for the wrong
      // reason even if the tree row were still (incorrectly) visible.
      const treeNodeNames = () => Array.from(document.querySelectorAll('.hierarchy-node-name')).map((el) => el.textContent)
      expect(treeNodeNames().some((text) => text?.startsWith('level2'))).toBe(false)
      expect(treeNodeNames().some((text) => text?.startsWith('target_button'))).toBe(false)

      // "level2" is a clickable breadcrumb segment (an ancestor of the
      // selection, not the current/last one) -- clicking it selects
      // level2 and un-collapses ITS ancestors, i.e. level1, which is
      // exactly the collapsed node hiding level2's own row.
      const breadcrumb = document.querySelector('.hierarchy-breadcrumb') as HTMLElement
      await userEvent.click(within(breadcrumb).getByText('level2'))
      expect(screen.getByTestId('selected-probe')).toHaveTextContent('level2')
      // getByRole('button', ...), not getByText -- after this click the
      // breadcrumb ALSO shows "level2" (now the current/non-clickable
      // segment), so a plain text query would be ambiguous. Only the
      // tree row's own name is a <button>.
      expect(screen.getByRole('button', { name: /level2/ })).toBeInTheDocument() // level1 got re-expanded, so level2's row is visible again
    })
  })

  // Phase 11: drag-to-reparent.
  describe('drag-to-reparent', () => {
    it('dropping widget A onto widget B reparents A as B\'s last child', () => {
      const a = makeNode({ node_id: 'a', object_name: 'label_a' })
      const b = makeNode({ node_id: 'b', object_name: 'label_b' })
      const root = makeNode({ node_id: 'root', children: [a, b] })
      const onReparentWidget = vi.fn()
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} {...noopHandlers} onReparentWidget={onReparentWidget} />
        </SelectionProvider>,
      )
      const rowA = screen.getByText(/label_a/).closest('.hierarchy-row') as HTMLElement
      const rowB = screen.getByText(/label_b/).closest('.hierarchy-row') as HTMLElement
      const dataTransfer = makeDataTransfer()
      fireEvent.dragStart(rowA, { dataTransfer })
      fireEvent.drop(rowB, { dataTransfer })
      expect(onReparentWidget).toHaveBeenCalledWith('a', 'b', null)
    })

    it('dropping onto the Page Root row reparents to the document root', () => {
      const nested = makeNode({ node_id: 'nested1', object_name: 'nested_button' })
      const container = makeNode({ node_id: 'container1', object_name: 'container1', children: [nested] })
      const root = makeNode({ node_id: 'root', object_name: 'MainWindow', children: [container] })
      const onReparentWidget = vi.fn()
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} {...noopHandlers} onReparentWidget={onReparentWidget} />
        </SelectionProvider>,
      )
      const nestedRow = screen.getByText(/nested_button/).closest('.hierarchy-row') as HTMLElement
      const rootRow = document.querySelector('.hierarchy-root-row') as HTMLElement
      const dataTransfer = makeDataTransfer()
      fireEvent.dragStart(nestedRow, { dataTransfer })
      fireEvent.drop(rootRow, { dataTransfer })
      expect(onReparentWidget).toHaveBeenCalledWith('nested1', 'root', null)
    })

    it('dropping a node onto itself is a no-op', () => {
      const a = makeNode({ node_id: 'a', object_name: 'label_a' })
      const root = makeNode({ node_id: 'root', children: [a] })
      const onReparentWidget = vi.fn()
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} {...noopHandlers} onReparentWidget={onReparentWidget} />
        </SelectionProvider>,
      )
      const rowA = screen.getByText(/label_a/).closest('.hierarchy-row') as HTMLElement
      const dataTransfer = makeDataTransfer()
      fireEvent.dragStart(rowA, { dataTransfer })
      fireEvent.drop(rowA, { dataTransfer })
      expect(onReparentWidget).not.toHaveBeenCalled()
    })

    it('a locked widget\'s row is not draggable', () => {
      const a = makeNode({ node_id: 'a', object_name: 'label_a', locked: true })
      const root = makeNode({ node_id: 'root', children: [a] })
      render(
        <SelectionProvider>
          <ObjectHierarchy document={{ root }} {...noopHandlers} />
        </SelectionProvider>,
      )
      const rowA = screen.getByText(/label_a/).closest('.hierarchy-row') as HTMLElement
      expect(rowA).toHaveAttribute('draggable', 'false')
    })
  })
})
