import { describe, expect, it } from 'vitest'
import { findParent, findPath } from './tree'
import type { WidgetNode } from '../api/types'

function makeNode(overrides: Partial<WidgetNode> = {}): WidgetNode {
  return {
    node_id: 'n1', widget_type: 'QPushButton', object_name: 'button1',
    x: 0, y: 0, width: 100, height: 30, visible: true, layout_mode: null,
    layout_spacing: null, layout_margin: null, layout_align: null, layout_justify: null,
    min_width: null, max_width: null, min_height: null, max_height: null,
    locked: false, properties: {}, children: [], nav_target_page_id: null,
    ...overrides,
  }
}

describe('findParent', () => {
  it('returns the root for a top-level child', () => {
    const child = makeNode({ node_id: 'child1' })
    const root = makeNode({ node_id: 'root', children: [child] })
    expect(findParent(root, 'child1')).toBe(root)
  })

  it('returns the immediate parent for a deeply nested node', () => {
    const grandchild = makeNode({ node_id: 'grandchild' })
    const child = makeNode({ node_id: 'child1', children: [grandchild] })
    const root = makeNode({ node_id: 'root', children: [child] })
    expect(findParent(root, 'grandchild')).toBe(child)
  })

  it('returns null for an unknown node id', () => {
    const root = makeNode({ node_id: 'root', children: [makeNode({ node_id: 'child1' })] })
    expect(findParent(root, 'does-not-exist')).toBeNull()
  })

  it('returns null for the root itself, which has no parent within the tree', () => {
    const root = makeNode({ node_id: 'root', children: [makeNode({ node_id: 'child1' })] })
    expect(findParent(root, 'root')).toBeNull()
  })
})

describe('findPath', () => {
  it('returns just the root for the root itself', () => {
    const root = makeNode({ node_id: 'root', children: [] })
    expect(findPath(root, 'root')).toEqual([root])
  })

  it('returns the full root-to-node chain for a deeply nested node', () => {
    const grandchild = makeNode({ node_id: 'grandchild' })
    const child = makeNode({ node_id: 'child1', children: [grandchild] })
    const root = makeNode({ node_id: 'root', children: [child] })
    expect(findPath(root, 'grandchild')).toEqual([root, child, grandchild])
  })

  it('returns null for an unknown node id', () => {
    const root = makeNode({ node_id: 'root', children: [makeNode({ node_id: 'child1' })] })
    expect(findPath(root, 'does-not-exist')).toBeNull()
  })
})
