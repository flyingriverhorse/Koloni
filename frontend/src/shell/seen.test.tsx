import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { AGENT_STATUS, WAITS } from '../agents/agentStatus'
import type { Board } from '../api/types'
import { waitCount, waitingTotal } from '../board/waiting'
import { commandStatus } from '../commands/commandStatus'
import { Inspector } from '../inspector/Inspector'
import { agent, boardTurn, convState, run } from '../test-fixtures'
import { Rail } from './Rail'
import { RunStatus } from './RunStatus'
import { NotificationBell } from './NotificationBell'

type BoardConversation = Board['conversations'][number]
type BoardAgent = BoardConversation['agents'][number]

const worker = (over: Partial<BoardAgent> = {}): BoardAgent => ({
  id: over.name ?? 'Lead',
  name: 'Lead',
  status: 'running',
  role: 'Lead',
  provider_name: 'Local',
  model_id: 'qwen',
  holds: [],
  copy: null,
  waiting_for: null,
  sign: null,
  last_event_at: null,
  in_tool: false,
  questions: 0,
  own_questions: 0,
  secrets: 0,
  ...over,
})
const talk = (id: string, title: string, over: Partial<BoardConversation> = {}): BoardConversation => ({
  conversation_id: id,
  title,
  agents: [],
  merges_pending: 0,
  unseen: false,
  turn: null,
  ...over,
})
const boardOf = (...conversations: BoardConversation[]): Board => ({
  backlog_waiting: 0,
  limit: null,
  running: 0,
  conversations,
  conflicts: [],
})

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

// --- what waits for you: one count, from the Board's own data -----------------------------------

test('an approval or a question is one thing; each set of changes to apply is one more', () => {
  const asks = talk('a', 'Docs', { agents: [worker({ status: 'waiting_approval' })] })
  // (an agent "proposed" before 0.2.1 is no card: its opener asks one thing)
  const spawn = talk('b', 'Plans', {
    agents: [worker({ status: 'waiting_approval' }), worker({ name: 'Coder', status: 'proposed' })],
  })
  const merges = talk('c', 'Merging', { merges_pending: 2 })
  const busy = talk('d', 'Busy', { agents: [worker(), worker({ name: 'Coder 2', status: 'blocked' })] })
  expect([asks, spawn, merges, busy].map(waitCount)).toEqual([1, 1, 2, 0])
  expect(waitingTotal(boardOf(asks, spawn, merges, busy))).toBe(4)
  expect(waitingTotal(null)).toBe(0)
})

test('the evening note counts what waits the same way: the cases of `waiting_in` in tests/test_day_note.py', () => {
  const mixed = talk('a', 'Docs', {
    merges_pending: 2,
    agents: [
      worker({ status: 'proposed' }),
      worker({ name: 'Coder', status: 'waiting_approval' }),
      worker({ name: 'Coder 2' }),
    ],
  })
  const proposed = talk('b', 'Plans', { agents: [worker({ status: 'proposed' })] })
  const two = talk('c', 'Two', {
    agents: [
      worker({ status: 'waiting_approval' }),
      worker({ name: 'Coder', status: 'waiting_approval' }),
      worker({ name: 'Coder 2', status: 'proposed' }),
    ],
  })
  // (an agent "proposed" before 0.2.1 waits for nothing: no card asks before one opens)
  // (work to take in waits only once no agent and no answer is at work: the Orchestrator may take it in itself)
  expect([mixed, proposed, two].map(waitCount)).toEqual([1, 0, 2])
  const kept = (status: 'running' | 'completed') =>
    waitCount(talk('f', 'Kept', { merges_pending: 2, turn: boardTurn('r', status, null) }))
  expect([kept('running'), kept('completed')]).toEqual([0, 2])
  // a plan that waits for a yes is one thing more (K-60b-kalan)
  expect(
    waitCount(talk('d', 'Plan', { merges_pending: 1, turn: boardTurn('r', 'completed', 't', { plan_waits: true }) })),
  ).toBe(2)
  // an agent that asks two questions at once, and a change, is three things (K-38f2)
  expect(waitCount(talk('e', 'Asks', { agents: [worker({ status: 'waiting_approval', questions: 3 })] }))).toBe(3)
})

