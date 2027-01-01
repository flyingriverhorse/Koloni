import { render, screen, within, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Merge, Price, Usage } from '../api/types'
import { agent, assistantMessage, command, convState, fileChange, run, userMessage } from '../test-fixtures'
import { requestOf } from '../canvas/thread.fixtures'
import { MessageList } from './MessageList'

const noop = async () => {}
const said = (runId: string) => [userMessage(runId, 'go'), assistantMessage(`a-${runId}`, runId, 'Done.')]
const row = (over: Partial<Usage['by_model'][number]> = {}): Usage['by_model'][number] => ({
  provider_name: 'Paid',
  model_id: 'qwen',
  runs: 1,
  agents: 2,
  input_tokens: 100,
  output_tokens: 10,
  cache_read_tokens: null,
  cache_write_tokens: null,
  unknown_agents: 0,
  cost: null,
  ...over,
})
const usage = (rows: Usage['by_model']): Usage => ({ by_model: rows, by_conversation: [], by_start: [], by_day: [] })
const WORK = 'What it did'
const coder = (runId: string, over = {}) => agent(runId, 'completed', { id: `k-${runId}`, depth: 1, ...over })

test('slice 107: an answer whose message did work has one quiet line - sub-agents, files changed, what is left - and the summary, with the cost, under "details"', async () => {
  const onOpenChange = vi.fn()
  const onUsage = vi.fn((runId: string) =>
    Promise.resolve(
      usage(
        runId === 'r2'
          ? [row({ input_tokens: 2100, output_tokens: 55, cost: { amount: 0.42, currency: 'USD' } })]
          : [row()],
      ),
    ),
  )
  const kept: Merge = {
    id: 'm',
    run_id: 'r2',
    agent_id: 'k-r2',
    status: 'kept',
    kept_in: 'C:/koloni/kept',
    files: [],
    created_at: 't',
    decided_at: null,
  }
  const state = convState({
    runs: [run('r1', 'completed'), run('r2', 'completed')],
    messages: [...said('r1'), ...said('r2')],
    agents: [
      agent('r1', 'completed'),
      agent('r2', 'completed', { input_tokens: 1200, output_tokens: 30 }),
      coder('r2', { input_tokens: 800, output_tokens: 20 }),
    ],
    fileChanges: [
      fileChange('f1', 'r2', { path: 'a.py' }),
      fileChange('f2', 'r2', { path: 'a.py' }),
      fileChange('f3', 'r2', { path: 'b.py', status: 'merged' }),
      fileChange('f4', 'r2', { path: 'c.py', status: 'rejected' }),
    ],
    merges: [kept],
  })
  render(
    <MessageList
      state={state}
      onRemoveQueued={() => {}}
      onOpenChange={onOpenChange}
      onDecide={noop}
      onUsage={onUsage}
    />,
  )
  // The plain answer before it has nothing under it: it opened nobody, changed nothing.
  const line = screen.getByRole('region', { name: WORK })
  expect(screen.getAllByRole('region', { name: WORK })).toHaveLength(1)
  expect(within(line).getByText('1 agent · 2 files changed · changes to put in or throw away')).toBeInTheDocument()
  expect(line.querySelector('table')).toBeNull()
  // Nothing is read for a cost until it is asked for: no request per message of the chat.
  expect(onUsage).not.toHaveBeenCalled()
  await userEvent.click(within(line).getByRole('button', { name: 'details ▸' }))
  expect(within(line).getByRole('button', { name: 'details ▾' })).toHaveAttribute('aria-expanded', 'true')
  expect(onUsage.mock.calls).toEqual([['r2']])
  expect(within(line).getByRole('row', { name: 'Files View changes 2' })).toBeInTheDocument()
  expect(within(line).getByRole('row', { name: 'Agents 1' })).toBeInTheDocument()
  expect(await within(line).findByText('≈ $0.42')).toHaveAttribute('title', '≈ 0.42 USD')
  // (of the same as the cost: KOLONİ's own requests of the answer with its agents' 2,000)
  expect(within(line).getByText('2k')).toHaveAttribute('title', 'in 2,100 · out 55')
  expect(line).toHaveTextContent('Cost at your prices.')
  expect(within(line).getByRole('row', { name: 'Left open changes to put in or throw away' })).toBeInTheDocument()
  await userEvent.click(within(line).getByRole('button', { name: 'View changes' }))
  expect(onOpenChange).toHaveBeenCalledWith('f1')
})

