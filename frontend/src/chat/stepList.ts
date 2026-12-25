import type { ToolCall } from '../api/types'
import { answersOf, atWorkIn } from '../canvas/turns'
import { TERMINAL, type AgentLive, type ConvState } from '../state/applyEvent'

export type Step = NonNullable<AgentLive['plan']>[number]

/**
 * How a list of steps is shown. The newest of its request: `working` while an answer or an agent of the request is at
 * work, `stopped` where its last answer failed or was stopped - both open. All done, over with steps left, or followed by a
 * newer list: `line`, one line.
 */
export type StepList = { steps: Step[]; look: 'working' | 'stopped' | 'line'; runIds: string[] }

/** A call that shows the Orchestrator's steps (update_plan; a Codex plan of its own is kept as one): never a row, unless it went wrong. */
const showsSteps = (call: ToolCall) =>
  call.name === 'update_plan' && ['pending', 'running', 'succeeded'].includes(call.status)

/** The steps a call holds, as KOLONİ kept them (`shown_plan`: masked, cut). A list of one step is none. */
function stepsOf(call: ToolCall | undefined): Step[] | null {
  if (!call) return null
  try {
    const { steps } = JSON.parse(call.arguments) as { steps: Step[] }
    return steps.length > 1 ? steps : null
  } catch {
    return null
  }
}

/** The chat's calls without those that show steps, and each answer's list - its last call's -, by its first such call, which stays: the card's place. */
export function stepLists(state: ConvState): { calls: ToolCall[]; lists: Map<string, StepList> } {
  const leads = new Set(state.agents.filter(a => a.depth === 0).map(a => a.id))
  const shows = state.toolCalls
    .filter(call => leads.has(call.agent_id) && showsSteps(call))
    .sort((a, b) => a.seq - b.seq)
  const lists = new Map<string, StepList>()
  const newest = new Map<string, StepList>()
  for (const run of state.runs) {
    const mine = shows.filter(call => call.run_id === run.id && call.status === 'succeeded')
    const steps = stepsOf(mine.at(-1))
    // (An answer whose plan is on its card shows its steps there: they move only once approved, in another answer.)
    if (!steps || run.plan) continue
    const answers = answersOf(state, run)
    const list: StepList = { steps, look: 'line', runIds: answers.map(one => one.id) }
    lists.set(mine[0].id, list)
    newest.set(list.runIds[0], list)
  }
  for (const list of newest.values()) list.look = lookOf(state, list)
  const hidden = new Set(shows.map(call => call.id).filter(id => !lists.has(id)))
  return { calls: state.toolCalls.filter(call => !hidden.has(call.id)), lists }
}

function lookOf(state: ConvState, { steps, runIds }: StepList): StepList['look'] {
  if (steps.every(step => step.status === 'completed')) return 'line'
  const runs = state.runs.filter(run => runIds.includes(run.id))
  if (runs.some(run => !TERMINAL.has(run.status)) || atWorkIn(state, runIds)) return 'working'
  return runs.at(-1)?.status === 'completed' ? 'line' : 'stopped'
}
