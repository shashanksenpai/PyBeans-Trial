/**
 * Generic property form driven entirely by PropertySpec.kind (7 kinds
 * -> 7 HTML controls) -- zero per-widget-type frontend code, mirroring
 * how the desktop PropertyInspectorPanel works off the same registry.
 *
 * Text-like fields commit onBlur, not per-keystroke -- per the Phase 9
 * plan: continuous typing must not fire one PATCH per character, the
 * same reason MainWindow debounces undo commits, just handled
 * client-side here instead of via a server-side timer.
 *
 * Phase 12 (Property Inspector Overhaul): properties are grouped into
 * four collapsible, semantic sections (Layout/Appearance/Typography/
 * Behavior, lib/propertySections.ts's sectionOf()) instead of one flat
 * list, plus a static Responsive placeholder -- no breakpoint/
 * responsive data model exists anywhere in this codebase yet (that's
 * Phase 15), so this is an honest, disabled placeholder rather than a
 * section that looks interactive but does nothing, mirroring how the
 * desktop PropertyInspectorPanel's own Signals group handles a
 * named-but-unbuilt feature. Layout also gains real x/y/width/height
 * numeric fields (previously only editable via canvas drag/resize in
 * the browser, despite desktop's own "General" group already having
 * them) -- these are what guarantee Layout is never empty, unlike the
 * other three sections, which only render when the widget type has at
 * least one matching PropertySpec. PropertyField's own per-kind
 * rendering is unchanged; this phase only reorganizes which properties
 * appear under which header.
 */
import { useState, type ReactElement } from 'react'
import { api, ApiError } from '../api/client'
import type { PropertySpec, PropertyKind, SizeLimitsPayload, WidgetNode, WidgetTypeSpec } from '../api/types'
import {
  DEFAULT_LAYOUT_ALIGN,
  DEFAULT_LAYOUT_JUSTIFY,
  DEFAULT_LAYOUT_MARGIN,
  DEFAULT_LAYOUT_SPACING,
  LAYOUT_ALIGN_VALUES,
  LAYOUT_JUSTIFY_VALUES,
  LAYOUT_MODES,
  LAYOUT_MODE_LABELS,
  alignmentLabels,
  isAlignableMode,
  type AlignableLayoutMode,
} from '../lib/layout'
import { SECTION_LABELS, sectionOf, type PropertySection } from '../lib/propertySections'
import { findNode } from '../lib/tree'
import { useSelection } from '../state/SelectionContext'

interface PropertyInspectorProps {
  document: { root: WidgetNode } | null
  registry: WidgetTypeSpec[]
  onRename: (nodeId: string, newName: string) => void
  onSetProperty: (nodeId: string, key: string, value: unknown) => void
  onMoveWidget: (nodeId: string, x: number, y: number) => void
  onResizeWidget: (nodeId: string, width: number, height: number) => void
  onSetLayoutMode: (nodeId: string, mode: string | null) => void
  onSetLayoutSpacing: (nodeId: string, spacing: number | null) => void
  onSetLayoutMargin: (nodeId: string, margin: number | null) => void
  onSetLayoutAlign: (nodeId: string, align: string | null) => void
  onSetLayoutJustify: (nodeId: string, justify: string | null) => void
  onSetSizeLimits: (nodeId: string, limits: SizeLimitsPayload) => void
}

export function PropertyInspector({
  document,
  registry,
  onRename,
  onSetProperty,
  onMoveWidget,
  onResizeWidget,
  onSetLayoutMode,
  onSetLayoutSpacing,
  onSetLayoutMargin,
  onSetLayoutAlign,
  onSetLayoutJustify,
  onSetSizeLimits,
}: PropertyInspectorProps) {
  const { selectedNodeIds } = useSelection()

  if (selectedNodeIds.size > 1) {
    return (
      <div className="panel property-inspector">
        <h2>Property Inspector</h2>
        <p className="empty-hint">{selectedNodeIds.size} widgets selected.</p>
      </div>
    )
  }

  const soleSelectedId = selectedNodeIds.size === 1 ? [...selectedNodeIds][0] : null
  const node = document && soleSelectedId ? findNode(document.root, soleSelectedId) : null

  if (!node) {
    return (
      <div className="panel property-inspector">
        <h2>Property Inspector</h2>
        <p className="empty-hint">No widget selected.</p>
      </div>
    )
  }

  const spec = registry.find((s) => s.type_id === node.widget_type)

  return (
    <div className="panel property-inspector">
      <h2>Property Inspector</h2>
      {/* key={node.node_id}: a full remount on every newly-selected
          node, not just re-rendered props -- resets every uncontrolled
          defaultValue field AND PropertyForm's own collapse state
          together, rather than needing a separate effect to sync them. */}
      <PropertyForm
        key={node.node_id}
        node={node}
        spec={spec}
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
    </div>
  )
}

