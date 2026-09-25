import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { DirectoryPicker } from './DirectoryPicker'
import { ApiError } from '../api/client'
import type { BrowseResult } from '../api/types'

const { browseFilesystemMock } = vi.hoisted(() => ({ browseFilesystemMock: vi.fn() }))
vi.mock('../api/client', async () => {
  const actual = await vi.importActual<typeof import('../api/client')>('../api/client')
  return { ...actual, api: { ...actual.api, browseFilesystem: browseFilesystemMock } }
})

function result(overrides: Partial<BrowseResult> = {}): BrowseResult {
  return {
    current_path: 'C:\\Users\\me',
    parent_path: 'C:\\Users',
    directories: [
      { name: 'Documents', path: 'C:\\Users\\me\\Documents', is_project: false },
      { name: 'MyProject', path: 'C:\\Users\\me\\MyProject', is_project: true },
    ],
    ...overrides,
  }
}

describe('DirectoryPicker', () => {
  it('loads and shows the current path and its subdirectories on mount', async () => {
    browseFilesystemMock.mockResolvedValueOnce(result())
    render(<DirectoryPicker onSelect={vi.fn()} onCancel={vi.fn()} />)

    expect(await screen.findByText('C:\\Users\\me')).toBeInTheDocument()
    expect(screen.getByText('Documents')).toBeInTheDocument()
    expect(screen.getByText('MyProject')).toBeInTheDocument()
  })

  it('clicking a plain subdirectory navigates into it', async () => {
    browseFilesystemMock.mockResolvedValueOnce(result())
    render(<DirectoryPicker onSelect={vi.fn()} onCancel={vi.fn()} />)
    await screen.findByText('Documents')

    browseFilesystemMock.mockResolvedValueOnce(
      result({ current_path: 'C:\\Users\\me\\Documents', parent_path: 'C:\\Users\\me', directories: [] }),
    )
    await userEvent.click(screen.getByText('Documents'))

    expect(browseFilesystemMock).toHaveBeenLastCalledWith('C:\\Users\\me\\Documents')
    expect(await screen.findByText('No subfolders.')).toBeInTheDocument()
  })

  it('clicking a project folder navigates into it when selectProjectsDirectly is off', async () => {
    browseFilesystemMock.mockResolvedValueOnce(result())
    const onSelect = vi.fn()
    render(<DirectoryPicker onSelect={onSelect} onCancel={vi.fn()} />)
    await screen.findByText('MyProject')

    browseFilesystemMock.mockResolvedValueOnce(result({ current_path: 'C:\\Users\\me\\MyProject', directories: [] }))
    await userEvent.click(screen.getByText('MyProject'))
    expect(onSelect).not.toHaveBeenCalled()
    expect(browseFilesystemMock).toHaveBeenLastCalledWith('C:\\Users\\me\\MyProject')
  })

  it('clicking a project folder selects it directly when selectProjectsDirectly is on', async () => {
    browseFilesystemMock.mockResolvedValueOnce(result())
    const onSelect = vi.fn()
    render(<DirectoryPicker selectProjectsDirectly onSelect={onSelect} onCancel={vi.fn()} />)
    await screen.findByText('MyProject')

    await userEvent.click(screen.getByText('MyProject'))
    expect(onSelect).toHaveBeenCalledWith('C:\\Users\\me\\MyProject')
  })

  it('the Up button navigates to the parent path', async () => {
    browseFilesystemMock.mockResolvedValueOnce(result())
    render(<DirectoryPicker onSelect={vi.fn()} onCancel={vi.fn()} />)
    await screen.findByText('C:\\Users\\me')

    browseFilesystemMock.mockResolvedValueOnce(result({ current_path: 'C:\\Users', parent_path: 'C:\\', directories: [] }))
    await userEvent.click(screen.getByRole('button', { name: 'Up' }))
    expect(browseFilesystemMock).toHaveBeenLastCalledWith('C:\\Users')
  })

  it('the Up button is disabled at a filesystem root (parent_path is null)', async () => {
    browseFilesystemMock.mockResolvedValueOnce(result({ current_path: 'C:\\', parent_path: null }))
    render(<DirectoryPicker onSelect={vi.fn()} onCancel={vi.fn()} />)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Up' })).toBeDisabled())
  })

  it('Select This Folder calls onSelect with the current path', async () => {
    browseFilesystemMock.mockResolvedValueOnce(result())
    const onSelect = vi.fn()
    render(<DirectoryPicker onSelect={onSelect} onCancel={vi.fn()} />)
    await screen.findByText('C:\\Users\\me')

    await userEvent.click(screen.getByRole('button', { name: 'Select This Folder' }))
    expect(onSelect).toHaveBeenCalledWith('C:\\Users\\me')
  })

  it('a manually pasted path can be used even if browsing never resolves', async () => {
    browseFilesystemMock.mockImplementationOnce(() => new Promise(() => {})) // never resolves
    const onSelect = vi.fn()
    render(<DirectoryPicker onSelect={onSelect} onCancel={vi.fn()} />)

    await userEvent.type(screen.getByLabelText(/Or paste a path directly/), 'C:\\Some\\Typed\\Path')
    await userEvent.click(screen.getByRole('button', { name: 'Use This Path' }))
    expect(onSelect).toHaveBeenCalledWith('C:\\Some\\Typed\\Path')
  })

  it('a manually pasted path can be used after browsing fails with an error', async () => {
    browseFilesystemMock.mockRejectedValueOnce(new ApiError(404, 'Not Found'))
    const onSelect = vi.fn()
    render(<DirectoryPicker onSelect={onSelect} onCancel={vi.fn()} />)
    await screen.findByText('Not Found')

    await userEvent.type(screen.getByLabelText(/Or paste a path directly/), 'C:\\Some\\Typed\\Path')
    await userEvent.click(screen.getByRole('button', { name: 'Use This Path' }))
    expect(onSelect).toHaveBeenCalledWith('C:\\Some\\Typed\\Path')
  })

  it('Cancel calls onCancel', async () => {
    browseFilesystemMock.mockResolvedValueOnce(result())
    const onCancel = vi.fn()
    render(<DirectoryPicker onSelect={vi.fn()} onCancel={onCancel} />)
    await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onCancel).toHaveBeenCalled()
  })
})
