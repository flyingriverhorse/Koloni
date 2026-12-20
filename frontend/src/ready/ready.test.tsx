import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { BacklogTask, Merge } from '../api/types'
import { Rail } from '../shell/Rail'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, command, conversation, convState, memoryRecord, projectMemory, question, run } from '../test-fixtures'
import { greeting, readyItems } from './ready'
import { ReadyPage, ReadyPanel } from './ReadyViews'
import { useReady } from './useReady'

const task = (id: string, over: Partial<BacklogTask> = {}): BacklogTask => ({
  id,
  title: `Task ${id}`,
  detail: null,
  criteria: null,
  priority: 'normal',
  status: 'proposed',
  position: 0,
  conversation_id: null,
  created_by: 'agent',
  pending: null,
  assessment: null,
  not_in: false,
  after: [],
  waiting: false,
  kind: 'task',
  created_at: '2026-10-05T10:00:00Z',
  ...over,
})

/** The open chat "c", asking a question; another chat "x" of the folder whose agent asks to run a long command. */
const LONG =
  'npm run build -- --mode production && node scripts/check-every-file-of-the-project.mjs --strict --report reports/today.json && echo done'
const here = convState({
  runs: [run('r', 'waiting_approval')],
  questions: [question('q', 'r', { question: 'Which greeting?', created_at: '2026-10-05T10:05:00Z' })],
})
const other = convState({
  conversation: { ...conversation, id: 'x', title: 'Fix the login' },
  runs: [run('rx', 'waiting_approval', { conversation_id: 'x' })],
  commands: [command('cmd', 'rx', { status: 'proposed', command: LONG, created_at: '2026-10-05T09:00:00Z' })],
})

/** The panel or the page as App draws them, from the store. */
function Shown({
  page,
  openChat = vi.fn(async () => {}),
}: {
  page?: boolean
  openChat?: (id: string, key?: string) => Promise<void>
}) {
  const items = useReady()
  return page ? (
    <ReadyPage items={items} openChat={openChat} />
  ) : (
    <ReadyPanel items={items} openChat={openChat} onPage={vi.fn()} onClose={() => useApp.getState().showReady(false)} />
  )
}

beforeEach(() => {
  resetStoreForTests()
  useApp.setState({
    projectId: 'p',
    conv: here,
    readyChats: { x: other },
    backlog: [task('t1'), task('t2')],
    memory: projectMemory({ proposals: [memoryRecord('m1', { status: 'proposed' })] }),
  })
})
afterEach(() => vi.unstubAllGlobals())

test('one list, oldest first, each decision once: a task waiting for Take in is its chat’s', () => {
  const items = readyItems({
    conv: here,
    chats: { x: other, c: here },
    projectId: 'p',
    backlog: [task('t1'), task('t3', { status: 'review', not_in: true }), task('t4', { status: 'review' })],
    memory: null,
  })
  expect(items.map(item => [item.key, item.source])).toEqual([
    ['cmd', 'chat'],
    ['q', 'chat'],
    ['todo:t1:new task', 'todo'],
    ['todo:t4:done?', 'todo'],
  ])
  // Another folder's chat is "other folders"; a plain chat is not another folder.
  expect(
    readyItems({
      conv: null,
      chats: { x: { ...other, conversation: { ...other.conversation, project_id: 'q' } } },
      projectId: 'p',
      backlog: null,
      memory: null,
    })[0].source,
  ).toBe('other')
})

