import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { agent, conversation } from '../test-fixtures'
import { resetStoreForTests, useApp } from './store'

/** A stand-in for the browser's EventSource that tests can drive by hand. */
class FakeEventSource {
  static all: FakeEventSource[] = []
  closed = false
  onopen: (() => void) | null = null
  onerror: (() => void) | null = null
  listeners = new Map<string, (event: MessageEvent<string>) => void>()
  url: string

  constructor(url: string) {
    this.url = url
    FakeEventSource.all.push(this)
  }
  addEventListener(type: string, listener: (event: MessageEvent<string>) => void) {
    this.listeners.set(type, listener)
  }
  close() {
    this.closed = true
  }
  emit(type: string, data: unknown, id = '') {
    this.listeners.get(type)?.({ data: JSON.stringify(data), lastEventId: id } as MessageEvent<string>)
  }
  static open() {
    return FakeEventSource.all.filter(source => !source.closed)
  }
}

const snapshot = (id: string) => ({
  conversation: { ...conversation, id },
  messages: [
    { id: 'm', conversation_id: id, run_id: 'r', role: 'assistant', content: '', status: 'streaming', created_at: 't' },
  ],
  runs: [],
  tool_calls: [],
  file_changes: [],
  agents: [],
  board_posts: [],
  last_event_id: 3,
})

beforeEach(() => {
  vi.useFakeTimers()
  FakeEventSource.all = []
  vi.stubGlobal('EventSource', FakeEventSource)
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url.endsWith('/conversations') || url.endsWith('/projects')) return new Response('[]', { status: 200 })
      const id = /conversations\/([^/?]+)(\?turns=\d+)?$/.exec(url)?.[1] ?? 'c'
      return new Response(JSON.stringify(snapshot(id)), { status: 200 })
    }),
  )
  resetStoreForTests()
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

test('the board shown is the answer to the read asked for last, of the project that is open', async () => {
  const board = (running: number) => ({ limit: null, running, conversations: [], conflicts: [] })
  const asked: { answer: (running: number) => void; fail: () => void }[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string) =>
      // (Every chat's board, read with it, is answered at once: these are the folder's.)
      url === '/api/board'
        ? Promise.resolve(new Response(JSON.stringify(board(0)), { status: 200 }))
        : new Promise<Response>((resolve, reject) =>
            asked.push({
              answer: running => resolve(new Response(JSON.stringify(board(running)), { status: 200 })),
              fail: () => reject(new TypeError('Failed to fetch')),
            }),
          ),
    ),
  )
  useApp.setState({ projectId: 'p' })
  const reads = [useApp.getState().loadBoard(), useApp.getState().loadBoard()]
  // The later read's answer comes first; the earlier one's, late, is not put over it.
  asked[1].answer(2)
  asked[0].answer(1)
  await Promise.all(reads)
  expect(useApp.getState().board?.running).toBe(2)

  // Nor does a late failure of an earlier read take a later answer away...
  const again = [useApp.getState().loadBoard(), useApp.getState().loadBoard()]
  asked[3].answer(3)
  asked[2].fail()
  await Promise.all(again)
  expect(useApp.getState().board?.running).toBe(3)

  // ...and an answer of a project that was left is not this one's.
  const left = [useApp.getState().loadBoard()]
  useApp.setState({ projectId: 'q', board: null })
  asked[4].answer(4)
  await Promise.all(left)
  expect(useApp.getState().board).toBeNull()
  // A read that fails keeps the last reading: it is read again in a few seconds.
  useApp.setState({ projectId: 'p' })
  await Promise.all([useApp.getState().loadBoard()].map(async read => (asked[5].answer(5), await read)))
  const failed = useApp.getState().loadBoard()
  asked[6].fail()
  await failed
  expect(useApp.getState().board?.running).toBe(5)
})

test('a board read again that says the same keeps the board it had: nothing that reads it is drawn again', async () => {
  const said = { limit: null, running: 1, conversations: [], conflicts: [] }
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify(said), { status: 200 })),
  )
  useApp.setState({ projectId: 'p' })
  await useApp.getState().loadBoard()
  const first = useApp.getState().board
  await useApp.getState().loadBoard()
  expect(useApp.getState().board).toBe(first)
  said.running = 2
  await useApp.getState().loadBoard()
  expect(useApp.getState().board).not.toBe(first)
})

test('a slow read of the conversations list does not overwrite a later one', async () => {
  const answers: ((list: unknown[]) => void)[] = []
  vi.mocked(fetch).mockImplementation(
    () =>
      new Promise<Response>(done => answers.push(list => done(new Response(JSON.stringify(list), { status: 200 })))),
  )
  const first = useApp.getState().loadConversations()
  const second = useApp.getState().loadConversations()
  answers[1]([{ ...conversation, id: 'new' }])
  await second
  answers[0]([{ ...conversation, id: 'old' }])
  await first
  expect(useApp.getState().conversations.map(c => c.id)).toEqual(['new'])
})

