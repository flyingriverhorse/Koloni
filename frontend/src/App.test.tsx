import { act, cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { typeWords } from './agents/drafts'
import { role } from './agents/testPage'
import { App } from './App'
import { OPEN_TODO } from './chat/TodoCards'
import { OPEN_CANVAS } from './git/scm'
import { resetStoreForTests, useApp } from './state/store'
import type { Discussion } from './api/types'
import {
  agent,
  appSettings,
  assistantMessage,
  command,
  conversation,
  question,
  run,
  userMessage,
} from './test-fixtures'

const project = {
  id: 'p',
  name: 'demo',
  root_path: 'C:/demo',
  created_at: 't',
  search_url: null,
  search_order: 'builtin',
  search_agy: false,
  notify_desktop: false,
  turn_token_limit: null,
  max_agents: null,
  monthly_budget: null,
  also_in: [],
  read_in: [],
  pass_env: null,
  held_env: [],
  koloni: { rules_kept: false, rules: null, broken: [] },
}
const health = {
  desktop_available: true,
  error: null,
  model_base_url: 'http://x/v1',
  model_id: null,
  model_reachable: true,
  state: 'ready',
  not_listed: false,
  provider_name: null,
  tools_supported: null,
  api_hash: import.meta.env.VITE_API_HASH,
  shell: 'PowerShell 7',
  shell_note: null,
}

const chat = { ...conversation, kept: false, archived_at: null }
const snapshot = {
  conversation,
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
/** What the server answers: the project, the model, one chat in the project (opened at the start) - or what `over` says of a path. */
const BOARD = { limit: null, running: 0, conversations: [], conflicts: [], backlog_waiting: 0 }
const NONE_READ = { providers: [], only_seeded: false, make_in: '' }
const answer = (url: string, over: Record<string, unknown> = {}) => {
  const said: Record<string, unknown> = {
    '/api/projects': [project],
    '/api/settings': appSettings,
    '/api/health': health,
    '/api/first-steps': NONE_READ,
    '/api/conversations': [chat],
    '/api/conversations/c': snapshot,
    '/api/projects/p/board': { limit: null, running: 0, conversations: [], conflicts: [] },
    '/api/projects/p/others-instructions': { paths: [], more: 0, partial: false },
    '/api/projects/p/decisions': { rows: [], judge_fine: 0, more: false },
    '/api/decisions': { rows: [], judge_fine: 0, more: false },
    '/api/projects/p/work': { at_work: [], watches: [], finished: [], more: false, landed: null },
    '/api/board': { backlog_waiting: 0, limit: null, running: 0, conversations: [], conflicts: [] },
    '/api/models/known': { models: [], stock_notes: [] },
    '/api/models/web': {
      says: [],
      models: 0,
      rest: 0,
      payer: null,
      why_not: null,
      running: null,
      missed: 0,
      undo: false,
    },
    '/api/hold': {
      held: false,
      since: null,
      running: 0,
      stopped: [],
      stopping: 0,
    },
    ...over,
  }
  return new Response(JSON.stringify(said[url.split('?')[0]] ?? []), { status: 200 })
}

beforeEach(() => {
  // React Flow watches its pane; jsdom has nothing to watch with.
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
  vi.stubGlobal(
    'EventSource',
    class {
      addEventListener() {}
      close() {}
    },
  )
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url)),
  )
  resetStoreForTests()
})
// (Unmounted first: React Flow's late effects still reach for the stubbed ResizeObserver.)
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

test('Changes stands at the right end of the canvas’s row, with how many files changed where git says it, not in the top bar', async () => {
  render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  await vi.waitFor(() => expect(useApp.getState().health).not.toBeNull())
  // (commands on this machine: not said any more; a folder that is no repository: the button, with no count)
  expect(screen.queryByText('this machine')).toBeNull()
  expect(screen.getByRole('button', { name: 'Changes: Source Control' })).toBeInTheDocument()
  cleanup()
  const git = {
    branch: 'main',
    changed: 2,
    worktrees: [{ path: 'C:/demo', branch: 'main', here: true }],
    branches: [],
    current: null,
    switch_blocked: null,
    reports: [],
    commit: false,
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      answer(url, { '/api/projects': [project], '/api/projects/p/git': git, '/api/projects/p/map': { parts: [] } }),
    ),
  )
  resetStoreForTests()
  render(<App />)
  const changes = await screen.findByRole('button', { name: 'Changes: Source Control, 2 changed' })
  expect(changes).toHaveAttribute('aria-pressed', 'false')
  expect(changes.closest('.canvas-row')).not.toBeNull()
  expect(within(screen.getByRole('banner')).queryByRole('button', { name: /Source Control/ })).toBeNull()
  // The branch is in the project's panel.
  await userEvent.click(screen.getByRole('tab', { name: 'demo' }))
  expect(
    within(screen.getByRole('dialog', { name: 'This project' })).getByRole('button', { name: 'Branch: main' }),
  ).toBeInTheDocument()
})

test('Agents shows what another window changed of the categories as it opens and as you come back to it, not over words typed on a role', async () => {
  const has = (...names: string[]) => names.map(name => ({ key: name, name, colour: 'rose' }))
  const coder = role({ id: 'coder', name: 'Coder', kind: 'Build', builtin: false })
  const now: Record<string, unknown> = {
    '/api/roles': [coder],
    '/api/roles/activity': { last: {}, running: {} },
    '/api/categories': has('Build', 'Research'),
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url, now)),
  )
  render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  await vi.waitFor(() => expect(useApp.getState().categories).toHaveLength(2))
  // Each looks a moment after the one before (at most every 2 s).
  let clock = Date.now()
  vi.spyOn(Date, 'now').mockImplementation(() => clock)
  const back = async () => {
    clock += 3000
    await act(async () => void window.dispatchEvent(new Event('focus')))
  }
  const frame = (name: string) => screen.queryByRole('region', { name })
  now['/api/categories'] = has('Build', 'Research', 'Ops')
  await userEvent.click(
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Agents' }),
  )
  expect(await screen.findByRole('region', { name: 'Ops' })).toBeInTheDocument()
  now['/api/categories'] = has('Build', 'Ops')
  await back()
  await vi.waitFor(() => expect(frame('Research')).toBeNull())
  expect(frame('Ops')).not.toBeNull()
  // (A save over another window's change of the same words is refused: so it stays, as long as the page has the old ones.)
  act(() => typeWords('coder', () => ({ instructions: 'Mine' })))
  now['/api/roles'] = [{ ...coder, instructions: 'Theirs', updated_at: 't1' }]
  await back()
  expect(useApp.getState().roles[0].updated_at).toBe('t0')
  act(() => typeWords('coder', () => ({})))
  await back()
  await vi.waitFor(() => expect(useApp.getState().roles[0].updated_at).toBe('t1'))
})

