import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { LandingGate } from './App'
import type { BrowseResult, ProjectSummary, RecentProject } from './api/types'

const { listRecentProjectsMock, getDefaultLocationMock, createProjectMock, openProjectMock, setDefaultLocationMock, browseFilesystemMock } =
  vi.hoisted(() => ({
    listRecentProjectsMock: vi.fn(),
    getDefaultLocationMock: vi.fn(),
    createProjectMock: vi.fn(),
    openProjectMock: vi.fn(),
    setDefaultLocationMock: vi.fn(),
    browseFilesystemMock: vi.fn(),
  }))

vi.mock('./api/client', async () => {
  const actual = await vi.importActual<typeof import('./api/client')>('./api/client')
  return {
    ...actual,
    api: {
      ...actual.api,
      listRecentProjects: listRecentProjectsMock,
      getDefaultLocation: getDefaultLocationMock,
      createProject: createProjectMock,
      openProject: openProjectMock,
      setDefaultLocation: setDefaultLocationMock,
      browseFilesystem: browseFilesystemMock,
    },
  }
})

const PROJECT: ProjectSummary = { project_id: 'p1', name: 'MyProject', root_path: 'C:\\Users\\me\\MyProject' }
const RECENT: RecentProject[] = [
  { project_path: 'C:\\Users\\me\\MyProject', project_name: 'MyProject', last_opened_at: '2026-01-01T00:00:00Z' },
]

function browseResult(overrides: Partial<BrowseResult> = {}): BrowseResult {
  return { current_path: 'C:\\Users\\me', parent_path: 'C:\\Users', directories: [], ...overrides }
}

function setUp(recent: RecentProject[] = [], defaultLocation: string | null = null) {
  listRecentProjectsMock.mockResolvedValue(recent)
  getDefaultLocationMock.mockResolvedValue({ path: defaultLocation })
}

describe('LandingGate', () => {
  it('shows no Recent Projects section when there are none', async () => {
    setUp([])
    render(<LandingGate error={null} onActivated={vi.fn()} onError={vi.fn()} />)
    await waitFor(() => expect(listRecentProjectsMock).toHaveBeenCalled())
    expect(screen.queryByText('Recent Projects')).not.toBeInTheDocument()
  })

  it('lists recent projects and opens one on click', async () => {
    setUp(RECENT)
    openProjectMock.mockResolvedValueOnce(PROJECT)
    const onActivated = vi.fn()
    render(<LandingGate error={null} onActivated={onActivated} onError={vi.fn()} />)

    const entry = await screen.findByText('MyProject')
    await userEvent.click(entry)

    expect(openProjectMock).toHaveBeenCalledWith('C:\\Users\\me\\MyProject')
    await waitFor(() => expect(onActivated).toHaveBeenCalledWith(PROJECT))
  })

  it('creating a project with a browsed directory calls createProject and remembers the location', async () => {
    setUp([], null)
    browseFilesystemMock.mockResolvedValueOnce(
      browseResult({ directories: [{ name: 'Docs', path: 'C:\\Users\\me\\Docs', is_project: false }] }),
    )
    createProjectMock.mockResolvedValueOnce(PROJECT)
    const onActivated = vi.fn()
    render(<LandingGate error={null} onActivated={onActivated} onError={vi.fn()} />)
    await waitFor(() => expect(listRecentProjectsMock).toHaveBeenCalled())

    await userEvent.click(screen.getByRole('button', { name: 'Browse…' }))
    await screen.findByText('C:\\Users\\me')
    await userEvent.click(screen.getByRole('button', { name: 'Select This Folder' }))

    await userEvent.clear(screen.getByLabelText('Project name'))
    await userEvent.type(screen.getByLabelText('Project name'), 'MyProject')
    await userEvent.click(screen.getByRole('button', { name: 'Create Project' }))

    await waitFor(() => expect(createProjectMock).toHaveBeenCalledWith('MyProject', 'C:\\Users\\me'))
    expect(setDefaultLocationMock).toHaveBeenCalledWith('C:\\Users\\me')
    expect(onActivated).toHaveBeenCalledWith(PROJECT)
  })

  it('opening a project via browse opens it directly when a project folder is picked', async () => {
    setUp([], null)
    browseFilesystemMock.mockResolvedValueOnce(
      browseResult({ directories: [{ name: 'MyProject', path: 'C:\\Users\\me\\MyProject', is_project: true }] }),
    )
    openProjectMock.mockResolvedValueOnce(PROJECT)
    const onActivated = vi.fn()
    render(<LandingGate error={null} onActivated={onActivated} onError={vi.fn()} />)
    await waitFor(() => expect(listRecentProjectsMock).toHaveBeenCalled())

    await userEvent.click(screen.getByRole('button', { name: 'Open Project…' }))
    const projectEntry = await screen.findByText('MyProject')
    await userEvent.click(projectEntry)

    expect(openProjectMock).toHaveBeenCalledWith('C:\\Users\\me\\MyProject')
    await waitFor(() => expect(onActivated).toHaveBeenCalledWith(PROJECT))
  })

  it('shows the error banner passed in via props', async () => {
    setUp([])
    render(<LandingGate error="Something went wrong." onActivated={vi.fn()} onError={vi.fn()} />)
    expect(screen.getByText('Something went wrong.')).toBeInTheDocument()
  })
})
