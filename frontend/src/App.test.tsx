import { act, cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from './App'
import { OPEN_TODO } from './chat/TodoCards'
import { OPEN_CANVAS } from './git/scm'
import { greeting } from './ready/nightText'
import { resetStoreForTests, useApp } from './state/store'
import type { Discussion } from './api/types'
import { agent, appSettings, command, conversation, question, run } from './test-fixtures'

const project = {
  id: 'p',
  name: 'demo',
  root_path: 'C:/demo',
  created_at: 't',
  exec_location: 'host',
  docker_image: null,
  docker_network: false,
  search_url: null,
  search_order: 'builtin',
  search_agy: false,
  notify_desktop: false,
  turn_token_limit: null,
  max_agents: null,
  monthly_budget: null,
  git_commit: false,
  auto_notes: false,
  day_note_at: null,
  also_in: [],
  read_in: [],
  hide_secrets: true,
  lead_work: 'delegates',
  pass_env: null,
  held_env: [],
  koloni: { settings_kept: false, rules_kept: false, rules: null, broken: [], asks: {} },
}
const health = {
  desktop_available: true,
  docker_available: true,
  docker_error: null,
  error: null,
  model_base_url: 'http://x/v1',
  model_id: null,
  model_reachable: true,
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
/** What the server answers: the project, the model, one chat in the project (opened at the start) - or what `over` says of a path. */
const BOARD = { limit: null, running: 0, conversations: [], conflicts: [], backlog_waiting: 0 }
const answer = (url: string, over: Record<string, unknown> = {}) => {
  const said: Record<string, unknown> = {
    '/api/projects': [project],
    '/api/settings': appSettings,
    '/api/health': health,
    '/api/conversations': [chat],
    '/api/conversations/c': snapshot,
    '/api/projects/p/board': { limit: null, running: 0, conversations: [], conflicts: [] },
    '/api/projects/p/others-instructions': { paths: [], more: 0, partial: false },
    '/api/projects/p/decisions': { rows: [], judge_fine: 0, more: false },
    '/api/board': { backlog_waiting: 0, limit: null, running: 0, conversations: [], conflicts: [] },
    '/api/hold': {
      held: false,
      since: null,
      running: 0,
      backlogs: [],
      nights: [],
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
  vi.unstubAllGlobals()
})

test('the top bar says where commands run only where that is Docker, and has no Source Control button: its strip stands at the workspace’s right edge while the project is a git repository (0.1.11)', async () => {
  render(<App />)
  await screen.findByRole('button', { name: 'Folder: demo' })
  await vi.waitFor(() => expect(useApp.getState().health).not.toBeNull())
  // (commands on this machine: not said any more; a folder that is no repository: no git button, no strip)
  expect(screen.queryByText('this machine')).toBeNull()
  expect(screen.queryByRole('navigation', { name: 'Side bars' })).toBeNull()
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
      answer(url, { '/api/projects': [{ ...project, exec_location: 'docker' }], '/api/projects/p/git': git }),
    ),
  )
  resetStoreForTests()
  render(<App />)
  const bar = within(await screen.findByRole('banner'))
  expect(await bar.findByText('docker')).toHaveClass('tag')
  expect(await bar.findByRole('button', { name: '⑂ main · 2 changed' })).toBeInTheDocument()
  expect(bar.queryByRole('button', { name: /Source Control/ })).toBeNull()
  const strip = screen.getByRole('navigation', { name: 'Side bars' })
  expect(strip.parentElement).toHaveClass('workspace')
  expect(strip.parentElement?.lastElementChild).toBe(strip)
  expect(within(strip).getByRole('button', { name: 'Source Control, 2 changed' })).toHaveAttribute(
    'aria-pressed',
    'false',
  )
})

test('⚙ Settings on the rail opens Settings as a page over the canvas and closes it; a page chosen on the rail closes it too (tek-ev)', async () => {
  render(<App />)
  // The top bar has no gear and no Backup now.
  expect(await screen.findByRole('button', { name: 'Folder: demo' })).toBeInTheDocument()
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
  expect(screen.getByRole('form', { name: 'How agents work' })).toBeVisible()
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

test('what Source Control opens on the canvas brings the Canvas page: from another page, and from under Settings (0.1.11)', async () => {
  render(<App />)
  expect(await screen.findByRole('button', { name: 'Folder: demo' })).toBeInTheDocument()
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

test('with no folder and no chat KOLONİ opens on the canvas, not on a setup page: the folder button says "No folder", there is no gear, and To-do asks for a folder', async () => {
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
    'Ask anything - pick a folder with the folder button to work on files',
  )
  expect(screen.getByRole('button', { name: 'Folder: No folder' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /^Project settings for/ })).toBeNull()
  // Nothing is made at the start: the first message makes a plain chat.
  expect(vi.mocked(fetch).mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  // (To-do is Work's second tab, 0.1.10.)
  await userEvent.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Work' }))
  await userEvent.click(screen.getByRole('tab', { name: 'To-do' }))
  const none = screen.getByText('This chat has no folder - pick one with the folder button to use the To-do.')
  // ...with the way to one beside it: the folder button's own panel.
  expect(screen.queryByRole('button', { name: 'Open a folder…' })).toBeNull()
  await userEvent.click(within(none.parentElement!).getByRole('button', { name: 'Choose a folder' }))
  expect(screen.getByRole('button', { name: 'Open a folder…' })).toBeInTheDocument()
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
    provider_id: 'p-local',
    provider_name: 'Local',
    error: 'connection refused',
  }
  // (A new chat's Orchestrator would run on the default: it is in use.)
  const inUse = {
    '/api/providers': [{ id: 'p-local', name: 'Local', kind: 'openai_compat', default_model: 'qwen', models: [] }],
    '/api/roles': [{ name: 'Lead', builtin: true, enabled: true, teams: [] }],
    '/api/roles/models': [{ role: 'Lead', provider_name: 'Local', asks_how_hard: null }],
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url, { '/api/health': down, '/api/conversations': [archived], ...inUse })),
  )
  render(<App />)
  // (First steps say it, with what to do: the top bar leaves it to them - and says it once they are hidden.)
  expect(
    await screen.findByText("Local isn't answering - add another provider, or start its model server."),
  ).toBeInTheDocument()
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
    await screen.findByRole('button', { name: 'Folder: demo' })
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
      await screen.findByRole('button', { name: 'Folder: demo' })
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

test('in a plain chat what waits in another folder’s chat is counted on the rail and said in a toast', async () => {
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
        changes_to_approve: 0,
        questions: 0,
      },
    ],
  })
  // (Ready for you counts each chat's cards, read whole: one question in each.)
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
  expect(await screen.findByText('2 waiting')).toBeInTheDocument()
})

