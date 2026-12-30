// What the message box shows is what the chat gets (0.1.11, slice 4): a chat is born with what was picked in the box
// before it was made - one creating request, no PATCH after it - and a message goes only to the chat it was written
// for, carrying the level the box showed as Send was pressed - taken into no chat above it. Against a small stand-in for
// the server, so each request is seen: what was made, changed and posted, and where.
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { AppSettings, Conversation, PermissionMode, Provider, Run } from '../api/types'
import { ChatPanel } from '../chat/ChatPanel'
import { appSettings, conversation } from '../test-fixtures'
import { useSettings } from './settings'
import { resetStoreForTests, useApp } from './store'

const snapshot = {
  messages: [],
  runs: [],
  tool_calls: [],
  file_changes: [],
  commands: [],
  agents: [],
  channel_messages: [],
  questions: [],
  discussions: [],
  discussion_posts: [],
  board_posts: [],
  last_event_id: 0,
}
const provider = {
  id: 'p1',
  name: 'Local',
  kind: 'openai_compat',
  default_model: 'm',
  models: [],
} as unknown as Provider

/** The server's chats, by id. */
let chats: Map<string, Conversation>
/** Every request, as "METHOD /path" with its body. */
let asked: [string, Record<string, unknown> | undefined][]
/** Each message posted: to which chat, and that chat's level on the server as it came. */
let posted: { chat: string; content: unknown; level: PermissionMode }[]
/** Settings as the server has them; null: their read fails. */
let settings: AppSettings | null
/** A request the test answers by hand: the status it is to answer with, once given; undefined: at once, 200. */
let hold: (request: string, body?: Record<string, unknown>) => Promise<number> | undefined
/** Each turn's chat, by the turn's id; the To-do tasks on the server, by id. */
let ranIn: Map<string, string>
let tasks: string[]

/** A request held until `go(status)`. */
function held() {
  let go = (_status: number) => {}
  const answer = new Promise<number>(resolve => (go = resolve))
  return { answer, go }
}

/** What the box shows of Settings' Plan first (`appSettings`'), sent with a first chat. */
const SHOWN = { plan_first: 'off' }
const made = () => asked.filter(([request]) => request === 'POST /api/conversations').map(([, body]) => body)
/** The level each message posted carried: what the box showed as Send was pressed. */
const carried = () => asked.filter(([request]) => request.endsWith('/messages')).map(([, body]) => body?.shown_level)
const RANK = { full_auto: 1 }
/** The server's refusal of a chat above the level the box showed (`app.api.conversations.ABOVE_SHOWN`). */
const above = (now: PermissionMode, shown: PermissionMode) =>
  `Nothing was done: this chat is at ${NAMES[now]} now, and the box showed ${NAMES[shown]}. Look at the level under the message box, then try again.`
const patched = () => asked.filter(([request]) => request.startsWith('PATCH '))

async function answer(url: string, init?: RequestInit) {
  const method = init?.method ?? 'GET'
  const path = url.split('?')[0]
  const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : undefined
  asked.push([`${method} ${path}`, body])
  const status = (await hold(`${method} ${path}`, body)) ?? 200
  const json = (value: unknown, code = status) => new Response(JSON.stringify(value), { status: code })
  if (status === 409) return json({ detail: "KOLONİ is over this month's budget: say to go on over it" })
  if (status >= 400) return json({ detail: `${method} ${path} failed` })
  if (path === '/api/settings') return settings ? json(settings) : json({ detail: 'down' }, 500)
  if (path === '/api/conversations' && method === 'POST') {
    const chat = { ...conversation, ...body, id: `c${chats.size + 1}`, title: 'New' } as Conversation
    chat.permission_mode = (body?.permission_mode as PermissionMode) ?? settings?.new_chat_mode ?? 'full_auto'
    chats.set(chat.id, chat)
    return json(chat, 201)
  }
  if (path === '/api/conversations') return json([...chats.values()].map(c => ({ ...c, kept: false, answered: false })))
  const [, id, messages] = /^\/api\/conversations\/([^/]+)(\/messages)?$/.exec(path) ?? []
  const chat = id ? chats.get(id) : undefined
  // (a turn's decision: refused where that chat is above the level carried)
  const [, run] = /^\/api\/runs\/([^/]+)\//.exec(path) ?? []
  const target = chats.get(String(body?.conversation_id ?? (run && ranIn.get(run)) ?? ''))
  const carriedLevel = body?.shown_level as PermissionMode | undefined
  if (target && carriedLevel && RANK[target.permission_mode] > RANK[carriedLevel])
    return json({ detail: above(target.permission_mode, carriedLevel) }, 409)
  if (path === '/api/projects/p/backlog' && method === 'POST') {
    tasks.push(`t${asked.length}`)
    return json({ id: tasks.at(-1) }, 201)
  }
  const [, task] = /^\/api\/backlog\/([^/]+)$/.exec(path) ?? []
  if (task && method === 'DELETE') {
    tasks = tasks.filter(t => t !== task)
    return new Response(null, { status: 204 })
  }
  if (chat && messages) {
    const shown = body?.shown_level as PermissionMode | undefined
    if (shown && RANK[chat.permission_mode] > RANK[shown])
      return json({ detail: above(chat.permission_mode, shown) }, 409)
    posted.push({ chat: chat.id, content: body?.content, level: chat.permission_mode })
    return json({ queued_why: null }, 201)
  }
  if (chat && method === 'PATCH') return json(chats.set(chat.id, { ...chat, ...body }).get(chat.id))
  if (chat) {
    const runs = [...ranIn].filter(([, c]) => c === chat.id).map(([r]) => ({ id: r, conversation_id: chat.id }))
    return json({ ...snapshot, conversation: chat, runs })
  }
  if (path.endsWith('/board')) return json({ limit: null, running: 0, conversations: [], conflicts: [] })
  return json(method === 'GET' ? [] : {})
}

