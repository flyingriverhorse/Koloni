import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { Compare, CompareSide, Merge, Provider } from '../api/types'
import { resetStoreForTests, useApp } from '../state/store'
import { assistantMessage, convState, run, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

// An old chat's comparison (slice 54), once nothing can start one: its turns come from the chat's
// record and the comparison from the store's loadCompare / decideCompare - never the Compare dialog.

afterEach(() => {
  vi.restoreAllMocks()
  resetStoreForTests()
})

const provider = (id: string, name: string) => ({ id, name }) as Provider
const providers = [provider('pa', 'Alpha'), provider('pb', 'Beta')]

const side = (runId: string, providerId: string, model: string, answer: string, kept: boolean): CompareSide => ({
  run_id: runId,
  provider_id: providerId,
  model_id: model,
  status: 'completed',
  answer,
  error: null,
  changed_files: ['greeting.txt'],
  kept,
  input_tokens: 21,
  output_tokens: 8,
  cost: null,
  seconds: 3,
})
const old = (status: Compare['status'], chosen: string | null, kept: boolean): Compare => ({
  id: 'k',
  conversation_id: 'c',
  status,
  chosen_run_id: chosen,
  sides: [side('a', 'pa', 'alpha-1', 'Alpha made it.', kept), side('b', 'pb', 'beta-1', 'Beta made it.', kept)],
})
const kept = (runId: string): Merge =>
  ({
    id: `m${runId}`,
    run_id: runId,
    agent_id: `lead-${runId}`,
    status: 'interrupted',
    kept_in: 'x',
    check: null,
    commit: null,
    created_at: 't',
    decided_at: 't',
    files: [
      { path: 'greeting.txt', kind: 'new', state: 'ready', diff: '+hello\n', additions: 1, deletions: 0, note: null },
    ],
  }) as Merge

/** The chat as its record has it, the comparison read through the store (`get` answers it). */
function shown(compare: Compare, merges: Merge[] = []) {
  const get = vi
    .spyOn(api, 'get')
    .mockImplementation(path => (path === '/compares/k' ? Promise.resolve(compare as never) : new Promise(() => {})))
  const state = convState({
    runs: [run('a', 'completed', { compare_id: 'k' }), run('b', 'completed', { compare_id: 'k' })],
    messages: [
      userMessage('a', 'make greeting.txt'),
      userMessage('b', 'make greeting.txt'),
      assistantMessage('ma', 'a', 'Alpha made it.'),
      assistantMessage('mb', 'b', 'Beta made it.'),
    ],
    merges,
  })
  const app = useApp.getState()
  const view = render(
    <MessageList
      state={state}
      providers={providers}
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      onDecideCommand={vi.fn()}
      onLoadCompare={app.loadCompare}
      onDecideCompare={app.decideCompare}
    />,
  )
  return { get, ...view }
}

test('an old comparison’s turn shows the message once and both sides, its pick and Undo', async () => {
  const { get } = shown(old('chosen', 'b', false))
  const beta = await screen.findByRole('region', { name: 'Beta · beta-1' })
  expect(get).toHaveBeenCalledWith('/compares/k')
  expect(screen.getAllByText('make greeting.txt')).toHaveLength(1)
  expect(screen.getByRole('region', { name: 'Alpha · alpha-1' })).toHaveTextContent('Alpha made it.')
  expect(beta).toHaveTextContent('Beta made it.')
  expect(within(beta).getByText('Chosen')).toBeInTheDocument()
  expect(screen.getByRole('status')).toHaveTextContent('Beta’s work was taken; the other’s was thrown away.')
  expect(screen.queryByRole('button', { name: /^Use / })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Discard both' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Undo these changes' }))
  expect(screen.getByRole('region', { name: 'Undo these changes' })).toBeInTheDocument()
})

test('an old open comparison still offers Use X’s work and Discard both', async () => {
  const ready = old('ready', null, true)
  const post = vi
    .spyOn(api, 'post')
    .mockImplementation(path =>
      Promise.resolve(
        (path === '/compares/k/discard' ? { ...ready, status: 'discarded' } : old('chosen', 'a', false)) as never,
      ),
    )
  const { unmount } = shown(ready, [kept('a'), kept('b')])
  await userEvent.click(await screen.findByRole('button', { name: 'Discard both' }))
  expect(post).toHaveBeenCalledWith('/compares/k/discard')
  expect(await screen.findByRole('status')).toHaveTextContent('Both were thrown away')
  unmount()

  shown(ready, [kept('a'), kept('b')])
  expect(await screen.findByRole('button', { name: 'Use Beta’s work' })).toBeEnabled()
  await userEvent.click(screen.getByRole('button', { name: 'Use Alpha’s work' }))
  expect(post).toHaveBeenLastCalledWith('/compares/k/choose', { run_id: 'a' })
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Alpha’s work was taken'))
})