test('the panel: This chat first, then Elsewhere; it takes the focus, Esc closes it and the focus goes back', async () => {
  render(<button type="button">pill</button>)
  screen.getByRole('button', { name: 'pill' }).focus()
  useApp.getState().showReady(true)
  const { unmount } = render(<Shown />)
  const panel = screen.getByRole('complementary', { name: 'Ready for you · 5' })
  expect(panel).toHaveFocus()
  const mine = within(panel).getByRole('heading', { name: 'This chat · 1' })
  const rest = within(panel).getByRole('heading', { name: 'Elsewhere · 4' })
  expect(
    mine.compareDocumentPosition(screen.getByText('Which greeting?')) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy()
  expect(
    screen.getByText('Which greeting?').compareDocumentPosition(rest) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy()
  expect(within(panel).getByRole('group', { name: 'chat: “Fix the login”' })).toBeInTheDocument()
  expect(within(panel).getByRole('button', { name: 'Open all as a page →' })).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  expect(useApp.getState().readyPanel.open).toBe(false)
  unmount()
  expect(screen.getByRole('button', { name: 'pill' })).toHaveFocus()
})

test('decision 1: the command beside Run is the whole command, in a monospace block', () => {
  render(<Shown page />)
  const row = screen.getByRole('group', { name: 'chat: “Fix the login”' })
  expect(within(row).getByText(LONG).tagName).toBe('PRE')
  expect(within(row).getByText(LONG)).toHaveClass('mono')
  expect(within(row).getByRole('button', { name: 'Run once' })).toBeInTheDocument()
})

test('a chat’s row says who asks as the screen calls them: the Orchestrator, not its record’s Lead', () => {
  useApp.setState({ readyChats: { x: { ...other, agents: [agent('rx', 'waiting')] } } })
  render(<Shown page />)
  expect(screen.getByRole('group', { name: 'chat: Orchestrator asks · “Fix the login”' })).toBeInTheDocument()
})

test('KOLONİ’s own card about an agent is for it: the agent asks nothing (as the chat’s Ready for you says)', () => {
  const card = question('qx', 'rx', {
    leave: true,
    question: 'Researcher came to its limit of 5 steps',
    options: ['Continue (+25 steps)', 'Stop here'],
  })
  useApp.setState({
    readyChats: { x: { ...other, commands: [], agents: [agent('rx', 'waiting')], questions: [card] } },
  })
  render(<Shown page />)
  expect(screen.getByRole('group', { name: 'chat: for Orchestrator · “Fix the login”' })).toBeInTheDocument()
})

test('a copy kept for Take in is KOLONİ’s card about its agent too: "for Coder", not "Coder asks"', () => {
  // (live, 20 Nov 2026: a Coder's copy kept at its step limit read "Coder asks", which it did not)
  const file = {
    path: 'tests/test_calc.py',
    kind: 'new',
    state: 'ready',
    whole: false,
    diff: '',
    additions: 1,
    deletions: 0,
    note: null,
  } as const
  const kept: Merge = {
    id: 'g',
    run_id: 'rx',
    agent_id: 'coder',
    status: 'kept',
    files: [file],
    kept_in: 'C:/copies/c',
    check: null,
    commit: null,
    created_at: 't',
    decided_at: null,
  }
  const coder = agent('rx', 'failed', { id: 'coder', role_name: 'Coder', parent_agent_id: 'rx' })
  useApp.setState({
    readyChats: { x: { ...other, commands: [], agents: [agent('rx', 'running'), coder], merges: [kept] } },
  })
  render(<Shown page />)
  expect(screen.getByRole('group', { name: 'chat: for Coder · “Fix the login”' })).toBeInTheDocument()
})

test('N11: the Orchestrator’s kept copy says “Orchestrator” on its card as over it, never its record’s “Lead”', () => {
  // (live, 27 Nov 2026: "for Orchestrator" over it, "Lead's changes did not reach the project" on it)
  const kept: Merge = {
    id: 'g',
    run_id: 'rx',
    agent_id: 'rx',
    status: 'kept',
    files: [
      { path: 'a.txt', kind: 'new', state: 'ready', whole: false, diff: '', additions: 1, deletions: 0, note: null },
    ],
    kept_in: 'C:/copies/c',
    check: null,
    commit: null,
    created_at: 't',
    decided_at: null,
  }
  useApp.setState({ readyChats: { x: { ...other, commands: [], agents: [agent('rx', 'completed')], merges: [kept] } } })
  render(<Shown page />)
  const row = screen.getByRole('group', { name: 'chat: for Orchestrator · “Fix the login”' })
  expect(
    within(row).getByText("Orchestrator's changes did not reach the project — take in what it had changed? · 1 file"),
  ).toBeInTheDocument()
  expect(row).not.toHaveTextContent(/Lead/)
})

test('the page: the same list, by where it is from', async () => {
  render(<Shown page />)
  // (On Work's tab Ready for you, its count the list's; To-do says none while it has no count.)
  expect(screen.getByRole('tab', { name: 'Ready for you · 5', selected: true })).toBeInTheDocument()
  expect(screen.getByRole('tab', { name: 'To-do', selected: false })).toBeInTheDocument()
  const shows = screen.getByRole('group', { name: 'Show' })
  expect(
    within(shows)
      .getAllByRole('button')
      .map(button => button.textContent),
  ).toEqual(['All · 5', 'Chats · 2', 'To-do · 2', 'Memory · 1', 'Other folders · 0'])
  await userEvent.click(within(shows).getByRole('button', { name: 'To-do · 2' }))
  expect(
    screen.getAllByRole('group', { name: /^(chat|to-do|memory)/ }).map(row => row.getAttribute('aria-label')),
  ).toEqual(['to-do: To-do', 'to-do: To-do'])
  await userEvent.click(within(shows).getByRole('button', { name: 'Memory · 1' }))
  expect(screen.getByRole('button', { name: 'Approve' })).toBeInTheDocument()
  await userEvent.click(within(shows).getByRole('button', { name: 'Other folders · 0' }))
  expect(screen.getByText('Nothing waits for you here.')).toBeInTheDocument()
})

test('Approve all: the To-do list’s new tasks one after another; one that fails stays on its row with why', async () => {
  const order: string[] = []
  const decideTask = vi.fn(async (id: string) => {
    order.push(id)
    if (id === 't1') throw new Error('It changed meanwhile.')
    useApp.setState(s => ({ backlog: s.backlog!.filter(one => one.id !== id) }))
  })
  useApp.setState({ decideTask, backlog: [task('t1'), task('t2'), task('t3', { status: 'review' })] })
  render(<Shown page />)
  await userEvent.click(screen.getByRole('button', { name: 'Approve all 2 proposals' }))
  expect(order).toEqual(['t1', 't2'])
  expect(decideTask).toHaveBeenCalledWith('t1', 'approve')
  const rows = screen.getAllByRole('group', { name: 'to-do: To-do' })
  // t1 left, with its error; t3 ("done?") was not touched.
  expect(rows).toHaveLength(2)
  expect(within(rows[0]).getByRole('alert')).toHaveTextContent('It changed meanwhile.')
  expect(screen.getByRole('button', { name: 'Approve all 1 proposal' })).toBeInTheDocument()
})

test('the same decision everywhere: answered in Ready, another chat’s card is read again and gone; answered in the chat, it leaves Ready', async () => {
  const fetch = vi.fn(
    async (url: string) =>
      new Response(
        JSON.stringify(
          url.endsWith('/conversations/x?turns=1')
            ? {
                conversation: other.conversation,
                messages: [],
                runs: other.runs,
                tool_calls: [],
                file_changes: [],
                commands: [{ ...other.commands[0], status: 'approved' }],
                allowed_commands: [],
                agents: [],
                channel_messages: [],
                questions: [],
                discussions: [],
                discussion_posts: [],
                board_posts: [],
                last_event_id: 1,
              }
            : {},
        ),
        { status: 200 },
      ),
  )
  vi.stubGlobal('fetch', fetch)
  // (The Board still says "x" waits: it is read again because a decision was made on it.)
  useApp.setState({
    everywhere: {
      backlog_waiting: 0,
      limit: null,
      running: 0,
      conflicts: [],
      conversations: [
        { conversation_id: 'x', title: 'Fix the login', merges_pending: 1, turn: null, agents: [], project_id: 'p' },
      ],
    } as never,
  })
  render(<Shown page />)
  await userEvent.click(
    within(screen.getByRole('group', { name: 'chat: “Fix the login”' })).getByRole('button', { name: 'Run once' }),
  )
  expect(fetch.mock.calls.map(([url]) => String(url))).toEqual(
    expect.arrayContaining([
      expect.stringContaining('/api/commands/cmd/approve'),
      // (its newest turn, not the whole chat: every older turn that still waits comes with it)
      expect.stringContaining('/api/conversations/x?turns=1'),
    ]),
  )
  await vi.waitFor(() => expect(screen.queryByRole('group', { name: 'chat: “Fix the login”' })).toBeNull())
  // The open chat's question, answered there (its event): gone from Ready too.
  expect(screen.getByText('Which greeting?')).toBeInTheDocument()
  act(() =>
    useApp.setState({ conv: { ...here, questions: [{ ...here.questions[0], status: 'answered', answer: 'hi' }] } }),
  )
  expect(screen.queryByText('Which greeting?')).toBeNull()
})

test('the rail: Work carries the badge, the total; no Board page (0.1.10)', () => {
  render(<Rail view="canvas" onView={vi.fn()} theme="dark" onToggleTheme={vi.fn()} waiting={5} />)
  expect(screen.getByRole('button', { name: 'Work' })).toHaveAccessibleDescription('5 waiting')
  expect(screen.queryByRole('button', { name: 'Board' })).toBeNull()
  expect(screen.getAllByText('5')).toHaveLength(1)
})

test('Open chat: a card’s row opens its chat at that card; a To-do row has no chat to open', async () => {
  const openChat = vi.fn(async () => {})
  render(<Shown page openChat={openChat} />)
  await userEvent.click(
    within(screen.getByRole('group', { name: 'chat: “Fix the login”' })).getByRole('button', { name: 'Open chat' }),
  )
  expect(openChat).toHaveBeenCalledWith('x', 'cmd')
  expect(
    within(screen.getAllByRole('group', { name: 'to-do: To-do' })[0]).queryByRole('button', { name: 'Open chat' }),
  ).toBeNull()
})

test('a chat answered here that asks again with the same Board row is read again: the badge says 1, not 0', async () => {
  let asking = command('cmd', 'rx', { status: 'proposed', command: 'python check.py' })
  const snapshot = () => ({
    conversation: other.conversation,
    messages: [],
    runs: other.runs,
    tool_calls: [],
    file_changes: [],
    commands: [asking],
    allowed_commands: [],
    agents: [],
    channel_messages: [],
    questions: [],
    discussions: [],
    discussion_posts: [],
    board_posts: [],
    last_event_id: 1,
  })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url.includes('/approve')) asking = { ...asking, status: 'approved' }
      return new Response(JSON.stringify(url.endsWith('/conversations/x?turns=1') ? snapshot() : {}), { status: 200 })
    }),
  )
  // (The Board's row says "x" waits - before the decision, and the same again once it asks anew.)
  const row = {
    conversation_id: 'x',
    title: 'Fix the login',
    merges_pending: 0,
    turn: null,
    project_id: 'p',
    agents: [{ id: 'a', status: 'waiting_approval', changes_to_approve: 0, questions: 0 }],
  }
  useApp.setState({
    conv: null,
    readyChats: {},
    backlog: [],
    memory: null,
    everywhere: { backlog_waiting: 0, limit: null, running: 0, conflicts: [], conversations: [row] } as never,
  })
  function Badge() {
    return <Rail view="ready" onView={vi.fn()} theme="dark" onToggleTheme={vi.fn()} waiting={useReady().length} />
  }
  await act(() => useApp.getState().loadReadyChats())
  render(
    <>
      <Badge />
      <Shown page />
    </>,
  )
  const ready = screen.getByRole('button', { name: 'Work' })
  expect(ready).toHaveAccessibleDescription('1 waiting')
  await userEvent.click(screen.getByRole('button', { name: 'Run once' }))
  await vi.waitFor(() => expect(ready).not.toHaveAccessibleDescription())
  // It asks again; the next reading of the Board finds the same row.
  asking = command('cmd2', 'rx', { status: 'proposed', command: 'python check.py' })
  await act(() => useApp.getState().loadReadyChats())
  expect(ready).toHaveAccessibleDescription('1 waiting')
})