test('details opened come into view, and again once what they cost is read and the table grew; closing moves nothing', async () => {
  // (As Chromium's: it gives a promise, which is no clean-up of an effect.)
  const into = vi.fn(() => Promise.resolve())
  Element.prototype.scrollIntoView = into
  try {
    let read!: (usage: Usage) => void
    const onUsage = vi.fn().mockReturnValueOnce(new Promise<Usage>(resolve => (read = resolve)))
    onUsage.mockResolvedValue(usage([row()]))
    const state = convState({
      runs: [run('r', 'completed')],
      messages: said('r'),
      agents: [agent('r', 'completed'), coder('r')],
    })
    const list = (prices: Price[]) => (
      <MessageList
        state={state}
        onRemoveQueued={() => {}}
        onOpenChange={() => {}}
        onDecide={noop}
        onUsage={onUsage}
        prices={prices}
      />
    )
    const { rerender } = render(list([]))
    const line = screen.getByRole('region', { name: WORK })
    into.mockClear()
    await userEvent.click(within(line).getByRole('button', { name: 'details ▸' }))
    expect(into.mock.calls).toEqual([[{ block: 'nearest' }]])
    expect(into.mock.contexts[0]).toBe(line)
    read(usage([row({ cost: { amount: 0.42, currency: 'USD' } })]))
    await within(line).findByText('≈ $0.42')
    // (Its effect can run a moment after the words are there: a slow machine of GitHub's.)
    await waitFor(() => expect(into).toHaveBeenCalledTimes(2))
    // A price written later reads it again: whatever the user looks at by then stays.
    rerender(list([{ model_id: 'qwen', currency: 'USD', input: 1, output: 2 }]))
    await within(line).findByText('What qwen used: its cost is not known.')
    await userEvent.click(within(line).getByRole('button', { name: 'details ▾' }))
    expect(into).toHaveBeenCalledTimes(2)
  } finally {
    delete (Element.prototype as Partial<Element>).scrollIntoView
  }
})

test('a price written while its details are open reads its cost again (K-38f2)', async () => {
  const onUsage = vi.fn().mockResolvedValueOnce(usage([row()]))
  onUsage.mockResolvedValueOnce(usage([row({ cost: { amount: 0.42, currency: 'USD' } })]))
  const state = convState({
    runs: [run('r', 'completed')],
    messages: said('r'),
    agents: [agent('r', 'completed'), coder('r')],
  })
  const list = (prices: Price[]) => (
    <MessageList
      state={state}
      onRemoveQueued={() => {}}
      onOpenChange={() => {}}
      onDecide={noop}
      onUsage={onUsage}
      prices={prices}
    />
  )
  const { rerender } = render(list([]))
  const line = screen.getByRole('region', { name: WORK })
  expect(within(line).getByText('1 agent')).toBeInTheDocument()
  await userEvent.click(within(line).getByRole('button', { name: 'details ▸' }))
  await vi.waitFor(() => expect(onUsage).toHaveBeenCalledTimes(1))
  expect(await within(line).findByText('What qwen used: its cost is not known.')).toBeInTheDocument()
  // (the same prices, another array: not read again)
  rerender(list([]))
  rerender(list([{ model_id: 'qwen', currency: 'USD', input: 1, output: 2 }]))
  expect(await within(line).findByText('≈ $0.42')).toBeInTheDocument()
  expect(onUsage).toHaveBeenCalledTimes(2)
})

