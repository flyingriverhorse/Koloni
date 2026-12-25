import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { agent, assistantMessage, convState, run, userMessage } from '../test-fixtures'
import { api } from '../api/client'
import { atWorkLine } from './atWork'
import { CiLines } from './CiLine'
import { MessageList } from './MessageList'
import { reportsWaiting, wokeBy } from './woken'

afterEach(cleanup)

const coder = agent('a', 'completed', { id: 'coder', name: 'Coder', role_name: 'Coder', depth: 1 })
const tester = agent('a', 'completed', { id: 'tester', name: 'Tester', role_name: 'Tester', depth: 1 })
const report = (id: string, runId: string, from: string, delivered: string | null = '2026-10-05T10:00:05Z') => ({
  ...assistantMessage(id, runId, `${from} done`),
  role: 'agent' as const,
  from_agent_id: from,
  delivered_at: delivered,
})

const woke = () =>
  convState({
    runs: [run('a', 'completed'), run('w', 'completed', { woken: true, by_user: false })],
    agents: [agent('a', 'completed'), coder, tester],
    messages: [
      userMessage('a', 'build it'),
      assistantMessage('m1', 'a', 'Coder is at work'),
      report('n1', 'w', 'coder'),
      report('n2', 'w', 'tester'),
      assistantMessage('m2', 'w', 'Both are done.'),
    ],
  })

test('an answer nobody wrote to says what woke it: the agents whose reports it read', () => {
  const state = woke()
  expect(wokeBy(state, state.runs[1])).toBe('after Coder and Tester’s reports')
  expect(wokeBy(state, state.runs[0])).toBeNull()
  const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn() }
  render(<MessageList state={state} {...handlers} />)
  expect(screen.getByText('after Coder and Tester’s reports')).toBeInTheDocument()
})

test('with nothing at work, the reports that wait for your next message are counted', () => {
  const state = convState({
    runs: [run('a', 'completed')],
    agents: [agent('a', 'completed'), coder],
    messages: [userMessage('a', 'build it'), { ...report('n1', 'a', 'coder', null), agent_id: 'a' }],
  })
  expect(reportsWaiting(state)).toBe(1)
  // (one left for a sub-agent, or in a To-do task's turn, is no report for your next message)
  expect(reportsWaiting({ ...state, messages: [{ ...report('n1', 'a', 'coder', null), agent_id: 'coder' }] })).toBe(0)
  expect(reportsWaiting({ ...state, runs: [run('a', 'completed', { task_id: 't' })] })).toBe(0)
  expect(atWorkLine(state, null)).toBe('1 report waits for your next message')
  expect(atWorkLine({ ...state, messages: [{ ...report('n1', 'a', 'coder'), agent_id: 'a' }] }, null)).toBeNull()
})

test('GitHub’s checks that ended woke it: said so, KOLONİ’s note folded to its first line', () => {
  const state = woke()
  const text = 'KOLONİ, of your watch_ci: CI: red - pull request #12 of o/r: 2 failed.\n\n- lint\n- e2e\n- pytest'
  const note = { ...report('n0', 'w', 'x'), from_agent_id: null, ci_watch: '#12', content: text }
  const ended = { ...state, messages: [state.messages[0], note, state.messages[4]] }
  expect(wokeBy(ended, state.runs[1])).toBe('after GitHub’s checks of #12')
  const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn() }
  render(<MessageList state={ended} {...handlers} />)
  expect(screen.getByText('after GitHub’s checks of #12')).toBeInTheDocument()
  expect(screen.queryByText('e2e')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: /CI: red - pull request #12 of o\/r: 2 failed/ }))
  expect(screen.getByText('e2e')).toBeInTheDocument()
  // (none woke for it - a limit reached, say: it waits for your next message)
  const waiting = { ...note, run_id: 'a', agent_id: 'a', delivered_at: null }
  expect(reportsWaiting({ ...state, runs: [run('a', 'completed')], messages: [waiting] })).toBe(1)
})

test('a command that went on after its answer ended: said so, and it waits where none woke for it', () => {
  const state = woke()
  const note = { ...report('n0', 'w', 'x'), from_agent_id: null, command_over: 'python slow.py' }
  expect(wokeBy({ ...state, messages: [state.messages[0], note] }, state.runs[1])).toBe('after “python slow.py” ended')
  const waiting = { ...note, run_id: 'a', agent_id: 'a', delivered_at: null }
  expect(reportsWaiting({ ...state, runs: [run('a', 'completed')], messages: [waiting] })).toBe(1)
})

test('the checks KOLONİ watches, a line each with its Stop, also with no answer at work', async () => {
  const watch = { conversation_id: 'c', run_id: 'a', status: 'watching' as const, created_at: '2026-12-23T10:00:00Z' }
  const conv = convState({
    runs: [run('a', 'completed')],
    ciWatches: [
      { ...watch, id: 'w1', what: '#12', done: 8, total: 49 },
      { ...watch, id: 'w2', what: 'main', done: null, total: null },
    ],
  })
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  render(<CiLines conv={conv} />)
  expect(screen.getByText('Watching GitHub’s checks of #12 · 8 of 49 done')).toBeInTheDocument()
  expect(screen.getByText('Watching GitHub’s checks of main')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Stop watching GitHub’s checks of #12' }))
  await waitFor(() => expect(post).toHaveBeenCalledWith('/ci-watches/w1/stop'))
  post.mockRestore()
})
