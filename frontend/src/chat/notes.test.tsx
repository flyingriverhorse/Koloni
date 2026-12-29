import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { AgentWindow } from '../agents/AgentWindow'
import { ROLE_TOOLS } from '../agents/roleTools'
import { EVENT_TYPES } from '../api/sse'
import type { ChannelMessage } from '../api/types'
import { type Node, type NodeProps, ReactFlowProvider } from '@xyflow/react'
import { deriveGraph } from '../canvas/deriveGraph'
import type { SharedData } from '../canvas/sharedColumn'
import { SharedNode } from '../canvas/SharedNode'
import { foldGraph } from '../canvas/foldGraph'
import { ChannelPanel } from './ChannelPanel'
import { ChatPanel } from './ChatPanel'
import { MessageList } from './MessageList'
import { applyEvent, fromSnapshot } from '../state/applyEvent'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, assistantMessage, convState, handedNote, note, openAgentFold, run, userMessage } from '../test-fixtures'

// The Lead opened a Coder and a Tester. The Tester wrote a note; the Coder and the Lead
// were handed it. Then the user wrote one (as they could before 0.2.5), which only the Coder was handed.
const first = note('n1', 'r', { agent_id: 'tester', content: 'hello.py is mine' })
const second = note('n2', 'r', {
  agent_id: null,
  content: 'Leave the tests alone.',
  created_at: '2026-10-05T10:07:09Z',
})
const state = convState({
  runs: [run('r', 'running')],
  agents: [
    agent('r', 'running', { id: 'lead' }),
    agent('r', 'running', { id: 'coder', parent_agent_id: 'lead', role_name: 'Coder', depth: 1 }),
    agent('r', 'completed', { id: 'tester', parent_agent_id: 'lead', role_name: 'Tester', depth: 1 }),
  ],
  messages: [
    userMessage('r', 'fix it'),
    handedNote(first, 'coder'),
    handedNote(first, 'lead'),
    { ...assistantMessage('m1', 'r', 'Working on it.'), agent_id: 'lead' },
    { ...assistantMessage('k1', 'r', 'I leave hello.py alone.'), agent_id: 'coder' },
    handedNote(second, 'coder'),
  ],
  boardPosts: [first, second],
})

const handlers = {
  onRemoveQueued: () => {},
  onOpenChange: () => {},
  onDecide: async () => {},
}

afterEach(() => resetStoreForTests())

test('the notebook is in the snapshot, and a new note arrives as an event', () => {
  const snapshot = { board_posts: [first], last_event_id: 4 } as Parameters<typeof fromSnapshot>[0]
  let s = fromSnapshot(snapshot)
  expect(s.boardPosts).toEqual([first])
  expect(EVENT_TYPES).toContain('board.posted')
  s = applyEvent(s, 5, 'board.posted', second)
  s = applyEvent(s, 5, 'board.posted', second)
  expect(s.boardPosts).toEqual([first, second])
})

test('a role can be given the two notebook tools', () => {
  const hints = Object.fromEntries(ROLE_TOOLS.map(tool => [tool.name, tool.hint]))
  expect(hints.post_note).toBe('leave notes on the shared notebook')
  expect(hints.read_notes).toBe('read the shared notebook')
  // in the order the server keeps them: the backlog's tiles (63b) before the notebook, the two memory tools after
  // (slice 17)
  expect(ROLE_TOOLS.map(tool => tool.name).slice(-7)).toEqual([
    'read_backlog',
    'add_task',
    'change_task',
    'post_note',
    'read_notes',
    'remember',
    'recall',
  ])
})

// --- a note handed to an agent is not something one agent said to another ------------

test('the chat leaves out the notes the lead was handed, and does not count them', () => {
  const { container, unmount } = render(<MessageList {...handlers} state={state} />)
  expect(screen.getByText('Working on it.')).toBeInTheDocument()
  expect(screen.queryByText('hello.py is mine')).not.toBeInTheDocument()
  expect(container.querySelector('.msg-from')).toBeNull()
  unmount()

  useApp.setState({ conv: state })
  render(<ChatPanel />)
  // what you asked and what the lead said
  expect(document.querySelector('.chat-count')).toHaveTextContent(/^2$/)
})

