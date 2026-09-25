/**
 * Widget palette, rendered entirely from the widget registry the
 * backend serves (GET /api/widgets/registry -- see
 * pybeans/design/widget_registry.py) -- zero per-widget-type frontend
 * code, matching how the desktop WidgetToolboxPanel works.
 *
 * Two ways to add a widget: click (fixed default position, the Unit 2
 * behavior, kept as a no-drag-required fallback) or drag onto the
 * canvas (Unit 3 -- plain HTML5 draggable/dragstart, no DnD library;
 * see Canvas.tsx's onDrop for the other half of this gesture, and the
 * Phase 9 plan for why this genuinely is classic drag-and-drop, unlike
 * in-canvas move/resize).
 */
import { useMemo } from 'react'
import type { WidgetTypeSpec } from '../api/types'
import { WIDGET_DRAG_MIME_TYPE } from '../lib/dnd'

interface ToolboxProps {
  registry: WidgetTypeSpec[]
  onAddWidget: (typeId: string) => void
}

export function Toolbox({ registry, onAddWidget }: ToolboxProps) {
  const byCategory = useMemo(() => {
    const groups = new Map<string, WidgetTypeSpec[]>()
    for (const spec of registry) {
      const list = groups.get(spec.category) ?? []
      list.push(spec)
      groups.set(spec.category, list)
    }
    return groups
  }, [registry])

  return (
    <div className="panel toolbox">
      <h2>Widget Toolbox</h2>
      {[...byCategory.entries()].map(([category, specs]) => (
        <div key={category} className="toolbox-category">
          <h3>{category}</h3>
          <ul>
            {specs.map((spec) => (
              <li key={spec.type_id}>
                <button
                  type="button"
                  draggable
                  onDragStart={(event) => event.dataTransfer.setData(WIDGET_DRAG_MIME_TYPE, spec.type_id)}
                  onClick={() => onAddWidget(spec.type_id)}
                  title="Click to add, or drag onto the canvas"
                >
                  {spec.display_name}
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  )
}
