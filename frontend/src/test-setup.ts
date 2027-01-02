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

// jsdom 31 has these two, the page's tests are written for a page without them: they stub their own matchMedia (a
// window of 1024 px would close Source control's small window as over the page), and a pointer they make up is not
// one jsdom knows, so capturing it throws.
if (typeof window !== 'undefined') {
  Reflect.deleteProperty(window, 'matchMedia')
  for (const name of ['setPointerCapture', 'releasePointerCapture', 'hasPointerCapture'])
    Reflect.deleteProperty(window.Element.prototype, name)
}
// (jsdom has no IntersectionObserver: nothing ever comes into view.)
if (typeof window !== 'undefined')
  window.IntersectionObserver ??= class {
    observe() {}
    disconnect() {}
  } as unknown as typeof IntersectionObserver

// jsdom 31 draws on one timer, which any change of the page sets while something has the focus. Set under a test's fake
// timers it never ran, nor did any later frame of the worker (its files share the window): the focus given in a frame
// (requestAnimationFrame) was lost in whatever test came next. That timer is a real one always.
const drawing = (globalThis as { jsdom?: { window: { _renderingScheduler: Record<string, (of?: unknown) => void> } } })
  .jsdom?.window._renderingScheduler
if (drawing && !Object.hasOwn(drawing, 'requestFrame')) {
  const real = globalThis.setTimeout // (the worker's first file: no test has faked it yet)
  for (const name of ['requestFrame', 'requestStyleUpdate']) {
    const ask = drawing[name].bind(drawing)
    drawing[name] = of => {
      const now = globalThis.setTimeout
      globalThis.setTimeout = real
      try {
        ask(of)
      } finally {
        globalThis.setTimeout = now
      }
    }
  }
}