test('the known cost holds what its CLIs say themselves - Copilot’s credits, Claude Code’s worth - beside what is priced', async () => {
  const onUsage = vi.fn().mockResolvedValue(
    usage([
      row({ cost: { amount: 0.42, currency: 'USD' } }),
      row({ model_id: 'luna', cost: null, nano_aiu: 602_273_000, premium_requests: null }),
      row({ model_id: 'haiku', cost: null, list_cost: 0.00180781, list_cost_at_least: false }),
      // (Claude Code's too, and not one of its agents said an amount: the sum is the least)
      row({ model_id: 'sonnet', cost: null, list_cost: null, list_cost_at_least: true }),
      row({ model_id: 'gpt', cost: null }),
    ]),
  )
  const state = convState({
    runs: [run('r', 'completed')],
    messages: said('r'),
    agents: [agent('r', 'completed'), coder('r')],
  })
  render(
    <MessageList state={state} onRemoveQueued={() => {}} onOpenChange={() => {}} onDecide={noop} onUsage={onUsage} />,
  )
  const line = screen.getByRole('region', { name: WORK })
  await userEvent.click(within(line).getByRole('button', { name: 'details ▸' }))
  // (what a CLI says is never added to your prices' sum; the whole of it under the pointer)
  expect(await within(line).findByText('≈ $0.42 · 0.6 AI credits · worth ≈ $0.0018+')).toHaveAttribute(
    'title',
    '≈ 0.42 USD · 0.6 AI credits · worth ≥ 0.0018 USD at list prices · not known: sonnet, gpt',
  )
  expect(line).toHaveTextContent('+ and what sonnet and gpt used: their cost is not known.')
  expect(line).toHaveTextContent('Cost at your prices, worth at list prices.')
})

test('a cost not known is said though its model has a price; a price of the catalogue is named; tokens not reported are the tokens’ "+", not the cost’s', async () => {
  const state = convState({
    runs: [run('r', 'completed')],
    messages: said('r'),
    agents: [
      agent('r', 'completed', { input_tokens: 100, output_tokens: 10 }),
      coder('r', { input_tokens: null, output_tokens: null }),
    ],
  })
  const price = { model_id: 'gpt-6-sol', currency: 'USD', input: 1, output: 2 } as Price
  let read!: (usage: Usage) => void
  const spent = [
    row({ cost: { amount: 0.04, currency: 'USD', price_from: 'models.dev' } }),
    row({ model_id: 'gpt-6-sol', cost: null }),
  ]
  const onUsage = vi
    .fn()
    .mockReturnValueOnce(new Promise<Usage>(resolve => (read = resolve)))
    .mockResolvedValueOnce(
      usage([
        row({ cost: { amount: 0.04, currency: 'USD' } }),
        row({ model_id: 'luna', cost: null, nano_aiu: 602_273_000, unknown_agents: 1 }),
      ]),
    )
  const list = (prices: Price[]) => (
    <MessageList
      state={state}
      onRemoveQueued={() => {}}
      onOpenChange={() => {}}
      onDecide={noop}
      onUsage={onUsage}
      prices={prices}
    />
  )
  const { rerender } = render(list([price]))
  const line = screen.getByRole('region', { name: WORK })
  await userEvent.click(within(line).getByRole('button', { name: 'details ▸' }))
  const notes = () => line.querySelector('.turn-table-notes')
  // Not read yet: the "+" of the page's own count says what it stands for too.
  expect(within(line).getByText('110+')).toBeInTheDocument()
  expect(notes()).toHaveTextContent('+ and what was not reported.')
  read(usage(spent))
  expect(await within(line).findByText('≈ $0.04+')).toBeInTheDocument()
  expect(notes()).toHaveTextContent('+ and what gpt-6-sol used: its cost is not known. Cost at models.dev’s prices.')
  rerender(list([]))
  expect(await within(line).findByText('≈ $0.04 · 0.6 AI credits')).toBeInTheDocument()
  expect(notes()).toHaveTextContent('+ and what luna used: its other tokens are not known. Cost at your prices.')
})