beforeEach(() => {
  localStorage.clear()
  resetStoreForTests()
  chats = new Map()
  asked = []
  posted = []
  ranIn = new Map()
  tasks = []
  settings = { ...appSettings, new_chat_mode: 'full_auto' }
  hold = () => undefined
  vi.stubGlobal(
    'EventSource',
    class {
      addEventListener() {}
      close() {}
    },
  )
  vi.stubGlobal('fetch', vi.fn(answer))
  useApp.setState({ conv: null, projectId: 'p', providers: [provider] })
  useSettings.setState({ settings })
})
afterEach(() => vi.unstubAllGlobals())

/** A chat there already, at `level`. */
function chatAt(id: string, level: PermissionMode) {
  chats.set(id, { ...conversation, id, title: id, permission_mode: level })
}

const levelButton = () => screen.getByRole('button', { name: /^Permission level: / })
const NAMES = { full_auto: 'Full auto' }
/** A level picked in the box's menu (opened if it is not). */
async function pickLevel(level: PermissionMode) {
  if (!screen.queryByRole('dialog', { name: 'Permission level' })) await userEvent.click(levelButton())
  await userEvent.click(screen.getByRole('menuitemradio', { name: NAMES[level] }))
}
const write = (text: string) => userEvent.type(screen.getByLabelText('Message'), `${text}{Enter}`)
const open = (id: string) => act(() => useApp.getState().openConversation(id))
/** Until a message was posted, or the box says why it was not. */
const settled = () => waitFor(() => expect(posted.length > 0 || screen.queryByText(/^Not sent/) !== null).toBe(true))

// I1: a message goes only to the chat open when Send was pressed (or the one being made for it).
test('Send pressed while this chat’s level is being set, another chat opened before it is set: nothing is sent, and the words stay in the chat they were written in', async () => {
  chatAt('A', 'full_auto')
  chatAt('B', 'full_auto')
  await open('A')
  const level = held()
  hold = request => (request === 'PATCH /api/conversations/A' ? level.answer : undefined)
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await write('do it')
  await open('B')
  level.go(200)
  await settled()
  expect(posted).toEqual([])
  expect(screen.getByText(/^Not sent: another chat was opened/)).toBeVisible()
  expect(useApp.getState().drafts.A).toBe('do it')
})

test('Send pressed while the first chat is being made, another chat opened before it is open: nothing is sent there, nor anywhere, and nothing is changed in it', async () => {
  chatAt('B', 'full_auto')
  const made1 = held()
  const opened = held()
  hold = request =>
    request === 'POST /api/conversations'
      ? made1.answer
      : request === 'GET /api/conversations/c2'
        ? opened.answer
        : undefined
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await write('do it')
  made1.go(201)
  // (the chat made, not open yet: the user opens B, and then it answers)
  await waitFor(() => expect(asked.map(([request]) => request)).toContain('GET /api/conversations/c2'))
  await open('B')
  opened.go(200)
  await settled()
  expect(posted).toEqual([])
  expect(screen.getByText(/^Not sent: another chat was opened/)).toBeVisible()
  expect(patched()).toEqual([])
  expect(made()).toHaveLength(1)
  // (its words go into the box of the chat they were for)
  expect(useApp.getState().drafts).toMatchObject({ c2: 'do it', 'new in p': '' })
})

