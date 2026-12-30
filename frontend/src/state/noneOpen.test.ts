import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { conversation } from '../test-fixtures'
import { resetStoreForTests, useApp } from './store'

/** A stand-in for the browser's EventSource, dropped by hand. */
class FakeEventSource {
  static all: FakeEventSource[] = []
  closed = false
  onerror: (() => void) | null = null
  constructor() {
    FakeEventSource.all.push(this)
  }
  addEventListener() {}
  close() {
    this.closed = true
  }
  static open() {
    return FakeEventSource.all.filter(source => !source.closed)
  }
}

// Chat a is in folder p, b has none.
const folders: Record<string, string | null> = { a: 'p', b: null }
const listed = (id: string) => ({
  ...conversation,
  id,
  project_id: folders[id],
  kept: false,
  backlog_task: null,
  answered: false,
  reports: 0,
})
let held: Promise<void> | null = null
let asked: string[] = []

beforeEach(() => {
  vi.useFakeTimers()
  FakeEventSource.all = []
  held = null
  asked = []
  vi.stubGlobal('EventSource', FakeEventSource)
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method && init.method !== 'GET') asked.push(`${init.method} ${url}`)
      if (url.endsWith('/conversations/delete')) return new Response(JSON.stringify({ deleted: ['a'], refused: [] }))
      if (init?.method === 'DELETE') return new Response(null, { status: 204 })
      const id = /conversations\/([^/?]+)\?turns=\d+$/.exec(url)?.[1]
      if (!id) return new Response('[]')
      await held
      const empty = { messages: [], runs: [], tool_calls: [], file_changes: [], agents: [], board_posts: [] }
      return new Response(JSON.stringify({ ...empty, conversation: listed(id), last_event_id: 3 }))
    }),
  )
  localStorage.clear()
  resetStoreForTests()
})

afterEach(() => {
  localStorage.clear()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('the last tab closed leaves no chat open: nothing of it comes back by itself, and any chat opens as before', async () => {
  useApp.setState({ conversations: [listed('a'), listed('b')] })
  await useApp.getState().openConversation('a')
  useApp.setState({ selectedNodeId: 'agent:x', agentWindowId: 'x' })
  FakeEventSource.open()[0].onerror?.()
  expect(useApp.getState().connection).toBe('reconnecting')
  // (another chat on its way as the tab closes)
  let go = () => {}
  held = new Promise(done => (go = done))
  const opening = useApp.getState().openConversation('b')
  const steps = history.length
  await useApp.getState().closeTab('p')
  go()
  await opening
  await vi.advanceTimersByTimeAsync(30_000)
  expect(useApp.getState()).toMatchObject({
    conv: null,
    projectId: null,
    chatOpening: null,
    connection: 'open',
    tabs: [],
    noneOpen: true,
    selectedNodeId: null,
    agentWindowId: null,
  })
  expect(FakeEventSource.open()).toEqual([])
  expect(localStorage.getItem('koloni-open-chats')).toBe('[]')
  // (a step of the browser's history of its own, that names no chat: a reload opens none)
  expect([history.state, history.length]).toEqual([{ chat: null }, steps + 1])

  await useApp.getState().openTab('p')
  expect(useApp.getState().conv?.conversation.id).toBe('a')
  expect(useApp.getState()).toMatchObject({ noneOpen: false, tabs: ['p'] })
  expect(FakeEventSource.open()).toHaveLength(1)
})

test.each([
  ['chat', () => useApp.getState().deleteConversations(['a']), 'POST /api/conversations/delete'],
  ['project', () => useApp.getState().deleteProject('p'), 'DELETE /api/projects/p'],
])('the last %s deleted while open leaves none open: no chat is made in its place', async (_, remove, request) => {
  useApp.setState({ conversations: [listed('a')], projects: [{ id: 'p' }] as never })
  await useApp.getState().openConversation('a')
  await remove()
  expect(asked).toEqual([request])
  expect(useApp.getState()).toMatchObject({ conv: null, noneOpen: true, tabs: [] })
})