test('the first load does not overwrite the conversations list read after it asked', async () => {
  const read = vi.mocked(fetch).getMockImplementation()!
  const held = new Map<string, ((body: unknown) => void)[]>()
  vi.mocked(fetch).mockImplementation(async (url, init) => {
    const path = String(url)
    if (!path.endsWith('/conversations') && !path.endsWith('/projects')) return read(url, init)
    const body = await new Promise(done => held.set(path, [...(held.get(path) ?? []), done]))
    return new Response(JSON.stringify(body), { status: 200 })
  })
  const loading = useApp.getState().loadProjects()
  const later = useApp.getState().loadConversations()
  await vi.waitFor(() => expect(held.get('/api/conversations')).toHaveLength(2))
  held.get('/api/conversations')![1]([{ ...conversation, id: 'new' }])
  await later
  held.get('/api/conversations')![0]([{ ...conversation, id: 'old' }])
  held.get('/api/projects')![0]([])
  await loading
  expect(useApp.getState().conversations.map(c => c.id)).toEqual(['new'])
  expect(useApp.getState().conv?.conversation.id).toBe('new')
})

test('a burst of agents reads both boards immediately and once more for the latest changes', async () => {
  await useApp.getState().openConversation('a')
  const source = FakeEventSource.open()[0]
  const calls = vi.mocked(fetch).mockClear().mock.calls
  const boards = () => calls.map(([url]) => String(url)).filter(url => url.endsWith('/board'))
  const pair = ['/api/board', '/api/projects/p/board']
  for (let n = 0; n < 32; n++) source.emit('agent.created', agent('r', 'running', { id: String(n) }))
  expect(boards()).toEqual(pair)
  await vi.advanceTimersByTimeAsync(100)
  expect(boards()).toEqual([...pair, ...pair])
  // A continuous stream still gets fresh readings. A manual read is immediate.
  for (let n = 0; n < 10; n++) {
    source.emit('claims.changed', { claims: [] })
    await vi.advanceTimersByTimeAsync(10)
  }
  expect(boards()).toHaveLength(6)
  source.emit('backlog.changed', {})
  await useApp.getState().loadBoard()
  expect(boards()).toHaveLength(8)
  await vi.advanceTimersByTimeAsync(500)
  expect(boards()).toHaveLength(8)
})

test('slow boards advance during continuous changes and never roll back on out-of-order answers', async () => {
  await useApp.getState().openConversation('a')
  await vi.advanceTimersByTimeAsync(0)
  const source = FakeEventSource.open()[0]
  const answers: (() => void)[] = []
  vi.mocked(fetch).mockImplementation(url => {
    if (!String(url).endsWith('/board')) return Promise.resolve(new Response('[]'))
    const running = Math.floor(answers.length / 2) + 1
    return new Promise(resolve =>
      answers.push(() => resolve(new Response(JSON.stringify({ running, conversations: [] })))),
    )
  })
  for (let i = 0; i < 7; i++) {
    source.emit('claims.changed', { claims: [] })
    await vi.advanceTimersByTimeAsync(32)
  }
  const shown = () => [useApp.getState().everywhere?.running, useApp.getState().board?.running]
  // Three reads are in flight. Two newer requests must not hide the first answer.
  answers[0]()
  answers[1]()
  await vi.advanceTimersByTimeAsync(0)
  expect(shown()).toEqual([1, 1])
  answers[4]()
  answers[3]()
  await vi.advanceTimersByTimeAsync(0)
  expect(shown()).toEqual([3, 2])
  answers[2]()
  answers[5]()
  await vi.advanceTimersByTimeAsync(0)
  expect(shown()).toEqual([3, 3])
})

test('a background poll that takes longer than the interval can still update both boards', async () => {
  useApp.setState({ projectId: 'p' })
  let running = 1
  vi.mocked(fetch).mockImplementation(async () => {
    const body = JSON.stringify({ running, conversations: [] })
    await new Promise(resolve => setTimeout(resolve, 6000))
    return new Response(body)
  })
  const first = useApp.getState().loadBoard('background')
  await vi.advanceTimersByTimeAsync(5000)
  running = 2
  const second = useApp.getState().loadBoard('background')
  await vi.advanceTimersByTimeAsync(1000)
  await first
  const shown = () => [useApp.getState().everywhere?.running, useApp.getState().board?.running]
  expect(shown()).toEqual([1, 1])
  await vi.advanceTimersByTimeAsync(5000)
  await second
  expect(shown()).toEqual([2, 2])
})

test('switching chats and resetting the store discard pending board refreshes', async () => {
  for (const id of ['a', 'b']) {
    await useApp.getState().openConversation(id)
    const source = FakeEventSource.open()[0]
    source.emit('claims.changed', { claims: [] })
    source.emit('claims.changed', { claims: [] })
    if (id === 'a') await useApp.getState().openConversation('c')
    else resetStoreForTests()
    vi.mocked(fetch).mockClear()
    await vi.advanceTimersByTimeAsync(500)
    expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).endsWith('/board'))).toBe(false)
  }
})
