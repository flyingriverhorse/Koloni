import { cleanup, render, screen, within } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import type { Finding } from '../agents/foundWords'
import type { ChannelMessage } from '../api/types'
import { deriveGraph } from '../canvas/deriveGraph'
import { type GoalData, withPlanMaps } from '../canvas/planMap'
import type { ConvState } from '../state/applyEvent'
import { CommandRow } from '../commands/CommandRow'
import { agent, assistantMessage, command, convState, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'
import { ToolRun } from './ToolRun'
import { TurnSteps } from './TurnSteps'

// F411, K4: commands a judge refused and one KOLONİ did - each call denied to its agent - are said as that.
const calls = ['1', '2', '3'].map(id => toolCall(id, 'r', 'run_command', 'denied', '{"command":"python q.py"}'))
const judged = { kind: 'risk', verdict: 'refuse', why: 'risky', model: 'haiku' } as ReturnType<typeof command>['judged']
const state = {
  commands: [
    command('k1', 'r', { tool_call_id: '1', status: 'refused', judged }),
    command('k2', 'r', { tool_call_id: '2', status: 'refused', judged }),
    command('k3', 'r', { tool_call_id: '3', status: 'refused', judged: { ...judged!, model: '' } }),
  ],
  fileChanges: [],
}

test('a turn folded and a run of calls count refused commands as such, not rejected', () => {
  render(
    <>
      <TurnSteps refocus={false} ended="completed" count={3} took={null} calls={calls} state={state}>
        steps
      </TurnSteps>
      <ToolRun calls={calls} state={state}>
        rows
      </ToolRun>
    </>,
  )
  expect(screen.getAllByText('2 refused by the judge')).toHaveLength(2)
  expect(screen.getAllByText('1 refused by KOLONİ')).toHaveLength(2)
  expect(screen.queryByText(/rejected/)).toBeNull()
})

test('a command one of KOLONİ’s own limits kept from running is said refused by KOLONİ, not by the judge', () => {
  const limit = { ...judged, model: '', not_run: true } as typeof judged
  const commands = [command('k1', 'r', { tool_call_id: '1', status: 'refused', judged: limit })]
  render(
    <ToolRun calls={calls.slice(0, 1)} state={{ commands, fileChanges: [] }}>
      rows
    </ToolRun>,
  )
  expect(screen.getAllByText('1 refused by KOLONİ')).toHaveLength(1)
  expect(screen.queryByText(/judge/)).toBeNull()
})

test('a turn folded names the skills it used, and a script of one opened is named over its command', () => {
  const skill = toolCall('1', 'r', 'use_skill', 'succeeded', '{"name":"letters"}')
  render(
    <TurnSteps
      refocus={false}
      ended="completed"
      count={2}
      took="9s"
      calls={[skill, toolCall('2', 'r', 'use_skill', 'failed', '{"name":"gone"}')]}
      state={{ commands: [], fileChanges: [] }}
    >
      steps
    </TurnSteps>,
  )
  expect(screen.getByText('Completed 2 steps in 9s · used the skill letters')).toBeInTheDocument()
  const script = toolCall('3', 'r', 'run_skill_script', 'succeeded', '{"skill":"letters","script":"make.py"}')
  render(<CommandRow command={command('c', 'r', { tool_call_id: '3' })} call={script} />)
  expect(screen.getByText('ran make.py of the skill letters')).toBeInTheDocument()
})

test.each([
  ['KOLONİ', {}],
  ['a CLI, under a call of its own', { origin: 'cli' as const, parent_call_id: '1' }],
])('what an agent found is one line of its own beside the closed steps: opened through %s', (_, how) => {
  const mended = {
    what: 'x',
    kind: 'code' as const,
    role: null,
    blocking: true,
    became: 'mended' as const,
    by: 'Orchestrator',
  }
  const by = (id: string, name: string) =>
    toolCall(id, 'r', name, 'succeeded', '{}', { message_id: 'm', seq: Number(id) })
  const tester = { id: 'k', name: 'Tester', role_name: 'Tester', parent_agent_id: 'r', depth: 1, tool_call_id: '2' }
  const conv = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed'), agent('r', 'completed', { ...tester, findings: [mended, mended] })],
    messages: [
      userMessage('r', 'go'),
      assistantMessage('m', 'r', 'I look first.'),
      assistantMessage('z', 'r', 'Done.'),
    ],
    toolCalls: [by('1', 'read_file'), { ...by('2', 'spawn_agent'), ...how }],
  })
  const { container } = render(
    <MessageList state={conv} onRemoveQueued={vi.fn()} onOpenChange={vi.fn()} onDecide={vi.fn()} />,
  )
  const line = screen.getByText('Tester: 2 findings, all mended')
  expect(line.closest('details')).not.toHaveAttribute('open')
  expect(container.querySelector('details.turn-steps')).not.toBeNull()
  expect(container.querySelector('details.turn-steps')).not.toContainElement(line)
})