test('⚙ Settings on the rail opens Settings as a page over the canvas and closes it; a page chosen on the rail closes it too (tek-ev)', async () => {
  render(<App />)
  // The top bar has no gear and no Backup now.
  expect(await screen.findByRole('tab', { name: 'demo' })).toBeInTheDocument()
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  const gear = rail('Settings')
  expect(screen.queryByRole('button', { name: /^Project settings for/ })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Your data' })).toBeNull()
  const message = screen.getByLabelText('Message')
  await userEvent.type(message, 'not sent yet')
  expect(gear).toHaveAttribute('aria-pressed', 'false')
  await userEvent.click(gear)
  expect(screen.getByRole('region', { name: 'Settings' })).toBeInTheDocument()
  // (on its first section: 0.1.11)
  expect(screen.getByRole('region', { name: 'How agents work' })).toBeVisible()
  expect(gear).toHaveAttribute('aria-pressed', 'true')
  // No page of the rail is the one shown while the settings are.
  expect(rail('Canvas')).toHaveAttribute('aria-pressed', 'false')
  // The canvas is hidden under it, not gone: the very same box, with what is being typed.
  expect(message.isConnected).toBe(true)
  expect(message).not.toBeVisible()
  await userEvent.click(gear)
  expect(screen.queryByRole('region', { name: 'Settings' })).toBeNull()
  expect(screen.getByLabelText('Message')).toBe(message)
  expect(message).toBeVisible()
  expect(message).toHaveValue('not sent yet')
  expect(rail('Canvas')).toHaveAttribute('aria-pressed', 'true')
  // Closed by its own button, the focus goes back to ⚙.
  await userEvent.click(gear)
  await userEvent.click(screen.getByRole('button', { name: 'Close settings' }))
  expect(screen.queryByRole('region', { name: 'Settings' })).toBeNull()
  expect(gear).toHaveFocus()
  await userEvent.click(gear)
  await userEvent.click(rail('Chats'))
  expect(screen.queryByRole('region', { name: 'Settings' })).toBeNull()
  expect(rail('Chats')).toHaveAttribute('aria-pressed', 'true')
})

test('Chats is drawn from the board read as it opens, not from the last one: a chat just looked at has left its comb', async () => {
  render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  const loadBoard = vi.fn(async () => {})
  useApp.setState({ loadBoard })
  await userEvent.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Chats' }))
  expect(loadBoard).toHaveBeenCalledOnce()
})

test('what Source Control opens on the canvas brings the Canvas page: from another page, and from under Settings (0.1.11)', async () => {
  render(<App />)
  expect(await screen.findByRole('tab', { name: 'demo' })).toBeInTheDocument()
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await userEvent.click(rail('Chats'))
  expect(rail('Canvas')).toHaveAttribute('aria-pressed', 'false')
  act(() => void window.dispatchEvent(new Event(OPEN_CANVAS)))
  expect(rail('Canvas')).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(rail('Settings'))
  expect(screen.getByRole('region', { name: 'Settings' })).toBeInTheDocument()
  act(() => void window.dispatchEvent(new Event(OPEN_CANVAS)))
  expect(screen.queryByRole('region', { name: 'Settings' })).toBeNull()
  expect(rail('Canvas')).toHaveAttribute('aria-pressed', 'true')
})

test('with no folder and no chat KOLONİ opens on the canvas, not on a setup page: its tab says "No folder", there is no gear, and To-do asks for a folder', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url, { '/api/projects': [], '/api/conversations': [] })),
  )
  render(<App />)
  expect(await screen.findByLabelText('Message')).toBeInTheDocument()
  expect(screen.queryByText('Open a project')).toBeNull()
  // (Nothing here is about a project: the box says what a plain chat is.)
  expect(screen.getByLabelText('Message')).toHaveAttribute(
    'placeholder',
    'Ask anything - give this chat a folder, from its tab, to work on files',
  )
  expect(screen.getByRole('tab', { name: 'No folder' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Project settings for/ })).toBeNull()
  // Nothing is made at the start (the first steps' reading alone is a POST): the first message makes a plain chat.
  const posted = vi.mocked(fetch).mock.calls.filter(([, init]) => init?.method === 'POST')
  expect(posted.filter(([url]) => url !== '/api/first-steps')).toEqual([])
  // (To-do is Work's second tab, 0.1.10.)
  await userEvent.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Work' }))
  await userEvent.click(screen.getByRole('tab', { name: 'To-do' }))
  const none = screen.getByText('This chat has no folder - give it one to use the To-do.')
  // ...with the way to one beside it: the tab's own panel, on the canvas.
  expect(screen.queryByRole('dialog')).toBeNull()
  await userEvent.click(within(none.parentElement!).getByRole('button', { name: 'Choose a folder' }))
  expect(
    within(await screen.findByRole('dialog', { name: 'This project' })).getByRole('button', {
      name: /^Choose a folder/,
    }),
  ).toBeInTheDocument()
})

test('the last tab closed, nothing is open: the Canvas alone says the ways back - a project by "+", a chat by Chats - with no chat, no row and no first steps', async () => {
  render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  act(() => void screen.getByRole('tab', { name: 'demo' }).focus())
  await userEvent.keyboard('{Delete}')
  const said = 'Open a project, or go back to a chat.'
  expect(await screen.findByText(said)).toBeInTheDocument()
  expect(screen.queryByText('No message yet. Write one to start.')).toBeNull()
  for (const name of ['Chat', 'First steps']) expect(screen.queryByRole('region', { name })).toBeNull()
  expect(screen.queryByRole('tab')).toBeNull()
  expect(document.querySelector('.canvas-row, .work-row')).toBeNull()
  expect(screen.getByRole('button', { name: /^Nothing at work/ })).toBeInTheDocument()

  // Its keys find nothing to act on; a page of a project says none is open.
  await userEvent.keyboard('c/{Escape}')
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await userEvent.click(rail('Memory'))
  const none = screen.getByText('No project is open - open one to use the Memory.')
  await userEvent.click(within(none.parentElement!).getByRole('button', { name: 'Open a project' }))
  expect(await screen.findByRole('dialog', { name: 'Open a project' })).toHaveTextContent('demo')
  await userEvent.keyboard('{Escape}')

  await userEvent.click(within(screen.getByText(said)).getByRole('button', { name: 'Chats' }))
  await userEvent.click(await screen.findByRole('button', { name: new RegExp(`^${conversation.title}`) }))
  expect(await screen.findByRole('tab', { name: 'demo', selected: true })).toBeInTheDocument()
  expect(screen.getByRole('region', { name: 'Chat' })).toBeInTheDocument()
  expect(screen.queryByText(said)).toBeNull()
  localStorage.clear()
})

test('with nothing open, Help’s first steps come with the message box their last step is written in', async () => {
  render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  act(() => void screen.getByRole('tab', { name: 'demo' }).focus())
  await userEvent.keyboard('{Delete}')
  await userEvent.click(screen.getByRole('button', { name: 'Help' }))
  await userEvent.click(screen.getByRole('button', { name: 'Show the first steps' }))
  expect(screen.getByRole('region', { name: 'First steps' })).toBeInTheDocument()
  expect(screen.getByLabelText('Message')).toBeInTheDocument()
  expect(screen.queryByText('Open a project, or go back to a chat.')).toBeNull()
  localStorage.clear()
})

