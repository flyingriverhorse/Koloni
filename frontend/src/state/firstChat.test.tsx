// What the message box shows is what the chat gets (0.1.11, slice 4): a chat is born with what was picked in the box
// before it was made - one creating request, no PATCH after it - and a message goes only to the chat it was written
// for, carrying the level the box showed as Send was pressed - taken into no chat above it. Against a small stand-in for
// the server, so each request is seen: what was made, changed and posted, and where.
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { AppSettings, Conversation, PermissionMode, Provider, Run } from '../api/types'
import { ChatPanel } from '../chat/ChatPanel'
import { addToStory, doInChat, fixTask } from '../chat/todoActions'
import { appSettings, conversation } from '../test-fixtures'
import { useSettings } from './settings'
import { resetStoreForTests, useApp } from './store'

const snapshot = {
  messages: [],
  runs: [],
  tool_calls: [],
  file_changes: [],
  commands: [],
  allowed_commands: [],
  agents: [],
  channel_messages: [],
  pending_roles: [],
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

/** What the box shows of Settings' Plan first and automatic (`appSettings`'), sent with a first chat. */
const SHOWN = { plan_first: false, lead_auto: false }
const made = () => asked.filter(([request]) => request === 'POST /api/conversations').map(([, body]) => body)
/** The level each message posted carried: what the box showed as Send was pressed. */
const carried = () => asked.filter(([request]) => request.endsWith('/messages')).map(([, body]) => body?.shown_level)
const RANK = { ask: 1, auto_edit: 2, full_auto: 3 }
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
    chat.permission_mode = (body?.permission_mode as PermissionMode) ?? settings?.new_chat_mode ?? 'ask'
    chats.set(chat.id, chat)
    return json(chat, 201)
  }
  if (path === '/api/conversations') return json([...chats.values()].map(c => ({ ...c, kept: false, wrote: false })))
  const [, id, messages] = /^\/api\/conversations\/([^/]+)(\/messages)?$/.exec(path) ?? []
  const chat = id ? chats.get(id) : undefined
  // (a turn's decision, or a To-do task into a chat: refused where that chat is above the level carried)
  const [, run] = /^\/api\/runs\/([^/]+)\//.exec(path) ?? []
  const target = chats.get(String(body?.conversation_id ?? (run && ranIn.get(run)) ?? ''))
  const carriedLevel = body?.shown_level as PermissionMode | undefined
  if (target && carriedLevel && RANK[target.permission_mode] > RANK[carriedLevel])
    return json({ detail: above(target.permission_mode, carriedLevel) }, 409)
  if (path.endsWith('/backlog/do-in-chat')) return json({ conversation_id: body?.conversation_id ?? 'A', queued: [] })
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
const NAMES = { ask: 'Ask before changes', auto_edit: 'Auto-edit files', full_auto: 'Full auto' }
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
  chatAt('A', 'ask')
  chatAt('B', 'full_auto')
  await open('A')
  const level = held()
  hold = request => (request === 'PATCH /api/conversations/A' ? level.answer : undefined)
  render(<ChatPanel />)
  await pickLevel('auto_edit')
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
  await pickLevel('ask')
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
  await pickLevel('ask')
  await write('do it')
  await open('B')
  made1.go(201)
  await settled()
  // (the chat made is opened when the server answers, as any new chat is: the message goes there, at its level)
  expect(posted).toEqual([{ chat: 'c2', content: 'do it', level: 'ask' }])
  expect(made()).toHaveLength(1)
  expect(patched()).toEqual([])
})