test('Settings in a plain chat is the same one list as a folder’s chat has (0.1.11), and neither has a line of the Project page under it', async () => {
  const plain = { ...chat, id: 'n', project_id: null }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => answer(url, { '/api/conversations/n': { ...snapshot, conversation: plain } })),
  )
  render(<App />)
  await screen.findByRole('button', { name: 'Folder: demo' })
  await userEvent.click(
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Settings' }),
  )
  const nav = () => within(screen.getByRole('navigation', { name: 'Settings sections' }))
  const sections = () =>
    nav()
      .getAllByRole('button')
      .filter(b => b.classList.contains('conv-row'))
      .map(b => b.textContent)
  // (Only the sections: the Project page's ways are the folder button's panel, Chats' folder heading and Ctrl+K.)
  const none = () => {
    expect(nav().getAllByRole('button')).toHaveLength(sections().length)
    expect(screen.queryByText(/has its own page/)).toBeNull()
  }
  none()
  const folders = sections()
  await act(() => useApp.getState().openConversation('n'))
  expect(sections()).toEqual(folders)
  expect(nav().queryByRole('button', { name: 'This chat' })).toBeNull()
  none()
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
  await screen.findByRole('button', { name: 'Folder: demo' })
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await userEvent.click(rail('Chats'))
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
  await userEvent.keyboard('{Escape}')
  // A chat's own row (0.1.11): its Project page through that chat - not the folder's last one.
  await userEvent.click(screen.getByRole('button', { name: 'Project page of other, from Older work' }))
  expect(await screen.findByRole('dialog', { name: 'Project · other' })).toBeVisible()
  expect(useApp.getState().conv?.conversation.id).toBe('e')
  expect(screen.getByRole('heading', { name: 'Chats', level: 2 })).toBeInTheDocument()
})

