import type { Agent, Merge, View } from '../api/types'
import type { ConvState, PlanPoint, PlanRow } from '../state/applyEvent'
import { agent, convState, run, toolCall, userMessage } from '../test-fixtures'
import { deriveGraph } from './deriveGraph'
import { type StepData, withPlanMaps } from './planMap'

/** A list as `plan_list.py` keeps an approved plan's: each step with its number. */
export const row = (id: number, status: PlanRow['status'] = 'pending', over: Partial<PlanRow> = {}): PlanRow => ({
  id,
  step: `Step ${id}`,
  status,
  ...over,
})
let seq = 0
export const shows = (steps: PlanRow[], points?: PlanPoint[], runId = 'w') => {
  const said = JSON.stringify({ steps, ...(points && { done_when: points }) })
  return toolCall(`p${++seq}`, runId, 'update_plan', 'succeeded', said, { seq })
}

/** The minute of the hour the work began in. */
export const at = (minute: number) => new Date(Date.UTC(2026, 9, 5, 10, minute)).toISOString()

/** An agent the Orchestrator opened for a step, at work from one minute - to another, where it is done. */
export const worker = (id: string, step: number | null, from: number, to?: number, over: Partial<Agent> = {}): Agent =>
  agent('w', to === undefined ? 'running' : 'completed', {
    id,
    parent_agent_id: 'w',
    depth: 1,
    role_name: 'Coder',
    name: id,
    step,
    created_at: at(from),
    started_at: at(from),
    ended_at: to === undefined ? null : at(to),
    ...over,
  })

/** The work of a plan approved in the answer before it: each list the Orchestrator showed, and its agents. */
export function planWork(lists: ReturnType<typeof shows>[], agents: Agent[] = [], over: Partial<ConvState> = {}) {
  const plan = { text: '1. x', status: 'approved' as const, model_id: 'big', strongest: false }
  return convState({
    runs: [run('p', 'completed', { plan }), run('w', 'running', { started_at: at(0) })],
    messages: [userMessage('p', 'Keep a delivery address'), userMessage('w', 'Go ahead')],
    agents: [agent('p', 'completed'), agent('w'), ...agents],
    toolCalls: lists,
    ...over,
  })
}

export const taken = (agentId: string, status: Merge['status'], tried?: Merge['taken'] & object): Merge =>
  ({ id: `m-${agentId}`, run_id: 'w', agent_id: agentId, status, files: [], created_at: at(9), taken: tried }) as never

export const mapOf = (state: ConvState, made: View[] = []) => {
  const { nodes, edges } = withPlanMaps(state, deriveGraph(state, made))
  const own = nodes.filter(node => node.runId === 'w')
  const boxes = own.filter(node => node.kind === 'step').map(node => node.data as StepData)
  const box = (n: number) => boxes.find(one => one.n === n)!
  const said = (n: number) => [box(n).look, box(n).line]
  /** "1>2", and "1..2" where what is waited for is not done; the Orchestrator is W, when it is done G. */
  const name = (id: string) => (id.startsWith('step:') ? id.split(':')[2] : id.startsWith('goal:') ? 'G' : 'W')
  const lines = edges
    .filter(e => e.step)
    .map(e => `${name(e.source)}${e.step === 'done' ? '>' : '..'}${name(e.target)}`)
  return { nodes: own, edges, boxes, box, said, lines }
}
