/**
 * Selection is client-only, never sent to the backend -- WidgetNode
 * has no "selected" field on the Python side either (confirmed reading
 * design/model.py); on the desktop app it's pure UI state converging
 * on MainWindow from three panels (canvas/hierarchy/inspector). This
 * context is the browser equivalent: one source of truth, read by
 * Canvas/ObjectHierarchy/PropertyInspector alike.
 *
 * Phase 10: multi-select. One `select(nodeId, additive)` function, not
 * two -- every call site already has the modifier flag sitting right
 * there as `event.shiftKey`. Shift-clicking the sole-selected item
 * toggles it off to empty -- a real improvement over the desktop app,
 * which (confirmed reading ui/canvas_items.py) has no way to remove a
 * single item from a multi-selection at all; not a precedent worth
 * copying. Editing multiple widgets' properties at once is still out
 * of scope (PropertyInspectorPanel's own documented v1 limit --
 * "Only single-selection editing is supported in this phase" --
 * carries into the browser unchanged).
 */
import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react'

interface SelectionContextValue {
  selectedNodeIds: Set<string>
  isSelected: (nodeId: string) => boolean
  select: (nodeId: string, additive: boolean) => void
  selectMany: (nodeIds: string[], additive: boolean) => void
  clear: () => void
}

const SelectionContext = createContext<SelectionContextValue | null>(null)

export function SelectionProvider({ children }: { children: ReactNode }) {
  const [selectedNodeIds, setSelectedNodeIds] = useState<Set<string>>(new Set())

  const select = useCallback((nodeId: string, additive: boolean) => {
    setSelectedNodeIds((current) => {
      if (!additive) return new Set([nodeId])
      const next = new Set(current)
      if (next.has(nodeId)) {
        next.delete(nodeId)
      } else {
        next.add(nodeId)
      }
      return next
    })
  }, [])

  const selectMany = useCallback((nodeIds: string[], additive: boolean) => {
    setSelectedNodeIds((current) => (additive ? new Set([...current, ...nodeIds]) : new Set(nodeIds)))
  }, [])

  const clear = useCallback(() => setSelectedNodeIds(new Set()), [])

  const value = useMemo(
    () => ({
      selectedNodeIds,
      isSelected: (nodeId: string) => selectedNodeIds.has(nodeId),
      select,
      selectMany,
      clear,
    }),
    [selectedNodeIds, select, selectMany, clear],
  )

  return <SelectionContext.Provider value={value}>{children}</SelectionContext.Provider>
}

export function useSelection(): SelectionContextValue {
  const ctx = useContext(SelectionContext)
  if (ctx === null) {
    throw new Error('useSelection must be used within a SelectionProvider')
  }
  return ctx
}
