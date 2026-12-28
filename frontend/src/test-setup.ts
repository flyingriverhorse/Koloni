import '@testing-library/jest-dom/vitest'
import { cleanup } from '@testing-library/react'
import { afterEach, beforeAll } from 'vitest'
import { useRoleDrafts } from './agents/drafts'
import { resetLookingForTests } from './api/looking'
import { useScm } from './git/scm'
import { useOwn } from './shell/settings/now'
import { resetSavesForTests } from './shell/settings/saves'
import { useSettings } from './state/settings'
import { resetStoreForTests } from './state/store'
import { DEFAULTS, useVoice } from './voice/voice'

afterEach(cleanup)
// (What was typed on the Agents page outlives it: none of one test's is in the next.)
afterEach(() => useRoleDrafts.setState(useRoleDrafts.getInitialState(), true))
// The files of a worker share their modules (isolate: false, vite.config.ts): each starts from the stores a new page has.
beforeAll(() => {
  // (And the browser storage a new page has: an earlier file's closed chat panel hid the tabs of a later one.)
  if (typeof window !== 'undefined') {
    localStorage.clear()
    document.body.replaceChildren() // (what a test put there by hand: `cleanup` knows only what it rendered)
  }
  resetStoreForTests()
  resetLookingForTests() // (the page's words to the server: none of an earlier file's still on its way)
  // (Its defaults by name: voice.test.tsx reads the module anew over what a browser kept, and that is its first state then.)
  useVoice.setState({ ...useVoice.getInitialState(), ...DEFAULTS }, true)
  // (Source control's own store: closed, no git read yet)
  useScm.setState(useScm.getInitialState(), true)
  // (the app's settings, 0.1.11: not read yet)
  useSettings.setState(useSettings.getInitialState(), true)
  // (and those kept by endpoints of their own, and what Settings had on its way)
  useOwn.setState(useOwn.getInitialState(), true)
  resetSavesForTests()
})

// React Flow reads a node's zoom from DOMMatrixReadOnly as its handles are measured again (the recipe board's
// useUpdateNodeInternals, B-85); jsdom has none. Stubbed as xyflow's own testing guide does: no zoom.
// (A test in the node environment, as contrast.test.ts, has no window.)
if (typeof window !== 'undefined')
  window.DOMMatrixReadOnly ??= class {
    m22 = 1
  } as unknown as typeof DOMMatrixReadOnly
// (jsdom has none either: nothing ever comes into view.)
if (typeof window !== 'undefined')
  window.IntersectionObserver ??= class {
    observe() {}
    disconnect() {}
  } as unknown as typeof IntersectionObserver
