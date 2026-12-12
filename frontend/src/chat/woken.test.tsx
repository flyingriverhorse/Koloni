import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { agent, assistantMessage, convState, run, userMessage } from '../test-fixtures'
import { atWorkLine } from './atWork'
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
  const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn(), onDecideCommand: vi.fn() }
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