test('opening with 6 waiting chats asks no 40 turns of any but the one whose agent waits to be opened; the badge counts each card', async () => {
  const asked: string[] = []
  // (Each chat's newest turn alone: its older turn that still waits comes with it, as the server sends it.)
  const page = (id: string) => ({
    conversation: { ...conversation, id, title: `chat ${id}` },
    messages: [],
    runs: [
      run(`old-${id}`, 'completed', { conversation_id: id }),
      run(`new-${id}`, 'completed', { conversation_id: id }),
    ],
    tool_calls: [],
    file_changes: [],
    commands: [command(`cmd-${id}`, `old-${id}`, { status: 'proposed', command: 'python check.py' })],
    allowed_commands: [],
    agents: id === 'w5' ? [agent(`sp-${id}`, 'proposed', { run_id: `new-${id}` })] : [],
    channel_messages: [],
    questions: [],
    discussions: [],
    discussion_posts: [],
    board_posts: [],
    last_event_id: 1,
  })
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      asked.push(url)
      const id = /conversations\/([^/?]+)\?turns=\d+$/.exec(url)?.[1]
      return new Response(JSON.stringify(id ? page(id) : {}), { status: 200 })
    }),
  )
  const row = (id: string) => ({
    conversation_id: id,
    title: `chat ${id}`,
    merges_pending: id === 'w5' ? 0 : 1,
    turn: null,
    project_id: 'p',
    agents: id === 'w5' ? [{ id: `sp-${id}`, status: 'proposed', changes_to_approve: 0, questions: 0 }] : [],
  })
  const ids = ['w0', 'w1', 'w2', 'w3', 'w4', 'w5']
  useApp.setState({
    conv: null,
    readyChats: {},
    backlog: [],
    memory: null,
    everywhere: { backlog_waiting: 0, limit: null, running: 0, conflicts: [], conversations: ids.map(row) } as never,
  })
  await act(() => useApp.getState().loadReadyChats())
  expect(asked.filter(url => url.includes('?turns=40'))).toEqual(['/api/conversations/w5?turns=40'])
  expect(asked.filter(url => url.includes('?turns=1')).sort()).toEqual(
    ids.slice(0, 5).map(id => `/api/conversations/${id}?turns=1`),
  )
  function Badge() {
    return <span data-testid="count">{useReady().length}</span>
  }
  render(<Badge />)
  // (each chat's proposed command, and w5's agent to open: what the 40 turns drew before)
  expect(screen.getByTestId('count')).toHaveTextContent('7')
})

