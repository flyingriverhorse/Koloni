import { titleOf } from '../agents/agentStatus'
import { atLimit } from '../agents/failure'
import type { Agent, Provider, Run } from '../api/types'
import { answersOf } from '../canvas/turns'
import { isCli } from '../models/ModelsPage'
import type { ConvState } from '../state/applyEvent'
import { refills } from '../usage/limitsText'

/** A plan an answer's agents met the limit of, in one line for all of them. */
export interface PlanLimit {
  /** Its provider's name. */
  plan: string
  said: string
  /** The Orchestrator itself stopped there. */
  lead: Agent | undefined
  /** It is known to be back. */
  back: boolean
}

const two = (time: Date) => time.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })

/** "at 14:00" today, else "on Tue 14:00", and past the week its date. */
const when = (iso: string, now: number) =>
  new Date(iso).toDateString() === new Date(now).toDateString() ? `at ${two(new Date(iso))}` : `on ${refills(iso, now)}`

/** What the limit is of: a subscription's plan, or an API itself. */
function whose(plan: string, providers: Provider[]) {
  // shortcut: matched by its name, as a card's spend is; two providers on one account have a line each.
  const one = providers.find(p => p.name === plan)
  return one && (one.plan || (isCli(one.kind) && !one.base_url))
    ? [`${plan}'s plan`, 'used up']
    : [plan, 'at its limit']
}

/** "Coder and Tester", "3 agents". */
function named(agents: Agent[]) {
  const names = agents.map(a => titleOf(a.name || a.role_name))
  return names.length > 2 ? `${names.length} agents` : names.join(' and ')
}

/** The agents by the provider they run on now. */
function byProvider(agents: Agent[]): [on: string, agents: Agent[]][] {
  const on = (a: Agent) => a.provider_name ?? 'another model'
  return [...new Set(agents.map(on))].map(name => [name, agents.filter(a => on(a) === name)])
}

/** Who did not finish there, and whether anyone was opened since, in the same request, on another plan. */
function unfinished(state: ConvState, run: Run, plan: string, fell: Agent[]): string {
  const from = Math.min(...fell.map(a => Date.parse(a.ended_at ?? a.created_at)))
  const answers = new Set(answersOf(state, run).map(one => one.id))
  const since = state.agents.filter(
    a => a.depth > 0 && answers.has(a.run_id) && a.provider_name !== plan && Date.parse(a.created_at) >= from,
  )
  const opened = byProvider(since).map(([on, { length }]) => `${length} ${length > 1 ? 'were' : 'was'} opened on ${on}`)
  const after = opened.length ? `since then ${opened.join(' and ')}` : 'no other agent has taken over yet'
  return `${named(fell)} did not finish; ${after}.`
}

/** Whether a turn's Orchestrator stopped at its plan's limit: it did not fail. */
export const leadAtLimit = (state: ConvState, run: Run) =>
  state.agents.some(a => a.run_id === run.id && a.depth === 0 && atLimit(a))

/**
 * The plans whose limit an answer's agents met, each in one line for all of them (K57): that it is used up, when it is
 * back where that is known, who went on with another model and who did not finish. All of it from their records.
 */
export function planLimits(state: ConvState, run: Run, providers: Provider[], now = Date.now()): PlanLimit[] {
  const here = state.agents.filter(a => a.run_id === run.id)
  const stopped = here.filter(a => a.status === 'failed' && atLimit(a))
  const plans = new Set([
    ...here.flatMap(a => a.left_full?.provider ?? []),
    ...stopped.map(a => a.provider_name ?? 'The model'),
  ])
  return [...plans].map(plan => {
    const left = here.filter(a => a.left_full?.provider === plan)
    const fell = stopped.filter(a => (a.provider_name ?? 'The model') === plan)
    const lead = fell.find(a => a.depth === 0)
    const subs = fell.filter(a => a !== lead)
    const times = [...left.map(a => a.left_full!.resets_at), ...fell.map(a => a.failure_resets_at)].filter(
      t => t != null,
    )
    const resets = times.sort((a, b) => Date.parse(a) - Date.parse(b)).at(-1)
    const back = !!resets && Date.parse(resets) <= now
    const [what, is] = whose(plan, providers)
    const first = back
      ? `${what} was ${is} until ${refills(resets, now)}.`
      : resets
        ? `${what} is ${is}; it is back ${when(resets, now)}.`
        : fell.some(a => a.failure === 'credits_exhausted')
          ? `${plan} is out of credits.`
          : `${what} has reached its limit.`
    const said = [
      first,
      ...byProvider(left).map(([on, agents]) => `${named(agents)} went on with ${on}.`),
      ...(subs.length ? [unfinished(state, run, plan, subs)] : []),
      ...(lead ? [`The ${titleOf(lead.name || 'Lead')} stopped there.`] : []),
    ]
    return { plan, said: said.join(' '), lead, back }
  })
}