test('0.1.11: ⚙ beside the folder button opens the open chat’s Project page in a window over the chat; Esc closes it, the focus back on ⚙', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) =>
      url.split('?')[0].endsWith('/map')
        ? new Response('{"detail": "no map"}', { status: 404 })
        : // (all the page reads, so that nothing is a change not saved when it opens)
          answer(url, { '/api/projects': [{ ...project, continue_steps: 25 }] }),
    ),
  )
  render(<App />)
  await screen.findByRole('button', { name: 'Folder: demo' })
  const gear = screen.getByRole('button', { name: 'Project page' })
  await userEvent.click(gear)
  const window = await screen.findByRole('dialog', { name: 'Project · demo' })
  expect(window).toHaveAttribute('aria-modal', 'true')
  // (the chat stays as it is behind it)
  expect(screen.getByLabelText('Message')).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  expect(gear).toHaveFocus()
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
  await screen.findByRole('button', { name: 'Folder: demo' })
  await userEvent.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Chats' }))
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

test('while the default does not answer, First steps offers another provider for new chats without asking anything of it; its button makes it the default, and the step is done once that one answers', async () => {
  const down = {
    ...health,
    model_reachable: false,
    provider_id: 'p-local',
    provider_name: 'Local',
    error: 'connection refused',
  }
  const local = { id: 'p-local', name: 'Local', kind: 'openai_compat', default_model: 'qwen', models: [] }
  const cli = { ...local, id: 'p-cli', name: 'Claude Code', kind: 'claude_cli' }
  // (The server's side of the press: the list turned round, and the default's reading the other one's.)
  let pressed = false
  const fetched = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method === 'POST' && url.endsWith('/default')) pressed = true
    const now = pressed
      ? {
          '/api/health': { ...health, provider_id: 'p-cli', provider_name: 'Claude Code' },
          '/api/providers': [cli, local],
        }
      : { '/api/health': down, '/api/providers': [local, cli] }
    return answer(url, {
      '/api/projects': [],
      '/api/conversations': [],
      '/api/providers/p-cli/limits': { unknown: true },
      ...now,
    })
  })
  vi.stubGlobal('fetch', fetched)
  // (A test above hid the steps: the store of the page is one for the file.)
  localStorage.removeItem('koloni-first-steps')
  render(<App />)
  const steps = await screen.findByRole('region', { name: 'First steps' })
  const use = await within(steps).findByRole('button', { name: 'Use Claude Code for new chats' })
  expect(use.closest('li')).toHaveTextContent(
    "Local isn't answering, and new chats run on it. Claude Code is set up too.",
  )
  // (Not done by the offer: nothing is known to answer yet.)
  expect(use.closest('li')).toHaveAttribute('aria-current', 'step')
  // No provider is asked whether it answers but the one the chat runs on: such a reading may send its model a request.
  const asked = () => fetched.mock.calls.map(([url, init]) => `${init?.method ?? 'GET'} ${url}`)
  expect(asked().filter(call => call.includes('provider_id='))).toEqual([])
  expect(asked().some(call => call.startsWith('POST'))).toBe(false)
  await userEvent.click(use)
  expect(asked()).toContain('POST /api/providers/p-cli/default')
  // The new default answers: the step is done, its note and offer are gone, and the focus is on the page, not nowhere.
  expect(await within(steps).findByText('A provider is set up.')).toBeInTheDocument()
  expect(within(steps).queryByText(/isn't answering/)).toBeNull()
  expect(
    within(steps)
      .getAllByRole('button')
      .map(button => button.textContent),
  ).toEqual(['Choose a folder', 'Hide the first steps'])
  await vi.waitFor(() => expect(document.activeElement).toHaveClass('main'))
  expect(asked().filter(call => call.includes('provider_id='))).toEqual([])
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
  await screen.findByRole('button', { name: 'Folder: demo' })
  fetched.mockClear()
  await userEvent.click(
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Memory' }),
  )
  await vi.waitFor(() =>
    expect(fetched.mock.calls.map(([url]) => String(url).split('?')[0])).toContain('/api/projects/p/knowledge'),
  )
})
test('the budget’s pill opens Usage on All projects, where KOLONİ’s budget is; the rail’s Usage on This project (0.1.11)', async () => {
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
  await userEvent.click(await screen.findByRole('button', { name: 'Budget 84%' }))
  expect(shownOf()).toHaveTextContent('All projects')
  expect(screen.getByRole('region', { name: 'This month’s budget (all of KOLONİ)' })).toBeInTheDocument()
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
  await screen.findByRole('button', { name: 'Folder: demo' })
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
    ['Agents', 'paged', 'Agents'],
    ['Models', 'paged', 'Models'],
    ['Tools', 'memory-page tools-page', 'Tools'],
    ['Work', 'ready-page', 'Work'],
    ['Usage', 'memory-page', 'Usage'],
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
  const noFolder = (page: string) => `This chat has no folder - pick one with the folder button to use the ${page}.`
  await visit([
    ['Agents', 'paged', 'Agents'],
    ['Models', 'paged', 'Models'],
    ['Tools', 'memory-page tools-page', 'Tools'],
    ['Work', 'ready-page', 'Work'],
    ['Usage', 'memory-page', 'Usage'],
    ['Memory', 'memory-page', noFolder('Memory')],
    ['Chats', 'conv-page', 'Chats'],
    ['Canvas', 'stage', 'First steps'],
  ])
  // (Work's Ready for you; its To-do, a tab since 0.1.10, asks for one there.)
  await visit([['Work', 'ready-page', 'Work']])
  expect(screen.getByRole('heading', { name: `Ready for you ${greeting()}` })).toBeVisible()
  await userEvent.click(screen.getByRole('tab', { name: 'To-do' }))
  expect(screen.getByRole('region', { name: 'To-do' })).toHaveTextContent(noFolder('To-do'))
  // (The day of a folder says it is read as soon as it is drawn: here there is none.)
  await visit([['Usage', 'memory-page', 'Usage']])
  expect(screen.queryByText(/^Reading the day…$|^The day could not be read/)).toBeNull()
})

