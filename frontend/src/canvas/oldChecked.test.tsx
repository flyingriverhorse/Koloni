import { cleanup } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { Message } from '../api/types'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { deriveGraph } from './deriveGraph'
import { nodeOf } from './foldGraph'
import { drawScene } from './scenes.fixtures'

// 0.2.2: Checked is gone. An old chat still holds its records - a `checked` message, KOLONİ's own test run at the answer's
// end (`koloni_proof_…`), a Reviewer KOLONİ opened to look, and the Checks box's fold kept by its id: none of them is drawn.

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const checked: Message = {
  ...assistantMessage('k', 'r', '✓ Tests passed: pytest - 2 passed'),
  role: 'checked',
  agent_id: null,
  checked: [
    { kind: 'tests', state: 'passed', text: 'Tests passed: pytest - 2 passed', command: 'pytest', started_at: null },
  ],
}
const old = () =>
  convState({
    runs: [run('r', 'completed')],
    agents: [
      agent('r', 'completed'),
      agent('r', 'completed', {
        id: 'rv',
        role_name: 'Reviewer',
        name: 'Reviewer',
        parent_agent_id: 'r',
        depth: 1,
        tool_call_id: 'look',
      }),
      // (and a Coder the Orchestrator opened itself: drawn, its line from the Orchestrator)
      agent('r', 'completed', {
        id: 'c',
        role_name: 'Coder',
        name: 'Coder',
        parent_agent_id: 'r',
        depth: 1,
        tool_call_id: 'own',
      }),
    ],
    toolCalls: [
      toolCall('p', 'r', 'run_command', 'succeeded', '{"command":"pytest"}', { provider_call_id: 'koloni_proof_p' }),
      toolCall('look', 'r', 'spawn_agent', 'succeeded', '{"role":"Reviewer"}', {
        provider_call_id: 'koloni_proof_review_1',
      }),
      toolCall('own', 'r', 'spawn_agent', 'succeeded', '{"role":"Coder"}', { provider_call_id: 'call_own' }),
    ],
    messages: [userMessage('r', 'fix it'), assistantMessage('m', 'r', 'Fixed.'), checked],
  })

test('an old chat’s Checked records draw no Checks box, no line into one, and no agent KOLONİ opened to look', async () => {
  const graph = deriveGraph(old())
  expect(graph.nodes.map(n => n.id).filter(id => id.startsWith('checks:'))).toEqual([])
  expect(graph.nodes.some(n => n.id === 'agent:rv')).toBe(false)
  expect(
    graph.edges.filter(e => [e.source, e.target].some(id => id.startsWith('checks:') || id === 'agent:rv')),
  ).toEqual([])
  // (A selection of the old box - kept, say, from before the upgrade - stands for nothing.)
  expect(nodeOf(graph, 'checks:r')).toBeUndefined()
  // Drawn as the canvas draws it, with the old box's fold still kept: no error, the Orchestrator's and its Coder's cards.
  const { nodes } = await drawScene(old(), { 'checks:r': true })
  expect(nodes.map(n => n.id)).toEqual(expect.arrayContaining(['agent:r', 'agent:c']))
  expect(nodes.filter(n => n.id.startsWith('checks:') || n.id === 'agent:rv')).toEqual([])
  expect(document.querySelector('.react-flow__node-checks')).toBeNull()
})