// I2: never into a chat at a level above the one the box showed - and I3: no chat left over.
test('a chat at Full auto, Ask picked and Send pressed while it is set, the change refused: nothing is sent, the box says why - and the next Send goes at the level the box shows then', async () => {
  chatAt('A', 'full_auto')
  await open('A')
  const level = held()
  hold = request => (request === 'PATCH /api/conversations/A' && patched().length === 1 ? level.answer : undefined)
  render(<ChatPanel />)
  await pickLevel('ask')
  await write('do it')
  level.go(500)
  await settled()
  expect(posted).toEqual([])
  expect(screen.getByText(/^Not sent: what you picked under the message box could not be set/)).toBeVisible()
  expect(screen.getByLabelText('Message')).toHaveValue('do it')
  // (the box is the truth: it shows the chat's level, and the user has been told - nothing is held back after)
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))
  await waitFor(() => expect(posted).toEqual([{ chat: 'A', content: 'do it', level: 'full_auto' }]))
})

test('Settings at Full auto, Ask picked before the first chat and sent at once: one chat, made at Ask, with the message in it', async () => {
  render(<ChatPanel />)
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
  await pickLevel('ask')
  await write('do it')
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'ask' }]))
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'ask', ...SHOWN }])
  expect(patched()).toEqual([])
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Ask before changes/)
})

test('the first chat cannot be made: no message, the words stay, the box says why - and a later Send makes it at the level the box shows then', async () => {
  const made1 = held()
  hold = request => (request === 'POST /api/conversations' && made().length === 1 ? made1.answer : undefined)
  render(<ChatPanel />)
  await pickLevel('ask')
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
    { project_id: 'p', permission_mode: 'ask', ...SHOWN },
    { project_id: 'p', permission_mode: 'full_auto', ...SHOWN },
  ])
})

test('two levels picked quickly before the first chat (Ask, then Auto-edit), then Send: one chat, at Auto-edit, with the message', async () => {
  const made1 = held()
  hold = request => (request === 'POST /api/conversations' ? made1.answer : undefined)
  render(<ChatPanel />)
  await pickLevel('ask')
  await pickLevel('auto_edit')
  await write('do it')
  made1.go(201)
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'auto_edit' }]))
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'ask', ...SHOWN }])
  expect(patched()).toEqual([['PATCH /api/conversations/c1', { permission_mode: 'auto_edit' }]])
  expect(chats.size).toBe(1)
})

test('Full auto then Ask picked while the first chat is being made, Send once it is open (its list of chats not read yet): the message goes at Ask', async () => {
  settings = { ...appSettings, new_chat_mode: 'ask' }
  useSettings.setState({ settings })
  const made1 = held()
  hold = request =>
    request === 'POST /api/conversations'
      ? made1.answer
      : request === 'GET /api/conversations'
        ? new Promise<number>(() => {}) // (a list read that never answers holds nothing back)
        : undefined
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await pickLevel('ask')
  made1.go(201)
  await waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c1'))
  await write('do it')
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'ask' }]))
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'full_auto', ...SHOWN }])
  expect(patched()).toEqual([['PATCH /api/conversations/c1', { permission_mode: 'ask' }]])
})

test('a level, Plan first and a model picked before the first chat, then Send: one chat with all three, the message in it', async () => {
  const made1 = held()
  hold = request => (request === 'POST /api/conversations' ? made1.answer : undefined)
  render(<ChatPanel />)
  await pickLevel('ask')
  await userEvent.click(screen.getByRole('switch', { name: 'Plan first' }))
  const model = act(() => useApp.getState().setModelChoice({ provider_id: 'p1', model_id: 'big' }))
  await write('do it')
  made1.go(201)
  await model
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'ask' }]))
  expect(made()).toHaveLength(1)
  expect(chats.size).toBe(1)
  expect(chats.get('c1')).toMatchObject({
    permission_mode: 'ask',
    plan_first: true,
    provider_id: 'p1',
    model_id: 'big',
  })
})

for (const how of ['not read yet', 'failed'] as const)
  test(`before the first chat, Settings ${how}: the box does not say Ask, and a first Send makes no chat at a level it did not show`, async () => {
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
  await pickLevel('ask')
  await waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c1'))
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'ask' }])
  // (the chat made at the level picked: its box holds the words, and they are sent)
  expect(screen.getByLabelText('Message')).toHaveValue('do it')
  await userEvent.click(screen.getByRole('button', { name: 'Send' }))
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'ask' }]))
  expect(patched()).toEqual([])
})