test('a plan that begins to wait is told as a plan, not as changes', () => {
  const ran = boardOf(talk('a', 'Docs', { turn: boardTurn('r1', 'running', null) }))
  const { rerender, container } = render(<NotificationBell board={ran} shownId={null} onOpen={() => {}} />)
  rerender(
    <NotificationBell
      board={boardOf(talk('a', 'Docs', { turn: boardTurn('r1', 'completed', 't', { plan_waits: true }) }))}
      shownId={null}
      onOpen={() => {}}
    />,
  )
  expect(container.querySelector('[aria-live="polite"]')).toHaveTextContent('A plan waits for you · Docs')
})

test('the badge on the Work button (tek-ev §1) counts what waits, goes with a decision, and opens Work', async () => {
  const onView = vi.fn()
  const props = { view: 'canvas' as const, onView, theme: 'dark' as const, onToggleTheme: () => {} }
  const asking = boardOf(
    talk('a', 'Docs', { agents: [worker({ status: 'waiting_approval' })] }),
    talk('c', 'Merging', { merges_pending: 1 }),
  )
  const { rerender } = render(<Rail {...props} waiting={waitingTotal(asking)} />)
  // its name stays the page's; the count is its description
  const button = screen.getByRole('button', { name: 'Work' })
  // (To-do is a tab of Work since 0.1.10: no button of its own)
  expect(screen.queryByRole('button', { name: 'To-do' })).toBeNull()
  expect(button).toHaveAccessibleDescription('2 waiting')
  expect(within(button).getByText('2')).toHaveClass('tag-warn')
  // a fake approval more, then the decisions
  rerender(
    <Rail
      {...props}
      waiting={waitingTotal(
        boardOf(...asking.conversations, talk('e', 'More', { agents: [worker({ status: 'waiting_approval' })] })),
      )}
    />,
  )
  expect(button).toHaveAccessibleDescription('3 waiting')
  rerender(<Rail {...props} waiting={waitingTotal(boardOf(talk('a', 'Docs', { agents: [worker()] })))} />)
  expect(button).not.toHaveAttribute('aria-describedby')
  expect(within(button).queryByText(/\d/)).toBeNull()
  await userEvent.click(button)
  expect(onView).toHaveBeenCalledWith('ready')
})

// --- the bell's notes -------------------------------------------------------------------------

/** The top bar's slot the bell is drawn in. */
const slot = () => document.body.appendChild(document.createElement('span'))
/** The live region: each new note is said there once, not drawn. */
const liveOf = (container: HTMLElement) => container.querySelector('[aria-live="polite"]') as HTMLElement
/** What the bell's list says, newest first. */
const listed = () =>
  within(screen.getByRole('dialog', { name: 'Recent notifications' }))
    .getAllByRole('listitem')
    .map(li => li.querySelector('.recent-text')?.textContent)

test('what starts waiting elsewhere is said once, counted on the bell, says who and where, and Open goes there', async () => {
  const onOpen = vi.fn()
  const bellIn = slot()
  const calm = boardOf(talk('a', 'tes test 1', { agents: [worker({ name: 'Coder' })] }))
  const { rerender, container } = render(
    <NotificationBell board={calm} shownId={null} onOpen={onOpen} bellIn={bellIn} />,
  )
  const live = liveOf(container)
  // what was there when the page first read the Board is no news: no bell yet
  expect(live).toBeEmptyDOMElement()
  expect(screen.queryByRole('button', { name: /^Notifications/ })).toBeNull()
  const asks = boardOf(talk('a', 'tes test 1', { agents: [worker({ name: 'Coder', status: 'waiting_approval' })] }))
  rerender(<NotificationBell board={asks} shownId={null} onOpen={onOpen} bellIn={bellIn} />)
  expect(live).toHaveTextContent('Coder waits for you · tes test 1')
  // read again, the same: nothing new
  rerender(<NotificationBell board={{ ...asks }} shownId={null} onOpen={onOpen} bellIn={bellIn} />)
  const bell = screen.getByRole('button', { name: 'Notifications, 1 new' })
  expect(bell).toHaveTextContent('1')
  // the bell stands where it is given (the top bar), not in the live region; nothing pops up anywhere else
  expect(bellIn).toContainElement(bell)
  expect(live).not.toContainElement(bell)
  expect(document.querySelector('.toast, .toasts')).toBeNull()
  // opened, nothing is new
  await userEvent.click(bell)
  expect(bell).toHaveAccessibleName('Notifications')
  expect(bell).not.toHaveTextContent('1')
  expect(listed()).toEqual(['Coder waits for you · tes test 1'])
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Open' }))
  expect(onOpen).toHaveBeenCalledWith('a')
  expect(screen.queryByRole('dialog', { name: 'Recent notifications' })).toBeNull()
})