test('a note left for one agent is not taken as delivered because the notebook said the same', () => {
  // The Tester also left the Coder a note of its own, in the same words; that one waits.
  const left: ChannelMessage = {
    id: 'c1',
    run_id: 'r',
    from_agent_id: 'tester',
    to_agent_id: 'coder',
    kind: 'note',
    content: 'hello.py is mine',
    created_at: '2026-10-05T10:00:05Z',
  }
  const waiting = { ...handedNote(first, 'coder'), id: 'w1', board_post_id: null, delivered_at: null }
  render(<ChannelPanel state={{ ...state, channelMessages: [left], messages: [...state.messages, waiting] }} />)
  expect(screen.getByText('Tester → Coder · note · not delivered')).toBeInTheDocument()
})

test('the raw steps of an agent show the notes it was handed as notes, as its story does', async () => {
  render(
    <AgentWindow state={state} agentId="coder" onClose={() => {}} onOpenChange={() => {}} onSelectAgent={() => {}} />,
  )
  const steps = await openAgentFold('Every step as recorded')
  expect(within(steps).getByText('I leave hello.py alone.')).toBeInTheDocument()
  // never as its own words: whose note it is, over it
  expect(within(steps).getByText('note from the notebook, written by Tester')).toBeInTheDocument()
  expect(within(steps).getByText('note from the notebook, written by you')).toBeInTheDocument()
})

