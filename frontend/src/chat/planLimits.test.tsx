import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import { standsAs } from '../agents/agentStatus'
import { SpawnRow } from '../agents/SpawnRow'
import type { Agent, Provider, Run } from '../api/types'
import { agent, assistantMessage, convState, run, userMessage } from '../test-fixtures'
import { dayAndTime } from '../agents/failure'
import { nowIn } from '../shell/now'
import { MessageList } from './MessageList'
import { planLimits } from './planLimits'
import { wokeBy } from './woken'

const NOW = new Date(2027, 0, 2, 12, 0).getTime()
const at = (hours: number) => new Date(NOW + hours * 3600000).toISOString()
const clock = (iso: string) => new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
const PROVIDERS = [
  { name: 'Codex', kind: 'codex_cli' },
  { name: 'Claude Code', kind: 'claude_cli' },
  { name: 'Api', kind: 'openai_compat' },
] as Provider[]

const sub = (id: string, status: Agent['status'], over: Partial<Agent> = {}) =>
  agent('r', status, {
    id,
    name: id,
    depth: 1,
    parent_agent_id: 'r',
    provider_name: 'Codex',
    created_at: at(-2),
    ...over,
  })
const moved = (id: string, resets_at: string | null) =>
  sub(id, 'running', { provider_name: 'Claude Code', left_full: { provider: 'Codex', resets_at } })
const fell = (id: string, over: Partial<Agent> = {}) =>
  sub(id, 'failed', { failure: 'rate_limited', failure_resets_at: at(2), ended_at: at(-1), ...over })

function said(agents: Agent[], runs: Run[] = [run('r', 'running')]) {
  const state = convState({ runs, agents: [agent('r', 'running', { name: 'Lead', depth: 0 }), ...agents] })
  return planLimits(state, state.runs[0], PROVIDERS, NOW).map(one => one.said)
}

test('agents a full plan sent on to another model are one line, with when it is back', () => {
  const three = [moved('Coder', at(2)), moved('Coder 2', at(2)), moved('Tester', null)]
  expect(said(three)).toEqual([
    `Codex's plan is used up; it is back at ${clock(at(2))}. 3 agents went on with Claude Code.`,
  ])
  // Another day, by its name; no time known, none said; an API has no plan.
  expect(said([moved('Coder', at(48))])[0]).toContain(`it is back on ${dayAndTime(at(48))}. Coder went on with`)
  expect(said([moved('Coder', null)])).toEqual(["Codex's plan has reached its limit. Coder went on with Claude Code."])
  expect(said([fell('Coder', { provider_name: 'Api' })])[0]).toMatch(/^Api is at its limit; it is back at /)
  // Read again after it: it is not said to be used up now.
  expect(said([moved('Coder', at(-3))])[0]).toMatch(/^Codex's plan was used up until /)
})

test('agents that fell are told of once, and whether anyone was opened since', () => {
  const two = [fell('Coder'), fell('Tester')]
  const first = `Codex's plan is used up; it is back at ${clock(at(2))}. Coder and Tester did not finish; `
  expect(said(two)).toEqual([`${first}no other agent has taken over yet.`])
  // (Not one on the same plan, one opened before it, nor one of another request.)
  const no = [
    sub('Coder 3', 'running', { created_at: at(0) }),
    sub('Coder 4', 'running', { created_at: at(-2), provider_name: 'Claude Code' }),
    sub('Coder 5', 'running', { created_at: at(0), provider_name: 'Claude Code', run_id: 'other' }),
  ]
  const runs = [run('r', 'completed'), run('w', 'running', { woken: true, woken_by: 'r' }), run('other', 'running')]
  expect(said([...two, ...no], runs)).toEqual([`${first}no other agent has taken over yet.`])
  const since = ['a', 'b'].map(id =>
    sub(id, 'running', { created_at: at(0), provider_name: 'Claude Code', run_id: 'w' }),
  )
  expect(said([...two, ...since], runs)).toEqual([`${first}since then 2 were opened on Claude Code.`])
  // A plan each, and a real failure is none of this.
  expect(said([fell('Coder'), fell('Tester', { provider_name: 'Claude Code' })])).toHaveLength(2)
  expect(said([fell('Coder', { failure: 'cli_crashed' })])).toEqual([])
})

test('a limit is not drawn as a failure; a real failure is', () => {
  render(<SpawnRow agent={fell('Coder')} onSelect={vi.fn()} />)
  expect(screen.getByText('stopped at its limit')).toBeInTheDocument()
  expect(standsAs({ status: 'failed', failure: 'rate_limited' })[1]).toBe('var(--muted)')
  expect(standsAs({ status: 'failed', failure: 'cli_crashed' })).toEqual(['failed', 'var(--del)'])
  const report = { ...assistantMessage('n', 'w', 'x'), role: 'agent' as const, from_agent_id: 'Coder' }
  const woke = (one: Agent) => {
    const runs = [run('r', 'completed'), run('w', 'running', { woken: true, woken_by: 'r' })]
    return wokeBy(convState({ runs, agents: [one], messages: [report] }), runs[1])
  }
  expect(woke(fell('Coder'))).toMatchObject({ did: 'stopped at a limit', failed: false })
  expect(woke(fell('Coder', { failure: 'other' }))).toMatchObject({ did: 'failed', failed: true })
})

test("the Orchestrator's own limit: a plain line, how to go on, the raw words folded; an older answer says no more how", () => {
  const error = "Codex reported an error: You've hit your usage limit."
  const soon = new Date(Date.now() + 90 * 60000).toISOString()
  const lead = (id: string) =>
    agent(id, 'failed', {
      name: 'Lead',
      provider_name: 'Codex',
      failure: 'rate_limited',
      failure_resets_at: soon,
      error,
    })
  const shown = (runs: Run[]) => (
    <MessageList
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      providers={PROVIDERS}
      state={convState({
        runs,
        agents: [lead('r')],
        messages: [userMessage('r', 'do it'), assistantMessage('m', 'r', 'I begin')],
      })}
    />
  )
  const { rerender } = render(shown([run('r', 'failed', { error })]))
  const stopped = { ...run('r', 'failed', { error }), started_at: '2027-01-02T10:00:00Z' }
  expect(nowIn(convState({ runs: [stopped], agents: [lead('r')] }))).toMatchObject({
    look: 'off',
    words: 'Stopped at its limit',
  })
  const note = screen.getByRole('status')
  expect(note).toHaveTextContent(/^Codex's plan is used up; it is back .+\. The Orchestrator stopped there\./)
  expect(note).toHaveTextContent(
    'Wait until it resets, or pick another model. Then write “go on”: the work carries on where it stopped.',
  )
  expect(screen.getByText(error).closest('details')).not.toHaveAttribute('open')
  expect(screen.queryByText('Run failed')).toBeNull()
  rerender(shown([run('r', 'failed', { error }), run('r2', 'running')]))
  expect(screen.getByRole('status')).not.toHaveTextContent('go on')
  const poor = agent('r', 'failed', { provider_name: 'Api', failure: 'credits_exhausted' })
  const state = convState({ runs: [run('r', 'failed', { error })], agents: [poor] })
  expect(planLimits(state, state.runs[0], PROVIDERS)[0].said).toBe(
    'Api is out of credits. The Orchestrator stopped there.',
  )
})
