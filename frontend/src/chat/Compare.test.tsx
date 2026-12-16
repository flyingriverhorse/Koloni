import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { Compare, CompareSide, Merge, Provider } from '../api/types'
import { resetStoreForTests } from '../state/store'
import { assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

afterEach(() => resetStoreForTests())

const provider = (id: string, name: string): Provider => ({
  id,
  name,
  kind: 'openai_compat',
  base_url: 'http://x/v1',
  default_model: `${name.toLowerCase()}-1`,
  executable: null,
  mode: null,
  options: null,
  for_agents: true,
  note: null,
  models: [],
  only_listed: false,
  max_running: null,
  plan: false,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: false,
  position: 0,
  created_at: 't',
  updated_at: 't',
})
const providers = [provider('pa', 'Alpha'), provider('pb', 'Beta')]

const side = (
  runId: string,
  providerId: string,
  model: string,
  answer: string,
  over: Partial<CompareSide> = {},
): CompareSide => ({
  run_id: runId,
  provider_id: providerId,
  model_id: model,
  status: 'completed',
  answer,
  error: null,
  changed_files: ['greeting.txt'],
  kept: true,
  input_tokens: 21,
  output_tokens: 8,
  cost: null,
  seconds: 3.2,
  ...over,
})
const kept = (id: string, runId: string): Merge =>
  ({
    id,
    run_id: runId,
    agent_id: `lead-${runId}`,
    status: 'interrupted',
    kept_in: 'x',
    check: null,
    commit: null,
    created_at: 't',
    decided_at: 't',
    files: [
      {
        path: 'greeting.txt',
        kind: 'new',
        state: 'ready',
        diff: '--- a\n+++ b\n@@ -0,0 +1 @@\n+hello\n',
        additions: 1,
        deletions: 0,
        note: null,
      },
    ],
  }) as Merge

test('the two sides stand side by side, the message once; one is used, or both thrown away', async () => {
  const ready: Compare = {
    id: 'k',
    conversation_id: 'c',
    status: 'ready',
    chosen_run_id: null,
    sides: [side('a', 'pa', 'alpha-1', 'Alpha made it.'), side('b', 'pb', 'beta-1', 'Beta made it.')],
  }
  const onLoad = vi.fn().mockResolvedValue(ready)
  const onDecide = vi.fn().mockResolvedValue({
    ...ready,
    status: 'chosen',
    chosen_run_id: 'b',
    sides: [
      side('a', 'pa', 'alpha-1', 'Alpha made it.', { kept: false }),
      side('b', 'pb', 'beta-1', 'Beta made it.', { kept: false }),
    ],
  })
  const state = convState({
    runs: [run('a', 'completed', { compare_id: 'k' }), run('b', 'completed', { compare_id: 'k' })],
    messages: [userMessage('a', 'make greeting.txt'), userMessage('b', 'make greeting.txt')],
    merges: [kept('ma', 'a'), kept('mb', 'b')],
  })
  render(
    <MessageList
      state={state}
      providers={providers}
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      onDecideCommand={vi.fn()}
      onLoadCompare={onLoad}
      onDecideCompare={onDecide}
    />,
  )
  expect(await screen.findByRole('region', { name: 'Alpha · alpha-1' })).toHaveTextContent('Alpha made it.')
  expect(screen.getAllByText('make greeting.txt')).toHaveLength(1)
  const beta = screen.getByRole('region', { name: 'Beta · beta-1' })
  expect(beta).toHaveTextContent('in 21 · out 8')
  expect(beta).toHaveTextContent('Cost –')
  expect(within(beta).getByText('View diff')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Use Beta’s work' }))
  expect(onDecide).toHaveBeenCalledWith('k', 'b')
  // (the cards still waiting in the chat's record until their events come: the answer is what counts)
  await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('Beta’s work was taken'))
  expect(screen.queryByRole('button', { name: 'Discard both' })).not.toBeInTheDocument()
})

test('a side that failed says why; one that left nothing is not offered; what was not all taken stays on its card', async () => {
  const failed = side('a', 'pa', 'alpha-1', '', {
    status: 'failed',
    error: 'the model server is down',
    changed_files: [],
    kept: false,
  })
  const stopped = side('b', 'pb', 'beta-1', '', { status: 'cancelled', changed_files: [], kept: false })
  const onLoad = vi.fn().mockResolvedValue({
    id: 'k',
    conversation_id: 'c',
    status: 'ready',
    chosen_run_id: null,
    sides: [failed, stopped],
  })
  const state = convState({
    runs: [run('a', 'failed', { compare_id: 'k' }), run('b', 'cancelled', { compare_id: 'k' })],
    messages: [userMessage('a', 'go'), userMessage('b', 'go')],
  })
  const view = (s = state) => (
    <MessageList
      state={s}
      providers={providers}
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      onDecideCommand={vi.fn()}
      onLoadCompare={onLoad}
      onDecideCompare={vi.fn()}
    />
  )
  const { unmount } = render(view())
  const alpha = await screen.findByRole('region', { name: 'Alpha · alpha-1' })
  expect(alpha).toHaveTextContent('Why it failed: the model server is down')
  expect(alpha).not.toHaveTextContent('still yours to pick')
  expect(screen.queryByRole('button', { name: /^Use / })).not.toBeInTheDocument()
  unmount()

  // chosen, but a file of it moved since: its card stays, and nothing says it was taken
  const chosen = side('a', 'pa', 'alpha-1', 'Alpha made it.', { kept: true })
  onLoad.mockResolvedValue({
    id: 'k',
    conversation_id: 'c',
    status: 'chosen',
    chosen_run_id: 'a',
    sides: [chosen, side('b', 'pb', 'beta-1', 'b', { kept: false })],
  })
  render(view({ ...state, merges: [kept('ma', 'a')] }))
  expect(await screen.findByRole('status')).toHaveTextContent('Not all of it could be taken yet: decide on its card.')
  expect(screen.queryByText(/work was taken/)).not.toBeInTheDocument()
})

test('while they work both can be thrown away; a side in two currencies says each', async () => {
  const two = side('a', 'pa', 'alpha-1', '', {
    status: 'running',
    cost: [
      { amount: 0.75, currency: 'USD' },
      { amount: 1, currency: 'EUR', at_least: true },
    ],
  })
  const running: Compare = {
    id: 'k',
    conversation_id: 'c',
    status: 'running',
    chosen_run_id: null,
    sides: [two, side('b', 'pb', 'beta-1', '', { status: 'queued' })],
  }
  const onDecide = vi.fn().mockResolvedValue({ ...running, status: 'discarded' })
  const state = convState({
    runs: [run('a', 'running', { compare_id: 'k' }), run('b', 'queued', { compare_id: 'k' })],
    messages: [userMessage('a', 'go'), userMessage('b', 'go')],
  })
  render(
    <MessageList
      state={state}
      providers={providers}
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      onDecideCommand={vi.fn()}
      onLoadCompare={vi.fn().mockResolvedValue(running)}
      onDecideCompare={onDecide}
    />,
  )
  expect(await screen.findByRole('region', { name: 'Alpha · alpha-1' })).toHaveTextContent(
    'Cost ≈ 0.75 USD + ≥ 1.00 EUR',
  )
  await userEvent.click(screen.getByRole('button', { name: 'Discard both' }))
  expect(onDecide).toHaveBeenCalledWith('k', null)
  expect(await screen.findByRole('status')).toHaveTextContent('Both were thrown away')
})

test('once one is used, the other side’s rows are one closed row, and the pick can be undone', async () => {
  const chosen: Compare = {
    id: 'k',
    conversation_id: 'c',
    status: 'chosen',
    chosen_run_id: 'b',
    sides: [side('a', 'pa', 'alpha-1', 'a', { kept: false }), side('b', 'pb', 'beta-1', 'b', { kept: false })],
  }
  const state = convState({
    runs: [run('a', 'completed', { compare_id: 'k' }), run('b', 'completed', { compare_id: 'k' })],
    messages: [
      userMessage('a', 'go'),
      userMessage('b', 'go'),
      assistantMessage('ma', 'a', 'a'),
      assistantMessage('mb', 'b', 'b'),
    ],
    toolCalls: [
      toolCall('ca', 'a', 'read_file', 'succeeded', '{"path":"alpha.py"}', { message_id: 'ma' }),
      toolCall('cb', 'b', 'read_file', 'succeeded', '{"path":"beta.py"}', { message_id: 'mb' }),
    ],
  })
  const { container } = render(
    <MessageList
      state={state}
      providers={providers}
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      onDecideCommand={vi.fn()}
      onLoadCompare={vi.fn().mockResolvedValue(chosen)}
      onDecideCompare={vi.fn()}
    />,
  )
  const folded = (await screen.findByText('The other side (not used)')).closest('details')!
  expect(folded).not.toHaveAttribute('open')
  expect(folded).toHaveTextContent('alpha.py')
  expect(container.querySelectorAll('details.tool-run')).toHaveLength(1) // the used side's rows stand as they were
  expect(screen.getByText(/beta\.py/)).toBeVisible()
  // (0.1.14: no Undo of the pick - git's revert takes work back)
  expect(screen.queryByRole('button', { name: 'Undo these changes' })).toBeNull()
})

test('two sides of one provider go by their models; a pick that changed no files says its answer goes on', async () => {
  const ready: Compare = {
    id: 'k',
    conversation_id: 'c',
    status: 'ready',
    chosen_run_id: null,
    sides: [
      side('a', 'pa', 'alpha-1', 'One.', { changed_files: [], kept: false }),
      side('b', 'pa', 'alpha-2', 'Two.', { kept: false }),
    ],
  }
  const onDecide = vi.fn().mockResolvedValue({ ...ready, status: 'chosen', chosen_run_id: 'a' })
  const state = convState({
    runs: [run('a', 'completed', { compare_id: 'k' }), run('b', 'completed', { compare_id: 'k' })],
    messages: [userMessage('a', 'go'), userMessage('b', 'go')],
  })
  render(
    <MessageList
      state={state}
      providers={providers}
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      onDecideCommand={vi.fn()}
      onLoadCompare={vi.fn().mockResolvedValue(ready)}
      onDecideCompare={onDecide}
    />,
  )
  const one = await screen.findByRole('region', { name: 'Alpha · alpha-1' })
  expect(within(one).getByText('It changed no files: its answer goes on as the conversation’s.')).toHaveClass(
    'muted cmd-approval-note',
  )
  expect(screen.getByRole('region', { name: 'Alpha · alpha-2' })).not.toHaveTextContent('It changed no files')
  expect(screen.queryByText('Chosen')).toBeNull()
  await userEvent.click(within(one).getByRole('button', { name: 'Use Alpha · alpha-1’s work' }))
  expect(await screen.findByRole('status')).toHaveTextContent(
    /^Alpha · alpha-1’s answer goes on; it changed no files; the other’s was thrown away\.$/,
  )
  expect(within(one).getByText('Chosen')).toHaveClass('tag tag-accent')
  expect(screen.queryByRole('button', { name: 'Undo these changes' })).toBeNull()
  expect(screen.queryByRole('button', { name: /^Use / })).toBeNull()
})

test('while both work their files stay in their copies; a pick that clashes says so over its card; what is refused is said', async () => {
  const running: Compare = {
    id: 'k',
    conversation_id: 'c',
    status: 'running',
    chosen_run_id: null,
    sides: [side('a', 'pa', 'alpha-1', '', { status: 'running' }), side('b', 'pb', 'beta-1', '', { status: 'queued' })],
  }
  const state = convState({
    runs: [run('a', 'running', { compare_id: 'k' }), run('b', 'queued', { compare_id: 'k' })],
    messages: [userMessage('a', 'go'), userMessage('b', 'go')],
  })
  const view = (onLoad: () => Promise<Compare>, s = state) => (
    <MessageList
      state={s}
      providers={providers}
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      onDecideCommand={vi.fn()}
      onLoadCompare={onLoad}
      onDecideCompare={vi.fn().mockRejectedValue(new Error('the turn is gone'))}
    />
  )
  const { unmount } = render(view(vi.fn().mockResolvedValue(running)))
  expect(await screen.findByText('Files they write stay in their own copies until you pick one.')).toHaveClass(
    'muted cmd-approval-note',
  )
  expect(screen.queryByRole('status')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Discard both' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(/^the turn is gone$/)
  unmount()

  const clash: Merge = { ...kept('ma', 'a'), files: [{ ...kept('ma', 'a').files[0], state: 'conflict' }] }
  const chosen: Compare = {
    ...running,
    status: 'chosen',
    chosen_run_id: 'a',
    sides: [side('a', 'pa', 'alpha-1', 'One.', { kept: true }), side('b', 'pb', 'beta-1', 'Two.', { kept: false })],
  }
  // Every file changed meanwhile: nothing to take in - the card offers no Take in, and the line names none.
  const { unmount: all } = render(view(vi.fn().mockResolvedValue(chosen), { ...state, merges: [clash] }))
  expect(await screen.findByRole('status')).toHaveTextContent(
    /^The project changed meanwhile: copy what you want of it by hand from its folder\.$/,
  )
  expect(screen.queryByRole('button', { name: 'Take in' })).toBeNull()
  all()
  const some: Merge = { ...clash, files: [...clash.files, kept('ma', 'a').files[0]] }
  const { unmount: gone } = render(view(vi.fn().mockResolvedValue(chosen), { ...state, merges: [some] }))
  expect(await screen.findByRole('status')).toHaveTextContent(
    /^The project changed meanwhile: Take in takes what it did not change; copy the rest by hand\.$/,
  )
  expect(screen.queryByRole('button', { name: 'Undo these changes' })).toBeNull()
  expect(screen.queryByText('Files they write stay in their own copies until you pick one.')).toBeNull()
  gone()

  // Not read at all: only the refusal.
  render(view(vi.fn().mockRejectedValue(new Error('no such comparison'))))
  expect(await screen.findByRole('alert')).toHaveTextContent(/^no such comparison$/)
  expect(screen.queryByRole('group', { name: 'Two models compared' })).toBeNull()
})

test('a side’s time, tokens and cost: each a dash while it is not known', async () => {
  const sides = [
    side('a', 'pa', 'alpha-1', 'Alpha made it.'),
    side('b', 'pb', 'beta-1', '', { status: 'running', seconds: null, input_tokens: null, output_tokens: null }),
  ]
  const onLoad = vi.fn().mockResolvedValue({
    id: 'k',
    conversation_id: 'c',
    status: 'running',
    chosen_run_id: null,
    sides,
  } satisfies Compare)
  const state = convState({
    runs: [run('a', 'completed', { compare_id: 'k' }), run('b', 'running', { compare_id: 'k' })],
    messages: [userMessage('a', 'make greeting.txt'), userMessage('b', 'make greeting.txt')],
  })
  render(
    <MessageList
      state={state}
      providers={providers}
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      onDecideCommand={vi.fn()}
      onLoadCompare={onLoad}
      onDecideCompare={vi.fn()}
    />,
  )
  const meta = (name: string) =>
    Array.from(screen.getByRole('region', { name }).querySelectorAll('.compare-meta > div'), one => one.textContent)
  await screen.findByRole('region', { name: 'Alpha · alpha-1' })
  expect(meta('Alpha · alpha-1')).toEqual(['Time 3 s', 'Tokensin 21 · out 8', 'Cost –'])
  expect(meta('Beta · beta-1')).toEqual(['Time –', 'Tokens–', 'Cost –'])
  expect(
    screen.getByRole('region', { name: 'Beta · beta-1' }).querySelector('.compare-meta')?.previousElementSibling,
  ).toHaveClass('compare-files')
})