test('Send pressed while the first chat is being made, another chat opened before the server answers: nothing goes to that other chat', async () => {
  chatAt('B', 'full_auto')
  const made1 = held()
  hold = request => (request === 'POST /api/conversations' ? made1.answer : undefined)
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await write('do it')
  await open('B')
  made1.go(201)
  await settled()
  // (the chat made is opened when the server answers, as any new chat is: the message goes there, at its level)
  expect(posted).toEqual([{ chat: 'c2', content: 'do it', level: 'full_auto' }])
  expect(made()).toHaveLength(1)
  expect(patched()).toEqual([])
})

// I2: never into a chat at a level above the one the box showed - and I3: no chat left over.
test('the first chat cannot be made: no message, the words stay, the box says why - and a later Send makes it at the level the box shows then', async () => {
  const made1 = held()
  hold = request => (request === 'POST /api/conversations' && made().length === 1 ? made1.answer : undefined)
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await write('do it')
  made1.go(500)
  // (the pick's failure and the message's are both said over the box, whichever last: each names the server's why)
  const send = screen.getByRole('button', { name: 'Send' })
  await waitFor(() => {
    expect(send).toBeEnabled()
    expect(screen.getByText(/POST \/api\/conversations failed/)).toBeVisible()
  })
  expect(posted).toEqual([])
  expect(screen.getByLabelText('Message')).toHaveValue('do it')
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
  await userEvent.click(send)
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'full_auto' }]))
  expect(made()).toEqual([
    { project_id: 'p', permission_mode: 'full_auto', ...SHOWN },
    { project_id: 'p', permission_mode: 'full_auto', ...SHOWN },
  ])
})

test('a level, Plan first and a model picked before the first chat, then Send: one chat with all three, the message in it', async () => {
  const made1 = held()
  hold = request => (request === 'POST /api/conversations' ? made1.answer : undefined)
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await userEvent.click(screen.getByRole('menuitemradio', { name: 'Plan first' }))
  const model = act(() => useApp.getState().setModelChoice({ provider_id: 'p1', model_id: 'big' }))
  await write('do it')
  made1.go(201)
  await model
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'full_auto' }]))
  expect(made()).toHaveLength(1)
  expect(chats.size).toBe(1)
  expect(chats.get('c1')).toMatchObject({
    permission_mode: 'full_auto',
    plan_first: 'plan',
    provider_id: 'p1',
    model_id: 'big',
  })
})

for (const how of ['not read yet', 'failed'] as const)
  test(`before the first chat, Settings ${how}: the box says no level, and a first Send makes no chat at a level it did not show`, async () => {
    useSettings.setState({ settings: null })
    if (how === 'failed') settings = null
    render(<ChatPanel />)
    expect(levelButton()).toHaveAccessibleName('Permission level: Not known yet')
    await write('do it')
    if (how === 'failed') {
      expect(await screen.findByText(/^Not sent: the level a new chat starts at is not known/)).toBeVisible()
      settings = { ...appSettings, new_chat_mode: 'full_auto' } // (read again, and now known: shown, and not sent)
      await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    }
    expect(await screen.findByText(/^Not sent: a new chat starts at Full auto/)).toBeVisible()
    expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
    expect(made()).toEqual([])
    expect(screen.getByLabelText('Message')).toHaveValue('do it')
    await userEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'full_auto' }]))
    expect(made()).toEqual([{ project_id: 'p', permission_mode: 'full_auto', ...SHOWN }])
  })

test('Settings that could not be read: the box says what works - a level picked under it starts the chat at that level, in one request', async () => {
  settings = null
  useSettings.setState({ settings: null })
  render(<ChatPanel />)
  expect(levelButton()).toHaveAccessibleName('Permission level: Not known yet')
  await write('do it')
  expect(
    await screen.findByText(/Pick a level under the message box to start the chat at it, or reload the page\.$/),
  ).toBeVisible()
  expect(made()).toEqual([])
  await pickLevel('full_auto')
  await waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c1'))
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'full_auto' }])
  // (the chat made at the level picked: its box holds the words, and they are sent)
  expect(screen.getByLabelText('Message')).toHaveValue('do it')
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'full_auto' }]))
  expect(patched()).toEqual([])
})

// I4: a Send waits only on what was asked about its own chat.
test('a Send in chat B is not held back by a level change in chat A that never answers', async () => {
  chatAt('A', 'full_auto')
  chatAt('B', 'full_auto')
  await open('A')
  hold = request => (request === 'PATCH /api/conversations/A' ? new Promise<number>(() => {}) : undefined)
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await write('in A') // (its Send waits on A's level)
  await open('B')
  await write('in B')
  await waitFor(() => expect(posted).toEqual([{ chat: 'B', content: 'in B', level: 'full_auto' }]))
})

