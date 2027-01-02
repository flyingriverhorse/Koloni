import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api, ApiError } from '../api/client'
import type { GoOnOffer, PlanWait, Provider, Run } from '../api/types'
import { applyEvent, type ConvState } from '../state/applyEvent'
import { agent, assistantMessage, convState, run, userMessage } from '../test-fixtures'
import { atWorkLine } from './atWork'
import { MessageList } from './MessageList'
import { wokeBy } from './woken'

afterEach(() => vi.restoreAllMocks())

const SOON = new Date(Date.now() + 60_000).toISOString()
const clock = new Date(SOON).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
const WAIT: PlanWait = { run_id: 'r', plan: 'Claude Code', at: SOON, cut: true }
const PILOT = { provider_id: 'p', provider: 'Copilot', model: 'astra' }
const SMALL = { provider_id: 'q', provider: 'agy', model: 'flash' }
const PROVIDERS = [{ name: 'Claude Code', kind: 'claude_cli' }] as Provider[]

function shown(planWait: PlanWait | null, offer: GoOnOffer, over: Partial<ConvState> = {}) {
  vi.spyOn(api, 'get').mockResolvedValue(offer)
  const lead = agent('r', 'failed', {
    name: 'Lead',
    provider_name: 'Claude Code',
    failure: 'rate_limited',
    failure_resets_at: SOON,
  })
  const state = convState({
    runs: [run('r', 'failed', { error: 'You have hit your limit' })],
    agents: [lead],
    messages: [userMessage('r', 'write the letters'), assistantMessage('m', 'r', 'I begin')],
    planWait,
    ...over,
  })
  render(
    <MessageList
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      providers={PROVIDERS}
      state={state}
    />,
  )
  return state
}

test('work its plan cut short says when it goes on, with Cancel and the first model that can take it up', async () => {
  const state = shown(WAIT, { same: true, first: PILOT, more: [SMALL] })
  const card = screen.getByRole('status')
  expect(card).toHaveTextContent(`Claude Code's limit is reached. It goes on at ${clock}. Cancel`)
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  await userEvent.click(await screen.findByRole('button', { name: 'Go on with astra' }))
  const url = `/conversations/${state.conversation.id}/go-on`
  expect(post).toHaveBeenCalledWith(url, expect.objectContaining({ provider_id: 'p', model: 'astra' }))
  expect(screen.queryByRole('button', { name: 'Go on' })).toBeNull() // (it does by itself)
  expect(within(card).getByText('More models').closest('details')).not.toHaveAttribute('open')
  const cancel = vi.spyOn(api, 'delete').mockResolvedValue(undefined)
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(cancel).toHaveBeenCalledWith(url)
})

test('a CLI none of whose models is ranked goes by its own name', async () => {
  const codex = { provider_id: 'c', provider: 'Codex', model: null }
  const state = shown(WAIT, { same: true, first: codex, more: [{ ...PILOT, model: null }] })
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  await userEvent.click(await screen.findByRole('button', { name: 'Go on with Codex' }))
  const url = `/conversations/${state.conversation.id}/go-on`
  expect(post).toHaveBeenCalledWith(url, expect.objectContaining({ provider_id: 'c', model: null }))
  expect(screen.getByText('Copilot’s own default')).toBeInTheDocument()
})

test('a provider with many models shows its first three, the rest behind one line', async () => {
  const many = ['a', 'b', 'c', 'd', 'e'].map(model => ({ ...PILOT, model }))
  shown(WAIT, { same: true, first: null, more: [...many, SMALL] })
  const rest = (await screen.findByText('2 more of Copilot’s')).closest('details')!
  expect(rest).not.toHaveAttribute('open')
  expect(within(rest).getByText('Copilot · d')).toBeInTheDocument()
  expect(within(rest).queryByText('Copilot · c')).toBeNull()
  expect(screen.getByText('agy · flash')).toBeInTheDocument()
  expect(screen.queryByText(/more of agy/)).toBeNull()
})

test('with nothing waiting, Go on is a press, and a refusal is said beside it', async () => {
  shown(null, { same: true, first: null, more: [] })
  const press = await screen.findByRole('button', { name: 'Go on' })
  expect(screen.queryByText(/It goes on/)).toBeNull()
  const post = vi.spyOn(api, 'post').mockRejectedValue(new ApiError(409, 'there is nothing to go on with here now'))
  await userEvent.click(press)
  expect(post.mock.calls[0][1]).not.toHaveProperty('model')
  expect(await screen.findByRole('alert')).toHaveTextContent('there is nothing to go on with here now')
})

test('where no model can take it up, the old way is said', async () => {
  shown(null, { same: false, first: null, more: [] })
  expect(await screen.findByText(/write “go on”: the work carries on/)).toBeInTheDocument()
  await waitFor(() => expect(screen.queryByRole('button', { name: /^Go on/ })).toBeNull())
})

test('reports that wait for the plan say so, with Cancel', () => {
  const runs: Run[] = [run('r', 'completed')]
  const report = { ...assistantMessage('n', 'r', 'done'), role: 'agent' as const, agent_id: 'r', from_agent_id: 'c' }
  const agents = [agent('r', 'completed', { depth: 0 })]
  const state = shown(
    { ...WAIT, cut: false },
    { same: false, first: null, more: [] },
    { runs, agents, messages: [userMessage('r', 'go'), report] },
  )
  expect(screen.getByRole('status')).toHaveTextContent(
    `Claude Code's limit is reached. The reports that wait are read at ${clock}. Cancel`,
  )
  expect(atWorkLine(state, null)).toBeNull() // (the box says it, with the time)
  expect(atWorkLine({ ...state, planWait: null }, null)).toBe('1 report waits for your next message')
  expect(applyEvent(state, 9, 'plan_wait.updated', { plan_wait: null }).planWait).toBeNull()
})

test('an answer that went on by itself says why over it', () => {
  const on = (content: string, extra: ConvState['messages'] = []) => {
    const line = { ...assistantMessage('k', 'w', content), role: 'koloni' as const }
    const runs = [run('r', 'failed'), run('w', 'running', { woken: true, woken_by: 'r' })]
    return wokeBy(convState({ runs, messages: [line, ...extra] }), runs[1])
  }
  const back = "Claude Code's plan is back, so the work goes on."
  expect(on(back)).toMatchObject({ who: "Claude Code's plan", did: 'is back' })
  expect(on('You went on with Copilot · astra.')).toMatchObject({ who: 'You', did: 'went on' })
  expect(on('You pressed Go on.')).toMatchObject({ who: 'You', did: 'went on' })
  const put = "You put Coder's and Tester's work in, so the rest goes on."
  expect(on(put)).toMatchObject({ who: 'You', did: "put Coder's and Tester's work in" })
  expect(on("You put Coder's work in, so the Orchestrator looks whether something is left.")).toMatchObject({
    did: "put Coder's work in",
  })
  const report = { ...assistantMessage('n', 'w', 'x'), role: 'agent' as const, from_agent_id: 'c' }
  expect(on(back, [report])).toMatchObject({ did: 'reported' })
})
