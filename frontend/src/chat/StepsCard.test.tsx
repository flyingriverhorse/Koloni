import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test } from 'vitest'
import type { Run, ToolCall } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'
import { stepLists } from './stepList'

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

const show = (state: ConvState) =>
  render(<MessageList state={state} onRemoveQueued={() => {}} onOpenChange={() => {}} onDecide={async () => {}} />)

test('at work: the last list, how many are done, and no row of the tool', () => {
  const { container } = show(chat('running', [DONE, DONE, NOW, NEXT]))
  const card = screen.getByRole('region', { name: 'Steps' })
  expect(card).toHaveTextContent('2 of 4 done')
  expect(within(card).getAllByRole('listitem')).toHaveLength(4)
  expect(within(card).getAllByRole('listitem')[2]).toHaveTextContent('Step 3at work on it')
  expect(screen.queryByText(/update_plan/)).toBeNull()
  // (a step whose one call was the list leaves no empty place)
  expect(Array.from(container.querySelectorAll('.msg-group')).filter(one => !one.childElementCount)).toEqual([])
})

test('done: one line, opened by a click, before the answer - not counted among its steps', async () => {
  show(chat('completed', [DONE, DONE, DONE, DONE]))
  const line = screen.getByText('4 of 4 steps done')
  const card = line.closest('details')!
  expect(card).not.toHaveAttribute('open')
  await userEvent.click(line)
  expect(card).toHaveAttribute('open')
  expect(card.compareDocumentPosition(screen.getByText('Dark mode is in.'))).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  expect(screen.getByText(/^Completed 2 steps/)).toBeInTheDocument() // (its words and the file read)
})

test.each(['cancelled', 'failed', 'interrupted'] as const)('%s: "Stopped", and what was not finished', status => {
  show(chat(status, [DONE, DONE, NOW, NEXT]))
  const items = within(screen.getByRole('region', { name: 'Stopped' })).getAllByRole('listitem')
  expect(items[2]).toHaveTextContent('Step 3not finished')
  expect(items[3]).toHaveTextContent('Step 4not started')
})

test('an answer over with steps left says how many were done, and calls nothing stopped', () => {
  show(chat('completed', [DONE, DONE, NOW, NEXT]))
  expect(screen.getByText('2 of 4 steps done')).toBeInTheDocument()
  expect(screen.queryByText('Stopped')).toBeNull()
})

test('an answer whose plan is on its card has no card of steps beside it, nor rows of them', () => {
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

test('an agent that works on after the answer keeps its steps open, named in one line with its time', () => {
  const state = chat('completed', [DONE, DONE, NOW, NEXT])
  show({ ...state, agents: [...state.agents, child('Coder', 'r', 'running'), child('Old', 'r', 'completed')] })
  expect(screen.getByRole('region', { name: 'Steps' })).toHaveTextContent(/At work: Coder · 2m 1\ds$/)
})

test('of one request, the newest list is the open one: an answer a report woke goes on with it, or with its own', () => {
  const state = chat('completed', [DONE, DONE, NOW, NEXT])
  const woken = run('w', 'running', { woken: true, woken_by: 'r', by_user: false })
  const on = {
    ...state,
    runs: [...state.runs, woken],
    agents: [...state.agents, agent('w', 'running')],
    messages: [...state.messages, assistantMessage('m-w', 'w', 'The colours are in.')],
  }
  const looks = (conv: ConvState) => [...stepLists(conv).lists].map(([id, list]) => [id, list.look])
  expect(looks(on)).toEqual([['p1', 'working']])
  const own = { ...on, toolCalls: [...on.toolCalls, plan('p3', 'w', [DONE, DONE, DONE, NOW])] }
  expect(looks(own)).toEqual([
    ['p1', 'line'],
    ['p3', 'working'],
  ])
  const failed = { ...on, runs: [state.runs[0], { ...woken, status: 'failed' as const }] }
  expect(looks(failed)).toEqual([['p1', 'stopped']])
})

test('one step is no list, a call that went wrong keeps its row, a sub-agent’s is none of the chat’s', () => {
  expect(stepLists(chat('running', [NOW])).lists.size).toBe(0)
  const state = chat('running', [DONE, NOW])
  const wrong = plan('bad', 'r', [], { status: 'failed' })
  const below = plan('sub', 'r', [NOW, NEXT], { agent_id: 'Coder' })
  const { calls, lists } = stepLists({ ...state, toolCalls: [...state.toolCalls, wrong, below] })
  expect(calls.map(call => call.id)).toEqual(['p1', 'c', 'bad', 'sub'])
  expect([...lists.keys()]).toEqual(['p1'])
})