test('what is not known is left out of the line and of the details - never a made-up zero', async () => {
  const state = convState({
    runs: [run('r', 'failed', { error: 'boom' })],
    messages: said('r'),
    agents: [
      agent('r', 'failed', { input_tokens: null, output_tokens: null }),
      coder('r', { input_tokens: null, output_tokens: null }),
    ],
  })
  render(<MessageList state={state} onRemoveQueued={() => {}} onOpenChange={() => {}} onDecide={noop} />)
  const line = screen.getByRole('region', { name: WORK })
  expect(within(line).getByText('1 agent')).toBeInTheDocument()
  await userEvent.click(within(line).getByRole('button', { name: 'details ▸' }))
  expect(
    within(line)
      .getAllByRole('rowheader')
      .map(one => one.textContent!.trim()),
  ).toEqual(['Agents'])
  expect(within(line).getAllByRole('button')).toHaveLength(1)
})

test('a turn at work has no line yet', () => {
  const state = convState({
    runs: [run('r', 'running')],
    messages: said('r'),
    agents: [agent('r'), coder('r', { status: 'running' })],
  })
  render(<MessageList state={state} onRemoveQueued={() => {}} onOpenChange={() => {}} onDecide={noop} />)
  expect(screen.queryByRole('region', { name: WORK })).toBeNull()
})

test('a server the turn left running is said on the line (slice 42b); once stopped it is not', () => {
  const serving = command('k', 'r', {
    command: 'npm run dev',
    keep_running: true,
    status: 'running',
    exit_code: null,
    ended_at: null,
  })
  const state = convState({
    runs: [run('r', 'completed')],
    messages: said('r'),
    agents: [agent('r', 'completed')],
    commands: [serving],
  })
  const { unmount } = render(
    <MessageList state={state} onRemoveQueued={() => {}} onOpenChange={() => {}} onDecide={noop} />,
  )
  expect(screen.getByRole('region', { name: WORK })).toHaveTextContent('a server running')
  unmount()
  render(
    <MessageList
      state={{ ...state, commands: [{ ...serving, status: 'killed' }] }}
      onRemoveQueued={() => {}}
      onOpenChange={() => {}}
      onDecide={noop}
    />,
  )
  expect(screen.queryByRole('region', { name: WORK })).toBeNull()
})

test('a server stays open while a proposed file asks nothing, on the line and in the details', async () => {
  const serving = command('k', 'r', {
    command: 'npm run dev',
    keep_running: true,
    status: 'running',
    exit_code: null,
    ended_at: null,
  })
  const state = convState({
    runs: [run('r', 'completed')],
    messages: said('r'),
    agents: [agent('r', 'completed')],
    commands: [serving],
    fileChanges: [fileChange('f', 'r', { status: 'proposed' })],
  })
  render(<MessageList state={state} onRemoveQueued={() => {}} onOpenChange={() => {}} onDecide={noop} />)
  const line = screen.getByRole('region', { name: WORK })
  expect(line.querySelector('.turn-summary-line > span')).toHaveTextContent(/a server running$/)
  expect(line.querySelector('table')).toBeNull()
  await userEvent.click(within(line).getByRole('button', { name: /^details/ }))
  expect(within(line).getByRole('button', { name: /^details/ })).toHaveAttribute('aria-expanded', 'true')
  expect(
    within(line)
      .getAllByRole('rowheader')
      .map(one => one.textContent!.trim()),
  ).toEqual(['Left open'])
  expect(within(line).getByRole('row', { name: 'Left open a server running' })).toBeInTheDocument()
})

