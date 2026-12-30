import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from '../App'
import { Palette } from './Palette'
import { resetStoreForTests } from '../state/store'
import { appSettings, conversation, projectMemory, run } from '../test-fixtures'

// Ctrl+K and the first steps, in the app as it is put together (slice 38f-1).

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
  model_base_url: 'http://127.0.0.1:8080/v1',
  model_id: 'qwen',
  model_reachable: true,
  state: 'ready',
  not_listed: false,
  provider_name: 'Local',
  tools_supported: true,
  api_hash: import.meta.env.VITE_API_HASH,
  shell: 'PowerShell 7',
  shell_note: null,
}
const role = (id: string, name: string) => ({
  id,
  name,
  description: '',
  instructions: `${name}'s instructions`,
  tools: ['read_file'],
  builtin: false,
  models: null,
  provider_id: null,
  model_id: null,
  tier: null,
  tier_min: null,
  tier_max: null,
  kind: 'build',
  enabled: true,
  pick_from: null,
  max_tokens: null,
  mcp: [],
  created_at: 't',
  updated_at: 't',
})
const listed = (id: string, title: string) => ({
  ...conversation,
  id,
  title,
  kept: false,
  created_at: '2026-10-17T10:00:00Z',
  updated_at: '2026-10-17T10:00:00Z',
})
const snapshot = (id: string, messages: unknown[] = []) => ({
  conversation: { ...conversation, id },
  messages,
  runs: messages.length ? [run('r', 'completed')] : [],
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
})
const said = {
  id: 'm',
  conversation_id: 'c1',
  run_id: 'r',
  role: 'user',
  content: 'hello',
  status: 'completed',
  created_at: 't',
}

let answers: Record<string, unknown>
let asked: string[]

beforeEach(() => {
  localStorage.clear()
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
  answers = {
    '/api/projects': [project],
    '/api/settings': appSettings,
    '/api/health': health,
    '/api/first-steps': { providers: [], only_seeded: false, make_in: '' },
    '/api/roles': [role('r1', 'Reviewer'), role('r2', 'Documenter')],
    '/api/conversations': [listed('c1', 'Fix the login'), listed('c2', 'Tidy the docs')],
    '/api/conversations/c1': snapshot('c1', [said]),
    '/api/conversations/c2': snapshot('c2'),
    '/api/projects/p/memory': projectMemory(),
    '/api/record': { rows: [] },
    '/api/roles/activity': { last: {}, running: {} },
    '/api/roles/r2/jobs': { jobs: [], days30: { jobs: 0, failed: 0, tokens: 0, unreported: 0 } },
    '/api/projects/p/board': { limit: null, running: 0, conversations: [], conflicts: [] },
    '/api/board': { backlog_waiting: 0, limit: null, running: 0, conversations: [], conflicts: [] },
    '/api/hold': {
      held: false,
      since: null,
      running: 0,
      stopped: [],
      stopping: 0,
    },
    '/api/tiers': { strongest: [], balanced: [], fast: [] },
    '/api/projects/p/others-instructions': { paths: [], more: 0, partial: false },
    // (the Project page's, 0.1.11)
    '/api/projects/p/map': { parts: [], git: true, partial: false, not_copied: [], big: false },
    '/api/projects/p/decisions': { rows: [], judge_fine: 0, more: false },
    '/api/projects/p/work': { at_work: [], watches: [], finished: [], more: false, landed: null },
  }
  asked = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      asked.push(url)
      const path = url.split('?')[0]
      if (init?.method === 'POST' && path === '/api/conversations')
        return new Response(JSON.stringify(listed('c3', 'New conversation')), { status: 200 })
      if (path === '/api/conversations/c3') return new Response(JSON.stringify(snapshot('c3')), { status: 200 })
      if (path === '/api/projects/p/memory/search')
        return new Response(JSON.stringify({ memory: [], turns: [] }), { status: 200 })
      return new Response(JSON.stringify(answers[path] ?? []), { status: 200 })
    }),
  )
  resetStoreForTests()
})
// (Unmounted first: React Flow's late effects still reach for the stubbed ResizeObserver.)
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const palette = () => screen.queryByRole('dialog', { name: 'Go to' })
/**
 * Keys pressed, or words pasted in one go (the box takes them as one change: these tests find by the words, not
 * as each is typed - the first test does that). Each looks first whether its test timed out: one that did
 * presses nothing more on the next test's page (under load a timed-out test's keys went on there, and the next
 * test found no palette).
 */