test('in a project whose conversations are all archived, none is opened, and the default model is the one a notice is about', async () => {
  const archived = {
    id: 'a',
    project_id: 'p',
    title: 'Put away',
    archived_at: '2026-10-17T08:00:00Z',
    kept: false,
    updated_at: 't',
    provider_id: null,
  }
  const down = {
    ...health,
    model_reachable: false,
    state: 'down',
    provider_id: 'p-local',
    provider_name: 'Local',
    error: 'model server unreachable: refused',
  }
  // (A new chat's Orchestrator would run on the default: it is in use.)
  const inUse = {
    '/api/providers': [{ id: 'p-local', name: 'Local', kind: 'openai_compat', default_model: 'qwen', models: [] }],
    '/api/roles': [{ name: 'Lead', builtin: true, enabled: true }],
    '/api/roles/models': [{ role: 'Lead', provider_name: 'Local', asks_how_hard: null }],
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url, { '/api/health': down, '/api/conversations': [archived], ...inUse })),
  )
  render(<App />)
  // (First steps say it, with what to do: the top bar leaves it to them - and says it once they are hidden.)
  expect(await screen.findByText("Local isn't answering.")).toBeInTheDocument()
  expect(screen.queryByText(/Local isn't answering at/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Hide the first steps' }))
  expect(await screen.findByText(/Local isn't answering at/)).toBeInTheDocument()
  const asked = vi.mocked(fetch).mock.calls.map(([url]) => String(url))
  expect(asked.filter(url => url.startsWith('/api/conversations/a'))).toEqual([])
})

test('a server that runs another API than the page was built against, or does not say which, is to be restarted', async () => {
  const updated = /^KOLONİ was updated: .* Build the page \(npm run build\), restart KOLONİ, then reload\.$/
  // (Hashed from generated.ts when the page is built.)
  expect(import.meta.env.VITE_API_HASH).toMatch(/^[0-9a-f]{12}$/)
  for (const [said, shown] of [
    [import.meta.env.VITE_API_HASH, false],
    ['000000000000', true],
    [null, true],
    [undefined, true],
  ] as const) {
    resetStoreForTests()
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => answer(url, { '/api/health': { ...health, api_hash: said } })),
    )
    const { unmount } = render(<App />)
    await screen.findByRole('tab', { name: 'demo' })
    await vi.waitFor(() => expect(useApp.getState().health).not.toBeNull())
    if (shown) expect(await screen.findByText(updated)).toBeInTheDocument()
    else expect(screen.queryByText(updated)).toBeNull()
    unmount()
  }
})

test('the model server is not asked every 15 s while the tab is hidden; it is asked once as the tab comes back', async () => {
  vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] }) // (findBy and waitFor keep real timeouts)
  let hidden = false
  Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden })
  // (With a message answered the first steps read nothing of their own.)
  vi.mocked(fetch).mockImplementation(async url =>
    answer(String(url), { '/api/conversations': [{ ...chat, answered: true }] }),
  )
  const asked = () => vi.mocked(fetch).mock.calls.filter(([url]) => url === '/api/health').length
  try {
    render(<App />)
    await vi.waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c'))
    await vi.waitFor(() => expect(useApp.getState().health).not.toBeNull())
    await act(async () => void vi.advanceTimersByTime(15_000))
    const before = asked()
    expect(before).toBeGreaterThan(0)
    hidden = true
    await act(async () => void vi.advanceTimersByTime(60_000))
    expect(asked()).toBe(before)
    hidden = false
    await act(async () => void document.dispatchEvent(new Event('visibilitychange')))
    expect(asked()).toBe(before + 1)
    await act(async () => void vi.advanceTimersByTime(15_000))
    expect(asked()).toBe(before + 2)
  } finally {
    vi.useRealTimers()
    Reflect.deleteProperty(document, 'hidden')
  }
})

test('a page the server has since built anew says so, with a Reload; one of the same build says nothing (K-yenile-uyarisi)', async () => {
  const mine = Object.assign(document.createElement('script'), { type: 'module', src: '/assets/index-old.js' })
  document.head.append(mine)
  const rebuilt = /^KOLONİ's page was rebuilt: reload to use it\.$/
  try {
    for (const [served, shown] of [
      ['/assets/index-old.js', false],
      ['/assets/index-new.js', true],
    ] as const) {
      resetStoreForTests()
      const page = `<!doctype html><html><head><script type="module" crossorigin src="${served}"></script></head></html>`
      vi.stubGlobal(
        'fetch',
        vi.fn(async (url: string) => (url === '/' ? new Response(page, { status: 200 }) : answer(url))),
      )
      const { unmount } = render(<App />)
      await screen.findByRole('tab', { name: 'demo' })
      await vi.waitFor(() => expect(vi.mocked(fetch)).toHaveBeenCalledWith('/', { cache: 'no-store' }))
      if (shown) {
        expect(await screen.findByText(rebuilt)).toBeInTheDocument()
        expect(screen.getByRole('button', { name: 'Reload' })).toBeInTheDocument()
      } else {
        await act(() => new Promise(done => setTimeout(done, 20)))
        expect(screen.queryByText(rebuilt)).toBeNull()
      }
      unmount()
    }
  } finally {
    mine.remove()
  }
})

test('in a plain chat what waits in another folder’s chat is counted on the rail and said on the bell', async () => {
  const asking = (id: string, title: string) => ({
    conversation_id: id,
    title,
    merges_pending: 0,
    turn: null,
    agents: [
      {
        id: `l-${id}`,
        name: 'Lead',
        status: 'waiting_approval',
        role: 'Lead',
        provider_name: null,
        model_id: null,
        holds: [],
        copy: null,
        waiting_for: null,
        sign: null,
        last_event_at: null,
        in_tool: false,
        questions: 0,
      },
    ],
  })
  // (The Board's count of each chat: one question in each.)
  const read = (id: string) => ({
    ...snapshot,
    conversation: { ...conversation, id, project_id: 'p' },
    runs: [run(`r${id}`, 'waiting_approval')],
    questions: [question(`q${id}`, `r${id}`)],
  })
  const everywhere = {
    backlog_waiting: 0,
    limit: null,
    running: 0,
    conflicts: [],
    conversations: [asking('x', 'Fix the login')],
  }
  const plain = { ...chat, project_id: null }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      answer(url, {
        '/api/conversations': [plain],
        '/api/conversations/c': { ...snapshot, conversation: plain },
        '/api/board': everywhere,
        '/api/conversations/x': read('x'),
        '/api/conversations/y': read('y'),
      }),
    ),
  )
  render(<App />)
  expect(await screen.findByText('1 waiting')).toBeInTheDocument()
  everywhere.conversations = [...everywhere.conversations, asking('y', 'Tidy the docs')]
  await act(() => useApp.getState().loadBoard())
  expect(await screen.findByText('Orchestrator waits for you · Tidy the docs')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Notifications, 1 new' })).toBeInTheDocument()
  expect(await screen.findByText('2 waiting')).toBeInTheDocument()
})

