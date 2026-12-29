import { cleanup } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { Message } from '../api/types'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { deriveGraph } from './deriveGraph'
import { nodeOf } from './foldGraph'
import { drawScene } from './scenes.fixtures'

// Checked is gone. An old chat still holds its records - a `checked` message, KOLONİ's own test run at the answer's
// end (`koloni_proof_…`), a Reviewer KOLONİ opened to look, and the Checks box's fold kept by its id: no Checks box is
// drawn, and the Reviewer is drawn as any agent.

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const checked: Message = {
  ...assistantMessage('k', 'r', '✓ Tests passed: pytest - 2 passed'),
  role: 'checked',
  agent_id: null,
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

test('an old chat’s Checked records draw no Checks box and no line into one; the agent KOLONİ opened to look is drawn as any', async () => {
  const graph = deriveGraph(old())
  expect(graph.nodes.map(n => n.id).filter(id => id.startsWith('checks:'))).toEqual([])
  expect(graph.edges.filter(e => [e.source, e.target].some(id => id.startsWith('checks:')))).toEqual([])
  // (A selection of the old box - kept, say, from before the upgrade - stands for nothing.)
  expect(nodeOf(graph, 'checks:r')).toBeUndefined()
  // Drawn as the canvas draws it, with the old box's fold still kept: no error, every agent's card.
  const { nodes } = await drawScene(old(), { 'checks:r': true })
  expect(nodes.map(n => n.id)).toEqual(expect.arrayContaining(['agent:r', 'agent:c', 'agent:rv']))
  expect(nodes.filter(n => n.id.startsWith('checks:'))).toEqual([])
  expect(document.querySelector('.react-flow__node-checks')).toBeNull()
})