function PropertyForm({
  node,
  spec,
  onRename,
  onSetProperty,
  onMoveWidget,
  onResizeWidget,
  onSetLayoutMode,
  onSetLayoutSpacing,
  onSetLayoutMargin,
  onSetLayoutAlign,
  onSetLayoutJustify,
  onSetSizeLimits,
}: {
  node: WidgetNode
  spec: WidgetTypeSpec | undefined
  onRename: (nodeId: string, newName: string) => void
  onSetProperty: (nodeId: string, key: string, value: unknown) => void
  onMoveWidget: (nodeId: string, x: number, y: number) => void
  onResizeWidget: (nodeId: string, width: number, height: number) => void
  onSetLayoutMode: (nodeId: string, mode: string | null) => void
  onSetLayoutSpacing: (nodeId: string, spacing: number | null) => void
  onSetLayoutMargin: (nodeId: string, margin: number | null) => void
  onSetLayoutAlign: (nodeId: string, align: string | null) => void
  onSetLayoutJustify: (nodeId: string, justify: string | null) => void
  onSetSizeLimits: (nodeId: string, limits: SizeLimitsPayload) => void
}) {
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())

  const toggleCollapsed = (section: PropertySection) => {
    setCollapsed((prev) => {
      const next = new Set(prev)
      if (next.has(section)) next.delete(section)
      else next.add(section)
      return next
    })
  }

  const propsBySection: Record<PropertySection, PropertySpec[]> = {
    layout: [],
    appearance: [],
    typography: [],
    behavior: [],
  }
  spec?.property_specs.forEach((propSpec) => {
    propsBySection[sectionOf(propSpec.name)].push(propSpec)
  })

  return (
    <>
      <label className="field">
        Object Name
        <input
          type="text"
          defaultValue={node.object_name}
          onBlur={(event) => {
            if (event.target.value !== node.object_name) onRename(node.node_id, event.target.value)
          }}
        />
      </label>

      <PropertySectionGroup
        section="layout"
        collapsed={collapsed.has('layout')}
        onToggle={() => toggleCollapsed('layout')}
      >
        {spec?.is_container && <LayoutModeField node={node} onSetLayoutMode={onSetLayoutMode} />}
        {spec?.is_container && node.layout_mode !== null && (
          <LayoutSpacingMarginFields node={node} onSetLayoutSpacing={onSetLayoutSpacing} onSetLayoutMargin={onSetLayoutMargin} />
        )}
        {spec?.is_container && isAlignableMode(node.layout_mode) && (
          <LayoutAlignmentFields
            node={node}
            mode={node.layout_mode}
            onSetLayoutAlign={onSetLayoutAlign}
            onSetLayoutJustify={onSetLayoutJustify}
          />
        )}
        <GeometryFields node={node} onMoveWidget={onMoveWidget} onResizeWidget={onResizeWidget} />
        <SizeLimitFields node={node} onSetSizeLimits={onSetSizeLimits} />
        {propsBySection.layout.map((propSpec) => (
          <PropertyField
            key={propSpec.name}
            spec={propSpec}
            value={node.properties[propSpec.name] ?? propSpec.default}
            onChange={(value) => onSetProperty(node.node_id, propSpec.name, value)}
          />
        ))}
      </PropertySectionGroup>

      {(['appearance', 'typography', 'behavior'] as const).map((section) =>
        propsBySection[section].length > 0 ? (
          <PropertySectionGroup
            key={section}
            section={section}
            collapsed={collapsed.has(section)}
            onToggle={() => toggleCollapsed(section)}
          >
            {propsBySection[section].map((propSpec) => (
              <PropertyField
                key={propSpec.name}
                spec={propSpec}
                value={node.properties[propSpec.name] ?? propSpec.default}
                onChange={(value) => onSetProperty(node.node_id, propSpec.name, value)}
              />
            ))}
          </PropertySectionGroup>
        ) : null,
      )}

      <div className="property-section property-section-responsive">
        <div className="property-section-header">
          <span className="property-section-title">Responsive</span>
        </div>
        <p className="property-section-note">Per-breakpoint property overrides arrive with Phase 15 (Responsive Design).</p>
      </div>
    </>
  )
}