test('Open on a question’s note opens its chat at that message', async () => {
  const talk = (asked: object | null) => ({
    conversation_id: 'x',
    title: 'Mail',
    merges_pending: 0,
    turn: null,
    agents: [],
    asked,
  })
  const everywhere = { backlog_waiting: 0, limit: null, running: 0, conflicts: [], conversations: [talk(null)] }
  const mail = {
    ...snapshot,
    conversation: { ...conversation, id: 'x', project_id: 'p' },
    runs: [run('rx', 'running')],
    messages: [userMessage('rx', 'Write them'), assistantMessage('toldq1', 'rx', 'Formal letters?')],
  }
  const fetch = async (url: string) => answer(url, { '/api/board': everywhere, '/api/conversations/x': mail })
  vi.stubGlobal('fetch', vi.fn(fetch))
  render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  await act(() => useApp.getState().loadBoard())
  everywhere.conversations = [talk({ message_id: 'toldq1', words: 'Formal letters?' })]
  await act(() => useApp.getState().loadBoard())
  await userEvent.click(await screen.findByRole('button', { name: 'Notifications, 1 new' }))
  const was = Element.prototype.scrollIntoView // (jsdom has none)
  Element.prototype.scrollIntoView = vi.fn()
  try {
    await userEvent.click(screen.getByRole('button', { name: 'Open' }))
    await vi.waitFor(() => expect(document.activeElement).toHaveAttribute('id', 'asked-toldq1'))
  } finally {
    Element.prototype.scrollIntoView = was
  }
})

test('in a project’s chat the rail counts that project’s waiting chats, and on Work only they are read; All projects picked reads the rest at once', async () => {
  const asking = (id: string, projectId: string) => ({
    conversation_id: id,
    title: `chat ${id}`,
    merges_pending: 0,
    turn: null,
    project_id: projectId,
    agents: [{ id: `l-${id}`, name: 'Lead', status: 'waiting_approval', holds: [], questions: 1 }],
  })
  const read = (id: string, projectId: string) => ({
    ...snapshot,
    conversation: { ...conversation, id, project_id: projectId },
    runs: [run(`r${id}`, 'waiting_approval')],
    questions: [question(`q${id}`, `r${id}`)],
  })
  const everywhere = { backlog_waiting: 0, limit: null, running: 0, conflicts: [], conversations: [] as unknown[] }
  everywhere.conversations = [asking('x', 'p'), asking('z', 'q')]
  const fetch = vi.fn(async (url: string) =>
    answer(url, {
      '/api/board': everywhere,
      '/api/conversations/x': read('x', 'p'),
      '/api/conversations/z': read('z', 'q'),
    }),
  )
  vi.stubGlobal('fetch', fetch)
  const readOf = (id: string) => fetch.mock.calls.filter(([url]) => url.startsWith(`/api/conversations/${id}?`))
  render(<App />)
  expect(await screen.findByText('1 waiting')).toBeInTheDocument()
  await userEvent.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Work' }))
  expect(readOf('x')).toHaveLength(1)
  expect(readOf('z')).toHaveLength(0)
  // (Picked on Chats: no Board reading in between.)
  act(() => useApp.setState({ everyProject: true }))
  expect(await screen.findByText('2 waiting')).toBeInTheDocument()
  expect(readOf('z')).toHaveLength(1)
})

test('what waits on the Memory page is counted on its button while another page is open', async () => {
  const memory = { core: [], journal: [], past: [], suggestions: [{ id: 'm1' }, { id: 'm2' }] }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url, { '/api/projects/p/memory': memory })),
  )
  render(<App />)
  const rail = within(await screen.findByRole('navigation', { name: 'Main' }))
  await vi.waitFor(() => expect(rail.getByRole('button', { name: 'Memory' })).toHaveAccessibleDescription('2 waiting'))
  expect(rail.getByRole('button', { name: 'Work' })).toHaveAccessibleDescription('')
})

test('Settings in a plain chat is the same one list as a folder’s chat has (0.1.11), but for the folder’s own page at its end', async () => {
  const plain = { ...chat, id: 'n', project_id: null }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url, { '/api/conversations/n': { ...snapshot, conversation: plain } })),
  )
  render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  await userEvent.click(
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Settings' }),
  )
  const nav = () => within(screen.getByRole('navigation', { name: 'Settings sections' }))
  const sections = () =>
    nav()
      .getAllByRole('button')
      .map(b => b.querySelector('b')!.textContent)
  const folders = sections()
  await act(() => useApp.getState().openConversation('n'))
  expect(folders.at(-1)).toBe('demo')
  expect(sections()).toEqual(folders.slice(0, -1))
  expect(nav().queryByRole('button', { name: 'This chat' })).toBeNull()
})

test('a folder’s heading on Chats opens that folder’s Project page - another folder’s through its last chat, the open chat’s folder’s without leaving the chat', async () => {
  const other = { ...project, id: 'q', name: 'other', root_path: 'C:/other' }
  const last = { ...chat, id: 'd', project_id: 'q', title: 'Other work', updated_at: '2026-10-04T10:00:00Z' }
  const older = { ...last, id: 'e', title: 'Older work', updated_at: '2026-10-01T10:00:00Z' }
  const fetch = vi.fn(async (url: string) =>
    // (No project map: the Project page says it has none.)
    url.split('?')[0].endsWith('/map')
      ? new Response('{"detail": "no map"}', { status: 404 })
      : answer(url, {
          '/api/projects': [project, other],
          '/api/conversations': [chat, last, older],
          '/api/conversations/d': { ...snapshot, conversation: last },
          '/api/conversations/e': { ...snapshot, conversation: older },
          '/api/projects/q/board': { limit: null, running: 0, conversations: [], conflicts: [] },
          '/api/projects/q/others-instructions': { paths: [], more: 0, partial: false },
          '/api/projects/q/decisions': { rows: [], judge_fine: 0, more: false },
        }),
  )
  vi.stubGlobal('fetch', fetch)
  render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await userEvent.click(rail('Chats'))
  // (Chats lists the open project's chats: other's folder is under All projects.)
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Projects' }), 'All projects')
  // The open chat is demo's: other's page opens through other's last chat, and is other's.
  const page = await screen.findByRole('button', { name: 'Project page of other' })
  expect(page).toHaveAttribute('title', 'Opens other’s last chat and its Project page')
  await userEvent.click(page)
  expect(await screen.findByRole('dialog', { name: 'Project · other' })).toBeVisible()
  expect(useApp.getState().conv?.conversation.id).toBe('d')
  // Closed, Chats is there again; other is the open chat's folder now: its page without opening its chat again.
  await userEvent.click(screen.getByRole('button', { name: 'Close the project page' }))
  expect(screen.getByRole('heading', { name: 'Chats', level: 2 })).toBeVisible()
  const opened = () => fetch.mock.calls.filter(([url]) => url.startsWith('/api/conversations/d?')).length
  const before = opened()
  expect(before).toBeGreaterThan(0) // (the first click's open was counted)
  await userEvent.click(screen.getByRole('button', { name: 'Project page of other' }))
  expect(await screen.findByRole('dialog', { name: 'Project · other' })).toBeVisible()
  expect(opened()).toBe(before)
})

