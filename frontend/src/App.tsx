/**
 * Top-level app: project create/open gate, then the 4-panel workspace
 * (Toolbox | Canvas | Object Hierarchy + Property Inspector), matching
 * the desktop app's own panel set (minus Database/AI Assistant/Output
 * Console, which are Unit 5+ scope -- see the Phase 9 plan).
 */
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api, ApiError } from './api/client'
import type {
  DesignDocument,
  MutationResult,
  PagesState,
  ProjectSummary,
  RecentProject,
  SizeLimitsPayload,
  WidgetTypeSpec,
} from './api/types'
import { Canvas } from './components/Canvas'
import { DirectoryPicker } from './components/DirectoryPicker'
import { ObjectHierarchy } from './components/ObjectHierarchy'
import { PropertyInspector } from './components/PropertyInspector'
import { ThemeToggle } from './components/ThemeToggle'
import { Toolbox } from './components/Toolbox'
import { SelectionProvider } from './state/SelectionContext'

export default function App() {
  const [project, setProject] = useState<ProjectSummary | null | undefined>(undefined) // undefined = "still checking"
  const [registry, setRegistry] = useState<WidgetTypeSpec[]>([])
  const [pages, setPages] = useState<PagesState | null>(null)
  const [document, setDocument] = useState<DesignDocument | null>(null)
  const [error, setError] = useState<string | null>(null)

  const runAction = useCallback(async (action: () => Promise<void>) => {
    try {
      setError(null)
      await action()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
    }
  }, [])

  const refreshPages = useCallback(async () => setPages(await api.listPages()), [])
  const refreshDocument = useCallback(async () => setDocument(await api.getDocument()), [])

  useEffect(() => {
    void runAction(async () => {
      const active = await api.getActiveProject()
      setProject(active)
      setRegistry(await api.getWidgetRegistry())
      if (active) {
        await refreshPages()
        await refreshDocument()
      }
    })
  }, [refreshDocument, refreshPages, runAction])

  const handleProjectActivated = (activated: ProjectSummary) => {
    void runAction(async () => {
      setProject(activated)
      await refreshPages()
      await refreshDocument()
    })
  }

  const handleAddWidget = (typeId: string, x = 20, y = 20) => {
    const spec = registry.find((s) => s.type_id === typeId)
    const [defaultWidth, defaultHeight] = spec?.default_size ?? [100, 30]
    void runAction(async () => {
      await api.addWidget({ widget_type: typeId, x, y, width: defaultWidth, height: defaultHeight })
      await refreshDocument()
    })
  }

  const handleMoveWidget = (nodeId: string, x: number, y: number) => {
    void runAction(async () => {
      await api.moveWidget(nodeId, x, y)
      await refreshDocument()
    })
  }

  const handleResizeWidget = (nodeId: string, width: number, height: number) => {
    void runAction(async () => {
      await api.resizeWidget(nodeId, width, height)
      await refreshDocument()
    })
  }

  const handleNudgeWidgets = (moves: { node_id: string; x: number; y: number }[]) => {
    void runAction(async () => {
      setDocument(await api.nudgeWidgets(moves))
    })
  }

  // Phase 10 Round 2: multi-select copy/cut/paste/duplicate/delete/
  // z-order/group. `runMutation` is the shared shape for the four that
  // create or free new nodes (paste/duplicate/group/ungroup) -- they
  // all need to report which ids are new so Canvas.tsx (the only place
  // useSelection() is in scope) can select the result once the
  // request resolves, unlike every other handler here which is
  // fire-and-forget.
  const runMutation = useCallback(async (action: () => Promise<MutationResult>): Promise<string[]> => {
    try {
      setError(null)
      const result = await action()
      setDocument(result.document)
      return result.new_node_ids
    } catch (err) {
      setError(err instanceof ApiError ? err.message : String(err))
      return []
    }
  }, [])

  const handleCopyWidgets = (nodeIds: string[]) => {
    void runAction(async () => {
      await api.copyWidgets(nodeIds)
    })
  }

  const handleCutWidgets = (nodeIds: string[]) => {
    void runAction(async () => {
      setDocument(await api.cutWidgets(nodeIds))
    })
  }

  const handlePasteClipboard = () => runMutation(() => api.pasteClipboard())

  const handleDuplicateWidgets = (nodeIds: string[]) => runMutation(() => api.duplicateWidgets(nodeIds))

  const handleRemoveWidgets = (nodeIds: string[]) => {
    void runAction(async () => {
      setDocument(await api.removeWidgets(nodeIds))
    })
  }

  const handleGroupWidgets = (nodeIds: string[]) => runMutation(() => api.groupWidgets(nodeIds))

  const handleUngroupWidget = (nodeId: string) => runMutation(() => api.ungroupWidget(nodeId))

  const handleReparentWidget = (nodeId: string, newParentId: string, index: number | null) => {
    void runAction(async () => {
      await api.reparentWidget(nodeId, newParentId, index)
      await refreshDocument()
    })
  }

  const handleSetLayoutMode = (nodeId: string, mode: string | null) => {
    void runAction(async () => {
      await api.setLayoutMode(nodeId, mode)
      await refreshDocument()
    })
  }

  const handleSetLayoutSpacing = (nodeId: string, spacing: number | null) => {
    void runAction(async () => {
      await api.setLayoutSpacing(nodeId, spacing)
      await refreshDocument()
    })
  }

  const handleSetLayoutMargin = (nodeId: string, margin: number | null) => {
    void runAction(async () => {
      await api.setLayoutMargin(nodeId, margin)
      await refreshDocument()
    })
  }

  const handleSetLayoutAlign = (nodeId: string, align: string | null) => {
    void runAction(async () => {
      await api.setLayoutAlign(nodeId, align)
      await refreshDocument()
    })
  }

  const handleSetLayoutJustify = (nodeId: string, justify: string | null) => {
    void runAction(async () => {
      await api.setLayoutJustify(nodeId, justify)
      await refreshDocument()
    })
  }

  const handleSetSizeLimits = (nodeId: string, limits: SizeLimitsPayload) => {
    void runAction(async () => {
      await api.setSizeLimits(nodeId, limits)
      await refreshDocument()
    })
  }

  const handleSetLocked = (nodeId: string, locked: boolean) => {
    void runAction(async () => {
      await api.setLocked(nodeId, locked)
      await refreshDocument()
    })
  }

  const handleSetVisible = (nodeId: string, visible: boolean) => {
    void runAction(async () => {
      await api.setVisible(nodeId, visible)
      await refreshDocument()
    })
  }

  const handleRename = (nodeId: string, newName: string) => {
    void runAction(async () => {
      await api.renameWidget(nodeId, newName)
      await refreshDocument()
    })
  }

  const handleSetProperty = (nodeId: string, key: string, value: unknown) => {
    void runAction(async () => {
      await api.setProperties(nodeId, { [key]: value })
      await refreshDocument()
    })
  }

  const handleSwitchPage = (pageId: string) => {
    void runAction(async () => {
      setDocument(await api.switchPage(pageId));
      await refreshPages()
    })
  }

  const handleAddPage = () => {
    const name = window.prompt('New page name:', 'New Page')
    if (!name) return
    void runAction(async () => {
      const { page_id } = await api.addPage(name)
      await api.switchPage(page_id)
      await refreshPages()
      await refreshDocument()
    })
  }

  const handleSave = () => {
    void runAction(async () => {
      await api.saveProject()
    })
  }

  const handleCloseProject = () => {
    void runAction(async () => {
      await api.closeProject()
      setProject(null)
      setPages(null)
      setDocument(null)
    })
  }

  if (project === undefined) {
    return <div className="app-loading">Loading…</div>
  }

  if (project === null) {
    return <LandingGate error={error} onActivated={handleProjectActivated} onError={setError} />
  }

  return (
    <SelectionProvider>
      <div className="app">
        <header className="app-header">
          <h1>PyBeans — {project.name}</h1>
          <div className="page-bar">
            {pages &&
              Object.entries(pages.pages).map(([pageId, page]) => (
                <button
                  key={pageId}
                  type="button"
                  className={pageId === pages.current_page_id ? 'page-tab page-tab-active' : 'page-tab'}
                  onClick={() => handleSwitchPage(pageId)}
                >
                  {page.name}
                </button>
              ))}
            <button type="button" onClick={handleAddPage}>
              + Page
            </button>
          </div>
          <button type="button" onClick={handleSave}>
            Save Project
          </button>
          <button type="button" onClick={handleCloseProject}>
            Close Project
          </button>
          <ThemeToggle />
        </header>
        {error && <div className="error-banner">{error}</div>}
        <div className="app-body">
          <Toolbox registry={registry} onAddWidget={handleAddWidget} />
          <Canvas
            document={document}
            onMoveWidget={handleMoveWidget}
            onResizeWidget={handleResizeWidget}
            onDropWidget={handleAddWidget}
            onNudgeWidgets={handleNudgeWidgets}
            onRemoveWidgets={handleRemoveWidgets}
            onCopyWidgets={handleCopyWidgets}
            onCutWidgets={handleCutWidgets}
            onPasteClipboard={handlePasteClipboard}
            onDuplicateWidgets={handleDuplicateWidgets}
            onGroupWidgets={handleGroupWidgets}
            onUngroupWidget={handleUngroupWidget}
            onReparentWidget={handleReparentWidget}
          />
          <div className="side-panels">
            <ObjectHierarchy
              document={document}
              onSetLocked={handleSetLocked}
              onSetVisible={handleSetVisible}
              onReparentWidget={handleReparentWidget}
            />
            <PropertyInspector
              document={document}
              registry={registry}
              onRename={handleRename}
              onSetProperty={handleSetProperty}
              onMoveWidget={handleMoveWidget}
              onResizeWidget={handleResizeWidget}
              onSetLayoutMode={handleSetLayoutMode}
              onSetLayoutSpacing={handleSetLayoutSpacing}
              onSetLayoutMargin={handleSetLayoutMargin}
              onSetLayoutAlign={handleSetLayoutAlign}
              onSetLayoutJustify={handleSetLayoutJustify}
              onSetSizeLimits={handleSetSizeLimits}
            />
          </div>
        </div>
      </div>
    </SelectionProvider>
  )
}

