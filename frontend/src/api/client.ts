/**
 * Typed fetch wrappers over pybeans/server/'s FastAPI routes. One
 * function per endpoint, matching the route modules 1:1
 * (routes/projects.py -> the project* functions, etc.) so a change on
 * either side is easy to keep in sync.
 */
import type {
  BrowseResult,
  DesignDocument,
  MutationResult,
  PagesState,
  ProjectSummary,
  RecentProject,
  SizeLimitsPayload,
  UndoState,
  WidgetNode,
  WidgetTypeSpec,
} from './types'

const BASE = '/api'

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...init,
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: response.statusText }))
    throw new ApiError(response.status, body.detail ?? response.statusText)
  }
  if (response.status === 204) return undefined as T
  return (await response.json()) as T
}

export const api = {
  // -- projects -------------------------------------------------------
  getActiveProject: () => request<ProjectSummary | null>('/projects'),
  createProject: (name: string, parentDirectory: string, description = '', author = '') =>
    request<ProjectSummary>('/projects', {
      method: 'POST',
      body: JSON.stringify({ name, parent_directory: parentDirectory, description, author }),
    }),
  openProject: (path: string) =>
    request<ProjectSummary>('/projects/open', { method: 'POST', body: JSON.stringify({ path }) }),
  saveProject: () => request<{ ok: true }>('/projects/save', { method: 'POST' }),
  closeProject: () => request<{ ok: true }>('/projects/close', { method: 'POST' }),
  listRecentProjects: () => request<RecentProject[]>('/projects/recent'),
  getDefaultLocation: () => request<{ path: string | null }>('/projects/default-location'),
  setDefaultLocation: (path: string) =>
    request<{ ok: true }>('/projects/default-location', { method: 'PATCH', body: JSON.stringify({ path }) }),

  // -- filesystem (the "Browse..." directory picker) --------------------
  browseFilesystem: (path?: string) =>
    request<BrowseResult>(`/filesystem/browse${path ? `?path=${encodeURIComponent(path)}` : ''}`),

  // -- assets (image widget upload/list/serve) ---------------------------
  listAssets: () => request<string[]>('/projects/assets'),
  uploadAsset: async (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    const response = await fetch(`${BASE}/projects/assets`, { method: 'POST', body: formData })
    if (!response.ok) {
      const body = await response.json().catch(() => ({ detail: response.statusText }))
      throw new ApiError(response.status, body.detail ?? response.statusText)
    }
    return (await response.json()) as { path: string }
  },
  assetUrl: (relativePath: string) =>
    `${BASE}/projects/assets/${relativePath.split('/').map(encodeURIComponent).join('/')}`,

  // -- pages ------------------------------------------------------------
  listPages: () => request<PagesState>('/pages'),
  addPage: (name: string) =>
    request<{ page_id: string }>('/pages', { method: 'POST', body: JSON.stringify({ name }) }),
  switchPage: (pageId: string) => request<DesignDocument>(`/pages/${pageId}/switch`, { method: 'POST' }),
  deletePage: (pageId: string) => request<{ ok: true }>(`/pages/${pageId}`, { method: 'DELETE' }),
  renamePage: (pageId: string, name: string) =>
    request<{ ok: true }>(`/pages/${pageId}`, { method: 'PATCH', body: JSON.stringify({ name }) }),
  setStartPage: (pageId: string) => request<{ ok: true }>(`/pages/${pageId}/set-start`, { method: 'POST' }),

  // -- widgets ----------------------------------------------------------
  getWidgetRegistry: () => request<WidgetTypeSpec[]>('/widgets/registry'),
  getDocument: () => request<DesignDocument>('/widgets/document'),
  addWidget: (params: {
    widget_type: string
    x: number
    y: number
    width: number
    height: number
    parent_id?: string
    object_name?: string | null
    properties?: Record<string, unknown>
  }) => request<WidgetNode>('/widgets', { method: 'POST', body: JSON.stringify(params) }),
  removeWidget: (nodeId: string) => request<{ ok: true }>(`/widgets/${nodeId}`, { method: 'DELETE' }),
  moveWidget: (nodeId: string, x: number, y: number) =>
    request<{ ok: true }>(`/widgets/${nodeId}/position`, { method: 'PATCH', body: JSON.stringify({ x, y }) }),
  nudgeWidgets: (moves: { node_id: string; x: number; y: number }[]) =>
    request<DesignDocument>('/widgets/nudge', { method: 'POST', body: JSON.stringify(moves) }),
  resizeWidget: (nodeId: string, width: number, height: number) =>
    request<{ ok: true }>(`/widgets/${nodeId}/size`, {
      method: 'PATCH',
      body: JSON.stringify({ width, height }),
    }),
  reparentWidget: (nodeId: string, newParentId: string, index: number | null = null) =>
    request<{ ok: true }>(`/widgets/${nodeId}/reparent`, {
      method: 'POST',
      body: JSON.stringify({ new_parent_id: newParentId, index }),
    }),
  renameWidget: (nodeId: string, objectName: string) =>
    request<{ ok: true }>(`/widgets/${nodeId}/name`, {
      method: 'PATCH',
      body: JSON.stringify({ object_name: objectName }),
    }),
  duplicateWidget: (nodeId: string) => request<WidgetNode>(`/widgets/${nodeId}/duplicate`, { method: 'POST' }),
  setProperties: (nodeId: string, properties: Record<string, unknown>) =>
    request<WidgetNode>(`/widgets/${nodeId}/properties`, {
      method: 'PATCH',
      body: JSON.stringify({ properties }),
    }),
  setLocked: (nodeId: string, locked: boolean) =>
    request<WidgetNode>(`/widgets/${nodeId}/locked`, { method: 'PATCH', body: JSON.stringify({ locked }) }),
  setVisible: (nodeId: string, visible: boolean) =>
    request<WidgetNode>(`/widgets/${nodeId}/visible`, { method: 'PATCH', body: JSON.stringify({ visible }) }),
  setLayoutMode: (nodeId: string, mode: string | null) =>
    request<WidgetNode>(`/widgets/${nodeId}/layout-mode`, { method: 'PATCH', body: JSON.stringify({ mode }) }),
  setLayoutSpacing: (nodeId: string, spacing: number | null) =>
    request<WidgetNode>(`/widgets/${nodeId}/layout-spacing`, { method: 'PATCH', body: JSON.stringify({ spacing }) }),
  setLayoutMargin: (nodeId: string, margin: number | null) =>
    request<WidgetNode>(`/widgets/${nodeId}/layout-margin`, { method: 'PATCH', body: JSON.stringify({ margin }) }),
  setLayoutAlign: (nodeId: string, align: string | null) =>
    request<WidgetNode>(`/widgets/${nodeId}/layout-align`, { method: 'PATCH', body: JSON.stringify({ align }) }),
  setLayoutJustify: (nodeId: string, justify: string | null) =>
    request<WidgetNode>(`/widgets/${nodeId}/layout-justify`, { method: 'PATCH', body: JSON.stringify({ justify }) }),
  // Phase 13 Unit 4: all four limits in one request (full replace) -- min <= max is a cross-field rule.
  setSizeLimits: (nodeId: string, limits: SizeLimitsPayload) =>
    request<WidgetNode>(`/widgets/${nodeId}/size-limits`, { method: 'PATCH', body: JSON.stringify(limits) }),

  // -- widgets: multi-select copy/cut/paste/duplicate/delete/group (Phase 10 Round 2) --
  copyWidgets: (nodeIds: string[]) => request<{ ok: true }>('/widgets/copy', { method: 'POST', body: JSON.stringify(nodeIds) }),
  cutWidgets: (nodeIds: string[]) =>
    request<DesignDocument>('/widgets/cut', { method: 'POST', body: JSON.stringify(nodeIds) }),
  pasteClipboard: () => request<MutationResult>('/widgets/paste', { method: 'POST' }),
  duplicateWidgets: (nodeIds: string[]) =>
    request<MutationResult>('/widgets/duplicate', { method: 'POST', body: JSON.stringify(nodeIds) }),
  removeWidgets: (nodeIds: string[]) =>
    request<DesignDocument>('/widgets/remove-many', { method: 'POST', body: JSON.stringify(nodeIds) }),
  groupWidgets: (nodeIds: string[]) =>
    request<MutationResult>('/widgets/group', { method: 'POST', body: JSON.stringify(nodeIds) }),
  ungroupWidget: (nodeId: string) => request<MutationResult>(`/widgets/${nodeId}/ungroup`, { method: 'POST' }),

  // -- undo ---------------------------------------------------------------
  getUndoState: () => request<UndoState>('/undo'),
  undo: () => request<DesignDocument | null>('/undo/undo', { method: 'POST' }),
  redo: () => request<DesignDocument | null>('/undo/redo', { method: 'POST' }),
}
