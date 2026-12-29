import { AT_WORK } from '../agents/agentStatus'
import type { Agent, Run, ToolCall } from '../api/types'
import { answersOf, atWorkIn, headsOf } from '../canvas/turns'
import { TERMINAL, type ConvState, type PlanPoint, type PlanRow as Step } from '../state/applyEvent'

/**
 * A request's list of steps, as the Orchestrator showed it last in any of its answers. `working` while an answer or an
 * agent of it is at work or waits for the user, `stopped` where its last answer failed or was stopped with steps left,
 * else `over`; `proposed` of a plan that waits on its card (planMap.ts: no list of the chat's). `turns`: somebody is at
 * work right now - not only waited for. `points`: when it is done. `calls`: every list of the request, oldest first, the
 * last one this.
 */
export type StepList = {
  steps: Step[]
  points: PlanPoint[]
  look: 'working' | 'stopped' | 'over' | 'proposed'
  turns: boolean
  runIds: string[]
  calls: ToolCall[]
}

export const doneOf = (steps: Step[]) => steps.filter(step => step.status === 'completed').length
/** The steps still part of the job: those left out are shown, and counted nowhere. */
export const standing = (steps: Step[]) => steps.filter(step => step.status !== 'left_out')

/** A call that shows the Orchestrator's steps (update_plan; a Codex plan of its own is kept as one): never a row, unless it went wrong. */
export const showsSteps = (call: ToolCall) =>
  call.name === 'update_plan' && ['pending', 'running', 'succeeded'].includes(call.status)

/** What a call shows, as KOLONİ kept it (`plan_list.py`: masked, cut). A list of one step is none. */
export function shownBy(call: ToolCall | undefined): Pick<StepList, 'steps' | 'points'> | null {
  if (!call) return null
  try {
    const { steps, done_when: points = [] } = JSON.parse(call.arguments) as { steps: Step[]; done_when?: PlanPoint[] }
    return steps.length > 1 ? { steps, points } : null
  } catch {
    return null
  }
}

interface Lists {
  calls: ToolCall[]
  lists: Map<string, StepList>
}

const known = new WeakMap<ToolCall[], Pick<ConvState, 'runs' | 'agents'> & { found: Lists }>()

/** The chat's calls without those that show steps, and each request's one list by its first such call, which stays: the
 *  list's place. Oldest request first. Worked out once for the chat and the line over its message box. */
export function stepLists(state: ConvState): Lists {
  const { runs, agents, toolCalls } = state
  const kept = known.get(toolCalls)
  if (kept?.runs === runs && kept.agents === agents) return kept.found
  const found = listsOf(state)
  known.set(toolCalls, { runs, agents, found })
  return found
}

function listsOf(state: ConvState): Lists {
  const leads = new Set(state.agents.filter(a => a.depth === 0).map(a => a.id))
  const shows = state.toolCalls.filter(call => leads.has(call.agent_id) && showsSteps(call))
  const withSteps = new Set(shows.map(call => call.run_id))
  const heads = headsOf(state.runs)
  const asked = new Set(state.runs.filter(run => withSteps.has(run.id)).map(run => heads.get(run.id)))
  // (An answer whose plan is on its card, there or gone on to a later one's, or being written, shows its steps there: they
  // move only once approved, in another answer.)
  const onCard = new Set(
    state.runs.flatMap(run => [run.plan || run.plan_turn ? run.id : null, run.plan?.of]).filter(id => id != null),
  )
  const lists = new Map<string, StepList>()
  for (const run of state.runs) {
    if (!asked.delete(heads.get(run.id))) continue
    const answers = answersOf(state, run)
    const mine = answers
      .filter(one => !onCard.has(one.id))
      .flatMap(one =>
        shows.filter(call => call.run_id === one.id && call.status === 'succeeded').sort((a, b) => a.seq - b.seq),
      )
    const last = shownBy(mine.at(-1)) // (the newest, where it is of one step too: K66)
    if (last && !(answers.length === 1 && onlyMeant(state, run, mine.at(-1)!, last.steps)))
      lists.set(mine[0].id, {
        ...last,
        runIds: answers.map(one => one.id),
        calls: mine,
        ...lookOf(state, last.steps, answers),
      })
  }
  const hidden = new Set(shows.map(call => call.id).filter(id => !lists.has(id)))
  return { calls: state.toolCalls.filter(call => !hidden.has(call.id)), lists }
}

/** Whether a list may be a plan's nobody has agreed to: of an answer to a message of the user's that asked for a yes
 *  (agree_first: refused, or on its way to the card), or that is not over or was cut short - with nothing begun and nothing
 *  else done since. */
function onlyMeant(state: ConvState, run: Run, list: ToolCall, steps: Step[]): boolean {
  if (!run.by_user || steps.some(step => step.status !== 'pending')) return false
  const calls = state.toolCalls.filter(call => call.agent_id === list.agent_id)
  return (
    (run.status !== 'completed' || calls.some(call => call.name === 'agree_first')) &&
    !calls.some(call => call.seq > list.seq && !['update_plan', 'agree_first'].includes(call.name))
  )
}

function lookOf(state: ConvState, steps: Step[], runs: Run[]): Pick<StepList, 'look' | 'turns'> {
  const below = atWorkIn(
    state,
    runs.map(run => run.id),
  )
  const turns = below > 0 || runs.some(run => run.status === 'running')
  if (turns || runs.some(run => !TERMINAL.has(run.status))) return { look: 'working', turns }
  const left = doneOf(steps) < standing(steps).length && runs.at(-1)?.status !== 'completed'
  return { look: left ? 'stopped' : 'over', turns }
}

/** The list pinned over the message box: the newest request's at work. */
export const pinnedSteps = (state: ConvState): StepList | undefined =>
  [...stepLists(state).lists.values()].findLast(list => list.look === 'working')

/** Who of the list's request is at work, from KOLONİ's record: its agents, else the Orchestrator itself. */
export function workersOf(state: ConvState, { runIds }: StepList): Agent[] {
  const of = state.agents.filter(one => runIds.includes(one.run_id))
  const below = of.filter(one => one.depth > 0 && AT_WORK.has(one.status))
  return below.length ? below : of.filter(one => one.depth === 0 && one.status === 'running')
}