const live =
  (signal: AbortSignal) =>
  (text: string, how: 'keyboard' | 'paste' = 'keyboard') => {
    signal.throwIfAborted()
    return userEvent[how](text)
  }
const options = () =>
  within(palette()!)
    .getAllByRole('option')
    .map(option => option.textContent)

test('Ctrl+K opens it from inside the message box; it finds by name as it is typed; Esc closes it and the focus is back in the box', async () => {
  render(<App />)
  const box = await screen.findByLabelText('Message')
  await waitFor(() => expect(asked).toContain('/api/conversations/c1?turns=40'))
  await userEvent.click(box)
  await userEvent.keyboard('{Control>}k{/Control}')
  expect(palette()).toBeInTheDocument()
  const find = within(palette()!).getByRole('combobox', { name: 'Go to' })
  expect(find).toHaveFocus()
  // (nothing of it went into the message box)
  expect(box).toHaveValue('')
  await userEvent.type(find, 'doc') // (not 'do': the To-do page has it too)
  expect(options()).toEqual(['Tidy the docsConversation', 'DocumenterRole', 'Search in messages: “doc”Search'])
  // the first is the one Enter takes, and the arrows move it, round the ends
  const selected = () => within(palette()!).getByRole('option', { selected: true })
  expect(selected()).toHaveTextContent('Tidy the docs')
  expect(find).toHaveAttribute('aria-activedescendant', selected().id)
  await userEvent.keyboard('{ArrowUp}')
  expect(selected()).toHaveTextContent('Search in messages')
  await userEvent.keyboard('{ArrowDown}{ArrowDown}')
  expect(selected()).toHaveTextContent('Documenter')
  await userEvent.keyboard('{Escape}')
  expect(palette()).not.toBeInTheDocument()
  expect(box).toHaveFocus()
})