// The closing review's probes (0.1.11): each a way a message reached a chat above what was chosen, or words were lost.
const failing = (field: string) => (request: string, body?: Record<string, unknown>) =>
  request.startsWith('PATCH ') && body && field in body ? Promise.resolve(500) : undefined
const planFirstSwitch = async () => {
  if (!screen.queryByRole('dialog', { name: 'Permission level' })) await userEvent.click(levelButton())
  await userEvent.click(screen.getByRole('menuitemradio', { name: 'Plan first' }))
}

// Right, not a hole: once a pick that failed has been said over the box, the box shows the chat's real level and the
// next message goes at it - the box is the truth, and nothing is remembered of a failed pick (decided, 0.1.11).
test('a level that could not be set, said over the box, and Plan first set since: the next Send goes at the level the box shows', async () => {
  chatAt('A', 'full_auto')
  await open('A')
  hold = failing('permission_mode')
  render(<ChatPanel />)
  await pickLevel('full_auto')
  expect(await screen.findByText('PATCH /api/conversations/A failed')).toBeVisible()
  hold = () => undefined
  await planFirstSwitch()
  await waitFor(() => expect(chats.get('A')?.plan_first).toBe('plan'))
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
  await write('do it')
  await waitFor(() => expect(posted).toEqual([{ chat: 'A', content: 'do it', level: 'full_auto' }]))
})

test('a level picked in a chat that cannot be set says so over the box, with no message sent', async () => {
  chatAt('A', 'full_auto')
  await open('A')
  hold = failing('permission_mode')
  render(<ChatPanel />)
  await pickLevel('full_auto')
  expect(await screen.findByText('PATCH /api/conversations/A failed')).toBeVisible()
  expect(posted).toEqual([])
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
})

test('Plan first, or /plan, that cannot be set says so over the box, as a level does', async () => {
  chatAt('A', 'full_auto')
  await open('A')
  hold = failing('plan_first')
  render(<ChatPanel />)
  await planFirstSwitch()
  expect(await screen.findByText('PATCH /api/conversations/A failed')).toBeVisible()
})

/** The first chat's open fails once: the chat is made, the box not showing it. */
function openFailsOnce() {
  let opens = 0
  hold = request => (request === 'GET /api/conversations/c1' && ++opens === 1 ? Promise.resolve(500) : undefined)
}
const sendButton = () => screen.getByRole('button', { name: 'Send' })

test('the first chat made but not opened: the next Send opens it and goes there, the chat not above the level shown - no other chat is made', async () => {
  openFailsOnce()
  render(<ChatPanel />)
  await pickLevel('full_auto')
  expect(await screen.findByText('GET /api/conversations/c1 failed')).toBeVisible()
  await write('do it')
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'full_auto' }]))
  expect(carried()).toEqual(['full_auto']) // (the box showed Settings' Full auto)
  expect(useApp.getState().conv?.conversation.id).toBe('c1')
  expect(made()).toHaveLength(1)
})

test('a Send whose chat was made but could not be opened is not sent, and says what is true', async () => {
  const opened = held()
  hold = request => (request === 'GET /api/conversations/c1' && !posted.length ? opened.answer : undefined)
  render(<ChatPanel />)
  await write('do it')
  opened.go(500)
  expect(await screen.findByText(/^Not sent: the chat was made, but it could not be opened/)).toBeVisible()
  expect(posted).toEqual([])
  hold = () => undefined
  await userEvent.click(sendButton())
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'full_auto' }]))
  expect(made()).toHaveLength(1)
})

test('P7: Settings not read, Plan first made the chat, its open failed: one Send opens it and is not sent, the next goes', async () => {
  settings = null
  useSettings.setState({ settings: null })
  openFailsOnce()
  render(<ChatPanel />)
  await planFirstSwitch()
  expect(await screen.findByText('GET /api/conversations/c1 failed')).toBeVisible()
  await write('do it')
  expect(await screen.findByText(/^Not sent: the chat was made before, and it is open now/)).toBeVisible()
  await userEvent.click(sendButton())
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'full_auto' }]))
  expect(made()).toHaveLength(1)
})

test('P3: a message stuck in chat A, one sent from B, back in A: A’s Send waits for its own message - never sent twice', async () => {
  chatAt('A', 'full_auto')
  chatAt('B', 'full_auto')
  await open('A')
  hold = request => (request === 'PATCH /api/conversations/A' ? new Promise<number>(() => {}) : undefined)
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await write('in A')
  await open('B')
  await write('in B')
  await waitFor(() => expect(posted).toHaveLength(1))
  await open('A')
  expect(screen.getByLabelText('Message')).toHaveValue('in A')
  expect(sendButton()).toBeDisabled()
})

