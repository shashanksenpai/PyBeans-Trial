/**
 * Shared types mirroring the JSON shapes pybeans/server/ actually
 * returns -- which are themselves the same shapes
 * pybeans/design/model.py's to_dict()/pybeans/design/widget_registry.py's
 * dataclasses.asdict() produce. Keep these in sync with those, not
 * with any hand-designed API schema of their own.
 */

export type PropertyKind = 'text' | 'multiline_text' | 'bool' | 'int' | 'choice' | 'color' | 'font'

export interface PropertySpec {
  name: string
  kind: PropertyKind
  default: unknown
  choices: string[]
}

export interface WidgetTypeSpec {
  type_id: string
  display_name: string
  category: string
  default_size: [number, number]
  is_container: boolean
  property_specs: PropertySpec[]
  signals: string[]
}

export interface WidgetNode {
  node_id: string
  widget_type: string
  object_name: string
  x: number
  y: number
  width: number
  height: number
  visible: boolean
  layout_mode: string | null
  layout_spacing: number | null
  layout_margin: number | null
  layout_align: string | null
  layout_justify: string | null
  min_width: number | null
  max_width: number | null
  min_height: number | null
  max_height: number | null
  locked: boolean
  properties: Record<string, unknown>
  children: WidgetNode[]
  nav_target_page_id: string | null
}

/** Phase 13 Unit 4: the PATCH /widgets/{id}/size-limits body -- all four
 * limits, null = no limit (a full replace, not a partial update). */
export interface SizeLimitsPayload {
  min_width: number | null
  max_width: number | null
  min_height: number | null
  max_height: number | null
}

export interface DesignDocument {
  root: WidgetNode
}

export interface ProjectSummary {
  project_id: string
  name: string
  root_path: string
}

export interface PagesState {
  pages: Record<string, { name: string }>
  start_page_id: string | null
  current_page_id: string | null
}

export interface UndoState {
  can_undo: boolean
  can_redo: boolean
}

export interface RecentProject {
  project_path: string
  project_name: string
  last_opened_at: string
}

export interface DirectoryEntry {
  name: string
  path: string
  is_project: boolean
}

export interface BrowseResult {
  current_path: string
  parent_path: string | null
  directories: DirectoryEntry[]
}

/** Response shape for mutations that create/free new nodes (duplicate,
 * paste, group, ungroup) -- callers need to know which ids are new so
 * they can select the result, unlike simpler mutations that only ever
 * return the updated document. */
export interface MutationResult {
  document: DesignDocument
  new_node_ids: string[]
}