export function LandingGate({
  error,
  onActivated,
  onError,
}: {
  error: string | null
  onActivated: (project: ProjectSummary) => void
  onError: (message: string) => void
}) {
  const [recent, setRecent] = useState<RecentProject[] | null>(null)
  const [defaultLocation, setDefaultLocationState] = useState<string | null>(null)
  const [name, setName] = useState('MyProject')
  const [parentDirectory, setParentDirectory] = useState('')
  const [pickerMode, setPickerMode] = useState<'new' | 'open' | null>(null)

  useEffect(() => {
    void (async () => {
      try {
        setRecent(await api.listRecentProjects())
        const { path } = await api.getDefaultLocation()
        setDefaultLocationState(path)
        if (path) setParentDirectory(path)
      } catch (err) {
        onError(err instanceof ApiError ? err.message : String(err))
      }
    })()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const openByPath = (path: string) => {
    void (async () => {
      try {
        onActivated(await api.openProject(path))
      } catch (err) {
        onError(err instanceof ApiError ? err.message : String(err))
      }
    })()
  }

  const handleCreate = (event: FormEvent) => {
    event.preventDefault()
    void (async () => {
      try {
        const project = await api.createProject(name, parentDirectory)
        if (parentDirectory) await api.setDefaultLocation(parentDirectory)
        onActivated(project)
      } catch (err) {
        onError(err instanceof ApiError ? err.message : String(err))
      }
    })()
  }

  return (
    <div className="new-project-gate">
      <div className="new-project-gate-header">
        <h1>PyBeans — Browser Design Canvas</h1>
        <ThemeToggle />
      </div>

      {recent && recent.length > 0 && (
        <section className="recent-projects">
          <h2>Recent Projects</h2>
          <ul>
            {recent.map((entry) => (
              <li key={entry.project_path}>
                <button type="button" onClick={() => openByPath(entry.project_path)}>
                  <span className="recent-project-name">{entry.project_name}</span>
                  <span className="recent-project-path">{entry.project_path}</span>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}

      <form onSubmit={handleCreate}>
        <label>
          Project name
          <input type="text" value={name} onChange={(e) => setName(e.target.value)} required />
        </label>
        <label>
          Parent directory
          <div className="directory-field">
            <input type="text" value={parentDirectory} readOnly placeholder="Choose a folder…" required />
            <button type="button" onClick={() => setPickerMode('new')}>
              Browse…
            </button>
          </div>
        </label>
        <button type="submit">Create Project</button>
      </form>

      <button type="button" onClick={() => setPickerMode('open')}>
        Open Project…
      </button>

      {error && <div className="error-banner">{error}</div>}

      {pickerMode && (
        <DirectoryPicker
          initialPath={parentDirectory || defaultLocation}
          selectProjectsDirectly={pickerMode === 'open'}
          onSelect={(path) => {
            setPickerMode(null)
            if (pickerMode === 'new') setParentDirectory(path)
            else openByPath(path)
          }}
          onCancel={() => setPickerMode(null)}
        />
      )}
    </div>
  )
}
