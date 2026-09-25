/** Tree view of the current page's document, click-to-select (shift-click to add/remove) -- same source of truth as Canvas.tsx (useSelection).
 * Phase 10 Round 2: each row also gets lock/hide toggle icons -- placed
 * here, not PropertyInspector, since they work regardless of how many
 * widgets are selected (PropertyInspector renders nothing for a
 * multi-select) and this mirrors where Figma-style tools put them.
 *
 * Phase 11 (Component Tree Polish): collapse/expand state (local,
 * client-only -- nothing outside this component needs it, same
 * "no Context without a concrete cross-component need" reasoning Phase
 * 10 Round 3a used for zoom/pan), a breadcrumb showing the sole
 * selected node's ancestor path, and drag-to-reparent (plain HTML5
 * native drag events, the same convention Toolbox.tsx already
 * established for toolbox->canvas drag -- not a DnD library). No
 * desktop precedent for collapse/expand or the breadcrumb (confirmed
 * by reading pybeans/ui/panels/object_hierarchy.py directly: its own
 * tree calls expandAll() unconditionally on every refresh, and has no
 * breadcrumb code at all). Desktop DOES support drag-to-reparent via
 * Qt's built-in QTreeWidget InternalMove mode; the browser has no such
 * native tree-widget primitive, so this is hand-rolled instead.
 *
 * Dropping onto a row reparents the dragged widget as that row's LAST
 * child (index: null) -- not a precise before/after sibling position.
 * Precise sibling ordering is already covered by the existing Ctrl+]/[
 * z-order shortcuts (Phase 10 Round 2); this only needed to close the
 * "reparent" gap, not reimplement "reorder." A deliberate v1 scope
 * limit, not an oversight.
 */
import { useState } from 'react'
import type { WidgetNode } from '../api/types'
import { HIERARCHY_NODE_DRAG_MIME_TYPE } from '../lib/dnd'
import { findPath } from '../lib/tree'
import { useSelection } from '../state/SelectionContext'

interface ObjectHierarchyProps {
  document: { root: WidgetNode } | null
  onSetLocked: (nodeId: string, locked: boolean) => void
  onSetVisible: (nodeId: string, visible: boolean) => void
  onReparentWidget: (nodeId: string, newParentId: string, index: number | null) => void
}

export function ObjectHierarchy({ document, onSetLocked, onSetVisible, onReparentWidget }: ObjectHierarchyProps) {
  const { isSelected, select, selectedNodeIds } = useSelection()
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())
  const [dragOverId, setDragOverId] = useState<string | null>(null)

  const toggleCollapsed = (nodeId: string) => {
    setCollapsed((prev) => {
      const next = new Set(prev)
      if (next.has(nodeId)) next.delete(nodeId)
      else next.add(nodeId)
      return next
    })
  }

  // Un-collapses every ancestor in `path` (the node itself, the last
  // element, is never in `collapsed` to begin with) so the target row
  // is actually visible in the tree.
  const expandAncestors = (path: WidgetNode[]) => {
    const ancestorIds = path.slice(0, -1).map((n) => n.node_id)
    if (ancestorIds.length === 0) return
    setCollapsed((prev) => {
      const next = new Set(prev)
      ancestorIds.forEach((id) => next.delete(id))
      return next
    })
  }

  const handleBreadcrumbClick = (path: WidgetNode[], index: number) => {
    select(path[index].node_id, false)
    expandAncestors(path.slice(0, index + 1))
  }

  const handleDropOnNode = (draggedId: string, targetId: string) => {
    if (draggedId === targetId) return // no-op, not worth a round trip -- the server would reject it anyway
    onReparentWidget(draggedId, targetId, null)
  }

  const soleSelectedId = selectedNodeIds.size === 1 ? [...selectedNodeIds][0] : null
  const breadcrumbPath = document && soleSelectedId ? findPath(document.root, soleSelectedId) : null

  return (
    <div className="panel object-hierarchy">
      <h2>Object Hierarchy</h2>
      {breadcrumbPath && breadcrumbPath.length > 1 && (
        <div className="hierarchy-breadcrumb">
          {breadcrumbPath.map((node, index) => (
            <span key={node.node_id}>
              {index > 0 && <span className="hierarchy-breadcrumb-separator">/</span>}
              {index === breadcrumbPath.length - 1 ? (
                <span className="hierarchy-breadcrumb-current">{node.object_name}</span>
              ) : (
                <button
                  type="button"
                  className="hierarchy-breadcrumb-segment"
                  onClick={() => handleBreadcrumbClick(breadcrumbPath, index)}
                >
                  {node.object_name}
                </button>
              )}
            </span>
          ))}
        </div>
      )}
      {document && (
        // Phase 11: a drop target for moving a nested widget back OUT
        // to the top level -- every other drop target is itself
        // nested, so without this there's no "drop into nothing"
        // gesture available. Not selectable/draggable itself; the root
        // form can't be reparented (model.py's reparent_widget
        // explicitly forbids it).
        <div
          className={`hierarchy-root-row${dragOverId === document.root.node_id ? ' hierarchy-row-drag-over' : ''}`}
          onDragOver={(event) => {
            event.preventDefault()
            setDragOverId(document.root.node_id)
          }}
          onDragLeave={() => setDragOverId(null)}
          onDrop={(event) => {
            event.preventDefault()
            setDragOverId(null)
            const draggedId = event.dataTransfer.getData(HIERARCHY_NODE_DRAG_MIME_TYPE)
            if (draggedId) handleDropOnNode(draggedId, document.root.node_id)
          }}
        >
          {document.root.object_name}
        </div>
      )}
      {document && document.root.children.length > 0 ? (
        <ul>
          {document.root.children.map((child) => (
            <HierarchyNode
              key={child.node_id}
              node={child}
              isSelected={isSelected}
              onSelect={select}
              onSetLocked={onSetLocked}
              onSetVisible={onSetVisible}
              collapsed={collapsed}
              onToggleCollapsed={toggleCollapsed}
              dragOverId={dragOverId}
              onDragOverId={setDragOverId}
              onDropOnNode={handleDropOnNode}
            />
          ))}
        </ul>
      ) : (
        <p className="empty-hint">No widgets yet.</p>
      )}
    </div>
  )
}

