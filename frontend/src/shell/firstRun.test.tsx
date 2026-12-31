import { act, renderHook } from '@testing-library/react'
import { beforeEach, expect, test, vi } from 'vitest'
import type { FirstRun, Health } from '../api/types'
import { resetStoreForTests, useApp } from '../state/store'
import { missingOf, useFirstRun } from './firstRun'

const down = {
  state: 'down',
  provider_id: 'p',
  provider_name: 'Local',
  error: 'model server unreachable: x',
} as Health
const NONE: FirstRun = { providers: [], only_seeded: false, make_in: '' }
const loadFirstRun = vi.fn(async () => {})
beforeEach(() => {
  resetStoreForTests()
  loadFirstRun.mockClear()
  useApp.setState({ ready: true, loadFirstRun })
})
const focus = () => act(() => void window.dispatchEvent(new Event('focus')))

test('once a message was answered only a sign-in is read again: a server that is down starts nothing', () => {
  useApp.setState({ health: down })
  const { rerender } = renderHook(({ answered }) => useFirstRun(answered), { initialProps: { answered: true } })
  focus()
  expect(loadFirstRun).not.toHaveBeenCalled()
  for (const state of ['signed_out', 'unknown'] as const) {
    act(() => useApp.setState({ health: { ...down, state } }))
    loadFirstRun.mockClear()
    focus()
    expect(loadFirstRun).toHaveBeenCalledTimes(1)
  }
  act(() => useApp.setState({ health: down }))
  loadFirstRun.mockClear()
  // Asked for from Help: they need it once.
  act(() => useApp.setState({ stepsAgain: true }))
  expect(loadFirstRun).toHaveBeenCalledTimes(1)
  act(() => useApp.setState({ firstRun: NONE }))
  focus()
  expect(loadFirstRun).toHaveBeenCalledTimes(1)
  rerender({ answered: false })
  focus()
  expect(loadFirstRun.mock.calls.length).toBeGreaterThan(1)
})

test('what is missing is not said before a newcomer’s providers are read; who had an answer is told at once', () => {
  expect(missingOf(down, null, false)).toBeNull()
  expect(missingOf(down, NONE, false)).toBe("Local isn't answering")
  expect(missingOf(down, null, true)).toBe("Local isn't answering")
})

test('a new folder that is a project already is listed once', async () => {
  const project = { id: 'q', name: 'shop', root_path: 'C:\\shop', git_start: null }
  useApp.setState({ projects: [project] as never })
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify({ ...project, name: 'again' }), { status: 200 })),
  )
  await useApp.getState().newFolder('shop')
  expect(useApp.getState().projects.map(one => one.name)).toEqual(['again'])
  vi.unstubAllGlobals()
})