test('the top bar has no Ready pill (0.1.11): what the Lead decided for you is the chat’s line; Ready for you’s panel still opens over a page, but not on the Work page', async () => {
  const decided = question('q', 'r', {
    status: 'answered',
    answer: 'yes',
    lead_why: 'as your rules say',
    answered_at: 't',
  })
  vi.stubGlobal(
    'fetch',
    emptyPages({
      '/api/conversations/c': { ...snapshot, runs: [run('r', 'completed')], questions: [decided] },
      // (K1: the project's count - Not seen's, every chat's - not the open chat's)
      '/api/projects/p/board': { ...BOARD, decided: 1 },
    }),
  )
  render(<App />)
  // What was decided for you is said in the chat, beside its tabs, with the way to Ready for you - not in the top bar.
  const chip = await screen.findByRole('button', { name: '1 decided for you' })
  expect(chip).toHaveAccessibleDescription('1 thing was decided for you in this project. Open in Ready for you')
  expect(chip.closest('.chat-top')).not.toBeNull()
  const bar = within(screen.getByRole('banner'))
  expect(bar.queryByRole('button', { name: /decided for you|waits? for you/ })).toBeNull()
  expect(bar.queryByText(/^\d+ (decided|waits?)$/)).toBeNull()
  expect(document.querySelector('.ready-pill')).toBeNull()
  // The panel, as the chat's own openers show it (Open Ready for you, a card's details →): over the page.
  expect(document.getElementById('ready-panel')).toBeNull()
  act(() => useApp.getState().showReady(true))
  expect(document.getElementById('ready-panel')).not.toBeNull()
  // (It was k-vekil-karar's, through the pill: nothing of this chat waits - its list is empty, and what was decided
  // is one line with the way to its page, not a box of the panel's own.)
  const panel = within(screen.getByRole('complementary', { name: /^Ready for you/ }))
  expect(panel.getByRole('heading', { name: 'This chat · 0' })).toBeInTheDocument()
  expect(panel.queryByRole('region', { name: /Decided for you/ })).toBeNull()
  expect(panel.queryByRole('region', { name: 'Needs your answer' })).toBeNull()
  expect(panel.getByText('1 thing was decided for you in this project.')).toBeInTheDocument()
  expect(panel.getByRole('button', { name: 'Open in Ready for you' })).toBeInTheDocument()
  act(() => useApp.getState().showReady(false))
  expect(document.getElementById('ready-panel')).toBeNull()
  // On the Work page the list itself is there: no panel over it.
  act(() => useApp.getState().showReady(true))
  await userEvent.click(within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Work' }))
  expect(useApp.getState().readyPanel.open).toBe(true)
  expect(document.getElementById('ready-panel')).toBeNull()
  expect(screen.getByRole('tab', { name: /^Ready for you/ })).toHaveAttribute('aria-selected', 'true')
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

test("a command Full auto's judge refused is counted: the chat says it in one line - Ready for you's panel too - and Ready for you has its OK", async () => {
  const { refused, log } = refusedByTheJudge()
  let seen = false
  const pages = emptyPages({
    '/api/conversations/c': { ...snapshot, runs: [run('r', 'completed')], commands: [refused] },
    '/api/projects/p/decisions': log,
    '/api/commands/k/seen': { ...refused, judged: { ...refused.judged, seen: true } },
    // (K1: the chat's line and Not seen say the project's one count)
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
  expect(await screen.findByRole('button', { name: '1 decided for you' })).toBeInTheDocument()
  act(() => useApp.getState().showReady(true))
  const panel = document.getElementById('ready-panel')!
  expect(within(panel).getByText('1 thing was decided for you in this project.')).toBeInTheDocument()
  await userEvent.click(within(panel).getByRole('button', { name: 'Open in Ready for you' }))
  const decided = await screen.findByRole('region', { name: /^Decided for you 1, 1 not seen/ })
  await vi.waitFor(() => expect(decided).toHaveFocus())
  // (at Not seen: the chat counted one that waits for your OK, whatever its age)
  expect(within(decided).getByRole('button', { name: 'Not seen' })).toHaveAttribute('aria-pressed', 'true')
  const unseen = (read.mock.calls as unknown as [string][]).map(([url]) => url)
  expect(unseen).toContain('/api/projects/p/decisions?unseen=true')
  expect(within(decided).getByText("KOLONİ's judge")).toHaveClass('who-judge')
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

test("Usage's Today says the day's decisions in one line; Open in Ready for you brings its Decided for you in view, once", async () => {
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
  // (Work's To-do shown last: the ask opens its Ready for you tab all the same.)
  act(() => useApp.setState({ readyTab: 'todo' }))
  await userEvent.click(screen.getByRole('button', { name: 'Open in Ready for you' }))
  const decided = await screen.findByRole('region', { name: /^Decided for you/ })
  await vi.waitFor(() => expect(decided).toHaveFocus())
  // The ask was taken: Ready for you opened later, from the rail, is as any.
  await userEvent.click(rail('Canvas'))
  await userEvent.click(rail('Work'))
  const again = await screen.findByRole('region', { name: /^Decided for you/ })
  await within(again).findByText("KOLONİ's judge")
  expect(again).not.toHaveFocus()
})

/** A night of project p that ended and is not seen yet. */
const endedNight = {
  id: 'a1',
  project_id: 'p',
  conversation_id: 'c',
  run_id: 'r',
  status: 'ended',
  jobs: [],
  kept_out: [],
  until: null,
  money: null,
  started_at: new Date(Date.now() - 6 * 3600 * 1000).toISOString(),
  ended_at: new Date(Date.now() - 3600 * 1000).toISOString(),
  why: null,
  seen_at: null,
  tried: [],
  slipped: [],
  spent: null,
  currency: 'USD',
  job_minutes: null,
  at_least: false,
  counts: {},
  proposed: [],
  decided: [],
}

test('after a night while you were away KOLONİ opens on Ready for you, where its strip is, and marks it seen', async () => {
  const read = vi.fn(async (url: string) =>
    url === '/api/projects/p/away' ? new Response(JSON.stringify(endedNight), { status: 200 }) : answer(url),
  )
  vi.stubGlobal('fetch', read)
  render(<App />)
  expect(await screen.findByRole('heading', { name: /^Ready for you/ })).toBeInTheDocument()
  expect(screen.getByRole('region', { name: /^Last night/ })).toBeInTheDocument()
  await vi.waitFor(() => expect(read.mock.calls.some(([url]) => url === '/api/away/a1/seen')).toBe(true))
})

test('a page you opened before the night was read is never taken from you: the morning leaves it (M1)', async () => {
  let release = () => {}
  const held = new Promise<void>(go => (release = go))
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url !== '/api/projects/p/away') return answer(url)
      await held
      return new Response(JSON.stringify(endedNight), { status: 200 })
    }),
  )
  render(<App />)
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await screen.findByRole('button', { name: 'Folder: demo' })
  await userEvent.click(rail('Agents'))
  release()
  await vi.waitFor(() => expect(useApp.getState().away?.id).toBe('a1'))
  await act(async () => {})
  expect(rail('Agents')).toHaveAttribute('aria-pressed', 'true')
  expect(screen.queryByRole('heading', { name: /^Ready for you/ })).toBeNull()
})

test('Work opens on the tab shown last, its arrows go between its two; the night is seen only once Ready for you is shown', async () => {
  let release = () => {}
  const held = new Promise<void>(go => (release = go))
  const read = vi.fn(async (url: string) => {
    if (url !== '/api/projects/p/away') return answer(url)
    await held
    return new Response(JSON.stringify(endedNight), { status: 200 })
  })
  vi.stubGlobal('fetch', read)
  render(<App />)
  const rail = (name: string) => within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name })
  await screen.findByRole('button', { name: 'Folder: demo' })
  // (Another page first: the morning leaves it, M1.)
  await userEvent.click(rail('Agents'))
  release()
  await vi.waitFor(() => expect(useApp.getState().away?.id).toBe('a1'))
  act(() => useApp.setState({ readyTab: 'todo' }))
  await userEvent.click(rail('Work'))
  const tab = (name: RegExp) => screen.getByRole('tab', { name })
  expect(tab(/^To-do/)).toHaveAttribute('aria-selected', 'true')
  expect(screen.queryByRole('region', { name: /^Last night/ })).toBeNull()
  const seen = () => read.mock.calls.some(([url]) => url === '/api/away/a1/seen')
  await act(async () => {})
  expect(seen()).toBe(false)
  tab(/^To-do/).focus()
  await userEvent.keyboard('{ArrowLeft}')
  expect(tab(/^Ready for you/)).toHaveFocus()
  expect(tab(/^Ready for you/)).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByRole('region', { name: /^Last night/ })).toBeVisible()
  await vi.waitFor(() => expect(seen()).toBe(true))
  await userEvent.keyboard('{End}')
  expect(tab(/^To-do/)).toHaveFocus()
  await userEvent.keyboard('{Home}')
  expect(tab(/^Ready for you/)).toHaveAttribute('aria-selected', 'true')
})

