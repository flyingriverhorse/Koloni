import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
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