test('Work, the panel and the rail show the open project’s; All projects picked on Chats, or no project open, every one’s', () => {
  // (Beside this project's x: chat z of project q asks a question.)
  const elsewhere = convState({
    conversation: { ...conversation, id: 'z', title: 'Ship it', project_id: 'q' },
    runs: [run('rz', 'waiting_approval', { conversation_id: 'z' })],
    questions: [question('qz', 'rz', { question: 'Which branch?', created_at: '2026-10-05T10:06:00Z' })],
  })
  useApp.setState({ readyChats: { x: other, z: elsewhere } })
  function Badge() {
    return <Rail view="ready" onView={vi.fn()} theme="dark" onToggleTheme={vi.fn()} waiting={useReady().length} />
  }
  const { unmount } = render(
    <>
      <Badge />
      <Shown page />
    </>,
  )
  const work = screen.getByRole('button', { name: 'Work' })
  expect(work).toHaveAccessibleDescription('5 waiting')
  expect(screen.getByRole('heading', { name: /^Ready for you · this project / })).toBeInTheDocument()
  expect(screen.getByRole('group', { name: 'chat: “Fix the login”' })).toBeInTheDocument()
  expect(screen.queryByText('Which branch?')).toBeNull()
  act(() => useApp.setState({ everyProject: true }))
  expect(work).toHaveAccessibleDescription('6 waiting')
  expect(screen.getByText('Which branch?')).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: /this project/ })).toBeNull()
  unmount()
  // The panel: This chat, then the rest of the project's.
  act(() => useApp.setState({ everyProject: false }))
  useApp.getState().showReady(true)
  render(<Shown />)
  expect(screen.getByRole('complementary', { name: 'Ready for you · 5' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Elsewhere · 4' })).toBeInTheDocument()
  expect(screen.queryByText('Which branch?')).toBeNull()
  // No project open (no chat, or a plain one): every project's.
  act(() => useApp.setState({ conv: null, projectId: null, backlog: null, memory: null }))
  expect(screen.getByRole('complementary', { name: 'Ready for you · 2' })).toBeInTheDocument()
  expect(screen.getByText('Which branch?')).toBeInTheDocument()
})

test('Approve all approves only what is shown: no button under a filter that shows no new task', async () => {
  render(<Shown page />)
  expect(screen.getByRole('button', { name: 'Approve all 2 proposals' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Memory · 1' }))
  expect(screen.queryByRole('button', { name: /^Approve all/ })).toBeNull()
})

test('the panel asked to open at a card takes the focus to it', () => {
  useApp.getState().showReady(true, 'ready-cmd')
  render(<Shown />)
  expect(document.getElementById('ready-cmd')).toHaveFocus()
})

test('the greeting by the hour', () => {
  expect([6, 13, 19, 2].map(hour => greeting(new Date(2026, 10, 26, hour)))).toEqual([
    'Good morning',
    'Good afternoon',
    'Good evening',
    'Good evening',
  ])
})