/** "Kitap ödünç": one mended, two left; "Harbour boat": three looks, six and two mended, then nothing found. */
const job = (looks: Finding[][], steps?: object) => {
  const said = (findings: Finding[], i: number): ChannelMessage => ({
    ...{ id: `c${i}`, run_id: 'r', from_agent_id: 'k', to_agent_id: 'r', content: 'x', findings },
    ...{ kind: i ? 'reply' : 'report', created_at: `2026-12-30T10:0${i}:00Z` },
  })
  const tester = { id: 'k', name: 'Tester', role_name: 'Tester', parent_agent_id: 'r', depth: 1 }
  const shows = toolCall('9', 'r', 'update_plan', 'succeeded', JSON.stringify(steps ?? {}), { message_id: 'm' })
  return convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed'), agent('r', 'completed', { ...tester, findings: looks.at(-1) })],
    messages: [userMessage('r', 'go'), assistantMessage('m', 'r', 'I look.'), assistantMessage('z', 'r', 'Done.')],
    toolCalls: steps ? [shows] : [],
    channelMessages: looks.map(said),
  })
}
const found = (what: string, became: Finding['became'] = null, why: string | null = null): Finding => ({
  ...{ what, kind: 'code', role: null, blocking: true, became, why },
  by: became === 'mended' ? 'Orchestrator' : null,
})
const list = (state: ConvState) => {
  render(<MessageList state={state} onRemoveQueued={vi.fn()} onOpenChange={vi.fn()} onDecide={vi.fn()} />)
  return screen.queryByRole('region', { name: 'What was found' })
}

test('what was found stands in a list under the answer: open first, then left and why, the mended ones in one line', () => {
  const books = [
    found('late', 'mended'),
    found('no fines', 'left', 'you decide'),
    found('no names'),
    found('no log', 'left'),
  ]
  const its = list(job([books]))!
  expect(its.closest('details.turn-steps, .found-fold')).toBeNull()
  const lines = within(its).getAllByRole('listitem')
  expect(lines.map(one => one.textContent)).toEqual([
    'no namesTester · open',
    'no finesTester · left on purpose: you decide',
    'no logTester · left on purpose',
    'lateTester · mended by Orchestrator',
  ])
  expect(lines[3].closest('.found-fold')).not.toHaveAttribute('open')
  expect(within(its).getByText('1 mended')).toBeVisible()
  // Here they are read: many left stand open too.
  cleanup()
  const left = Array.from({ length: 15 }, (_, i) => found(`f${i}`, 'left', 'you decide'))
  expect(list(job([left]))!.querySelector('.found-fold')).toBeNull()
})

test('three looks are one list, what an earlier one left open aside; nothing found, no list', () => {
  const [six, two] = [6, 2].map(many => Array.from({ length: many }, (_, i) => found(`f${i}`, 'mended')))
  expect(list(job([six, [...two, found('again')], []]))).toHaveTextContent(/^What was found8 mended/)
  cleanup()
  expect(list(job([[]]))).toBeNull()
  cleanup()
  // Still at work: under its agent's row alone.
  const works = job([[found('late')]])
  expect(list({ ...works, runs: [run('r', 'running')] })).toBeNull()
})

test('a job whose map says when all is done has the list there, and not in the chat', () => {
  const steps = [1, 2, 3].map(id => ({ id, step: `Step ${id}`, status: 'completed' }))
  const state = job([[found('late', 'left', 'you decide')]], { steps, done_when: [{ point: 'It runs', met: true }] })
  expect(list(state)).toBeNull()
  const goal = withPlanMaps(state, deriveGraph(state)).nodes.find(node => node.kind === 'goal')!.data as GoalData
  expect(goal.found.map(one => [one.one.what, one.became])).toEqual([['late', 'left on purpose: you decide']])
  cleanup()
  // Steps, and no box that says when it is done.
  expect(list(job([[found('late')]], { steps }))).not.toBeNull()
})
