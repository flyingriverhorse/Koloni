import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { conversation } from '../test-fixtures'
import { resetStoreForTests, useApp } from './store'

// The Work page and Chats read the waiting chats of the open project only (`scopeOf`): `loadReadyChats`.

/** Chats p1, p2 of project p and q1 of project q wait (the Board's rows); each read is held until let go. */
function waitingInTwoProjects() {
  const asked: string[] = []
  const held: (() => void)[] = []
  const projectOf = (id: string) => (id.startsWith('q') ? 'q' : 'p')
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      asked.push(url)
      await new Promise<void>(resolve => held.push(resolve))
      const id = /conversations\/([^/?]+)\?turns=\d+$/.exec(url)?.[1] ?? ''
      const read = {
        conversation: { ...conversation, id, project_id: projectOf(id) },
        messages: [],
        runs: [],
        tool_calls: [],
        file_changes: [],
        agents: [],
        board_posts: [],
        last_event_id: 1,
      }
      return new Response(JSON.stringify(read), { status: 200 })
    }),
  )
  const row = (id: string) => ({
    conversation_id: id,
    title: id,
    merges_pending: 1,
    turn: null,
    project_id: projectOf(id),
    agents: [],
  })
  const conversations = ['p1', 'p2', 'q1'].map(row)
  useApp.setState({
    everywhere: { backlog_waiting: 0, limit: null, running: 0, conflicts: [], conversations } as never,
  })
  const letGo = () => held.splice(0).forEach(resolve => resolve())
  const reads = () => asked.splice(0).sort()
  return { letGo, reads }
}

const chats = () => Object.keys(useApp.getState().readyChats).sort()

beforeEach(() => {
  resetStoreForTests()
  useApp.setState({ cardsShown: true })
})
afterEach(() => vi.unstubAllGlobals())

test('loadReadyChats reads the open project’s waiting chats only; All projects or no project open, every one’s', async () => {
  const { letGo, reads } = waitingInTwoProjects()
  useApp.setState({ projectId: 'p' })
  let loading = useApp.getState().loadReadyChats()
  expect(reads()).toEqual(['/api/conversations/p1?turns=1', '/api/conversations/p2?turns=1'])
  letGo()
  await loading
  // All projects picked: q1 is read now - p's, read, are not asked again.
  useApp.setState({ everyProject: true })
  loading = useApp.getState().loadReadyChats()
  expect(reads()).toEqual(['/api/conversations/q1?turns=1'])
  letGo()
  await loading
  expect(chats()).toEqual(['p1', 'p2', 'q1'])
  // No project open, nothing read before: all three.
  resetStoreForTests()
  useApp.setState({ cardsShown: true })
  const again = waitingInTwoProjects()
  loading = useApp.getState().loadReadyChats()
  expect(again.reads()).toHaveLength(3)
  again.letGo()
  await loading
})

test('a project switched while its chats are read lands none of them; back on it, they are read again', async () => {
  const { letGo, reads } = waitingInTwoProjects()
  useApp.setState({ projectId: 'p' })
  const first = useApp.getState().loadReadyChats()
  expect(reads()).toHaveLength(2)
  // Another project opened meanwhile (as `follow` sets it), and its chats read.
  useApp.setState({ projectId: 'q' })
  const second = useApp.getState().loadReadyChats()
  expect(reads()).toEqual(['/api/conversations/q1?turns=1'])
  letGo()
  await Promise.all([first, second])
  expect(chats()).toEqual(['q1'])
  // Back on p: its two are read now (no mark was kept for them); q1, held, is not asked again.
  useApp.setState({ projectId: 'p' })
  const third = useApp.getState().loadReadyChats()
  expect(reads()).toEqual(['/api/conversations/p1?turns=1', '/api/conversations/p2?turns=1'])
  letGo()
  await third
  expect(chats()).toEqual(['p1', 'p2', 'q1'])
})

test('a chat read before its project was left is kept, and shown again as it was when its project is - not read again', async () => {
  const { letGo, reads } = waitingInTwoProjects()
  useApp.setState({ everyProject: true })
  const all = useApp.getState().loadReadyChats()
  expect(reads()).toHaveLength(3)
  letGo()
  await all
  useApp.setState({ everyProject: false, projectId: 'p' })
  await useApp.getState().loadReadyChats()
  useApp.setState({ projectId: 'q' })
  await useApp.getState().loadReadyChats()
  expect(reads()).toEqual([])
  expect(chats()).toEqual(['p1', 'p2', 'q1'])
})

