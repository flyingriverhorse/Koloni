import { beforeEach, expect, test } from 'vitest'
import { agent, convState, run } from '../test-fixtures'
import { CANVAS, NO_TABS, SPACE, askedFor, cameTo, keepTabs, keptTabs, offTab, onTab, tabShown, tabsIn } from './tabs'

beforeEach(() => localStorage.clear())

test('a draft tab needs its plan and stays out of stored tabs', () => {
  const middle = onTab(NO_TABS, 'draft:r')
  const plan = { text: 'Read it', status: 'proposed' as const, model_id: null, strongest: false }
  expect(tabShown(middle, convState({ runs: [run('r', 'completed', { plan })] }))).toBe('draft:r')
  expect(tabShown(middle, convState({ runs: [run('r')] }))).toBe(CANVAS)
  expect(tabShown(middle, null)).toBe(CANVAS)
  keepTabs({ p: middle })
  expect(keptTabs()).toEqual({ p: NO_TABS })
})

test('a file opened comes on a tab at the end; on one already, it keeps its place - however its path is written', () => {
  const two = askedFor(askedFor(NO_TABS, 'src\\a.py'), 'preview-of:out/page.html')
  expect(two).toEqual({ tabs: ['src/a.py', 'out/page.html'], at: 'out/page.html', beside: false })
  expect(askedFor(two, 'src/a.py')).toEqual({ ...two, at: 'src/a.py' })
  // Nothing named, or a folder: the Workspace.
  expect(askedFor(two, null).at).toBe(SPACE)
  expect(askedFor(two, 'folder:.koloni/shared').at).toBe(SPACE)
})

test('the one shown closed, the tab before it is shown; the first, the list it stood beside, else the Canvas; another closed, nothing moves', () => {
  const three = ['a', 'b', 'c'].reduce((one, file) => onTab(one, file), NO_TABS)
  expect(offTab(three, 'c', three.tabs)).toMatchObject({ tabs: ['a', 'b'], at: 'b' })
  expect(offTab(three, 'a', three.tabs)).toMatchObject({ tabs: ['b', 'c'], at: 'c' })
  expect(offTab(onTab(three, 'a'), 'a', three.tabs)).toMatchObject({ tabs: ['b', 'c'], at: CANVAS })
  expect(offTab(onTab(three, 'a', true), 'a', three.tabs)).toMatchObject({ at: SPACE })
})

test('what comes by itself is on a tab, shown now only where it may be', () => {
  const reading = askedFor(NO_TABS, 'a.py')
  expect(cameTo(reading, 'b.py', false)).toEqual({ ...reading, tabs: ['a.py', 'b.py'] })
  expect(cameTo(NO_TABS, 'b.py', true)).toMatchObject({ tabs: ['b.py'], at: 'b.py' })
})

test('an agent’s copy is on a tab in its own chat only, and not kept over a reload; the files of each project are', () => {
  const tabs = ['a.py', 'copy:c1']
  const chat = convState({ agents: [agent('r1', 'running', { id: 'c1' })] })
  const middle = { tabs, at: 'copy:c1', beside: false }
  expect(tabsIn(tabs, chat)).toEqual(tabs)
  expect(tabShown(middle, chat)).toBe('copy:c1')
  expect(tabsIn(tabs, convState())).toEqual(['a.py'])
  expect(tabShown(middle, convState())).toBe(CANVAS)
  keepTabs({ p: middle, q: { tabs: ['b.py'], at: 'b.py', beside: true } })
  expect(keptTabs()).toEqual({
    p: { tabs: ['a.py'], at: CANVAS, beside: false },
    q: { tabs: ['b.py'], at: 'b.py', beside: true },
  })
  // What this browser kept of another shape is let go.
  localStorage.setItem('koloni-tabs', '{"p":{"tabs":"a.py"},"q":7}')
  expect(keptTabs()).toEqual({})
})