// I4: a Send waits only on what was asked about its own chat.
test('a Send in chat B is not held back by a level change in chat A that never answers', async () => {
  chatAt('A', 'ask')
  chatAt('B', 'ask')
  await open('A')
  hold = request => (request === 'PATCH /api/conversations/A' ? new Promise<number>(() => {}) : undefined)
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await write('in A') // (its Send waits on A's level)
  await open('B')
  await write('in B')
  await waitFor(() => expect(posted).toEqual([{ chat: 'B', content: 'in B', level: 'ask' }]))
})

// The closing review's probes (0.1.11): each a way a message reached a chat above what was chosen, or words were lost.
const failing = (field: string) => (request: string, body?: Record<string, unknown>) =>
  request.startsWith('PATCH ') && body && field in body ? Promise.resolve(500) : undefined
const planFirstSwitch = async () => {
  if (!screen.queryByRole('dialog', { name: 'Permission level' })) await userEvent.click(levelButton())
  await userEvent.click(screen.getByRole('switch', { name: 'Plan first' }))
}

// Right, not a hole: once a pick that failed has been said over the box, the box shows the chat's real level and the
// next message goes at it - the box is the truth, and nothing is remembered of a failed pick (decided, 0.1.11).
test('a level that could not be set, said over the box, and Plan first set since: the next Send goes at the level the box shows', async () => {
  chatAt('A', 'full_auto')
  await open('A')
  hold = failing('permission_mode')
  render(<ChatPanel />)
  await pickLevel('ask')
  expect(await screen.findByText('PATCH /api/conversations/A failed')).toBeVisible()
  hold = () => undefined
  await planFirstSwitch()
  await waitFor(() => expect(chats.get('A')?.plan_first).toBe(true))
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
  await write('do it')
  await waitFor(() => expect(posted).toEqual([{ chat: 'A', content: 'do it', level: 'full_auto' }]))
})

test('before the first chat, Full auto then Ask picked, Send pressed while Ask is set and it fails, Plan first set after it: not sent into the chat at Full auto', async () => {
  settings = { ...appSettings, new_chat_mode: 'ask' }
  useSettings.setState({ settings })
  const made1 = held()
  const ask = held()
  hold = (request, body) =>
    request === 'POST /api/conversations'
      ? made1.answer
      : body?.permission_mode === 'ask' && request.startsWith('PATCH ')
        ? ask.answer
        : undefined
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await pickLevel('ask')
  await planFirstSwitch()
  made1.go(201)
  await waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c1'))
  await write('do it') // (Ask, then Plan first, still on their way)
  ask.go(500)
  await settled()
  expect(posted).toEqual([])
  expect(screen.getByText(/^Not sent: what you picked under the message box could not be set/)).toBeVisible()
  expect(made()).toHaveLength(1)
})

test('a level picked in a chat that cannot be set says so over the box, with no message sent', async () => {
  chatAt('A', 'full_auto')
  await open('A')
  hold = failing('permission_mode')
  render(<ChatPanel />)
  await pickLevel('ask')
  expect(await screen.findByText('PATCH /api/conversations/A failed')).toBeVisible()
  expect(posted).toEqual([])
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
})

test('a raise the server holds back (409: a turn from elsewhere not over) says its sentence over the box; the level stays', async () => {
  const why = 'The permission level cannot be raised yet: a message in this chat did not come from KOLONİ’s own page.'
  chatAt('A', 'ask')
  await open('A')
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init?: RequestInit) =>
      init?.method === 'PATCH' && String(init.body).includes('permission_mode')
        ? Promise.resolve(new Response(JSON.stringify({ detail: why }), { status: 409 }))
        : answer(url, init),
    ),
  )
  render(<ChatPanel />)
  await pickLevel('full_auto')
  expect(await screen.findByText(why)).toBeVisible()
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Ask before changes/)
  expect(chats.get('A')?.permission_mode).toBe('ask')
})

