import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { BacklogTask } from '../api/types'
import { useApp } from '../state/store'
import { agent, command, conversation, convState, question, run } from '../test-fixtures'
import { WaitingList } from './MessageList'
import { decidedOf, waitingOf } from './waiting'
import { OPEN_DECISIONS, decidedSentence } from '../ready/decisionLog'
import { DecidedChip, DecidedLine } from './DecidedLine'

/** K-vekil-karar: "When you're away" in the chat's settings, and "Decided for you" in Ready for you - a project's chat
 *  says it in one line (its decisions are on the Ready for you page: ready/decisions.test.tsx); a chat with no folder,
 *  which has no decision log, keeps its box, tested here. */
const plainChat = { ...conversation, project_id: null }
const boxState = (over: Parameters<typeof convState>[0] = {}) => convState({ conversation: plainChat, ...over })

const lead = agent('r', 'running', { id: 'lead', name: 'Lead', depth: 0 })
const writer = agent('r', 'running', {
  id: 'spec',
  name: 'Spec writer',
  role_name: 'Spec writer',
  depth: 1,
  parent_agent_id: 'lead',
})
const tester = agent('r', 'completed', {
  id: 'tester',
  name: 'Tester',
  role_name: 'Tester',
  depth: 1,
  parent_agent_id: 'lead',
})
const decided = (id: string, over: Parameters<typeof question>[2]) =>
  question(id, 'r', {
    status: 'answered',
    answered_at: '2026-10-27T02:10:00Z',
    lead_why: 'The spec says newest first; by date matches it.',
    ...over,
  })
const state = boxState({
  runs: [run('r', 'running')],
  agents: [lead, writer, tester],
  questions: [
    decided('sort', {
      agent_id: 'spec',
      question: 'sort the list by date or by name?',
      options: ['by date', 'by name'],
      answer: 'by date',
    }),
    decided('ask', {
      agent_id: 'lead',
      leave: true,
      question: 'Ask me · Write the spec: Go on or Ask for changes?',
      options: ['Go on', 'Ask for changes', 'Stop'],
      answer: 'Go on',
      answered_at: '2026-10-27T02:40:00Z',
    }),
    decided('slow', { agent_id: 'tester', question: 'run the slow tests too?', options: ['Yes', 'No'], answer: 'No' }),
    decided('seen', { agent_id: 'spec', seen_at: '2026-10-27T08:00:00Z' }),
  ],
})
const known = { roles: [], providers: [] }
const on = {
  onOpenChange: vi.fn(),
  onDecide: vi.fn(),
  onDecideCommand: vi.fn(async () => {}),
  onDecideWeb: vi.fn(),
  onSelectAgent: vi.fn(),
  onDecideSpawn: vi.fn(),
  onDecideRole: vi.fn(),
  onDecideMerge: vi.fn(async () => {}),
  onAnswer: vi.fn(async () => {}),
}

afterEach(() => vi.restoreAllMocks())

test('what the Lead decided and you did not say OK to is to look at, not waiting', () => {
  expect(decidedOf(state).map(q => q.id)).toEqual(['sort', 'ask', 'slow'])
  // (answered only: one cut short, or asked again since - a Go on superseded - is no decision)
  const cut = boxState({
    ...state,
    questions: ['pending', 'interrupted', 'superseded'].map(status => decided(status, { status: status as 'pending' })),
  })
  expect(decidedOf(cut)).toEqual([])
  expect(waitingOf(state)).toEqual([])
})