test('a question in a message elsewhere is told with its words, and its note goes once you answered', async () => {
  const bellIn = slot()
  const at = (asked: BoardConversation['asked']) =>
    boardOf(talk('a', 'Mail', { agents: [worker()], asked }), talk('b', 'Docs', { agents: [worker()] }))
  const bell = (board: Board) => <NotificationBell board={board} shownId={null} onOpen={() => {}} bellIn={bellIn} />
  const { rerender, container } = render(bell(at(null)))
  const asks = at({ message_id: 'toldq1', words: 'Formal letters?' })
  rerender(bell(asks))
  const said = 'Orchestrator asks you: “Formal letters?” · Mail'
  expect(liveOf(container)).toHaveTextContent(said)
  // (Work has no card of it: its badge counts none.)
  expect(waitingTotal(asks)).toBe(0)
  rerender(bell({ ...asks }))
  await userEvent.click(screen.getByRole('button', { name: 'Notifications, 1 new' }))
  expect(listed()).toEqual([said])
  rerender(bell(at(null)))
  expect(screen.queryByRole('button', { name: /^Notifications/ })).toBeNull()
})

test('work at its plan’s limit elsewhere says when it goes on, or that it waits for you, not that it failed', () => {
  const going = boardOf(talk('a', 'Mail', { turn: boardTurn('r1', 'running', null) }))
  const full = (at: string | null) =>
    boardOf(talk('a', 'Mail', { turn: boardTurn('r1', 'failed', 't'), at_limit: { plan: 'Claude Code', at } }))
  const bell = (board: Board) => <NotificationBell board={board} shownId={null} onOpen={() => {}} bellIn={slot()} />
  const { rerender, container } = render(bell(going))
  const time = new Date()
  time.setHours(11, 4)
  rerender(bell(full(time.toISOString())))
  expect(liveOf(container)).toHaveTextContent(/^Claude Code’s limit is reached\. Goes on at 11.04.* · Mail$/)
  rerender(bell(full(null)))
  expect(liveOf(container)).toHaveTextContent(/^Claude Code’s limit is reached\. Waits for you to go on · Mail$/)
})

test('a turn that ends elsewhere says so; nothing is said of the conversation on screen', () => {
  const going = boardOf(
    talk('a', 'Docs', { turn: boardTurn('r1', 'running', null) }),
    talk('b', 'Open one', { turn: boardTurn('r2', 'running', null) }),
  )
  const { rerender, container } = render(<NotificationBell board={going} shownId="b" onOpen={() => {}} />)
  const done = boardOf(
    talk('a', 'Docs', { turn: boardTurn('r1', 'completed', 't') }),
    talk('b', 'Open one', { turn: boardTurn('r2', 'failed', 't'), agents: [worker({ status: 'waiting_approval' })] }),
  )
  rerender(<NotificationBell board={done} shownId="b" onOpen={() => {}} />)
  const live = liveOf(container)
  expect(live).toHaveTextContent('Done · Docs')
  expect(live).not.toHaveTextContent('Open one')
})

test('a turn that ends as the one queued after it starts is told too (K-38f2)', () => {
  // (the queued turn is its chat's turn in the board reading from the moment it is sent)
  const bellIn = slot()
  const queued = boardOf(talk('a', 'Docs', { turn: boardTurn('r2', 'queued', null) }))
  const { rerender, container } = render(
    <NotificationBell board={queued} shownId={null} onOpen={() => {}} bellIn={bellIn} />,
  )
  const started = boardOf(talk('a', 'Docs', { turn: boardTurn('r2', 'running', null, { started_at: 't' }) }))
  rerender(<NotificationBell board={started} shownId={null} onOpen={() => {}} bellIn={bellIn} />)
  expect(liveOf(container)).toHaveTextContent('Your queued message started · Docs')
  // read again, the same: no second note
  rerender(<NotificationBell board={{ ...started }} shownId={null} onOpen={() => {}} bellIn={bellIn} />)
  expect(screen.getByRole('button', { name: 'Notifications, 1 new' })).toBeInTheDocument()
})