function PropertySectionGroup({
  section,
  collapsed,
  onToggle,
  children,
}: {
  section: PropertySection
  collapsed: boolean
  onToggle: () => void
  children: React.ReactNode
}) {
  return (
    <div className="property-section">
      <button type="button" className="property-section-header" onClick={onToggle}>
        <span className="property-section-toggle">{collapsed ? '▸' : '▾'}</span>
        <span className="property-section-title">{SECTION_LABELS[section]}</span>
      </button>
      {!collapsed && <div className="property-section-body">{children}</div>}
    </div>
  )
}

/** Phase 13 Unit 1: exposes WidgetNode.layout_mode (FR-010) in the
 * browser for the first time -- the desktop app has had an equivalent
 * combo box since Phase 2, but nothing on the browser side ever called
 * the layout_engine.apply_layout() endpoint until this round. Commits
 * immediately on change, matching PropertyField's own "choice"-kind
 * convention (a <select> has no meaningful per-keystroke concern the
 * way a text field does). Only rendered for container widget types --
 * the caller (PropertyForm) already gates on spec?.is_container. */
function LayoutModeField({
  node,
  onSetLayoutMode,
}: {
  node: WidgetNode
  onSetLayoutMode: (nodeId: string, mode: string | null) => void
}) {
  return (
    <label className="field">
      Layout Mode
      <select
        value={node.layout_mode ?? ''}
        onChange={(e) => onSetLayoutMode(node.node_id, e.target.value === '' ? null : e.target.value)}
      >
        <option value="">None</option>
        {LAYOUT_MODES.map((mode) => (
          <option key={mode} value={mode}>
            {LAYOUT_MODE_LABELS[mode]}
          </option>
        ))}
      </select>
    </label>
  )
}

/** Phase 13 Unit 2: per-container spacing/margin overrides -- only
 * meaningful once a layout mode is active (the caller already gates on
 * node.layout_mode !== null), unlike LayoutModeField, which applies to
 * any container. Committed onBlur, matching GeometryFields' own
 * convention. An empty input commits `null` (revert to the module
 * default); the placeholder shows what that default actually is, so
 * the field communicates "inherits this" instead of looking blank/
 * broken. */
function LayoutSpacingMarginFields({
  node,
  onSetLayoutSpacing,
  onSetLayoutMargin,
}: {
  node: WidgetNode
  onSetLayoutSpacing: (nodeId: string, spacing: number | null) => void
  onSetLayoutMargin: (nodeId: string, margin: number | null) => void
}) {
  return (
    <>
      <label className="field">
        Spacing
        <input
          type="number"
          defaultValue={node.layout_spacing ?? undefined}
          placeholder={`${DEFAULT_LAYOUT_SPACING} (default)`}
          onBlur={(e) => {
            const raw = e.target.value
            const spacing = raw === '' ? null : Number(raw)
            if (spacing !== node.layout_spacing) onSetLayoutSpacing(node.node_id, spacing)
          }}
        />
      </label>
      <label className="field">
        Margin
        <input
          type="number"
          defaultValue={node.layout_margin ?? undefined}
          placeholder={`${DEFAULT_LAYOUT_MARGIN} (default)`}
          onBlur={(e) => {
            const raw = e.target.value
            const margin = raw === '' ? null : Number(raw)
            if (margin !== node.layout_margin) onSetLayoutMargin(node.node_id, margin)
          }}
        />
      </label>
    </>
  )
}