test('Plan first, or /plan, that cannot be set says so over the box, as a level does', async () => {
  chatAt('A', 'ask')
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
  await pickLevel('ask')
  expect(await screen.findByText('GET /api/conversations/c1 failed')).toBeVisible()
  await write('do it')
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'ask' }]))
  expect(carried()).toEqual(['full_auto']) // (the box showed Settings' Full auto; the chat at Ask is below it)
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

test('P1: Plan first made the chat at Full auto, its open failed, Settings set to Ask here: a Send carries Ask, opens that chat and is not sent', async () => {
  openFailsOnce()
  render(<ChatPanel />)
  await planFirstSwitch()
  expect(await screen.findByText('GET /api/conversations/c1 failed')).toBeVisible()
  act(() => useSettings.setState({ settings: { ...appSettings, new_chat_mode: 'ask' } }))
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Ask before changes/)
  await write('do it')
  expect(await screen.findByText(above('full_auto', 'ask'))).toBeVisible()
  expect(carried()).toEqual(['ask'])
  expect(posted).toEqual([])
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
  expect(screen.getByLabelText('Message')).toHaveValue('do it')
})

test('P1b: Full auto picked where Settings say Ask, its chat not opened: a Send carries Ask, opens it and is not sent', async () => {
  settings = { ...appSettings, new_chat_mode: 'ask' }
  useSettings.setState({ settings })
  openFailsOnce()
  render(<ChatPanel />)
  await pickLevel('full_auto')
  expect(await screen.findByText('GET /api/conversations/c1 failed')).toBeVisible()
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Ask before changes/)
  await write('do it')
  expect(await screen.findByText(above('full_auto', 'ask'))).toBeVisible()
  expect(posted).toEqual([])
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
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'ask' }]))
  expect(made()).toHaveLength(1)
})

test('P3: a message stuck in chat A, one sent from B, back in A: A’s Send waits for its own message - never sent twice', async () => {
  chatAt('A', 'ask')
  chatAt('B', 'ask')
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

test('with no chat open the box’s Plan first and automatic go with the first chat as shown - Settings changed elsewhere since', async () => {
  useSettings.setState({ settings: { ...appSettings, new_chat_mode: 'ask', new_chat_plan_first: true } })
  settings = { ...appSettings, new_chat_mode: 'full_auto', new_chat_plan_first: false, new_chat_lead_auto: true }
  render(<ChatPanel />)
  await write('do it')
  await waitFor(() => expect(posted).toHaveLength(1))
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'ask', plan_first: true, lead_auto: false }])
})

test('words written before the first chat go with it into its box when a level picked makes it', async () => {
  render(<ChatPanel />)
  await userEvent.type(screen.getByLabelText('Message'), 'half a thought')
  await pickLevel('ask')
  await waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c1'))
  expect(screen.getByLabelText('Message')).toHaveValue('half a thought')
  expect(useApp.getState().drafts['new in p'] ?? '').toBe('')
})

// The user's own raise in flight (decided by the invariant, 0.1.11): a message carries the level the box SHOWED as Send
// was pressed, not one picked and not shown yet. So Full auto picked where Settings say Ask, Send pressed while the box
// still says Ask: the message carries Ask, the chat is made at Full auto and refuses it - once the box shows Full auto,
// the next Send goes.
test('the user’s own raise in flight: Full auto picked where Settings say Ask, Send pressed while the box still shows Ask - it carries Ask and is not sent; once the box shows Full auto it goes', async () => {
  settings = { ...appSettings, new_chat_mode: 'ask' }
  useSettings.setState({ settings })
  const made1 = held()
  hold = request => (request === 'POST /api/conversations' ? made1.answer : undefined)
  render(<ChatPanel />)
  await pickLevel('full_auto')
  await write('do it')
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Ask before changes/)
  made1.go(201)
  expect(await screen.findByText(above('full_auto', 'ask'))).toBeVisible()
  expect(posted).toEqual([])
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
  expect(screen.getByLabelText('Message')).toHaveValue('do it')
  await userEvent.click(sendButton())
  await waitFor(() => expect(posted).toEqual([{ chat: 'c1', content: 'do it', level: 'full_auto' }]))
  expect(carried()).toEqual(['ask', 'full_auto'])
})

