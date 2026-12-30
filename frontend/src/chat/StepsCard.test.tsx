import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { Run, ToolCall } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'
import { StepsLine } from './StepsCard'
import { pinnedSteps, stepLists } from './stepList'

afterEach(cleanup)

const steps = (...marks: string[]) =>
  JSON.stringify({ steps: marks.map((status, i) => ({ step: `Step ${i + 1}`, status })) })
const [DONE, NOW, NEXT] = ['completed', 'inProgress', 'pending']

let seq = 0
const plan = (id: string, runId: string, marks: string[], over: Partial<ToolCall> = {}) =>
  toolCall(id, runId, 'update_plan', 'succeeded', steps(...marks), { seq: ++seq, message_id: `m-${id}`, ...over })

/** One answer "r" that showed its steps twice, a file read between; the second time as `marks`. */
const chat = (status: Run['status'], marks: string[], over: Partial<ConvState> = {}) =>
  convState({
    runs: [run('r', status, { ended_at: status === 'running' ? null : '2026-10-05T10:05:00Z' })],
    agents: [agent('r', status === 'running' ? 'running' : 'completed')],
    messages: [
      userMessage('r', 'Add a dark mode'),
      assistantMessage('m-p1', 'r', 'I will add it.'),
      assistantMessage('m-c', 'r', ''),
      assistantMessage('m-p2', 'r', ''),
      assistantMessage('end', 'r', 'Dark mode is in.'),
    ],
    toolCalls: [
      plan('p1', 'r', [NOW, NEXT, NEXT, NEXT]),
      toolCall('c', 'r', 'read_file', 'succeeded', '{"path":"a.py"}', { seq: ++seq, message_id: 'm-c' }),
      plan('p2', 'r', marks),
    ],
    ...over,
  })

/** The chat's messages and the line over its message box, as ChatPanel has both. */
const both = (state: ConvState) => (
  <>
    <MessageList state={state} onRemoveQueued={() => {}} onOpenChange={() => {}} onDecide={async () => {}} />
    <StepsLine conv={state} />
  </>
)
const pinned = () => screen.queryByRole('button', { name: /^Steps:/ })
const inChat = (container: HTMLElement) => Array.from(container.querySelectorAll('details.step-list'))

test('at work: one line over the message box, closed; in the answer one quiet line, and no row of the tool', async () => {
  const { container } = render(both(chat('running', [DONE, DONE, NOW, NEXT])))
  const line = pinned()!
  expect(line).toHaveTextContent('2 of 4 done')
  expect(line).toHaveTextContent('Step 3')
  expect(line).toHaveAttribute('aria-expanded', 'false')
  expect(line.querySelector('.spin')).not.toBeNull()
  const [quiet, ...more] = inChat(container)
  expect(more).toEqual([])
  expect(quiet).not.toHaveAttribute('open')
  expect(quiet.querySelector('summary')).toHaveTextContent(/^Steps · 2 of 4 done$/)
  expect(screen.queryByText(/update_plan/)).toBeNull()
  // (a step whose one call was the list leaves no empty place)
  expect(Array.from(container.querySelectorAll('.msg-group')).filter(one => !one.childElementCount)).toEqual([])
})

test("a list nobody has agreed to is none of the chat's, till something of it is done", () => {
  const shown = (status: Run['status'], after: string[], marks = [NEXT, NEXT], over: Partial<Run> = {}) =>
    stepLists(
      convState({
        runs: [run('r', status, over)],
        agents: [agent('r', status === 'running' ? 'running' : 'completed')],
        messages: [userMessage('r', 'Add a dark mode')],
        toolCalls: [
          plan('p1', 'r', marks),
          ...after.map((name, i) => toolCall(`c${i}`, 'r', name, 'succeeded', '{}', { seq: ++seq })),
        ],
      }),
    ).lists.size
  // On its way to the card, stopped before it, or the card refused.
  expect(shown('running', [])).toBe(0)
  expect(shown('running', ['agree_first'])).toBe(0)
  expect(shown('cancelled', [])).toBe(0)
  expect(shown('completed', ['agree_first'])).toBe(0)
  // Its work goes on, one is begun, the answer only said what it means to do, or the plan was approved before.
  expect(shown('running', ['read_file'])).toBe(1)
  expect(shown('completed', ['agree_first', 'write_file'])).toBe(1)
  expect(shown('cancelled', [], [NOW, NEXT])).toBe(1)
  expect(shown('completed', [])).toBe(1)
  expect(shown('running', [], [NEXT, NEXT], { by_user: false })).toBe(1)
})