test('a queued turn that started and ended between two readings is told once, by its end (B-200)', () => {
  const queued = boardOf(talk('a', 'Docs', { turn: boardTurn('r2', 'queued', null) }))
  const { rerender, container } = render(<NotificationBell board={queued} shownId={null} onOpen={() => {}} />)
  rerender(
    <NotificationBell
      board={boardOf(talk('a', 'Docs', { turn: boardTurn('r2', 'completed', 't', { started_at: 't' }) }))}
      shownId={null}
      onOpen={() => {}}
    />,
  )
  const live = liveOf(container)
  expect(live).toHaveTextContent('Done · Docs')
  expect(live).not.toHaveTextContent('started')
  expect(live.children).toHaveLength(1)
})

test('a second thing waiting in the same conversation is a note of its own that names what is new', async () => {
  const bellIn = slot()
  const at = (agents: BoardAgent[], merges = 0) => boardOf(talk('a', 'Docs', { agents, merges_pending: merges }))
  const lead = worker({ status: 'waiting_approval' })
  const { rerender, container } = render(
    <NotificationBell board={at([worker()])} shownId={null} onOpen={() => {}} bellIn={bellIn} />,
  )
  const live = liveOf(container)
  rerender(<NotificationBell board={at([lead])} shownId={null} onOpen={() => {}} bellIn={bellIn} />)
  expect(live).toHaveTextContent('Orchestrator waits for you · Docs')
  // answered, and its answer over: its changes wait - the note says it is changes, not the lead again
  const next = (agents: BoardAgent[], merges: number) =>
    rerender(<NotificationBell board={at(agents, merges)} shownId={null} onOpen={() => {}} bellIn={bellIn} />)
  next([worker()], 1)
  next([], 1)
  expect(live).toHaveTextContent('Changes wait for you · Docs')
  expect(live).not.toHaveTextContent('Orchestrator')
  next([worker()], 1)
  next([worker(), worker({ name: 'Coder', status: 'waiting_approval' })], 1)
  expect(live).toHaveTextContent('Coder waits for you · Docs')
  await userEvent.click(screen.getByRole('button', { name: 'Notifications, 3 new' }))
  expect(listed()).toEqual([
    'Coder waits for you · Docs',
    'Changes wait for you · Docs',
    'Orchestrator waits for you · Docs',
  ])
})

test('a question is told as one, by who asks; what else waits keeps its words', () => {
  const at = (agents: BoardAgent[]) => boardOf(talk('a', 'Docs', { agents }))
  const { rerender, container } = render(<NotificationBell board={at([worker()])} shownId={null} onOpen={() => {}} />)
  const live = liveOf(container)
  const asking = (over: Partial<BoardAgent> = {}) =>
    worker({ status: 'waiting_approval', questions: 1, own_questions: 1, ...over })
  rerender(<NotificationBell board={at([asking()])} shownId={null} onOpen={() => {}} />)
  expect(live).toHaveTextContent('Orchestrator asks you · Docs')
  // a sub-agent that begins to ask, while the Orchestrator still does
  rerender(<NotificationBell board={at([asking(), asking({ name: 'Coder' })])} shownId={null} onOpen={() => {}} />)
  expect(live).toHaveTextContent('Coder asks you · Docs')
  // KOLONİ's own card about an agent (leave for a tool): the agent asks nothing
  rerender(
    <NotificationBell
      board={at([asking(), asking({ name: 'Coder' }), asking({ name: 'Researcher', own_questions: 0 })])}
      shownId={null}
      onOpen={() => {}}
    />,
  )
  expect(live).toHaveTextContent('Researcher waits for you · Docs')
})

test('a secret asked for counts and is told while its agent works on; its wait for it is no second one', () => {
  const at = (agents: BoardAgent[]) => boardOf(talk('a', 'Docs', { agents }))
  const wants = worker({ name: 'Coder', secrets: 1 })
  const { rerender, container } = render(<NotificationBell board={at([worker()])} shownId={null} onOpen={() => {}} />)
  rerender(<NotificationBell board={at([worker(), wants])} shownId={null} onOpen={() => {}} />)
  expect(liveOf(container)).toHaveTextContent('Coder waits for you · Docs')
  const held = { ...wants, status: 'waiting_approval' as const }
  expect([wants, held].map(one => waitCount(talk('a', 'Docs', { agents: [one] })))).toEqual([1, 1])
})

