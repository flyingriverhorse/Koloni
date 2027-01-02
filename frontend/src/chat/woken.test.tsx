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

const noted = () => screen.getAllByRole('note').map(one => one.textContent)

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
  expect(wokeBy(state, state.runs[1])).toMatchObject({ who: 'Coder and Tester', did: 'reported', failed: false })
  expect(wokeBy(state, state.runs[0])).toBeNull()
  const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn() }
  render(<MessageList state={state} {...handlers} />)
  expect(noted()).toEqual([expect.stringMatching(/^Coder and Tester reported · \S/)])
})

test('an agent that failed is said in words: alone, all of them, or how many of them', () => {
  const state = woke()
  const failed = (...ids: string[]) => ({
    ...state,
    agents: state.agents.map(one => (ids.includes(one.id) ? { ...one, status: 'failed' as const } : one)),
  })
  const said = (conv: typeof state) => {
    const { who, did, failed } = wokeBy(conv, conv.runs[1])!
    return [`${who} ${did}`, failed]
  }
  expect(said(failed('tester'))).toEqual(['Coder and Tester reported, one failed', true])
  expect(said(failed('coder', 'tester'))).toEqual(['Coder and Tester failed', true])
  const one = failed('tester')
  expect(said({ ...one, messages: one.messages.filter(m => m.from_agent_id !== 'coder') })).toEqual([
    'Tester failed',
    true,
  ])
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
  expect(wokeBy(ended, state.runs[1])).toMatchObject({ who: 'GitHub’s checks of #12', did: 'ended' })
  const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn() }
  render(<MessageList state={ended} {...handlers} />)
  expect(noted()).toEqual([expect.stringMatching(/^GitHub’s checks of #12 ended · /)])
  expect(screen.queryByText('e2e')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: /CI: red - pull request #12 of o\/r: 2 failed/ }))
  expect(screen.getByText('e2e')).toBeInTheDocument()
  // (none woke for it - a limit reached, say: it waits for your next message)
  const waiting = { ...note, run_id: 'a', agent_id: 'a', delivered_at: null }
  expect(reportsWaiting({ ...state, runs: [run('a', 'completed')], messages: [waiting] })).toBe(1)
})

test.each([
  ['a command that went on after its answer', { command_over: 'python slow.py' }, '“python slow.py”'],
  ['a source it had learned', { learning_over: 'Pay' }, 'Learning Pay'],
])('%s ended: said so, and it waits where none woke for it', (_what, over, who) => {
  const state = woke()
  const note = { ...report('n0', 'w', 'x'), from_agent_id: null, ...over }
  expect(wokeBy({ ...state, messages: [state.messages[0], note] }, state.runs[1])).toMatchObject({ who, did: 'ended' })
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

/** A message, its answer and two its agents' reports woke; `b`: another message of the user's between the last two. */
const talk = (over: { model?: string; between?: boolean; joined?: boolean; own?: boolean } = {}) => {
  const answer = { woken: true, by_user: false, woken_by: 'a' }
  return convState({
    runs: [
      run('a', 'completed'),
      run('w1', 'completed', answer),
      ...(over.between ? [run('b', 'completed', over.joined ? { woken_by: 'w1' } : {})] : []),
      run('w2', 'completed', { ...answer, woken_by: 'w1' }),
    ],
    agents: [
      agent('a', 'completed', { model_id: 'haiku' }),
      coder,
      { ...tester, status: 'failed' as const },
      agent('w1', 'completed', { model_id: 'haiku' }),
      agent('b', 'completed', { model_id: 'haiku' }),
      agent('w2', 'completed', { model_id: over.model ?? 'haiku' }),
    ],
    messages: [
      userMessage('a', 'build it'),
      assistantMessage('m1', 'a', 'Coder is at work'),
      report('n1', 'w1', 'coder'),
      assistantMessage('m2', 'w1', 'Coder is done.'),
      ...(over.between ? [userMessage('b', 'and the docs?'), assistantMessage('m4', 'b', 'Yes.')] : []),
      report('n2', 'w2', 'tester'),
      ...(over.own ? [{ ...userMessage('w2', 'try again'), id: 'own' }] : []),
      assistantMessage('m3', 'w2', 'The tests failed.'),
    ],
  })
}
const show = (state: ReturnType<typeof talk>) =>
  render(<MessageList state={state} onRemoveQueued={vi.fn()} onOpenChange={vi.fn()} onDecide={vi.fn()} />).container
/** Who heads each answer: the author's line, or the small one in its place. */
const heads = (list: HTMLElement) =>
  Array.from(list.querySelectorAll('article.turn')).map(one => (one.querySelector('.turn-head') ? 'author' : 'small'))

test('the answers of one request read as one talk: who answered is said once, then only what woke each', () => {
  const list = show(talk())
  expect(heads(list)).toEqual(['author', 'small', 'small'])
  expect(noted()).toEqual([
    expect.stringMatching(/^Coder reported · /),
    // (the same model as before: not said again)
    expect.not.stringContaining('haiku'),
  ])
  // An agent that failed: its dot is red.
  expect(Array.from(list.querySelectorAll('.turn-woke')).map(one => one.matches('.turn-woke-failed'))).toEqual([
    false,
    true,
  ])
})

test('an answer on another model says it on the small line', () => {
  expect(heads(show(talk({ model: 'luna' })))).toEqual(['author', 'small', 'small'])
  expect(noted()[1]).toMatch(/^Tester failed · .* · luna$/)
})

test('a message written into the work at hand has its own head, and what its agents report goes on under it', () => {
  expect(heads(show(talk({ between: true, joined: true })))).toEqual(['author', 'small', 'author', 'small'])
})

test('after another message of yours, or with words of yours in it, a woken answer says who answers too', () => {
  const list = show(talk({ between: true }))
  expect(heads(list)).toEqual(['author', 'small', 'author', 'author'])
  expect(noted()).toHaveLength(2)
  cleanup()
  expect(heads(show(talk({ own: true })))).toEqual(['author', 'small', 'author'])
  expect(noted()).toHaveLength(2)
})