test('the line opens its list, closes it by a second press or Escape - never the chat -, and stays as it is in that chat', async () => {
  const onChat = vi.fn()
  const at = (state: ConvState) => (
    <div onKeyDown={onChat}>
      <StepsLine conv={state} />
    </div>
  )
  const state = chat('running', [DONE, NOW, NEXT])
  const { rerender } = render(at(state))
  await userEvent.click(pinned()!)
  const list = screen.getByRole('region', { name: 'Steps' })
  expect(within(list).getAllByRole('listitem')[1]).toHaveTextContent('Step 2at work on it')
  await userEvent.click(pinned()!)
  expect(screen.queryByRole('region', { name: 'Steps' })).toBeNull()
  await userEvent.click(pinned()!)
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('region', { name: 'Steps' })).toBeNull()
  expect(pinned()).toHaveFocus()
  expect(onChat.mock.calls.filter(([event]) => event.key === 'Escape')).toEqual([])
  await userEvent.click(pinned()!)
  rerender(at({ ...state, conversation: { ...state.conversation, id: 'another' } }))
  expect(pinned()).toHaveAttribute('aria-expanded', 'false')
  rerender(at(state))
  expect(pinned()).toHaveAttribute('aria-expanded', 'true')
})

test('done: the line over the box goes, the quiet one stays, opened by a click, before the answer', async () => {
  render(both(chat('completed', [DONE, DONE, DONE, DONE])))
  expect(pinned()).toBeNull()
  const line = screen.getByText('4 of 4 steps done')
  const card = line.closest('details')!
  expect(card).not.toHaveAttribute('open')
  await userEvent.click(line)
  expect(card).toHaveAttribute('open')
  expect(card.compareDocumentPosition(screen.getByText('Dark mode is in.'))).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  expect(screen.getByText(/^Completed 2 steps/)).toBeInTheDocument() // (its words and the file read)
})

test('all done while the answer still writes: the line stays till it is over', () => {
  render(both(chat('running', [DONE, DONE])))
  expect(pinned()).toHaveTextContent('2 of 2 done')
  expect(pinned()!.querySelector('.spin')).toBeNull()
})

test.each([
  ['cancelled', 'Stopped · 2 of 4 steps ticked'],
  ['failed', 'Stopped · 2 of 4 steps ticked'],
  ['interrupted', 'Stopped · 2 of 4 steps ticked'],
  ['completed', '2 of 4 steps ticked'],
] as const)(
  '%s with steps left: how many are ticked, and which are not - never undone, never at work',
  (status, words) => {
    const { container } = render(both(chat(status, [DONE, DONE, NOW, NEXT])))
    expect(pinned()).toBeNull()
    const [quiet] = inChat(container)
    expect(quiet.querySelector('summary')).toHaveTextContent(`${words}Not ticked: Step 3 · Step 4`)
    expect(quiet.querySelector('.spin')).toBeNull()
    expect(quiet.querySelectorAll('li')[2]).toHaveTextContent('Step 3not ticked')
  },
)

test('while the answer only waits for the user, no ring turns and nobody is said to be at work', () => {
  const state = chat('waiting_approval', [DONE, NOW, NEXT])
  render(both({ ...state, agents: [agent('r', 'waiting')] }))
  expect(pinned()).toHaveTextContent('1 of 3 done')
  expect(pinned()!.querySelector('.spin')).toBeNull()
  expect(pinned()!.querySelector('.steps-line-who')).toBeEmptyDOMElement()
})