test('Project page in the project’s panel opens it in a window over the chat; Esc closes it, the focus back on the tab', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      url.split('?')[0].endsWith('/map')
        ? new Response('{"detail": "no map"}', { status: 404 })
        : // (all the page reads, so that nothing is a change not saved when it opens)
          answer(url, { '/api/projects': [project] }),
    ),
  )
  render(<App />)
  const tab = await screen.findByRole('tab', { name: 'demo' })
  await userEvent.click(tab)
  await userEvent.click(screen.getByRole('button', { name: 'Project page' }))
  const window = await screen.findByRole('dialog', { name: 'Project · demo' })
  expect(window).toHaveAttribute('aria-modal', 'true')
  // (the chat stays as it is behind it)
  expect(screen.getByLabelText('Message')).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  expect(tab).toHaveFocus()
})

test('two Project page clicks on Chats: only the last one’s page opens, and what is typed in it stays - the first one’s chat, opened late, is not opened', async () => {
  const other = { ...project, id: 'q', name: 'other', root_path: 'C:/other' }
  const last = { ...chat, id: 'd', project_id: 'q', title: 'Other work', updated_at: '2026-10-04T10:00:00Z' }
  let land = () => {}
  const late = new Promise<void>(go => (land = go))
  const landed = vi.fn()
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url.startsWith('/api/conversations/d?')) await late.then(landed)
      return url.split('?')[0].endsWith('/map')
        ? new Response('{"detail": "no map"}', { status: 404 })
        : answer(url, {
            '/api/projects': [project, other],
            '/api/conversations': [chat, last],
            '/api/conversations/d': { ...snapshot, conversation: last },
            '/api/projects/q/board': { limit: null, running: 0, conversations: [], conflicts: [] },
          })
    }),
  )
  render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  await userEvent.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Chats' }))
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Projects' }), 'All projects')
  await userEvent.click(await screen.findByRole('button', { name: 'Project page of other' }))
  await userEvent.click(screen.getByRole('button', { name: 'Project page of demo' }))
  const page = await screen.findByRole('dialog', { name: 'Project · demo' })
  const field = within(page).getAllByRole('textbox')[0]
  await userEvent.type(field, 'kept')
  const asked = useApp.getState().settingsAsked
  await act(async () => {
    land()
    await vi.waitFor(() => expect(landed).toHaveBeenCalled())
  })
  await act(async () => {}) // (what the late open does with its answer, done)
  expect(useApp.getState().conv?.conversation.id).toBe('c')
  expect(useApp.getState().settingsAsked).toBe(asked)
  expect(screen.getByRole('dialog', { name: 'Project · demo' })).toBeVisible()
  expect(within(screen.getByRole('dialog', { name: 'Project · demo' })).getAllByRole('textbox')[0]).toHaveValue('kept')
})

test("another chat opened is a step of the browser's history: Back opens the one before (B-150)", async () => {
  const job = { ...conversation, id: 'c2', title: 'A job of the night' }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url, { '/api/conversations/c2': { ...snapshot, conversation: job } })),
  )
  render(<App />)
  await vi.waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c'))
  const steps = history.length
  expect(history.state).toEqual({ chat: 'c' })
  await act(() => useApp.getState().openConversation('c2'))
  expect([history.state, history.length]).toEqual([{ chat: 'c2' }, steps + 1])
  // (The browser has moved back by then: nothing is pushed again.)
  history.replaceState({ chat: 'c' }, '')
  act(() => void window.dispatchEvent(new PopStateEvent('popstate', { state: { chat: 'c' } })))
  await vi.waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c'))
  expect(history.length).toBe(steps + 1)
})

test('while the default does not answer, First steps offers another provider that is ready; its button makes it the default, and the step is done', async () => {
  const down = {
    ...health,
    model_reachable: false,
    state: 'down',
    provider_id: 'p-local',
    provider_name: 'Local',
    error: 'model server unreachable: refused',
  }
  const local = { id: 'p-local', name: 'Local', kind: 'openai_compat', default_model: 'qwen', models: [] }
  const cli = { ...local, id: 'p-cli', name: 'Claude Code', kind: 'claude_cli' }
  const stands = [
    { ...local, state: 'down', sign_in: null },
    { ...cli, state: 'ready', sign_in: null },
  ]
  // (The server's side of the press: the list turned round, and the default's reading the other one's.)
  let pressed = false
  const fetched = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'POST' && url.endsWith('/default')) pressed = true
    return answer(url, {
      '/api/projects': [],
      '/api/conversations': [],
      '/api/providers/p-cli/limits': { unknown: true },
      '/api/first-steps': { ...NONE_READ, providers: pressed ? stands.toReversed() : stands },
      '/api/health': pressed ? { ...health, provider_id: 'p-cli', provider_name: 'Claude Code' } : down,
      '/api/providers': pressed ? [cli, local] : [local, cli],
    })
  })
  vi.stubGlobal('fetch', fetched)
  // (A test above hid the steps: the store of the page is one for the file.)
  localStorage.removeItem('koloni-first-steps')
  render(<App />)
  const steps = await screen.findByRole('region', { name: 'First steps' })
  // The message box says it too, and leads here: no green "is ready" without a model.
  const missing = await screen.findByRole('button', { name: "Local isn't answering" })
  await userEvent.click(missing)
  await vi.waitFor(() => expect(steps).toHaveFocus())
  await userEvent.click(within(steps).getByRole('button', { name: 'Use something else' }))
  await userEvent.click(within(steps).getByRole('button', { name: 'Use Claude Code for new chats' }))
  const asked = fetched.mock.calls.map(([url, init]) => `${init?.method ?? 'GET'} ${url}`)
  expect(asked).toContain('POST /api/providers/p-cli/default')
  expect(await within(steps).findByText('Claude Code is ready.')).toBeInTheDocument()
  expect(within(steps).queryByText(/isn't answering/)).toBeNull()
  await vi.waitFor(() => expect(document.activeElement).toHaveClass('main'))
})