// X1: the chat being made at Full auto (Plan first picked), Settings set to Ask in this tab before it is open: the box
// showed Ask at the press, so the message carries Ask - and that chat refuses it.
test('X1: Plan first made the chat at Full auto, its open slow, Settings set to Ask here, Send pressed: it carries Ask - not sent, the words kept, the box then shows Full auto', async () => {
  const opened = held()
  hold = request => (request === 'GET /api/conversations/c1' ? opened.answer : undefined)
  render(<ChatPanel />)
  await planFirstSwitch()
  await waitFor(() => expect(made()).toHaveLength(1))
  act(() => useSettings.setState({ settings: { ...appSettings, new_chat_mode: 'ask' } }))
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Ask before changes/)
  await write('do it')
  opened.go(200)
  expect(await screen.findByText(above('full_auto', 'ask'))).toBeVisible()
  expect(carried()).toEqual(['ask'])
  expect(posted).toEqual([])
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
  expect(screen.getByLabelText('Message')).toHaveValue('do it')
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'full_auto', ...SHOWN, plan_first: true }])
})

// X3: another tab raises the chat while this one's Send waits on a pick of its own: the message carries the level the
// box showed at the press, not the one it shows after the wait.
test('X3: chat A at Ask, a Plan first pick in flight, Send pressed, another tab raises A to Full auto before the pick settles: it carries Ask - not sent, the words kept', async () => {
  chatAt('A', 'ask')
  await open('A')
  const planFirst = held()
  hold = (request, body) =>
    request.startsWith('PATCH ') && body && 'plan_first' in body ? planFirst.answer : undefined
  render(<ChatPanel />)
  await planFirstSwitch()
  await write('do it')
  // (the other tab's raise: on the server, and its conversation.updated event here)
  chatAt('A', 'full_auto')
  act(() => useApp.setState(s => ({ conv: s.conv && { ...s.conv, conversation: chats.get('A') ?? conversation } })))
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/)
  planFirst.go(200)
  expect(await screen.findByText(above('full_auto', 'ask'))).toBeVisible()
  expect(carried()).toEqual(['ask'])
  expect(posted).toEqual([])
  expect(screen.getByLabelText('Message')).toHaveValue('do it')
})

// X2: a pick that failed does not let a Send waiting on a later pick in the same chat go before that pick is set.
test('X2: chat A at Full auto, Plan first then Ask picked, Plan first fails while Ask is being set, Send pressed then: it waits for Ask, and is not sent', async () => {
  chatAt('A', 'full_auto')
  await open('A')
  const planFirst = held()
  const ask = held()
  hold = (request, body) => {
    if (!request.startsWith('PATCH ')) return undefined
    return body && 'plan_first' in body ? planFirst.answer : ask.answer
  }
  render(<ChatPanel />)
  await planFirstSwitch()
  await pickLevel('ask')
  planFirst.go(500)
  await waitFor(() => expect(patched()).toHaveLength(2)) // (Ask asked for once Plan first was answered)
  await write('do it')
  ask.go(200)
  await settled()
  expect(posted).toEqual([])
  expect(carried()).toEqual([])
  expect(screen.getByText(/^Not sent: what you picked under the message box could not be set/)).toBeVisible()
  expect(screen.getByLabelText('Message')).toHaveValue('do it')
})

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