function HierarchyNode({
  node,
  isSelected,
  onSelect,
  onSetLocked,
  onSetVisible,
  collapsed,
  onToggleCollapsed,
  dragOverId,
  onDragOverId,
  onDropOnNode,
}: {
  node: WidgetNode
  isSelected: (nodeId: string) => boolean
  onSelect: (nodeId: string, additive: boolean) => void
  onSetLocked: (nodeId: string, locked: boolean) => void
  onSetVisible: (nodeId: string, visible: boolean) => void
  collapsed: Set<string>
  onToggleCollapsed: (nodeId: string) => void
  dragOverId: string | null
  onDragOverId: (nodeId: string | null) => void
  onDropOnNode: (draggedId: string, targetId: string) => void
}) {
  const hasChildren = node.children.length > 0
  const isCollapsed = collapsed.has(node.node_id)

  return (
    <li>
      <div
        className={`hierarchy-row${dragOverId === node.node_id ? ' hierarchy-row-drag-over' : ''}`}
        draggable={!node.locked}
        onDragStart={(event) => {
          event.dataTransfer.setData(HIERARCHY_NODE_DRAG_MIME_TYPE, node.node_id)
          event.dataTransfer.effectAllowed = 'move'
        }}
        onDragOver={(event) => {
          // Unconditional preventDefault(), mirroring Canvas.tsx's own
          // handleDrop -- a real browser requires this in dragover to
          // allow a drop to happen at all; the type-specific check
          // belongs in onDrop below (getData returns '' for a
          // non-matching drag, harmlessly no-op'd there).
          event.preventDefault()
          onDragOverId(node.node_id)
        }}
        onDragLeave={() => onDragOverId(null)}
        onDrop={(event) => {
          event.preventDefault()
          onDragOverId(null)
          const draggedId = event.dataTransfer.getData(HIERARCHY_NODE_DRAG_MIME_TYPE)
          if (draggedId) onDropOnNode(draggedId, node.node_id)
        }}
      >
        {hasChildren ? (
          <button
            type="button"
            className="hierarchy-collapse-toggle"
            title={isCollapsed ? 'Expand' : 'Collapse'}
            onClick={() => onToggleCollapsed(node.node_id)}
          >
            {isCollapsed ? '▸' : '▾'}
          </button>
        ) : (
          <span className="hierarchy-collapse-spacer" />
        )}
        <button
          type="button"
          className={`hierarchy-node-name${isSelected(node.node_id) ? ' hierarchy-node-selected' : ''}`}
          onClick={(event) => onSelect(node.node_id, event.shiftKey)}
        >
          {node.object_name} <span className="hierarchy-node-type">({node.widget_type})</span>
        </button>
        <button
          type="button"
          className="hierarchy-icon-button"
          title={node.visible ? 'Hide' : 'Show'}
          onClick={() => onSetVisible(node.node_id, !node.visible)}
        >
          {node.visible ? '👁' : '🙈'}
        </button>
        <button
          type="button"
          className="hierarchy-icon-button"
          title={node.locked ? 'Unlock' : 'Lock'}
          onClick={() => onSetLocked(node.node_id, !node.locked)}
        >
          {node.locked ? '🔒' : '🔓'}
        </button>
      </div>
      {hasChildren && !isCollapsed && (
        <ul>
          {node.children.map((child) => (
            <HierarchyNode
              key={child.node_id}
              node={child}
              isSelected={isSelected}
              onSelect={onSelect}
              onSetLocked={onSetLocked}
              onSetVisible={onSetVisible}
              collapsed={collapsed}
              onToggleCollapsed={onToggleCollapsed}
              dragOverId={dragOverId}
              onDragOverId={onDragOverId}
              onDropOnNode={onDropOnNode}
            />
          ))}
        </ul>
      )}
    </li>
  )
}