test('a first job from the first steps fills the message box and sends nothing; a folder with nothing but git has others', async () => {
  let files = [{ name: '.git' }, { name: 'a.py' }]
  const fetched = vi.fn(async (url: string, _init?: RequestInit) => answer(url, { '/api/projects/p/files': files }))
  vi.stubGlobal('fetch', fetched)
  localStorage.removeItem('koloni-first-steps')
  render(<App />)
  const steps = await screen.findByRole('region', { name: 'First steps' })
  const press = (name: string) => userEvent.click(within(steps).getByRole('button', { name }))
  await press('Explain this project to me in plain words')
  await press('Write a README that says how to run it')
  // (In the first one's place: no words of the user's own were there.)
  expect(screen.getByLabelText('Message')).toHaveValue('Write a README that says how to run it')
  await vi.waitFor(() => expect(screen.getByLabelText('Message')).toHaveFocus())
  const posts = fetched.mock.calls.filter(([, init]) => init?.method === 'POST').map(([url]) => url)
  expect(posts.filter(url => url.includes('/messages'))).toEqual([])
  cleanup()
  resetStoreForTests()
  files = [{ name: '.git' }]
  render(<App />)
  expect(await screen.findByRole('button', { name: /^Make a small web page/ })).toBeInTheDocument()
})

/** A server whose pages read nothing yet: what is not a list is not there, the usage and the day are refused. */
const emptyPages = (over: Record<string, unknown> = {}) => {
  const none = ['/api/recipes', '/api/tiers', '/api/projects/p/away', '/api/budget', '/api/projects/p/memory']
  const refused = ['/api/usage', '/api/projects/p/day']
  return vi.fn(async (url: string) => {
    const path = url.split('?')[0]
    if (none.includes(path)) return new Response('null', { status: 200 })
    if (refused.includes(path)) return new Response('{"detail":"down"}', { status: 500 })
    return answer(url, over)
  })
}
test('0.1.10: Memory opened on its first part reads its sources too, for the tab that says how many may be old', async () => {
  const fetched = emptyPages()
  vi.stubGlobal('fetch', fetched)
  render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  fetched.mockClear()
  await userEvent.click(
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Memory' }),
  )
  await vi.waitFor(() =>
    expect(fetched.mock.calls.map(([url]) => String(url).split('?')[0])).toContain('/api/projects/p/knowledge'),
  )
})
test('the budget near its end, with the plans, opens Usage on All projects, where KOLONİ’s budget is; the rail’s Usage on This project (0.1.11)', async () => {
  const budget = { budget: 12, currency: 'USD', spent: 10, share: 0.84, warn: true, over: false, at_least: false }
  const pages = emptyPages()
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      url.split('?')[0] === '/api/budget'
        ? new Response(JSON.stringify({ ...budget, unpriced_runs: 0, currencies: ['USD'] }), { status: 200 })
        : pages(url),
    ),
  )
  render(<App />)
  const shownOf = () => within(screen.getByRole('group', { name: 'Projects' })).getByRole('button', { pressed: true })
  await userEvent.click(await screen.findByRole('button', { name: 'Left on your plans: Budget 16% left this month' }))
  await userEvent.click(screen.getByRole('button', { name: 'Open the budget' }))
  expect(shownOf()).toHaveTextContent('All projects')
  expect(screen.getByRole('button', { name: /^Monthly budget\. 2\.00 of 12 USD left/ })).toBeInTheDocument()
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await userEvent.click(rail('Canvas'))
  await userEvent.click(rail('Usage'))
  expect(shownOf()).toHaveTextContent('This project')
})
test('each page of the rail is the one in the workspace; a page of a folder, in a plain chat, asks for a folder, and Usage has no day', async () => {
  // (The canvas is known by its first steps: a test above may have hidden them.)
  localStorage.removeItem('koloni-first-steps')
  vi.stubGlobal('fetch', emptyPages())
  const { container } = render(<App />)
  await screen.findByRole('tab', { name: 'demo' })
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  /** The page in the workspace: its box's class and its heading, else its first words. */
  const shown = () => {
    const page = container.querySelector('.workspace')!.firstElementChild as HTMLElement
    return [page.className, (page.querySelector('h1, h2') ?? page.querySelector('p'))?.textContent]
  }
  /** Each page of the rail chosen in turn, and shown as said. */
  const visit = async (pages: [string, string, string][]) => {
    for (const [name, ...said] of pages) {
      await userEvent.click(rail(name))
      await vi.waitFor(() => expect([name, ...shown()]).toEqual([name, ...said]))
    }
  }
  await visit([
    ['Agents', 'paged ag-page', 'Agents'],
    ['Models', 'paged mp-page', 'Models'],
    ['Tools', 'memory-page tools-page', 'Tools'],
    ['Work', 'ready-page', 'Work'],
    ['Usage', 'memory-page usage-page', 'Usage'],
    // (0.1.10: its heading, the three ways and its tabs stand while its memory is read)
    ['Memory', 'memory-page', 'Memory'],
    ['Chats', 'conv-page', 'Chats'],
    ['Canvas', 'stage', 'First steps'],
  ])
  await userEvent.click(rail('Usage'))
  expect(await screen.findByText(/^The day could not be read/)).toBeInTheDocument()
  const plain = { ...chat, id: 'n', project_id: null }
  vi.stubGlobal('fetch', emptyPages({ '/api/conversations/n': { ...snapshot, conversation: plain } }))
  await act(() => useApp.getState().openConversation('n'))
  const noFolder = (page: string) => `This chat has no folder - give it one to use the ${page}.`
  await visit([
    ['Agents', 'paged ag-page', 'Agents'],
    ['Models', 'paged mp-page', 'Models'],
    ['Tools', 'memory-page tools-page', 'Tools'],
    ['Work', 'ready-page', 'Work'],
    ['Usage', 'memory-page usage-page', 'Usage'],
    ['Memory', 'memory-page', noFolder('Memory')],
    ['Chats', 'conv-page', 'Chats'],
    ['Canvas', 'stage', 'First steps'],
  ])
  // (Work's own; its To-do, a tab since 0.1.10, asks for one there.)
  await visit([['Work', 'ready-page', 'Work']])
  expect(screen.getByText('Open a chat of a project to see its agents’ work here.')).toBeVisible()
  await userEvent.click(screen.getByRole('tab', { name: 'To-do' }))
  expect(screen.getByRole('region', { name: 'To-do' })).toHaveTextContent(noFolder('To-do'))
  // (The day of a folder says it is read as soon as it is drawn: here there is none.)
  await visit([['Usage', 'memory-page usage-page', 'Usage']])
  expect(screen.queryByText(/^Reading the day…$|^The day could not be read/)).toBeNull()
})

test('no panel over a page (0.2.3): what was decided for you is the chat’s chip, and it opens the Work page', async () => {
  vi.stubGlobal(
    'fetch',
    emptyPages({
      '/api/conversations/c': { ...snapshot, runs: [run('r', 'completed')] },
      // (K1: the project's count, every chat's, not the open chat's)
      '/api/projects/p/board': { ...BOARD, decided: 1 },
    }),
  )
  render(<App />)
  const chip = await screen.findByRole('button', { name: '1 decided for you' })
  expect(chip.closest('.chat-top')).not.toBeNull()
  const bar = within(screen.getByRole('banner'))
  expect(bar.queryByRole('button', { name: /decided for you|waits? for you/ })).toBeNull()
  // (Work's To-do shown last: the ask opens its Agents' work all the same.)
  act(() => useApp.setState({ readyTab: 'todo' }))
  await userEvent.click(chip)
  expect(screen.getByRole('tab', { name: 'Agents’ work' })).toHaveAttribute('aria-selected', 'true')
  expect(document.getElementById('ready-panel')).toBeNull()
})