test('the morning is asked of the first answer about the night alone: a later one never moves you (M1)', async () => {
  // (the first read fails; the next, a minute later, finds the night ended - you may be typing by then)
  let failed = false
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url !== '/api/projects/p/away') return answer(url)
      if (!failed) {
        failed = true
        return new Response('{"detail":"down"}', { status: 500 })
      }
      return new Response(JSON.stringify(endedNight), { status: 200 })
    }),
  )
  render(<App />)
  await screen.findByRole('button', { name: 'Folder: demo' })
  await vi.waitFor(() => expect(failed).toBe(true))
  await act(async () => {
    await useApp.getState().loadAway()
  })
  expect(useApp.getState().away?.id).toBe('a1')
  expect(screen.queryByRole('heading', { name: /^Ready for you/ })).toBeNull()
  expect(screen.getByLabelText('Message')).toBeVisible()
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
    stuck: 'two tests fail',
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
  await screen.findByRole('button', { name: 'Folder: demo' })
  expect(rail('To-do')).toBeNull()
  act(() => void window.dispatchEvent(new CustomEvent(OPEN_TODO, { detail: 't1' })))
  const panel = await screen.findByRole('complementary', { name: 'Without a story' })
  expect(rail('Work')).toHaveAttribute('aria-pressed', 'true')
  // (Its tab says its open tasks: the one stuck.)
  expect(screen.getByRole('tab', { name: 'To-do · 1' })).toHaveAttribute('aria-selected', 'true')
  await vi.waitFor(() => expect(within(panel).getByRole('button', { name: 'Fix the login' })).toHaveFocus())
  // Its card says how it stands, in a word beside its cell.
  expect(screen.getByRole('button', { name: 'Without a story: 0 of 1 done' })).toHaveTextContent('Fix the login: stuck')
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
    stuck: null,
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
  await screen.findByRole('button', { name: 'Folder: demo' })
  act(() => void window.dispatchEvent(new CustomEvent(OPEN_TODO, { detail: 't1' })))
  expect(await screen.findByRole('complementary', { name: 'Without a story' })).toBeInTheDocument()
  await userEvent.click(rail('Usage'))
  await userEvent.click(rail('Work'))
  await screen.findByRole('button', { name: 'Without a story: 0 of 1 done' })
  expect(screen.queryByRole('complementary', { name: 'Without a story' })).toBeNull()
})

test('To-do’s Plan it in a chat starts its chat at Ask before changes whatever Settings say, as a chat KOLONİ opens itself does - its ask is KOLONİ’s words', async () => {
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
  await screen.findByRole('button', { name: 'Folder: demo' })
  act(() => useApp.setState({ readyTab: 'todo' }))
  await userEvent.click(rail('Work'))
  await userEvent.type(await screen.findByRole('textbox', { name: 'Your rough note' }), 'reports as PDF')
  await userEvent.click(screen.getByRole('button', { name: 'Plan it in a chat' }))
  await vi.waitFor(() => expect(posted.some(([url]) => url === '/api/conversations/c/messages')).toBe(true))
  expect(posted).toContainEqual(['/api/conversations', { project_id: 'p', permission_mode: 'ask' }])
})