test('an answer whose plan is on its card has no steps beside it, nor rows of them', () => {
  const state = chat('completed', [DONE, NOW, NEXT])
  const onCard = { text: '1. A\n2. B', status: 'proposed' as const, model_id: 'm', strongest: false }
  const { calls, lists } = stepLists({ ...state, runs: state.runs.map(one => ({ ...one, plan: onCard })) })
  expect(lists.size).toBe(0)
  expect(calls.some(call => call.name === 'update_plan')).toBe(false)
})

const child = (id: string, runId: string, status: 'running' | 'completed') =>
  agent(runId, status, {
    id,
    name: id,
    role_name: 'Coder',
    parent_agent_id: runId,
    depth: 1,
    started_at: new Date(Date.now() - 130_000).toISOString(),
  })

test('an agent that works on after the answer keeps the line, named in it with its time', () => {
  const state = chat('completed', [DONE, DONE, NOW, NEXT])
  render(both({ ...state, agents: [...state.agents, child('Coder', 'r', 'running'), child('Old', 'r', 'completed')] }))
  expect(pinned()!.querySelector('.steps-line-who')).toHaveTextContent(/^Coder · 2m 1\ds$/)
  expect(pinned()!.querySelector('.spin')).not.toBeNull()
})

test('one list a request: an answer a report woke goes on with it, ticked or not', () => {
  const state = chat('completed', [NOW, NEXT, NEXT])
  const woken = run('w', 'running', { woken: true, woken_by: 'r', by_user: false })
  const on = {
    ...state,
    runs: [...state.runs, woken],
    agents: [...state.agents, agent('w', 'running')],
    messages: [...state.messages, assistantMessage('m-w', 'w', 'The colours are in.')],
  }
  const lists = (conv: ConvState) =>
    [...stepLists(conv).lists].map(([id, list]) => [id, list.look, list.steps.map(one => one.status)])
  expect(lists(on)).toEqual([['p1', 'working', [NOW, NEXT, NEXT]]])
  const own = { ...on, toolCalls: [...on.toolCalls, plan('p3', 'w', [DONE, NOW, NEXT])] }
  expect(lists(own)).toEqual([['p1', 'working', [DONE, NOW, NEXT]]])
  const { container } = render(both(own))
  expect(pinned()).toHaveTextContent('1 of 3 done')
  expect(inChat(container)).toHaveLength(1)
  const over = (conv: ConvState, status: Run['status']) => ({ ...conv, runs: [state.runs[0], { ...woken, status }] })
  expect(lists(over(on, 'completed'))).toEqual([['p1', 'over', [NOW, NEXT, NEXT]]]) // (never ticked by itself)
  expect(lists(over(own, 'failed'))).toEqual([['p1', 'stopped', [DONE, NOW, NEXT]]])
})

test('of two requests at work, the newest one’s steps are over the box; each has its own line in the chat', () => {
  const state = chat('completed', [DONE, NOW])
  const two = {
    ...state,
    runs: [...state.runs, run('n', 'running')],
    agents: [...state.agents, child('Coder', 'r', 'running'), agent('n', 'running')],
    messages: [...state.messages, userMessage('n', 'And print it'), assistantMessage('m-p9', 'n', '')],
    toolCalls: [...state.toolCalls, plan('p9', 'n', [DONE, DONE, NOW])],
  }
  const { container } = render(both(two))
  expect(pinned()).toHaveTextContent('2 of 3 done')
  expect(inChat(container).map(one => one.querySelector('summary')!.textContent)).toEqual([
    'Steps · 1 of 2 done',
    'Steps · 2 of 3 done',
  ])
})