test('the other chats’ cards are read while Work or Chats is shown, not as the app opens; the rail counts them all along', async () => {
  const row = { conversation_id: 'x', title: 'Pay', merges_pending: 1, turn: null, project_id: 'p', agents: [] }
  const pages = emptyPages({
    '/api/board': { ...BOARD, conversations: [row] },
    '/api/conversations/x': { ...snapshot, conversation: { ...conversation, id: 'x' } },
  })
  const read = vi.fn(async (url: string) => pages(url))
  vi.stubGlobal('fetch', read)
  render(<App />)
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await vi.waitFor(() => expect(rail('Work')).toHaveAccessibleDescription('1 waiting'))
  const asked = (part: string) => read.mock.calls.filter(([url]) => url.includes(part)).length
  expect(asked('/conversations/x')).toBe(0)
  expect(asked('/projects/p/work')).toBe(0)
  await userEvent.click(rail('Work'))
  await vi.waitFor(() => expect(asked('/conversations/x?turns=1')).toBe(1))
  expect(asked('/projects/p/work')).toBeGreaterThan(0)
})

/** A command Full auto's judge refused in chat c, as the chat has it and as the project's decision log says it. */
function refusedByTheJudge() {
  const judged = { kind: 'risk' as const, verdict: 'refuse' as const, quote: '', source: '' as const }
  const refused = command('k', 'r', {
    status: 'refused',
    judged: { ...judged, why: 'It sends .env away.', model: 'Fast · quick', seen: false },
  })
  const row = {
    id: 'command:k',
    // (a month old: older than any period but Not seen)
    at: new Date(Date.now() - 30 * 24 * 3600 * 1000).toISOString(),
    kind: 'command',
    who: 'judge',
    what: "KOLONİ's judge did not run a command; the agent went on",
    quote: 'python gen.py',
    answer: null,
    options: null,
    why: 'It sends .env away.',
    conversation_id: 'c',
    chat: 'Chat',
    link: { kind: 'command', id: 'k' },
    undo: 'none',
    undo_reason: 'it did not run',
    seen: false,
  }
  return { refused, log: { rows: [row], judge_fine: 2, more: false } }
}

test("a command Full auto's judge refused is counted: the chat says it beside its tabs, and the Work page has its OK", async () => {
  const { refused, log } = refusedByTheJudge()
  let seen = false
  const pages = emptyPages({
    '/api/conversations/c': { ...snapshot, runs: [run('r', 'completed')], commands: [refused] },
    '/api/projects/p/decisions': log,
    '/api/commands/k/seen': { ...refused, judged: { ...refused.judged, seen: true } },
    // (K1: the chat and the page say the project's one count)
    get '/api/projects/p/board'() {
      return { ...BOARD, decided: seen ? 0 : 1 }
    },
  })
  const read = vi.fn(async (url: string, _init?: RequestInit) => {
    if (url === '/api/commands/k/seen') seen = true
    return pages(url)
  })
  vi.stubGlobal('fetch', read)
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: '1 decided for you' }))
  const decided = await screen.findByRole('region', { name: 'Decided for you 1 new' })
  await vi.waitFor(() => expect(decided).toHaveFocus())
  // (what the chat counted waits for your OK, whatever its age)
  const unseen = (read.mock.calls as unknown as [string][]).map(([url]) => url)
  expect(unseen).toContain('/api/projects/p/decisions?unseen=true')
  expect(within(decided).getByText("KOLONİ's judge")).toBeInTheDocument()
  await userEvent.click(within(within(decided).getByRole('listitem')).getAllByRole('button')[0])
  expect(within(decided).getByText('It sends .env away.').tagName).toBe('Q')
  expect(decided).toHaveTextContent('The judge let 2 commands run.')
  await userEvent.click(within(decided).getByRole('button', { name: 'OK' }))
  const calls = read.mock.calls as unknown as [string, RequestInit | undefined][]
  const asked = calls.map(([url, init]) => `${init?.method ?? 'GET'} ${url}`)
  expect(asked).toContain('POST /api/commands/k/seen')
  // (the project's board is read again after the OK - the chat's line has nothing more to say)
  await userEvent.click(
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Canvas' }),
  )
  await vi.waitFor(() => expect(screen.queryByRole('button', { name: /decided for you/ })).toBeNull())
})

