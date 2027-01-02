import { act, render, screen, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Merge, StepsAfter } from '../api/types'
import { useApp } from '../state/store'
import { agent, convState, run } from '../test-fixtures'
import { MergeCard } from './MergeCard'

/** A card that the rest of the work waits for says so: what goes on once you put it in. */

const BRANCH = {
  name: 'koloni/coder-3f2a91',
  into: 'main',
  conflicts: [],
  dirty: [],
  note: null,
} as unknown as NonNullable<Merge['branch']>
const card = (over: Partial<Merge> = {}): Merge => ({
  id: 'g1',
  run_id: 'r',
  agent_id: 'coder',
  status: 'kept',
  files: [
    {
      path: 'a.txt',
      kind: 'new',
      state: 'ready',
      diff: '',
      additions: 1,
      deletions: 0,
      note: null,
    } as Merge['files'][0],
  ],
  kept_in: 'C:/koloni/kept',
  taken: { waits: true, by: null, said: null },
  commit: null,
  branch: BRANCH,
  created_at: '2027-01-02T10:00:00Z',
  decided_at: null,
  ...over,
})

function shown(said: StepsAfter, merge = card(), status: 'completed' | 'running' = 'completed') {
  const conv = { ...convState(), runs: [run('r', status)], agents: [], merges: [merge] }
  useApp.setState({ conv })
  const get = vi.spyOn(api, 'get').mockResolvedValue(said)
  render(<MergeCard merge={merge} name="Coder" onDecide={vi.fn()} />)
  return { get, conv }
}
const note = () => screen.queryByRole('note', { name: 'What goes on' })

test.each<[StepsAfter, string]>([
  [{ goes_on: 'rest', others: 0 }, 'Put it in, and the rest goes on.'],
  [{ goes_on: 'if_left', others: 0 }, 'Put it in, and the Orchestrator goes on if something is left.'],
  [{ goes_on: 'rest', others: 1 }, 'Put this and the other card in, and the rest goes on.'],
  [
    { goes_on: 'if_left', others: 2 },
    'Put this and the other 2 cards in, and the Orchestrator goes on if something is left.',
  ],
])('a card steps wait for says what goes on: %o', async (said, words) => {
  const { get } = shown(said)
  await waitFor(() => expect(note()).toHaveTextContent(words))
  expect(get).toHaveBeenCalledWith('/conversations/c/go-on/after/g1')
  expect(screen.getByRole('button', { name: 'Put it in' })).toBeInTheDocument()
})

test('on Work too, of a chat that is not open', async () => {
  const merge = card()
  const chat = { ...convState(), runs: [run('r', 'completed')], merges: [merge] }
  useApp.setState({ conv: null, readyChats: { c: chat } })
  vi.spyOn(api, 'get').mockResolvedValue({ goes_on: 'rest', others: 0 })
  render(<MergeCard merge={merge} name="Coder" onDecide={vi.fn()} />)
  await waitFor(() => expect(note()).toHaveTextContent('Put it in, and the rest goes on.'))
})

test('at the end of the work the card says nothing more', async () => {
  const { get } = shown({ goes_on: null, others: 0 })
  await waitFor(() => expect(get).toHaveBeenCalled())
  await act(async () => {})
  expect(note()).toBeNull()
})

test('nothing is asked while the work goes on, and it is once it rests', async () => {
  const { get, conv } = shown({ goes_on: 'rest', others: 0 }, card(), 'running')
  expect(get).not.toHaveBeenCalled()
  act(() => useApp.setState({ conv: { ...conv, runs: [run('r', 'completed')] } }))
  await waitFor(() => expect(note()).toHaveTextContent('the rest goes on'))
  // An agent of it goes on: no promise stands.
  act(() => useApp.setState({ conv: { ...conv, runs: [run('r', 'completed')], agents: [agent('coder')] } }))
  expect(note()).toBeNull()
})

test('a card that cannot go in yet does not say it', () => {
  const { get } = shown({ goes_on: 'rest', others: 0 }, card({ branch: { ...BRANCH, dirty: ['a.txt'] } }))
  expect(get).not.toHaveBeenCalled()
  expect(note()).toBeNull()
})
