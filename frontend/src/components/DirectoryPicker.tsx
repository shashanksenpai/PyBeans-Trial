/**
 * Server-backed folder browser: the browser's own File System Access
 * API deliberately never exposes a real OS path string to JS, so a
 * native picker can't hand the FastAPI backend (same machine, no auth)
 * a path it can use. This re-queries GET /api/filesystem/browse as the
 * user clicks into folders instead -- see docs/PROJECT_CONTEXT.md's
 * browser-workspace-UX entry for why.
 */
import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { api, ApiError } from '../api/client'
import type { BrowseResult } from '../api/types'

interface DirectoryPickerProps {
  initialPath?: string | null
  /** When true, clicking a folder already marked as a PyBeans project
   * selects it directly instead of navigating into it -- the "Open
   * Project" flow. New-project browsing leaves this off: every folder
   * (project or not) is just a possible target to navigate into or pick. */
  selectProjectsDirectly?: boolean
  onSelect: (path: string) => void
  onCancel: () => void
}

export function DirectoryPicker({
  initialPath,
  selectProjectsDirectly = false,
  onSelect,
  onCancel,
}: DirectoryPickerProps) {
  const [result, setResult] = useState<BrowseResult | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [manualPath, setManualPath] = useState('')

  const load = useCallback((path?: string | null) => {
    void (async () => {
      try {
        setError(null)
        setResult(await api.browseFilesystem(path ?? undefined))
      } catch (err) {
        setError(err instanceof ApiError ? err.message : String(err))
      }
    })()
  }, [])

  useEffect(() => {
    load(initialPath)
    // Only re-run when the picker first opens with a given starting path.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  return (
    <div className="modal-overlay">
      <div className="modal directory-picker">
        <h2>Choose a folder</h2>
        <div className="directory-picker-path">{result?.current_path ?? 'Loading…'}</div>
        <button type="button" disabled={!result?.parent_path} onClick={() => load(result?.parent_path)}>
          Up
        </button>
        <ul className="directory-picker-list">
          {result?.directories.map((dir) => (
            <li key={dir.path}>
              <button
                type="button"
                className={dir.is_project ? 'directory-picker-project' : undefined}
                onClick={() => (selectProjectsDirectly && dir.is_project ? onSelect(dir.path) : load(dir.path))}
              >
                {dir.is_project ? '📦 ' : '📁 '}
                <span>{dir.name}</span>
              </button>
            </li>
          ))}
          {result && result.directories.length === 0 && <li className="empty-hint">No subfolders.</li>}
        </ul>
        {error && <div className="error-banner">{error}</div>}
        <form
          className="directory-picker-manual"
          onSubmit={(event: FormEvent) => {
            event.preventDefault()
            if (manualPath.trim()) onSelect(manualPath.trim())
          }}
        >
          <label>
            Or paste a path directly (works even if browsing above doesn't)
            <input
              type="text"
              value={manualPath}
              onChange={(e) => setManualPath(e.target.value)}
              placeholder="C:\Users\you\Documents\MyProject"
            />
          </label>
          <button type="submit" disabled={!manualPath.trim()}>
            Use This Path
          </button>
        </form>
        <div className="directory-picker-actions">
          <button type="button" onClick={onCancel}>
            Cancel
          </button>
          <button type="button" disabled={!result} onClick={() => result && onSelect(result.current_path)}>
            Select This Folder
          </button>
        </div>
      </div>
    </div>
  )
}
