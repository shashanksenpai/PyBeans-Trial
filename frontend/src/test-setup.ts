import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach } from 'vitest'

// vite.config.ts doesn't set test.globals -- so @testing-library/react's
// own auto-cleanup detection (which looks for a global afterEach) can't
// find one implicitly. Wire it explicitly instead, so DOM from one test
// never leaks into the next within the same file.
afterEach(() => {
  cleanup()
})