test('an agent’s window shows each note it was handed, and who wrote it', () => {
  render(
    <AgentWindow state={state} agentId="coder" onClose={() => {}} onOpenChange={() => {}} onSelectAgent={() => {}} />,
  )
  expect(screen.getByRole('heading', { name: 'Got a note from the notebook, by Tester' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Got a note from the notebook, by you' })).toBeInTheDocument()
  expect(screen.queryByRole('heading', { name: /^Got a message from/ })).not.toBeInTheDocument()
  const text = document.body.textContent ?? ''
  const order = ['hello.py is mine', 'I leave hello.py alone.', 'Leave the tests alone.']
  expect(order.map(piece => text.indexOf(piece)).every((at, i, all) => at >= 0 && (i === 0 || at > all[i - 1]))).toBe(
    true,
  )
})

// --- the canvas ---------------------------------------------------------------------

test('K-shared-bagli: on the canvas each agent’s notes are on its card - the newest two, then how many more; yours beside the Lead', () => {
  const more = ['check.py is mine too', 'and lint.py', 'and the docs'].map((content, at) =>
    note(`n${at + 3}`, 'r', { agent_id: 'tester', content }),
  )
  const { nodes, edges } = deriveGraph({ ...state, boardPosts: [first, second, ...more] })
  const block = (id: string) => nodes.find(n => n.id === id)?.data as SharedData | undefined
  // (No team: a card for each agent that used something, joined to its box by a dotted line; the Lead's and yours beside the Lead, with none.)
  expect(nodes.filter(n => n.kind === 'shared').map(n => n.id)).toEqual(['shared:r:top', 'shared:r:agent:tester'])
  expect(block('shared:r:top')?.rows.map(row => row.text)).toEqual(['You: “Leave the tests alone.”'])
  expect(block('shared:r:agent:tester')?.rows.map(row => [row.kind, row.text])).toEqual([
    ['notebook', '“and lint.py”'],
    ['notebook', '“and the docs”'],
    ['more', '+2 more notes'],
  ])
  // (On hover: who wrote it, when, and all of it; its turn too where its topic numbers it.)
  expect(block('shared:r:agent:tester')?.rows[0].title).toMatch(/^Tester · [^·]+ · to the notebook\nand lint.py$/)
  expect(edges.filter(e => e.shared)).toEqual([
    {
      id: 'shared:shared:r:top',
      source: 'agent:lead',
      target: 'shared:r:top',
      active: false,
      shared: { colour: 'var(--accent)', dotted: false },
    },
    {
      id: 'shared:shared:r:agent:tester',
      source: 'agent:tester',
      target: 'shared:r:agent:tester',
      active: false,
      shared: { colour: 'var(--accent)', dotted: true },
    },
  ])
  // Folded, the writer's box is still there for its line.
  expect(foldGraph({ nodes, edges }, { 'agent:tester': false }).edges.some(e => e.shared)).toBe(true)
})

test('a turn that used nothing has no card - KOLONİ’s own note is in Talk only - and each turn has its own', () => {
  expect(deriveGraph({ ...state, boardPosts: [] }).nodes.some(n => n.kind === 'shared')).toBe(false)
  const ended = note('n8', 'r', { agent_id: null, koloni: true, content: 'Waits for you: the plan.' })
  expect(deriveGraph({ ...state, boardPosts: [ended] }).nodes.some(n => n.kind === 'shared')).toBe(false)
  const two = {
    ...state,
    runs: [run('r', 'completed'), run('s', 'running')],
    agents: [...state.agents, agent('s', 'running')],
    messages: [...state.messages, userMessage('s', 'and now?')],
    boardPosts: [first, note('n9', 's', { agent_id: null, content: 'Second turn.' })],
  }
  expect(
    deriveGraph(two)
      .nodes.filter(n => n.kind === 'shared')
      .map(n => n.runId),
  ).toEqual(['r', 's'])
})

// --- in Talk (0.2.5: there is no Notes tab) ------------------------------------------------------

const at = (time: string) => `2026-10-05T${time}Z`
const talked = (from: string, to: string, kind: ChannelMessage['kind'], content: string, created_at: string) => ({
  id: `${kind}-${from}`,
  run_id: 'r',
  from_agent_id: from,
  to_agent_id: to,
  kind,
  content,
  created_at,
})
const heads = () => Array.from(document.querySelectorAll('.channel-head > :first-child')).map(el => el.textContent)

test('a note stands in Talk among the tasks and the reports, in the order of time; an old one of yours too, as you wrote it', () => {
  const mine = { ...second, content: 'Leave **tests** alone.\nAll.' }
  render(
    <ChannelPanel
      state={{
        ...state,
        boardPosts: [{ ...first, content: 'hello.py is **mine**' }, mine],
        channelMessages: [
          talked('lead', 'tester', 'task', 'Test it', at('10:00:01')),
          talked('tester', 'lead', 'report', 'It works.', at('10:05:00')),
        ],
      }}
    />,
  )
  expect(heads()).toEqual([
    'Orchestrator → Tester · task',
    'Tester → everyone · note',
    'Tester → Orchestrator · report',
    'You → everyone · note',
  ])
  expect(screen.getByText('mine').tagName).toBe('STRONG')
  expect(screen.getByText(/^Leave \*\*tests\*\* alone\./)).toHaveClass('said-plain')
})

test('a round’s result of /evolve is KOLONİ’s in Talk; its note of where a turn ended is in no tab, and nothing counts it', async () => {
  const ofKoloni = (id: string, created_at: string, content: string) =>
    note(id, 'r', { agent_id: null, koloni: true, content, created_at })
  const ended = {
    ...state,
    runs: [{ ...run('r', 'completed'), ended_at: at('10:09:00') }],
    // (a round can come after its answer's end: its agents went on)
    boardPosts: [
      ofKoloni('k1', at('10:09:01'), 'This turn is done.'),
      ofKoloni('k2', at('10:12:00'), 'Evolve round 1 of 3 (/evolve): best 80.'),
    ],
  }
  useApp.setState({ conv: ended })
  render(<ChatPanel />)
  expect(screen.queryByRole('tab', { name: /Notes/ })).toBeNull()
  await userEvent.click(await screen.findByRole('tab', { name: /^Talk\s*1$/ }))
  expect(heads()).toEqual(['KOLONİ → everyone · note'])
  expect(screen.getByText('Evolve round 1 of 3 (/evolve): best 80.')).toBeInTheDocument()
  expect(screen.queryByText('This turn is done.')).toBeNull()
})

test('a note’s row on the canvas opens Talk at that note, whole', async () => {
  // (jsdom lays nothing out: each box says it holds more than it shows.)
  const tall = vi.spyOn(HTMLElement.prototype, 'scrollHeight', 'get').mockReturnValue(400)
  const inView = vi.fn()
  HTMLElement.prototype.scrollIntoView = inView
  const data = deriveGraph(state).nodes.find(n => n.id === 'shared:r:agent:tester')!.data as SharedData
  render(
    <ReactFlowProvider>
      <SharedNode
        {...({ id: 'shared:r:agent:tester', data, selected: false } as unknown as NodeProps<
          Node<SharedData & Record<string, unknown>>
        >)}
      />
    </ReactFlowProvider>,
  )
  const row = screen.getByRole('button', { name: '“hello.py is mine” - open it on the Talk tab' })
  expect(row).toHaveAttribute('title', expect.stringContaining('hello.py is mine'))
  useApp.setState({ conv: state })
  render(<ChatPanel />)
  await userEvent.click(row)
  const there = document.getElementById('note-n1')!
  expect(there).toHaveTextContent('Tester → everyone · note')
  await waitFor(() => expect(there).toHaveFocus())
  expect(inView.mock.contexts).toContain(there)
  expect(within(there).getByRole('button', { name: 'Show less of Tester’s note' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Show all of your note' })).toHaveAttribute('aria-expanded', 'false')
  tall.mockRestore()
  Reflect.deleteProperty(HTMLElement.prototype, 'scrollIntoView')
})
