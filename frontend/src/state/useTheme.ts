/**
 * Light/dark theme state for the browser design canvas -- a separate,
 * independent implementation from the desktop app's own
 * ide_theme.py/canvas_theme.py (two different editing surfaces, two
 * different toggle mechanisms, same token-based approach in spirit).
 * Persists to localStorage so a reload keeps the user's choice;
 * defaults to the OS/browser's prefers-color-scheme when nothing has
 * been chosen yet.
 */
import { useCallback, useEffect, useState } from 'react'

export type Theme = 'light' | 'dark'

const STORAGE_KEY = 'pybeans-theme'

function getInitialTheme(): Theme {
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY)
    if (stored === 'light' || stored === 'dark') return stored
  } catch {
    // localStorage unavailable (private browsing, disabled storage, ...) -- fall through
  }
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function useTheme(): [Theme, () => void] {
  const [theme, setTheme] = useState<Theme>(getInitialTheme)

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    try {
      window.localStorage.setItem(STORAGE_KEY, theme)
    } catch {
      // ignore -- the theme still applies for this session, it just won't persist
    }
  }, [theme])

  const toggle = useCallback(() => {
    setTheme((current) => (current === 'dark' ? 'light' : 'dark'))
  }, [])

  return [theme, toggle]
}