test('Enter goes there: a page, a role on its page, a conversation by its name', async () => {
  render(<App />)
  await screen.findByLabelText('Message')
  const pick = async (words: string) => {
    await userEvent.keyboard('{Control>}k{/Control}')
    await userEvent.type(within(palette()!).getByRole('combobox'), `${words}{Enter}`)
    expect(palette()).not.toBeInTheDocument()
  }
  // 0.1.10: Knowledge is the Memory page's sources
  await pick('knowledge')
  expect(await screen.findByRole('tab', { name: /^Sources/, selected: true })).toBeInTheDocument()
  // the Chats page by the rail's word for it
  await pick('chats')
  expect(await screen.findByRole('heading', { name: 'Chats' })).toBeInTheDocument()
  // To-do, a tab of Work (0.1.10): that page on that tab, its To-do heading taking the focus
  await pick('to-do')
  expect(await screen.findByRole('heading', { name: /^To-do/ })).toHaveFocus()
  expect(screen.getByRole('button', { name: 'Work' })).toHaveAttribute('aria-pressed', 'true')
  expect(screen.getByRole('tab', { name: /^To-do/ })).toHaveAttribute('aria-selected', 'true')
  // ...and Agents' work, its other tab
  await pick('agents’ work')
  expect(screen.getByRole('tab', { name: 'Agents’ work' })).toHaveAttribute('aria-selected', 'true')
  // a role: the Agents page, open on it rather than on the first
  await pick('documenter')
  await userEvent.click(await screen.findByRole('tab', { name: 'Instructions' }))
  expect(screen.getByRole('textbox', { name: 'Instructions' })).toHaveValue("Documenter's instructions")
  // a section of the settings (the app's since 0.1.11) - the focus on its heading, not given back to the box under it
  await pick('memory and web')
  expect(screen.getByRole('region', { name: 'Memory and web' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Web search' })).toBeInTheDocument()
  await new Promise(resolve => requestAnimationFrame(resolve))
  expect(screen.getByRole('heading', { name: 'Memory and web' })).toHaveFocus()
  // a conversation, by its name: it is opened on the canvas
  await pick('tidy')
  await waitFor(() => expect(asked).toContain('/api/conversations/c2?turns=40'))
  expect(screen.queryByRole('region', { name: 'Memory and web' })).not.toBeInTheDocument()
  expect(await screen.findByLabelText('Message')).toBeInTheDocument()
})

test('a section picked while the settings are open is shown, and what was typed in another is saved as it is left', async () => {
  render(<App />)
  await screen.findByLabelText('Message')
  await userEvent.click(
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Settings' }),
  )
  await userEvent.click(
    within(screen.getByRole('navigation', { name: 'Settings sections' })).getByRole('button', {
      name: /^Limits and money/,
    }),
  )
  await userEvent.click(screen.getByRole('button', { name: /^Rarely needed/ }))
  await userEvent.type(screen.getByLabelText('Agents at work, all chats together'), '3')
  await userEvent.keyboard('{Control>}k{/Control}')
  await userEvent.type(within(palette()!).getByRole('combobox'), 'notifications{Enter}')
  expect(screen.getByRole('heading', { name: 'When you’re asked' })).toBeInTheDocument()
  await waitFor(() =>
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      '/api/settings',
      expect.objectContaining({ method: 'PATCH', body: '{"max_agents":3}' }),
    ),
  )
})

test('a section of the settings picked over a page picked before leaves that page as it was: what is written in it stays; ⚙ opens the settings on their first section again', async () => {
  render(<App />)
  await screen.findByLabelText('Message')
  const pick = async (words: string) => {
    await userEvent.keyboard('{Control>}k{/Control}')
    await userEvent.type(within(palette()!).getByRole('combobox'), `${words}{Enter}`)
  }
  await pick('documenter')
  await userEvent.click(await screen.findByRole('tab', { name: 'Instructions' }))
  const instructions = screen.getByRole('textbox', { name: 'Instructions' })
  await userEvent.type(instructions, ' Not saved yet.')
  await pick('notifications')
  expect(screen.getByRole('heading', { name: 'When you’re asked' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Close settings' }))
  expect(screen.getByRole('textbox', { name: 'Instructions' })).toHaveValue("Documenter's instructions Not saved yet.")
  await userEvent.click(
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Settings' }),
  )
  // (0.1.11: The app's first section, How agents work)
  expect(screen.getByRole('heading', { name: 'How agents work' })).toBeInTheDocument()
})

test('0.1.10: a section is found by its new name, and by a name it had before - listed by its new one', async ({
  signal,
}) => {
  render(<App />)
  await screen.findByLabelText('Message')
  const keys = live(signal)
  const find = async (words: string) => {
    await keys('{Control>}k{/Control}')
    await keys(words, 'paste')
    return within(palette()!)
      .getAllByRole('option')
      .map(one => one.textContent)
  }
  for (const [old, now] of [
    // (0.1.11: The app's Agents - most of its rows are How agents work's)
    ['agents', 'How agents work'],
    ['runs without asking', 'Project › Runs without asking'],
    ['commands and secrets', 'Project › Commands and secrets'],
    ['commands and secrets', 'When you’re asked › Planted test key (canary)'],
    ['asking and away', 'When you’re asked'],
    ['slash commands', 'How agents work'],
    ['new chats start with', 'Project › New chats start with'],
    ['this folder', 'Project'],
  ]) {
    expect(
      (await find(old)).some(one => one?.includes(now)),
      old,
    ).toBe(true)
    await keys('{Escape}')
  }
  // (0.2.0: When the work is done is gone - neither its name nor its old one finds it)
  for (const gone of ['when the work', 'checks and git']) {
    expect(
      (await find(gone)).some(one => one?.includes('When the work is done')),
      gone,
    ).toBe(false)
    await keys('{Escape}')
  }
})

test('0.1.10: a section folded into another is found by its old name, and opened where it is now - its setting, or the rules', async ({
  signal,
}) => {
  render(<App />)
  await screen.findByLabelText('Message')
  const keys = live(signal)
  const go = async (words: string, shown: string) => {
    await keys('{Control>}k{/Control}')
    await keys(words, 'paste')
    expect(within(palette()!).getAllByRole('option')[0]).toHaveTextContent(shown)
    await keys('{Enter}')
  }
  await go('slash commands', 'How agents work › Slash commands')
  expect(screen.getByRole('heading', { name: 'Slash commands' })).toBeVisible()
  // Commands and secrets, both its parts (0.1.11): what stayed, a setting of When you’re asked now...
  await keys('{Control>}k{/Control}')
  await keys('commands and secrets', 'paste')
  await userEvent.click(within(palette()!).getByRole('option', { name: /^When you’re asked › Planted test key/ }))
  expect(screen.getByLabelText(/^Planted test key/)).toBeVisible()
  expect(screen.queryByRole('dialog', { name: /^Project · / })).toBeNull()
  // ...and, first, what moved onto the Project page, opened in its window.
  await go('commands and secrets', 'Project › Commands and secrets')
  expect(screen.getByLabelText('Secret variables commands may see')).toBeVisible()
  await go('runs without asking', 'Project › Runs without asking')
  expect(screen.getByRole('button', { name: 'Hide the rules' })).toHaveAttribute('aria-expanded', 'true')
  await go('new chats start', 'Project › New chats start with')
  expect(screen.getByRole('list', { name: 'New chats’ other folders' })).toBeVisible()
  // ...and back: a section of Settings is Settings again.
  await go('slash commands', 'How agents work › Slash commands')
  expect(screen.getByRole('heading', { name: 'Slash commands' })).toBeVisible()
  expect(screen.queryByRole('dialog', { name: /^Project · / })).toBeNull()
})

test('a setting is found as Find a setting finds it, once, and opened at its row; what is on another page opens that page', async ({
  signal,
}) => {
  render(<App />)
  await screen.findByLabelText('Message')
  const keys = live(signal)
  const find = async (words: string) => {
    await keys('{Control>}k{/Control}')
    await keys(words, 'paste')
    return within(palette()!)
      .getAllByRole('option')
      .map(one => one.querySelector('.palette-name')!.textContent)
  }
  for (const [words, first] of [
    ['judge', 'When you’re asked › A judge looks at commands'],
    ['budget', 'Limits and money › Monthly budget'],
    ['export', 'Your data › Export everything'],
    ['how many agents at once', 'Limits and money › Agents at the same time'],
    ['dark', 'Left menu › Theme'],
  ]) {
    expect((await find(words))[0], words).toBe(first)
    await keys('{Escape}')
  }
  // (named and found: listed once)
  const named = await find('commands and secrets')
  expect(new Set(named).size).toBe(named.length)
  await keys('{Escape}')
  await find('budget')
  await keys('{Enter}')
  expect(screen.getByRole('heading', { name: 'Limits and money' })).toBeVisible()
  await waitFor(() => expect(screen.getByLabelText('Monthly budget')).toHaveFocus())
  await find('dark')
  await keys('{Enter}')
  await waitFor(() => expect(screen.getByRole('button', { name: /^Theme: switch to/ })).toHaveFocus())
  await find('tier')
  await keys('{Enter}')
  expect(screen.queryByRole('region', { name: 'Settings' })).toBeNull()
  expect(
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Models' }),
  ).toHaveAttribute('aria-pressed', 'true')
})

test('a page or a setting called so stands before the chats that have the word; with nothing typed the chats stand first', async ({
  signal,
}) => {
  answers['/api/conversations'] = [listed('c1', 'Try the judge'), listed('c2', 'Export and settings')]
  render(<App />)
  await screen.findByLabelText('Message')
  const keys = live(signal)
  const find = async (words: string) => {
    await keys('{Control>}k{/Control}')
    if (words) await keys(words, 'paste')
    const names = within(palette()!)
      .getAllByRole('option')
      .map(one => one.querySelector('.palette-name')!.textContent!)
    await keys('{Escape}')
    return names
  }
  const judge = await find('judge')
  expect(judge.slice(0, 3)).toEqual([
    'When you’re asked › A judge looks at commands',
    'When you’re asked › Judge model',
    'Try the judge',
  ])
  expect((await find('export')).slice(0, 2)).toEqual(['Your data › Export everything', 'Export and settings'])
  expect((await find('settings'))[0]).toBe('Settings')
  const all = await find('')
  expect(all.indexOf('Try the judge')).toBeLessThan(all.indexOf('How agents work'))
})

test('the Project page, closed, is not what Ctrl+K’s Settings opens next: Settings is, on its first section', async () => {
  render(<App />)
  await screen.findByLabelText('Message')
  const go = async (words: string) => {
    await userEvent.keyboard('{Control>}k{/Control}')
    await userEvent.type(within(palette()!).getByRole('combobox'), words)
    await userEvent.click(within(palette()!).getAllByRole('option')[0])
  }
  await go('project')
  await userEvent.click(screen.getByRole('button', { name: 'Close the project page' }))
  await go('settings')
  expect(screen.getByRole('region', { name: 'Settings' })).toBeVisible()
  expect(screen.queryByRole('dialog', { name: /^Project · / })).toBeNull()
  expect(screen.getByRole('heading', { name: 'How agents work' })).toBeVisible()
})

test('Ctrl+K’s Settings, picked while the Project page is open, shows Settings on its first section', async () => {
  render(<App />)
  await screen.findByLabelText('Message')
  const go = async (words: string) => {
    await userEvent.keyboard('{Control>}k{/Control}')
    await userEvent.type(within(palette()!).getByRole('combobox'), words)
    await userEvent.click(within(palette()!).getAllByRole('option')[0])
  }
  await go('limits')
  await go('project')
  expect(screen.getByRole('dialog', { name: /^Project · / })).toBeVisible()
  await go('settings')
  expect(screen.getByRole('region', { name: 'Settings' })).toBeVisible()
  expect(screen.queryByRole('dialog', { name: /^Project · / })).toBeNull()
  expect(screen.getByRole('heading', { name: 'How agents work' })).toBeVisible()
})

test('“Search in messages” opens the memory’s search with the words, and searches them', async () => {
  render(<App />)
  await screen.findByLabelText('Message')
  await userEvent.keyboard('{Control>}k{/Control}')
  await userEvent.type(within(palette()!).getByRole('combobox'), 'port 8123')
  await userEvent.click(within(palette()!).getByRole('option', { name: /Search in messages/ }))
  const search = await screen.findByLabelText('Search what KOLONİ knows here')
  expect(search).toHaveValue('port 8123')
  expect(search).toHaveFocus()
  await waitFor(() => expect(asked).toContain('/api/projects/p/memory/search?q=port%208123'))
})

test('the tool servers are read when it opens, and found', async () => {
  answers['/api/mcp-servers'] = [{ id: 's1', name: 'Files server', tools: [], read_at: null }]
  render(<App />)
  await screen.findByLabelText('Message')
  await userEvent.keyboard('{Control>}k{/Control}')
  await userEvent.type(within(palette()!).getByRole('combobox'), 'files')
  expect(await within(palette()!).findByRole('option', { name: /Files server/ })).toBeInTheDocument()
})

test('the first steps are one path - a provider, a folder, a message: the first not done is the current one, and all three done they are gone without a flag', async () => {
  answers['/api/projects'] = []
  answers['/api/conversations'] = []
  // (The provider made at the first start, "Local", with no model server behind it: that is not done.)
  answers['/api/health'] = {
    ...health,
    provider_id: 'pv',
    model_reachable: false,
    state: 'down',
    error: 'model server unreachable: refused',
  }
  answers['/api/first-steps'] = {
    providers: [{ id: 'pv', name: 'Local', kind: 'openai_compat', state: 'down', sign_in: null }],
    only_seeded: true,
    make_in: '/home/me',
  }
  // (What the add-a-provider form asks as it opens: nothing known.)
  answers['/api/providers/suggest'] = { models: [], service: null, api: null, env: [], addresses: [] }
  answers['/api/models/web'] = {
    says: [],
    models: 0,
    payer: null,
    why_not: null,
    running: null,
    missed: 0,
    rest: 0,
    undo: false,
  }
  render(<App />)
  const steps = await screen.findByRole('region', { name: 'First steps' })
  const items = () => within(screen.getByRole('region', { name: 'First steps' })).getAllByRole('listitem')
  const current = () => items().findIndex(item => item.getAttribute('aria-current') === 'step')
  // (Only the current one is open.)
  await waitFor(() => expect(items()[0]).toHaveTextContent(/^To do: What do you already have\?/))
  expect(
    items()
      .map(item => item.textContent)
      .slice(1),
  ).toEqual(['To do: A folder to work in', 'To do: Your first job'])
  expect(current()).toBe(0)
  await userEvent.click(within(steps).getByRole('button', { name: /^A subscription/ }))
  const adding = await screen.findByRole('complementary', { name: 'Add a provider' })
  // Said already what is there: its part alone.
  expect(within(adding).getByText('A plan you already pay for')).toBeInTheDocument()
  expect(within(adding).queryByText('An API key, paid per token')).toBeNull()
  // a provider that answers: the folder is the next
  answers['/api/health'] = { ...health, provider_id: 'pv' }
  await act(() => import('../state/store').then(({ useApp }) => useApp.getState().loadHealth()))
  await userEvent.click(
    within(screen.getByRole('navigation', { name: 'Main' })).getByRole('button', { name: 'Canvas' }),
  )
  expect(items()[0]).toHaveTextContent('Done: Local is ready.')
  expect(current()).toBe(1)
  answers['/api/folders/browse'] = {
    path: '/home/me',
    parts: [],
    shortcuts: [],
    entries: [],
    more: false,
    blocked: 'home',
  }
  await userEvent.click(
    within(screen.getByRole('region', { name: 'First steps' })).getByRole('button', { name: 'Choose a folder' }),
  )
  expect(await screen.findByRole('dialog')).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  // a folder: the message is the next
  answers['/api/projects'] = [project]
  await act(() => import('../state/store').then(({ useApp }) => useApp.getState().loadProjects()))
  expect(items()[1]).toHaveTextContent('Done: A project folder is added.')
  expect(current()).toBe(2)
  // a message answered in any chat: gone - in a new, empty chat too, with the model down since, and nothing kept to say so
  answers['/api/health'] = {
    ...health,
    provider_id: 'pv',
    model_reachable: false,
    state: 'down',
    error: 'model server unreachable: refused',
  }
  await act(() => import('../state/store').then(({ useApp }) => useApp.getState().loadHealth()))
  answers['/api/conversations'] = [{ ...listed('c1', 'Fix the login'), answered: true }]
  await act(() => import('../state/store').then(({ useApp }) => useApp.getState().loadProjects()))
  await act(() => import('../state/store').then(({ useApp }) => useApp.getState().newConversation()))
  await waitFor(() => expect(asked).toContain('/api/conversations/c3?turns=40'))
  expect(screen.queryByRole('region', { name: 'First steps' })).not.toBeInTheDocument()
  expect(localStorage.getItem('koloni-first-steps')).toBeNull()
})

test('a conversation with a turn has no first steps over it, even with the model down: the banner says that', async () => {
  answers['/api/health'] = {
    ...health,
    model_reachable: false,
    state: 'down',
    error: 'model server unreachable: refused',
  }
  // (its Reviewer would run on it: it is in use)
  answers['/api/providers'] = [{ id: 'pv', name: 'Local', kind: 'openai_compat', default_model: 'qwen', models: [] }]
  answers['/api/roles/models'] = [{ role: 'Reviewer', provider_name: 'Local', asks_how_hard: null }]
  render(<App />)
  await waitFor(() => expect(asked).toContain('/api/conversations/c1?turns=40'))
  expect(await screen.findByLabelText('Message')).toBeInTheDocument()
  await screen.findByText(/Local isn't answering at/)
  expect(screen.queryByRole('region', { name: 'First steps' })).not.toBeInTheDocument()
  expect(localStorage.getItem('koloni-first-steps')).toBeNull()
})

test('Hide puts them away for good; Help shows them again', async () => {
  answers['/api/conversations'] = []
  const { unmount } = render(<App />)
  const steps = await screen.findByRole('region', { name: 'First steps' })
  await userEvent.click(within(steps).getByRole('button', { name: 'Hide the first steps' }))
  expect(screen.queryByRole('region', { name: 'First steps' })).not.toBeInTheDocument()
  unmount()
  resetStoreForTests()
  render(<App />)
  await screen.findByLabelText('Message')
  expect(screen.queryByRole('region', { name: 'First steps' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Help' }))
  await userEvent.click(
    within(screen.getByRole('dialog', { name: 'Help' })).getByRole('button', { name: 'Show the first steps' }),
  )
  expect(await screen.findByRole('region', { name: 'First steps' })).toBeInTheDocument()
})

test('with no chat, the Chats page offers to start one', async () => {
  answers['/api/conversations'] = []
  render(<App />)
  await userEvent.click(await screen.findByRole('button', { name: 'Chats' }))
  expect(screen.getByText(/No chats yet/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'New chat' }))
  await waitFor(() =>
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      '/api/conversations',
      expect.objectContaining({ method: 'POST', body: JSON.stringify({ project_id: null }) }),
    ),
  )
})

test('Esc is the palette’s while it is open: a panel under it that listens for Esc on the document does not hear it, wherever the focus went', async () => {
  const under = vi.fn()
  const onEsc = (event: KeyboardEvent) => {
    if (event.key !== 'Escape') return
    event.stopPropagation()
    under()
  }
  document.addEventListener('keydown', onEsc, true)
  try {
    render(
      <>
        <button type="button">opener</button>
        <button type="button">elsewhere</button>
        <Palette places={[{ kind: 'Page', name: 'Usage', go: () => {} }]} onOpen={() => {}} onSearch={() => {}} />
      </>,
    )
    screen.getByRole('button', { name: 'opener' }).focus()
    await userEvent.keyboard('{Control>}k{/Control}')
    // (something under it took the focus, as a node's panel does)
    screen.getByRole('button', { name: 'elsewhere' }).focus()
    await userEvent.keyboard('{Escape}')
    expect(palette()).not.toBeInTheDocument()
    expect(under).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'opener' })).toHaveFocus()
    // closed, Esc is theirs again
    await userEvent.keyboard('{Escape}')
    expect(under).toHaveBeenCalledTimes(1)
  } finally {
    document.removeEventListener('keydown', onEsc, true)
  }
})

test('with Help open, Esc closes the palette over it and leaves Help open', async () => {
  render(<App />)
  await screen.findByLabelText('Message')
  await userEvent.click(screen.getByRole('button', { name: 'Help' }))
  await userEvent.keyboard('{Control>}k{/Control}')
  await userEvent.keyboard('{Escape}')
  expect(palette()).not.toBeInTheDocument()
  expect(screen.getByRole('dialog', { name: 'Help' })).toBeInTheDocument()
})

test('a name is found without its accents or case: “ilk” finds “İlk deneme”, “cagri” finds “Çağrı”', async () => {
  render(
    <Palette
      places={[
        { kind: 'Conversation', name: 'İlk deneme', go: () => {} },
        { kind: 'Role', name: 'Çağrı', go: () => {} },
      ]}
      onOpen={() => {}}
      onSearch={() => {}}
    />,
  )
  await userEvent.keyboard('{Control>}k{/Control}')
  await userEvent.type(within(palette()!).getByRole('combobox'), 'ilk')
  expect(options()[0]).toBe('İlk denemeConversation')
  await userEvent.clear(within(palette()!).getByRole('combobox'))
  await userEvent.type(within(palette()!).getByRole('combobox'), 'cagri')
  expect(options()[0]).toBe('ÇağrıRole')
})

test('gone to another page by Enter, the focus is on that page, not lost', async () => {
  render(<App />)
  const box = await screen.findByLabelText('Message')
  await userEvent.click(box)
  await userEvent.keyboard('{Control>}k{/Control}')
  await userEvent.type(within(palette()!).getByRole('combobox'), 'knowledge{Enter}')
  await screen.findByRole('tab', { name: /^Sources/, selected: true })
  await waitFor(() => expect(document.querySelector('.main')).toHaveFocus())
})