/** Phase 13 Unit 3: cross-axis "Align" and main-axis "Distribute" for
 * vertical/horizontal containers only (the caller gates on
 * isAlignableMode -- a grid/form has no single main/cross axis). Option
 * labels are direction-aware (lib/layout.ts's alignmentLabels): the
 * stored values are axis-relative start/center/end, but a designer
 * picks Top/Left/etc. Commits immediately, like LayoutModeField. Picking
 * the default sends `null` ("unset") rather than an explicit value, so a
 * container nobody has customized stays byte-identical in the project
 * file. */
function LayoutAlignmentFields({
  node,
  mode,
  onSetLayoutAlign,
  onSetLayoutJustify,
}: {
  node: WidgetNode
  mode: AlignableLayoutMode
  onSetLayoutAlign: (nodeId: string, align: string | null) => void
  onSetLayoutJustify: (nodeId: string, justify: string | null) => void
}) {
  const labels = alignmentLabels(mode)
  return (
    <>
      <label className="field">
        Align
        <select
          value={node.layout_align ?? DEFAULT_LAYOUT_ALIGN}
          onChange={(e) => onSetLayoutAlign(node.node_id, e.target.value === DEFAULT_LAYOUT_ALIGN ? null : e.target.value)}
        >
          {LAYOUT_ALIGN_VALUES.map((value) => (
            <option key={value} value={value}>
              {labels.align[value]}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        Distribute
        <select
          value={node.layout_justify ?? DEFAULT_LAYOUT_JUSTIFY}
          onChange={(e) =>
            onSetLayoutJustify(node.node_id, e.target.value === DEFAULT_LAYOUT_JUSTIFY ? null : e.target.value)
          }
        >
          {LAYOUT_JUSTIFY_VALUES.map((value) => (
            <option key={value} value={value}>
              {labels.justify[value]}
            </option>
          ))}
        </select>
      </label>
    </>
  )
}

/** Phase 12: x/y/width/height -- first-class WidgetNode fields, not
 * PropertySpec-driven, previously only editable via canvas drag/resize
 * in the browser (desktop's own "General" group already has these).
 * Committed onBlur, matching every other numeric PropertyField's own
 * convention. Disabled while locked -- locked specifically means
 * "prevents drag/resize" (Phase 10 Round 2's documented semantics), so
 * this is that same guard's Property Inspector equivalent; every other
 * section stays editable regardless of lock state. */
function GeometryFields({
  node,
  onMoveWidget,
  onResizeWidget,
}: {
  node: WidgetNode
  onMoveWidget: (nodeId: string, x: number, y: number) => void
  onResizeWidget: (nodeId: string, width: number, height: number) => void
}) {
  return (
    <>
      <label className="field">
        X
        <input
          type="number"
          defaultValue={node.x}
          disabled={node.locked}
          onBlur={(e) => {
            const x = Number(e.target.value)
            if (x !== node.x) onMoveWidget(node.node_id, x, node.y)
          }}
        />
      </label>
      <label className="field">
        Y
        <input
          type="number"
          defaultValue={node.y}
          disabled={node.locked}
          onBlur={(e) => {
            const y = Number(e.target.value)
            if (y !== node.y) onMoveWidget(node.node_id, node.x, y)
          }}
        />
      </label>
      {/* Keyed by value: these inputs are uncontrolled (defaultValue), so
          without a key they would keep showing a stale number when the
          server changes the size underneath them -- e.g. setting a max
          width re-clamps this very widget (Phase 13 Unit 4). */}
      <label className="field">
        Width
        <input
          key={`width-${node.width}`}
          type="number"
          min={16}
          defaultValue={node.width}
          disabled={node.locked}
          onBlur={(e) => {
            const width = Number(e.target.value)
            if (width !== node.width) onResizeWidget(node.node_id, width, node.height)
          }}
        />
      </label>
      <label className="field">
        Height
        <input
          key={`height-${node.height}`}
          type="number"
          min={16}
          defaultValue={node.height}
          disabled={node.locked}
          onBlur={(e) => {
            const height = Number(e.target.value)
            if (height !== node.height) onResizeWidget(node.node_id, node.width, height)
          }}
        />
      </label>
    </>
  )
}

/** Phase 13 Unit 4: optional min/max width and height, for ANY widget
 * type. Blank means "no limit" (commits null; the placeholder says so).
 * Each commit sends all four stored values with just the edited one
 * changed -- the endpoint is a full replace because min <= max is a
 * cross-field rule validated server-side. Committed onBlur like every
 * other numeric field here, and deliberately NOT disabled while locked:
 * locked means "prevents canvas drag/resize", and these are properties,
 * not a gesture. */
function SizeLimitFields({
  node,
  onSetSizeLimits,
}: {
  node: WidgetNode
  onSetSizeLimits: (nodeId: string, limits: SizeLimitsPayload) => void
}) {
  const fields: { key: keyof SizeLimitsPayload; label: string }[] = [
    { key: 'min_width', label: 'Min Width' },
    { key: 'max_width', label: 'Max Width' },
    { key: 'min_height', label: 'Min Height' },
    { key: 'max_height', label: 'Max Height' },
  ]
  return (
    <>
      {fields.map(({ key, label }) => (
        <label className="field" key={key}>
          {label}
          <input
            key={`${key}-${node[key]}`}
            type="number"
            min={1}
            defaultValue={node[key] ?? undefined}
            placeholder="none"
            onBlur={(e) => {
              const raw = e.target.value
              const value = raw === '' ? null : Number(raw)
              if (value === node[key]) return
              onSetSizeLimits(node.node_id, {
                min_width: node.min_width,
                max_width: node.max_width,
                min_height: node.min_height,
                max_height: node.max_height,
                [key]: value,
              })
            }}
          />
        </label>
      ))}
    </>
  )
}

function PropertyField({
  spec,
  value,
  onChange,
}: {
  spec: PropertySpec
  value: unknown
  onChange: (value: unknown) => void
}) {
  const label = spec.name.replace(/_/g, ' ')

  if (spec.name === 'image_path') {
    return (
      <label className="field">
        {label}
        <ImagePathField value={String(value ?? '')} onChange={onChange} />
      </label>
    )
  }

  const controls: Record<PropertyKind, () => ReactElement> = {
    text: () => (
      <input type="text" defaultValue={String(value ?? '')} onBlur={(e) => onChange(e.target.value)} />
    ),
    font: () => (
      <input type="text" defaultValue={String(value ?? '')} onBlur={(e) => onChange(e.target.value)} />
    ),
    multiline_text: () => (
      <textarea defaultValue={String(value ?? '')} onBlur={(e) => onChange(e.target.value)} />
    ),
    bool: () => <input type="checkbox" checked={Boolean(value)} onChange={(e) => onChange(e.target.checked)} />,
    int: () => (
      <input
        type="number"
        defaultValue={Number(value ?? 0)}
        onBlur={(e) => onChange(Number(e.target.value))}
      />
    ),
    choice: () => (
      <select defaultValue={String(value ?? '')} onChange={(e) => onChange(e.target.value)}>
        {spec.choices.map((choice) => (
          <option key={choice} value={choice}>
            {choice}
          </option>
        ))}
      </select>
    ),
    color: () => (
      <input type="color" value={String(value || '#000000')} onChange={(e) => onChange(e.target.value)} />
    ),
  }

  return (
    <label className="field">
      {label}
      {controls[spec.kind]()}
    </label>
  )
}

/** image_path's control: the plain text field still works (typing an
 * exact resources/-relative filename), plus an upload button that
 * copies a real file into <project>/resources/ via
 * ProjectManager.add_asset_bytes and fills the field with the path it
 * returns -- the asset-management UI that never existed anywhere in
 * this app before (core/project.py's add_asset/list_assets had zero
 * UI callers, desktop or browser, prior to this round). */
function ImagePathField({ value, onChange }: { value: string; onChange: (value: unknown) => void }) {
  const [error, setError] = useState<string | null>(null)

  const handleUpload = (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return
    void (async () => {
      try {
        setError(null)
        const { path } = await api.uploadAsset(file)
        onChange(path)
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err))
      }
    })()
  }

  return (
    <>
      {/* keyed by value: remounts (picking up the new default) once an
          upload commits a new path server-side, without turning this
          into a per-keystroke controlled input */}
      <input key={value} type="text" defaultValue={value} onBlur={(e) => onChange(e.target.value)} />
      <input type="file" accept="image/*" onChange={handleUpload} />
      {error && <span className="field-error">{error}</span>}
    </>
  )
}