test('every note goes on the bell’s list, newest first, the same words again too; one that comes while it is open is not new', async () => {
  const bellIn = slot()
  const at = (id: string, status: 'running' | 'failed' | 'completed') =>
    boardOf(talk('a', 'Docs', { turn: boardTurn(id, status, status === 'running' ? null : 't') }))
  const { rerender, container } = render(
    <NotificationBell board={at('r1', 'running')} shownId={null} onOpen={() => {}} bellIn={bellIn} />,
  )
  const live = liveOf(container)
  const read = (id: string, status: 'running' | 'failed' | 'completed') =>
    rerender(<NotificationBell board={at(id, status)} shownId={null} onOpen={() => {}} bellIn={bellIn} />)
  read('r1', 'failed')
  const said = live.firstElementChild
  read('r2', 'running')
  read('r2', 'failed')
  // the same words said again are a new element in the live region: read out again
  expect(live).toHaveTextContent('Failed · Docs')
  expect(live.firstElementChild).not.toBe(said)
  for (const [id, status] of [
    ['r3', 'running'],
    ['r3', 'completed'],
    ['r4', 'running'],
    ['r4', 'completed'],
  ] as const)
    read(id, status)
  const bell = screen.getByRole('button', { name: 'Notifications, 4 new' })
  await userEvent.click(bell)
  expect(listed()).toEqual(['Done · Docs', 'Done · Docs', 'Failed · Docs', 'Failed · Docs'])
  read('r5', 'running')
  read('r5', 'failed')
  expect(listed()[0]).toBe('Failed · Docs')
  expect(listed()).toHaveLength(5)
  expect(bell).toHaveAccessibleName('Notifications')
})

test('the list keeps the last 50 notes, and the bell counts no more than it lists', async () => {
  const bellIn = slot()
  const at = (n: number, status: 'running' | 'completed') =>
    boardOf(talk('a', `chat ${n}`, { turn: boardTurn(`r${n}`, status, status === 'running' ? null : 't') }))
  const { rerender } = render(
    <NotificationBell board={at(0, 'running')} shownId={null} onOpen={() => {}} bellIn={bellIn} />,
  )
  for (let n = 0; n < 55; n++) {
    rerender(<NotificationBell board={at(n, 'running')} shownId={null} onOpen={() => {}} bellIn={bellIn} />)
    rerender(<NotificationBell board={at(n, 'completed')} shownId={null} onOpen={() => {}} bellIn={bellIn} />)
  }
  await userEvent.click(screen.getByRole('button', { name: 'Notifications, 50 new' }))
  const notes = listed()
  expect(notes).toHaveLength(50)
  expect(notes[0]).toBe('Done · chat 54')
  expect(notes[49]).toBe('Done · chat 5')
})

// --- one word for one state ----------------------------------------------------------------------

test('what waits for you has one name and one colour: an agent, a sub-agent asked for, a command, the turn', () => {
  expect(WAITS).toBe('waits for you')
  expect(AGENT_STATUS.waiting_approval).toEqual([WAITS, 'var(--warn)'])
  expect(AGENT_STATUS.proposed).toEqual(AGENT_STATUS.waiting_approval)
  expect(commandStatus({ status: 'proposed', exit_code: null, started_at: null })).toEqual({
    label: WAITS,
    tone: 'warn',
  })
  const asking = convState({ runs: [run('r', 'waiting_approval')], agents: [agent('r')] })
  const bar = {
    connection: 'open' as const,
    board: null,
    every: 60_000,
    onOpen: () => {},
    onChats: () => {},
    projectId: null,
  }
  const { container } = render(<RunStatus conv={asking} {...bar} />)
  expect(container.querySelector('.now-wait')).toHaveTextContent(/waits for you/i)
  cleanup()
  // the inspector says the word too, not the record's own ("waiting approval")
  render(<Inspector state={asking} selectedId="agent:r" onClose={() => {}} />)
  expect(within(screen.getByRole('complementary', { name: 'Inspector' })).getByText(WAITS)).toHaveClass('status')
})

test('a turn that ended well says "done" in the top bar, as its agents, its row in the turn list and the Conversations list do', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => new Response(JSON.stringify({ held: false, running: 0, stopped: [] }))),
  )
  const { container } = render(
    <RunStatus
      conv={convState({ runs: [run('r', 'completed')], agents: [agent('r', 'completed')] })}
      connection="open"
      board={{ conversations: [] } as unknown as Board}
      every={60_000}
      onOpen={() => {}}
      onChats={() => {}}
      projectId={null}
    />,
  )
  await waitFor(() =>
    expect(container.querySelector('.now-ok .now-words')).toHaveTextContent(
      new RegExp(`^${AGENT_STATUS.completed[0]}$`, 'i'),
    ),
  )
})