test('K67: they are read three at a time, so a chat clicked meanwhile is not read after them all', async () => {
  const { letGo, reads } = waitingInTwoProjects()
  const row = useApp.getState().everywhere!.conversations[0]
  const ids = Array.from({ length: 8 }, (_, n) => `p${n}`)
  const conversations = ids.map(id => ({ ...row, conversation_id: id }))
  useApp.setState({ everywhere: { ...useApp.getState().everywhere!, conversations }, projectId: 'p' })
  const loading = useApp.getState().loadReadyChats()
  void useApp.getState().loadReadyChats() // (the Board read again meanwhile asks for none twice, nor for more at once)
  const asked = [reads()]
  while (asked.flat().length < 8) {
    letGo()
    await vi.waitFor(() => expect((asked[asked.length] = reads()).length).toBeGreaterThan(0))
  }
  letGo()
  await loading
  expect(Math.max(...asked.map(some => some.length))).toBeLessThanOrEqual(3)
  expect(asked.flat().sort()).toEqual(ids.map(id => `/api/conversations/${id}?turns=1`))
  expect(chats()).toEqual(ids)
})

test('one still in line when its project is left is not read, and is once the project is shown again', async () => {
  const { letGo, reads } = waitingInTwoProjects()
  const row = useApp.getState().everywhere!.conversations[0]
  const conversations = ['p0', 'p1', 'p2', 'p3'].map(id => ({ ...row, conversation_id: id }))
  useApp.setState({ everywhere: { ...useApp.getState().everywhere!, conversations }, projectId: 'p' })
  const first = useApp.getState().loadReadyChats()
  expect(reads()).toHaveLength(3)
  useApp.setState({ projectId: 'q' })
  letGo()
  await first
  expect(reads()).toEqual([])
  useApp.setState({ projectId: 'p' })
  const again = useApp.getState().loadReadyChats()
  expect(reads()).toHaveLength(3) // (none of the first three landed either)
  letGo()
  await vi.waitFor(() => expect(reads()).toEqual(['/api/conversations/p3?turns=1']))
  letGo()
  await again
  expect(chats()).toEqual(['p0', 'p1', 'p2', 'p3'])
})

test('a read that never answers gives its place back after 30 s, and is read again at the next reading of the Board', async () => {
  vi.useFakeTimers()
  // (Fake timers do not move the browser's own clock behind it.)
  vi.spyOn(AbortSignal, 'timeout').mockImplementation(ms => {
    const timer = new AbortController()
    setTimeout(() => timer.abort(), ms)
    return timer.signal
  })
  try {
    const asked: string[] = []
    let hangs = true
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string, init?: RequestInit) => {
        const id = /conversations\/([^/?]+)/.exec(url)![1]
        asked.push(id)
        // (as fetch does: no answer, until its signal aborts it)
        if (hangs && id !== 'p4')
          return new Promise<Response>((_, fail) =>
            init?.signal?.addEventListener('abort', () => fail(new Error('aborted'))),
          )
        const read = {
          conversation: { ...conversation, id, project_id: 'p' },
          messages: [],
          runs: [],
          tool_calls: [],
          file_changes: [],
          agents: [],
          board_posts: [],
          last_event_id: 1,
        }
        return Promise.resolve(new Response(JSON.stringify(read), { status: 200 }))
      }),
    )
    const conversations = ['p1', 'p2', 'p3', 'p4'].map(id => ({
      conversation_id: id,
      title: id,
      merges_pending: 1,
      turn: null,
      project_id: 'p',
      agents: [],
    }))
    useApp.setState({
      projectId: 'p',
      everywhere: { backlog_waiting: 0, limit: null, running: 0, conflicts: [], conversations } as never,
    })
    const loading = useApp.getState().loadReadyChats()
    await vi.advanceTimersByTimeAsync(29_000)
    expect(asked).toEqual(['p1', 'p2', 'p3'])
    await vi.advanceTimersByTimeAsync(1_000)
    expect(asked).toEqual(['p1', 'p2', 'p3', 'p4'])
    await loading
    expect(chats()).toEqual(['p4'])
    hangs = false
    await useApp.getState().loadReadyChats()
    expect(chats()).toEqual(['p1', 'p2', 'p3', 'p4'])
  } finally {
    vi.useRealTimers()
    vi.restoreAllMocks()
  }
})