for (const [status, said] of [
  [500, 'POST /api/conversations/c1/messages failed'],
  [409, 'Over this month’s budget. Send it anyway?'],
] as const)
  test(`P4: the first message refused (${status}) once its chat is open: its words, and what was said, are in that chat’s box`, async () => {
    hold = request => (request === 'POST /api/conversations/c1/messages' ? Promise.resolve(status) : undefined)
    render(<ChatPanel />)
    await write('do it')
    await waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c1'))
    expect(await screen.findByText(said)).toBeVisible()
    expect(screen.getByLabelText('Message')).toHaveValue('do it')
    expect(useApp.getState().drafts['new in p'] ?? '').toBe('')
  })

test('with no chat open the box’s Plan first goes with the first chat as shown - Settings changed elsewhere since', async () => {
  useSettings.setState({ settings: { ...appSettings, new_chat_mode: 'full_auto', new_chat_plan_first: 'plan' } })
  settings = { ...appSettings, new_chat_mode: 'full_auto', new_chat_plan_first: 'off' }
  render(<ChatPanel />)
  await write('do it')
  await waitFor(() => expect(posted).toHaveLength(1))
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'full_auto', plan_first: 'plan' }])
})

test('words written before the first chat go with it into its box when a level picked makes it', async () => {
  render(<ChatPanel />)
  await userEvent.type(screen.getByLabelText('Message'), 'half a thought')
  await pickLevel('full_auto')
  await waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c1'))
  expect(screen.getByLabelText('Message')).toHaveValue('half a thought')
  expect(useApp.getState().drafts['new in p'] ?? '').toBe('')
})

// A message carries the level the box SHOWED as Send was pressed (decided by the invariant, 0.1.11). (The races between two
// levels - a raise in flight, another tab's, a pick that failed - went with Auto-edit, 0.2.1: one level is left.)
test('a Send in a chat at Full auto carries Full auto', async () => {
  chatAt('A', 'full_auto')
  await open('A')
  render(<ChatPanel />)
  await write('do it')
  await waitFor(() => expect(posted).toEqual([{ chat: 'A', content: 'do it', level: 'full_auto' }]))
  expect(carried()).toEqual(['full_auto'])
})

test('a first Send that makes the chat carries the level its creating request carried', async () => {
  render(<ChatPanel />)
  await write('do it')
  await waitFor(() => expect(posted).toHaveLength(1))
  expect(carried()).toEqual(['full_auto'])
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'full_auto', ...SHOWN }])
})

test('a decision on a turn carries the level the box shows only where that turn is the open chat’s', async () => {
  chatAt('A', 'full_auto')
  await open('A')
  act(() => useApp.setState(s => ({ conv: s.conv && { ...s.conv, runs: [{ id: 'r' } as Run] } })))
  await act(() => useApp.getState().decidePlan('r', 'approve'))
  await act(() => useApp.getState().decidePlan('elsewhere', 'approve'))
  const approved = asked.filter(([request]) => request.endsWith('/plan/approve')).map(([, body]) => body?.shown_level)
  expect(approved).toEqual(['full_auto', undefined])
})

test('New chat, under the box, opens a chat in this chat’s folder with the focus in the box; what was half written stays the old chat’s draft; a failure is said over the box', async () => {
  chatAt('A', 'full_auto')
  chats.set('A', { ...chats.get('A')!, project_id: 'q' })
  await open('A')
  render(<ChatPanel />)
  const box = screen.getByLabelText('Message')
  await userEvent.type(box, 'half a thought')
  hold = request => (request === 'POST /api/conversations' ? Promise.resolve(500) : undefined)
  await userEvent.click(screen.getByRole('button', { name: 'New chat' }))
  expect(await screen.findByText('POST /api/conversations failed')).toBeVisible()
  expect(box).toHaveValue('half a thought')
  hold = () => undefined
  await userEvent.click(screen.getByRole('button', { name: 'New chat' }))
  await waitFor(() => expect(useApp.getState().conv?.conversation).toMatchObject({ id: 'c2', project_id: 'q' }))
  await waitFor(() => expect(box).toHaveFocus())
  expect(box).toHaveValue('')
  expect(screen.queryByText('POST /api/conversations failed')).toBeNull()
  expect(useApp.getState().drafts.A).toBe('half a thought')
  await open('A')
  expect(box).toHaveValue('half a thought')
})