test('a chat raised elsewhere, this page not told: the message carries the level shown and is refused, and the chat is read again - the box shows its level', async () => {
  chatAt('A', 'ask')
  await open('A')
  chatAt('A', 'full_auto') // (raised on the server; its event has not come)
  render(<ChatPanel />)
  expect(levelButton()).toHaveAccessibleName(/^Permission level: Ask before changes/)
  await write('do it')
  expect(await screen.findByText(above('full_auto', 'ask'))).toBeVisible()
  await waitFor(() => expect(levelButton()).toHaveAccessibleName(/^Permission level: Full auto/))
  expect(screen.getByLabelText('Message')).toHaveValue('do it')
  expect(posted).toEqual([])
})

test('a comparison carries the level the box shows; a decision on a turn carries it only where that turn is the open chat’s', async () => {
  chatAt('A', 'auto_edit')
  await open('A')
  await act(() => useApp.getState().compare('do it', { provider_id: 'p1', model_id: null }))
  expect(asked.find(([request]) => request === 'POST /api/conversations/A/compare')?.[1]?.shown_level).toBe('auto_edit')
  act(() => useApp.setState(s => ({ conv: s.conv && { ...s.conv, runs: [{ id: 'r' } as Run] } })))
  await act(() => useApp.getState().decidePlan('r', 'approve'))
  await act(() => useApp.getState().decidePlan('elsewhere', 'approve'))
  const approved = asked.filter(([request]) => request.endsWith('/plan/approve')).map(([, body]) => body?.shown_level)
  expect(approved).toEqual(['auto_edit', undefined])
})

test('a To-do card’s Fix it and Add a task in the open chat carry the level its box shows; in another chat, none', async () => {
  chatAt('A', 'auto_edit')
  await open('A')
  await fixTask('t', 'A')
  await addToStory('s', 'greet', 'A')
  await fixTask('t', 'B')
  const bodies = asked.filter(([request]) => /\/fix$|do-in-chat$/.test(request)).map(([, body]) => body?.shown_level)
  expect(bodies).toEqual(['auto_edit', 'auto_edit', undefined])
})

test('To-do’s Do in chat into this chat carries the level the page holds for it; into a new chat, none', async () => {
  chatAt('A', 'auto_edit')
  await open('A')
  await doInChat(['t'], 'A')
  await doInChat(['t'], null)
  const bodies = asked.filter(([request]) => request.endsWith('/do-in-chat')).map(([, body]) => body?.shown_level)
  expect(bodies).toEqual(['auto_edit', undefined])
})

test('a plan approved in a chat raised elsewhere is refused, the chat is read again, and the next approve carries its level and goes', async () => {
  chatAt('A', 'ask')
  ranIn.set('r', 'A')
  await open('A')
  chatAt('A', 'full_auto') // (raised on the server; its event has not come)
  await expect(useApp.getState().decidePlan('r', 'approve')).rejects.toThrow(above('full_auto', 'ask'))
  await waitFor(() => expect(useApp.getState().conv?.conversation.permission_mode).toBe('full_auto'))
  await act(() => useApp.getState().decidePlan('r', 'approve'))
  const approved = asked.filter(([request]) => request.endsWith('/plan/approve')).map(([, body]) => body?.shown_level)
  expect(approved).toEqual(['ask', 'full_auto'])
})

test('Add a task refused (the chat above the level shown) leaves no task behind; the retry makes one', async () => {
  chatAt('A', 'ask')
  await open('A')
  chatAt('A', 'full_auto')
  await expect(addToStory('s', 'greet', 'A')).rejects.toThrow(above('full_auto', 'ask'))
  expect(tasks).toEqual([])
  await waitFor(() => expect(useApp.getState().conv?.conversation.permission_mode).toBe('full_auto'))
  await addToStory('s', 'greet', 'A')
  expect(tasks).toHaveLength(1)
})