test('Decided for you: what was asked, what the Lead chose and why, with its count and times', () => {
  render(<WaitingList state={state} on={on} onDecidePlan={vi.fn()} known={known} />)
  const section = screen.getByRole('region', { name: /^Decided for you/ })
  expect(within(section).getByText(/^3 · /)).toBeInTheDocument()
  expect(within(section).getByText('Spec writer asked: sort the list by date or by name?')).toBeInTheDocument()
  expect(within(section).getAllByText('by date')[0].closest('div')).toHaveTextContent('Orchestrator chose by date')
  expect(within(section).getAllByText('“The spec says newest first; by date matches it.”')).toHaveLength(3)
  // (an old row - before 0.2.1 - has OK only, and says why in one line)
  expect(within(section).getAllByText(/^can't be changed here: answered for you before 0\.2\.1/)).toHaveLength(3)
  expect(screen.queryByText('Nothing waits for you.')).toBeNull()
})

test('the box says who decided each, as Ready for you’s Decided for you does', () => {
  render(<WaitingList state={state} on={on} onDecidePlan={vi.fn()} known={known} />)
  const section = screen.getByRole('region', { name: /^Decided for you/ })
  expect(
    within(section)
      .getAllByText('Orchestrator')
      .map(who => who.className),
  ).toEqual(['decided-who', 'decided-who', 'decided-who'])
  // (a chat with no folder: no line, no way to a log it has not)
  expect(screen.queryByRole('button', { name: 'Open in Ready for you' })).toBeNull()
})

test('a project’s chat says it in one line - no box -, and Ready for you opens at its Decided for you', async () => {
  const inProject = convState({ ...state, conversation })
  // (K1: the project's count - Not seen's, every chat's - not this chat's three)
  useApp.setState({
    board: { limit: null, running: 0, conversations: [], conflicts: [], backlog_waiting: 0, decided: 5 },
  })
  render(<WaitingList state={inProject} on={on} onDecidePlan={vi.fn()} known={known} />)
  expect(screen.queryByRole('region', { name: /Decided for you/ })).toBeNull()
  expect(screen.getByText('5 things were decided for you in this project.')).toBeInTheDocument()
  const asked = vi.fn()
  window.addEventListener(OPEN_DECISIONS, asked)
  await userEvent.click(screen.getByRole('button', { name: 'Open in Ready for you' }))
  window.removeEventListener(OPEN_DECISIONS, asked)
  // (the page's App opens Ready for you, its Decided for you in view)
  expect(asked).toHaveBeenCalledTimes(1)
})

test('beside the chat’s tabs it is "5 decided for you": the whole sentence its title and description; shown as the line is - a project’s chat, something decided', async () => {
  const board = { limit: null, running: 0, conversations: [], conflicts: [], backlog_waiting: 0, decided: 5 }
  useApp.setState({ board })
  const inProject = convState({ ...state, conversation })
  const { container, rerender } = render(<DecidedChip conv={inProject} />)
  const chip = screen.getByRole('button', { name: '5 decided for you' })
  const said = '5 things were decided for you in this project. Open in Ready for you'
  expect(chip).toHaveAttribute('title', said)
  expect(chip).toHaveAccessibleDescription(said)
  const asked = vi.fn()
  window.addEventListener(OPEN_DECISIONS, asked)
  await userEvent.click(chip)
  window.removeEventListener(OPEN_DECISIONS, asked)
  expect(asked).toHaveBeenCalledTimes(1)
  // (what waits here besides is in its sentence)
  const asks = convState({
    conversation,
    runs: [run('r', 'waiting_approval')],
    commands: [command('k', 'r', { status: 'proposed' })],
  })
  rerender(<DecidedChip conv={asks} />)
  expect(screen.getByRole('button', { name: '5 decided for you' })).toHaveAccessibleDescription(
    '5 things were decided for you in this project and 1 waits for you here. Open in Ready for you',
  )
  // A chat with no folder has no decision log to open: nothing; nor where nothing was decided.
  rerender(<DecidedChip conv={state} />)
  expect(container).toBeEmptyDOMElement()
  act(() => useApp.setState({ board: { ...board, decided: 0 } }))
  rerender(<DecidedChip conv={inProject} />)
  expect(container).toBeEmptyDOMElement()
})

test('the line counts what was decided and what waits besides, and is not there where nothing was decided', () => {
  useApp.setState({ board: null })
  expect(decidedSentence(3, 2)).toBe('3 things were decided for you in this project and 2 wait for you here.')
  expect(decidedSentence(1, 1)).toBe('1 thing was decided for you in this project and 1 waits for you here.')
  const quiet = convState({ conversation, runs: [run('r', 'running')] })
  const { container } = render(<DecidedLine conv={quiet} />)
  expect(container).toBeEmptyDOMElement()
  // (E1, K5: a watched chat's card alone is no "while you were away" - it has its own count and card)
  const asks = convState({
    conversation,
    runs: [run('r', 'waiting_approval')],
    commands: [command('k', 'r', { status: 'proposed' })],
  })
  expect(waitingOf(asks)).toHaveLength(1)
  const { container: one } = render(<DecidedLine conv={asks} />)
  expect(one).toBeEmptyDOMElement()
})

test('an old row has OK alone - no Change: the Orchestrator answers no card or question for you since k-soru-2', async () => {
  const ok = vi.spyOn(useApp.getState(), 'decidedOk').mockResolvedValue()
  render(<WaitingList state={state} on={on} onDecidePlan={vi.fn()} known={known} />)
  const [, , slow] = screen
    .getAllByRole('button', { name: 'OK' })
    .map(button => button.closest('.decided-item') as HTMLElement)
  expect(screen.queryByRole('button', { name: /Change/ })).toBeNull()
  await userEvent.click(within(slow).getByRole('button', { name: 'OK' }))
  expect(ok).toHaveBeenCalledWith('slow')
})

test('with nothing decided and nothing waiting, nothing waits', () => {
  render(<WaitingList state={boxState({ runs: [run('r', 'running')] })} on={on} onDecidePlan={vi.fn()} known={known} />)
  expect(screen.getByText('Nothing waits for you.')).toBeInTheDocument()
  expect(screen.queryByRole('region', { name: /Decided for you/ })).toBeNull()
})

test('a night past midnight reads from its first time to its last', () => {
  const at = (day: number, hour: number, minute: number) => new Date(2026, 9, day, hour, minute).toISOString()
  const night = boxState({
    runs: [run('r', 'running')],
    agents: [lead, writer],
    questions: [
      decided('late', { agent_id: 'spec', options: ['a', 'b'], answer: 'a', answered_at: at(27, 2, 40) }),
      decided('early', { agent_id: 'spec', options: ['a', 'b'], answer: 'b', answered_at: at(26, 23, 30) }),
    ],
  })
  render(<WaitingList state={night} on={on} onDecidePlan={vi.fn()} known={known} />)
  expect(screen.getByText('2 · 23:30–02:40')).toBeInTheDocument()
})

test('a follow-up task the Orchestrator decided at Full auto: OK keeps its word, Change undoes it', async () => {
  const po = (lead: 'add' | 'no') => ({
    chat: state.conversation.id,
    why: 'the parser tests',
    lead,
    lead_why: `It said ${lead}.`,
    seen: false,
    injection: [],
  })
  const task = (id: string, status: 'todo' | 'proposed' | 'doing', lead: 'add' | 'no'): BacklogTask => ({
    id,
    title: id,
    detail: null,
    criteria: null,
    priority: 'normal',
    status,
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
    po: po(lead),
  })
  useApp.setState({
    backlog: [
      task('tests', 'todo', 'add'),
      task('help', 'proposed', 'no'),
      task('docs', 'doing', 'add'),
      { ...task('other', 'todo', 'add'), po: { ...po('add'), chat: 'elsewhere' } },
    ],
  })
  const seen = vi.spyOn(useApp.getState(), 'seenTask').mockResolvedValue()
  const decide = vi.spyOn(useApp.getState(), 'decideTask').mockResolvedValue()
  render(
    <WaitingList
      state={boxState({ runs: [run('r', 'running')], agents: [lead] })}
      on={on}
      onDecidePlan={vi.fn()}
      known={known}
    />,
  )
  const section = screen.getByRole('region', { name: /Decided for you/ })
  expect(within(section).getByText('3')).toBeInTheDocument() // (this chat's only; no times)
  const [tests, help, docs] = within(section)
    .getAllByRole('button', { name: 'OK' })
    .map(button => button.closest('.decided-item') as HTMLElement)
  expect(tests).toHaveTextContent('The Scout proposed a To-do task: tests')
  expect(tests).toHaveTextContent('Orchestrator chose Add')
  expect(tests).toHaveTextContent('“It said add.”')
  await userEvent.click(within(tests).getByRole('button', { name: 'OK' }))
  expect(seen).toHaveBeenCalledWith('tests')
  await userEvent.click(within(tests).getByRole('button', { name: 'Change → Reject' }))
  expect(decide).toHaveBeenLastCalledWith('tests', 'reject') // (its title remembered, not proposed again)
  // one said no to: OK lets it go, Change adds it
  await userEvent.click(within(help).getByRole('button', { name: 'OK' }))
  expect(decide).toHaveBeenLastCalledWith('help', 'reject')
  await userEvent.click(within(help).getByRole('button', { name: 'Change → Add' }))
  expect(decide).toHaveBeenLastCalledWith('help', 'approve')
  // started since: no taking it off from here
  expect(within(docs).queryByRole('button', { name: /Change/ })).toBeNull()
  expect(within(docs).getByText("can't be undone: it has started")).toBeInTheDocument()
  useApp.setState({ backlog: null })
})

test('a record of the check of your words (gone in 0.2.0) kept from before is no row under Decided for you', () => {
  const judged = {
    kind: '' as const,
    verdict: 'run' as const,
    quote: 'You may delete build/ and dist/.',
    source: 'rules' as const,
    why: 'It names build/.',
    model: 'Fast · quick',
    seen: false,
  }
  const commands = [
    command('c1', 'r', { agent_id: 'lead', command: 'rm -rf build', judged }),
    command('c2', 'r', { status: 'refused', judged: { ...judged, kind: 'words', verdict: 'refuse' } }),
    // (Full auto's judge's, not refused: it ran, or you said on its card)
    command('c5', 'r', { judged: { ...judged, kind: 'risk', verdict: 'fine', quote: '', source: '' } }),
    command('c6', 'r', { judged: { ...judged, kind: 'risk', verdict: 'risky', quote: '', source: '' } }),
  ]
  render(
    <WaitingList
      state={boxState({ runs: [run('r', 'running')], agents: [lead], commands })}
      on={on}
      onDecidePlan={vi.fn()}
      known={known}
    />,
  )
  expect(screen.queryByRole('region', { name: /Decided for you/ })).toBeNull()
})

test('a command Full auto’s judge refused waits under Decided for you with its sentence until OK', async () => {
  const judged = {
    kind: 'risk' as const,
    verdict: 'refuse' as const,
    quote: '',
    source: '' as const,
    why: 'It sends .env away.',
    model: 'Fast · quick',
    seen: false,
  }
  const refused = command('c1', 'r', { agent_id: 'lead', command: 'python gen.py', status: 'refused', judged })
  const asked = vi.fn(
    async () => new Response(JSON.stringify({ ...refused, judged: { ...judged, seen: true } }), { status: 200 }),
  )
  vi.stubGlobal('fetch', asked)
  render(
    <WaitingList
      state={boxState({ runs: [run('r', 'running')], agents: [lead], commands: [refused] })}
      on={on}
      onDecidePlan={vi.fn()}
      known={known}
    />,
  )
  const section = screen.getByRole('region', { name: /Decided for you/ })
  const item = within(section).getByRole('button', { name: 'OK' }).closest('.decided-item') as HTMLElement
  expect(item).toHaveTextContent('KOLONİ did not run python gen.py for Lead')
  // (who decided, then its sentence, quoted: the judge's words, not KOLONİ's)
  expect(within(item).getByText("KOLONİ's judge")).toHaveClass('decided-who')
  expect(item).toHaveTextContent('“It sends .env away.”')
  expect(item).not.toHaveTextContent('Your rule')
  await userEvent.click(within(item).getByRole('button', { name: 'OK' }))
  expect(asked).toHaveBeenCalledWith('/api/commands/c1/seen', expect.objectContaining({ method: 'POST' }))
  vi.unstubAllGlobals()
})
