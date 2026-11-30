// What the message box shows is what the chat gets (0.1.11, slice 4): a chat is born with what was picked in the box
// before it was made - one creating request, no PATCH after it - and a message goes only to the chat it was written
// for. Against a small stand-in for the server, so each request is seen: what was made, changed and posted, and where.
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { AppSettings, Conversation, PermissionMode, Provider } from '../api/types'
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
let hold: (request: string) => Promise<number> | undefined

/** A request held until `go(status)`. */
function held() {
  let go = (_status: number) => {}
  const answer = new Promise<number>(resolve => (go = resolve))
  return { answer, go }
}

const made = () => asked.filter(([request]) => request === 'POST /api/conversations').map(([, body]) => body)
const patched = () => asked.filter(([request]) => request.startsWith('PATCH '))

async function answer(url: string, init?: RequestInit) {
  const method = init?.method ?? 'GET'
  const path = url.split('?')[0]
  const body = init?.body ? (JSON.parse(String(init.body)) as Record<string, unknown>) : undefined
  asked.push([`${method} ${path}`, body])
  const status = (await hold(`${method} ${path}`)) ?? 200
  const json = (value: unknown, code = status) => new Response(JSON.stringify(value), { status: code })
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
  if (chat && messages) {
    posted.push({ chat: chat.id, content: body?.content, level: chat.permission_mode })
    return json({ queued_why: null }, 201)
  }
  if (chat && method === 'PATCH') return json(chats.set(chat.id, { ...chat, ...body }).get(chat.id))
  if (chat) return json({ ...snapshot, conversation: chat })
  if (path.endsWith('/board')) return json({ limit: null, running: 0, conversations: [], conflicts: [] })
  return json(method === 'GET' ? [] : {})
}

beforeEach(() => {
  localStorage.clear()
  resetStoreForTests()
  chats = new Map()
  asked = []
  posted = []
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
  expect(useApp.getState().drafts['new in p']).toBe('do it')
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
test('a chat at Full auto, Ask picked and Send pressed while it is set, the change refused: nothing is sent, the box says why, and the next Send goes at the level it shows', async () => {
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
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'ask' }])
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
    { project_id: 'p', permission_mode: 'ask' },
    { project_id: 'p', permission_mode: 'full_auto' },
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
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'ask' }])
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
  expect(made()).toEqual([{ project_id: 'p', permission_mode: 'full_auto' }])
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
    expect(made()).toEqual([{ project_id: 'p', permission_mode: 'full_auto' }])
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
  // (the chat made at the level picked: its own box, written in and sent)
  await write('do it')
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
  await open('B')
  await write('in B')
  await waitFor(() => expect(posted).toEqual([{ chat: 'B', content: 'in B', level: 'ask' }]))
})