test('one step is no list, a call that went wrong keeps its row, a sub-agent’s is none of the chat’s', () => {
  expect(stepLists(chat('running', [], { toolCalls: [plan('one', 'r', [NOW])] })).lists.size).toBe(0)
  const state = chat('running', [DONE, NOW])
  const wrong = plan('bad', 'r', [], { status: 'failed' })
  const below = plan('sub', 'r', [NOW, NEXT], { agent_id: 'Coder' })
  const { calls, lists } = stepLists({ ...state, toolCalls: [...state.toolCalls, wrong, below] })
  expect(calls.map(call => call.id)).toEqual(['p1', 'c', 'bad', 'sub'])
  expect([...lists.keys()]).toEqual(['p1'])
})

test('an older request a report wakes does not take the line from a newer one at work', () => {
  const lead = (id: string) => agent(id, 'completed')
  const two = convState({
    runs: [run('r', 'completed'), run('n', 'completed'), run('w', 'running', { woken_by: 'r', by_user: false })],
    agents: [lead('r'), lead('n'), child('Coder', 'n', 'running'), agent('w', 'running')],
    toolCalls: [plan('new', 'n', [NOW, NEXT]), plan('old', 'w', [DONE, NOW, NEXT])],
  })
  expect(pinnedSteps(two)!.steps).toHaveLength(2)
})

test('K66: the newest list is the request’s: a later one of one step takes the older away, with its rows', () => {
  const state = chat('running', [DONE, NOW, NEXT])
  const later = { ...state, toolCalls: [...state.toolCalls, plan('p9', 'r', [NOW])] }
  const { calls, lists } = stepLists(later)
  expect(lists.size).toBe(0)
  expect(calls.map(call => call.id)).toEqual(['c'])
  expect(pinnedSteps(later)).toBeUndefined()
})

test('Tab goes from the line into its open list', async () => {
  render(<StepsLine conv={chat('running', [DONE, NOW, NEXT])} />)
  await userEvent.click(pinned()!)
  await userEvent.tab()
  expect(screen.getByRole('region', { name: 'Steps' })).toHaveFocus()
})

test('a step left out stays, struck, with why, and counts nowhere; one the plan did not have says so', async () => {
  const rows = [
    { id: 1, step: 'Read it', status: DONE, after: [], who: 'Scout' },
    { id: 2, step: 'Ask them', status: 'left_out', why: 'the file says it' },
    { id: 3, step: 'Write to them', status: 'left_out' },
    { id: 4, step: 'Mend it', status: DONE },
    { id: 5, step: 'Mend the build', status: DONE, added: true, why: 'it was red' },
    { id: 6, step: 'Look again', status: DONE, added: true },
  ]
  const listed = (marks: typeof rows) => plan('p2', 'r', [], { arguments: JSON.stringify({ steps: marks }) })
  const state = (status: Run['status'], marks = rows) => chat(status, [], { toolCalls: [listed(marks)] })
  const { container, rerender } = render(both(state('completed')))
  const summary = () => inChat(container)[0].querySelector('summary')!
  expect(summary()).toHaveTextContent(/^4 of 4 steps done$/)
  expect(summary().querySelector('.step-mark-done')).not.toBeNull()
  const read = () => Array.from(container.querySelectorAll('.step-list li')).map(one => one.textContent)
  expect(read()).toEqual([
    'Read itdone',
    'Ask themLeft out: the file says it',
    'Write to themLeft out: no reason given',
    'Mend itdone',
    'Mend the buildAdded on the way: it was reddone',
    'Look againAdded on the waydone',
  ])
  expect(container.querySelectorAll('.step-left_out')).toHaveLength(2)
  // Stopped, those left out are not named as open; at work, the line over the box counts without them.
  const open = rows.map(one => (one.id === 4 ? { ...one, status: NOW } : one))
  rerender(both(state('cancelled', open)))
  expect(summary()).toHaveTextContent('Stopped · 3 of 4 steps tickedNot ticked: Mend it')
  rerender(both(state('running', open)))
  expect(pinned()).toHaveTextContent('3 of 4 done')
  await userEvent.click(pinned()!)
  expect(screen.getByRole('region', { name: 'Steps' })).toHaveTextContent('Left out: the file says it')
})