const listOf = (state: Parameters<typeof MessageList>[0]['state'], onUsage = vi.fn().mockResolvedValue(usage([]))) => (
  <MessageList state={state} onRemoveQueued={() => {}} onOpenChange={() => {}} onDecide={noop} onUsage={onUsage} />
)
/** The request of the canvas's tests, each answer with words of its own and every agent's tokens known (100 in, 10 out). */
function request(until?: number) {
  const state = requestOf(until)
  state.messages.push(...state.runs.map(one => assistantMessage(`said-${one.id}`, one.id, `Answer ${one.id}.`)))
  state.agents = state.agents.map(one => ({ ...one, input_tokens: 100, output_tokens: 10 }))
  return state
}

test('the line under the last answer says the request first: a narrow chat cuts its end', () => {
  const state = request()
  const last = state.runs[state.runs.length - 1]
  state.agents.push(coder(last.id))
  render(listOf(state))
  expect(screen.getByText(/your request/)).toHaveTextContent(/^your request: 3 answers in .+ · 1 agent$/)
})

test('under the last answer of a request its whole: the answers its agents’ reports woke, the time from the message, what all of it spent', async () => {
  const onUsage = vi.fn((_: string, whole?: boolean) =>
    Promise.resolve(
      usage([
        row({ cost: { amount: whole ? 0.9 : 0.1, currency: 'USD', at_least: whole } }),
        ...(whole ? [row({ model_id: 'luna', input_tokens: 7, output_tokens: null, unknown_agents: 1 })] : []),
      ]),
    ),
  )
  render(listOf(request(), onUsage))
  const all = screen.getAllByRole('region', { name: WORK })
  const last = all[all.length - 1]
  // Said once, under the last: 0 s to 140 s.
  expect(screen.getAllByText(/your request/)).toHaveLength(1)
  // (whole under the pointer: a narrow chat cuts the line)
  expect(within(last).getByText('your request: 3 answers in 2m 20s')).toHaveAttribute(
    'title',
    'your request: 3 answers in 2m 20s',
  )
  expect(onUsage).not.toHaveBeenCalled()
  await userEvent.click(within(last).getByRole('button', { name: 'details ▸' }))
  expect(await within(last).findByText('≈ $0.90+')).toHaveAttribute('title', '≥ 0.90 USD · not known: luna')
  const rows = within(last).getAllByRole('row')
  expect(
    rows.map(one =>
      within(one)
        .getAllByRole('cell')
        .map(cell => cell.textContent),
    ),
  ).toEqual([[''], ['20s', '2m 20s'], ['–', '2'], ['110', '117+'], ['≈ $0.10', '≈ $0.90+']])
  expect(
    within(last)
      .getAllByRole('columnheader')
      .map(one => one.textContent),
  ).toEqual(['This answer', 'Whole request · 3 answers'])
  expect(within(last).getByText('117+')).toHaveAttribute('title', '≥ 117 tokens · 1 unknown')
  expect(last.querySelector('.turn-table-notes')).toHaveTextContent(
    '+ and what luna used: its other tokens and cost are not known. Cost at your prices. The whole request’s time counts the waiting.',
  )
  expect(onUsage.mock.calls).toEqual([['w2'], ['w2', true]])
})

test('of a request’s whole, what is not known is said so: a part of its tokens, an end not on record, a cost that could not be read', async () => {
  const state = request()
  state.agents[1] = { ...state.agents[1], input_tokens: null, output_tokens: null, ended_at: null }
  render(listOf(state, vi.fn().mockRejectedValue(new Error('gone'))))
  const last = screen.getByText('your request: 3 answers in –').closest('section')!
  await userEvent.click(within(last).getByRole('button', { name: 'details ▸' }))
  expect(within(last).getByRole('row', { name: /^Agents’ tokens/ })).toHaveTextContent('440+')
  expect(await within(last).findByText(/^What it cost could not be read\./)).toBeInTheDocument()
  expect(within(last).queryByRole('row', { name: /^Cost/ })).toBeNull()
})

test('no whole is said while something of the request is at work, nor for a request of one answer', () => {
  const { rerender } = render(listOf(request(90)))
  expect(screen.queryByText(/your request/)).toBeNull()
  rerender(listOf(request(50)))
  expect(screen.queryByText(/your request/)).toBeNull()
})