test("Usage's Today says the day's decisions in one line; Open in Work brings its Decided for you in view, once", async () => {
  const { refused, log } = refusedByTheJudge()
  const pages = emptyPages({
    '/api/conversations/c': { ...snapshot, runs: [run('r', 'completed')], commands: [refused] },
    '/api/projects/p/decisions': log,
    '/api/projects/p/board': { ...BOARD, decided: 1 },
  })
  const day = { turns: 0, agents: [], changed_files: [], waiting: 0, failed: 0, conversations: [] }
  const read = vi.fn(async (url: string) =>
    url.startsWith('/api/projects/p/day') ? new Response(JSON.stringify(day), { status: 200 }) : pages(url),
  )
  vi.stubGlobal('fetch', read)
  render(<App />)
  await screen.findByRole('button', { name: '1 decided for you' })
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await userEvent.click(rail('Usage'))
  expect(await screen.findByText("1 decision was made for you today, 1 of them you haven't seen.")).toBeInTheDocument()
  // (Usage keeps no list of them any more)
  expect(screen.queryByRole('region', { name: /Decisions|Decided for you/ })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Open in Work' }))
  const decided = await screen.findByRole('region', { name: /^Decided for you/ })
  await vi.waitFor(() => expect(decided).toHaveFocus())
  // The ask was taken: Work opened later, from the rail, is as any.
  await userEvent.click(rail('Canvas'))
  await userEvent.click(rail('Work'))
  const again = await screen.findByRole('region', { name: /^Decided for you/ })
  await within(again).findByText("KOLONİ's judge")
  expect(again).not.toHaveFocus()
})

/** A night of project p that ended and is not seen yet. */
test('Work opens on the tab shown last, its arrows go between its two', async () => {
  render(<App />)
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await screen.findByRole('tab', { name: 'demo' })
  act(() => useApp.setState({ readyTab: 'todo' }))
  await userEvent.click(rail('Work'))
  const tab = (name: RegExp) => screen.getByRole('tab', { name })
  expect(tab(/^To-do/)).toHaveAttribute('aria-selected', 'true')
  tab(/^To-do/).focus()
  await userEvent.keyboard('{ArrowLeft}')
  expect(tab(/^Agents’ work/)).toHaveFocus()
  expect(tab(/^Agents’ work/)).toHaveAttribute('aria-selected', 'true')
  await userEvent.keyboard('{End}')
  expect(tab(/^To-do/)).toHaveFocus()
  await userEvent.keyboard('{Home}')
  expect(tab(/^Agents’ work/)).toHaveAttribute('aria-selected', 'true')
})

test("an agent's window and a discussion's open over the canvas only with a chat; selecting a node opens the inspector", async () => {
  render(<App />)
  await vi.waitFor(() => expect(useApp.getState().conv?.conversation.id).toBe('c'))
  const lead = agent('r', 'running', { name: 'Lead' })
  const talk: Discussion = {
    id: 'd',
    run_id: 'r',
    agent_id: 'r',
    tool_call_id: '9',
    topic: 'Which way?',
    max_rounds: 3,
    round: 1,
    status: 'running',
    outcome: null,
    created_at: '2026-10-05T10:00:00Z',
    ended_at: null,
    members: [{ agent_id: 'r', status: 'in', opened_here: false }],
  }
  act(() =>
    useApp.setState(s => ({
      conv: { ...s.conv!, runs: [run('r')], agents: [lead], discussions: [talk] },
      agentWindowId: 'r',
    })),
  )
  expect(await screen.findByRole('region', { name: 'Agent window' })).toBeInTheDocument()
  act(() => useApp.setState({ agentWindowId: null, discussionWindowId: 'd' }))
  expect(screen.queryByRole('region', { name: 'Agent window' })).toBeNull()
  expect(await screen.findByRole('region', { name: 'Discussion' })).toBeInTheDocument()
  act(() => useApp.getState().select('agent:r'))
  expect(await screen.findByRole('complementary', { name: 'Inspector' })).toBeInTheDocument()
  act(() => useApp.setState({ conv: null, agentWindowId: 'r' }))
  expect(screen.queryByRole('region', { name: 'Agent window' })).toBeNull()
  expect(screen.queryByRole('region', { name: 'Discussion' })).toBeNull()
  expect(screen.queryByRole('complementary', { name: 'Inspector' })).toBeNull()
})

test('To-do is a tab of Work (0.1.10): no rail button of its own; a chat’s Open it in To-do lands there, at its task', async () => {
  const stuck = {
    id: 't1',
    title: 'Fix the login',
    detail: null,
    criteria: null,
    priority: 'normal',
    status: 'blocked',
    position: 0,
    conversation_id: null,
    created_by: 'user',
    pending: null,
    assessment: null,
    not_in: false,
    after: [],
    waiting: false,
    kind: 'task',
    created_at: '2026-10-05T10:00:00Z',
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url, { '/api/projects/p/backlog': [stuck] })),
  )
  render(<App />)
  const rail = (name: string) =>
    within(screen.getByRole('navigation', { name: 'Main' })).queryByRole('button', { name })
  await screen.findByRole('tab', { name: 'demo' })
  expect(rail('To-do')).toBeNull()
  act(() => void window.dispatchEvent(new CustomEvent(OPEN_TODO, { detail: 't1' })))
  const panel = await screen.findByRole('complementary', { name: 'Fix the login' })
  expect(rail('Work')).toHaveAttribute('aria-pressed', 'true')
  // (Its tab says its open tasks: the one stuck.)
  expect(screen.getByRole('tab', { name: 'To-do · 1' })).toHaveAttribute('aria-selected', 'true')
  await vi.waitFor(() => expect(panel).toHaveFocus())
  // Its row says how it stands, in a word beside its cell.
  expect(screen.getByRole('listitem', { name: 'Fix the login' })).toHaveTextContent('Fix the login blocked')
})

test('To-do asked at a task opens there once: Work opened again from the rail is on its To-do, as any', async () => {
  const task = {
    id: 't1',
    title: 'Fix the login',
    detail: null,
    criteria: null,
    priority: 'normal',
    status: 'todo',
    position: 0,
    conversation_id: null,
    created_by: 'user',
    pending: null,
    assessment: null,
    not_in: false,
    after: [],
    waiting: false,
    kind: 'task',
    created_at: '2026-10-05T10:00:00Z',
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url, { '/api/projects/p/backlog': [task] })),
  )
  render(<App />)
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await screen.findByRole('tab', { name: 'demo' })
  act(() => void window.dispatchEvent(new CustomEvent(OPEN_TODO, { detail: 't1' })))
  expect(await screen.findByRole('complementary', { name: 'Fix the login' })).toBeInTheDocument()
  await userEvent.click(rail('Usage'))
  await userEvent.click(rail('Work'))
  await screen.findByRole('button', { name: 'Without a story: 0 of 1 done' })
  expect(screen.queryByRole('complementary', { name: 'Fix the login' })).toBeNull()

  // Work on it in a chat: a new chat like any other, the words in its box as pasted ones - and nothing sent.
  const posted: [string, unknown][] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST') posted.push([url, JSON.parse(String(init.body ?? '{}'))])
      if (init?.method === 'POST' && url === '/api/conversations')
        return new Response(JSON.stringify({ ...conversation, id: 'c' }), { status: 201 })
      return answer(url, { '/api/projects/p/backlog': [task] })
    }),
  )
  await userEvent.click(within(screen.getByRole('listitem', { name: 'Fix the login' })).getByRole('button'))
  await userEvent.click(screen.getByRole('button', { name: 'Work on it in a chat' }))
  const words = 'Work on the To-do task: Fix the login'
  await vi.waitFor(() => expect(useApp.getState().drafts.c).toBe(words))
  expect(useApp.getState().pastes.c).toEqual([[0, words.length]])
  expect(posted).toContainEqual(['/api/conversations', { project_id: 'p' }])
  expect(posted.some(([url]) => url.endsWith('/messages'))).toBe(false)
})

test('To-do’s Plan it in a chat starts its chat at Full auto, the lowest level, whatever Settings say, as a chat KOLONİ opens itself does - its ask is KOLONİ’s words', async () => {
  const posted: [string, unknown][] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === 'POST') posted.push([url, JSON.parse(String(init.body ?? '{}'))])
      if (init?.method === 'POST' && url === '/api/conversations')
        return new Response(JSON.stringify({ ...conversation, id: 'c' }), { status: 201 })
      return answer(url, { '/api/settings': { ...appSettings, new_chat_mode: 'full_auto' } })
    }),
  )
  render(<App />)
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await screen.findByRole('tab', { name: 'demo' })
  act(() => useApp.setState({ readyTab: 'todo' }))
  await userEvent.click(rail('Work'))
  await userEvent.click(await screen.findByRole('button', { name: 'A rough note' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Your rough note' }), 'reports as PDF')
  await userEvent.click(screen.getByRole('button', { name: 'Plan it in a chat' }))
  await vi.waitFor(() => expect(posted.some(([url]) => url === '/api/conversations/c/messages')).toBe(true))
  expect(posted).toContainEqual(['/api/conversations', { project_id: 'p', permission_mode: 'full_auto' }])
})
