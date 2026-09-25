/** Small tree helpers mirroring DesignDocument.find()/all_nodes() (pybeans/design/model.py). */
import type { WidgetNode } from '../api/types'

export function findNode(root: WidgetNode, nodeId: string): WidgetNode | null {
  if (root.node_id === nodeId) return root
  for (const child of root.children) {
    const found = findNode(child, nodeId)
    if (found) return found
  }
  return null
}

/** Phase 10 Round 2: z-order needs a node's current sibling array +
 * index, computed purely client-side from the `document` prop already
 * in hand -- no round trip needed just to find out where a node sits. */
export function findParent(root: WidgetNode, nodeId: string): WidgetNode | null {
  for (const child of root.children) {
    if (child.node_id === nodeId) return root
    const found = findParent(child, nodeId)
    if (found) return found
  }
  return null
}

export function allNodes(root: WidgetNode): WidgetNode[] {
  const result: WidgetNode[] = []
  const walk = (node: WidgetNode): void => {
    result.push(node)
    node.children.forEach(walk)
  }
  walk(root)
  return result
}

/** Phase 11: the root-to-node chain (inclusive of both ends), for the
 * ObjectHierarchy breadcrumb. Returns null if nodeId isn't found,
 * mirroring findNode's own not-found contract. */
export function findPath(root: WidgetNode, nodeId: string): WidgetNode[] | null {
  if (root.node_id === nodeId) return [root]
  for (const child of root.children) {
    const rest = findPath(child, nodeId)
    if (rest) return [root, ...rest]
  }
  return null
}
