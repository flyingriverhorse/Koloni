import type { Run } from '../api/types'
import { titleOf } from '../agents/agentStatus'
import type { ConvState } from '../state/applyEvent'

const ENDED: ReadonlySet<Run['status']> = new Set(['completed', 'failed', 'cancelled', 'interrupted'])

/** The agents whose reports a turn read, by name, in the order they came. */
function reporters(conv: ConvState, runId: string): string[] {
  const named = (id: string) => {
    const one = conv.agents.find(agent => agent.id === id)
    return titleOf(one?.name || one?.role_name || 'an agent')
  }
  const ids = conv.messages.filter(m => m.run_id === runId && m.role === 'agent' && m.from_agent_id)
  return [...new Set(ids.map(m => named(m.from_agent_id as string)))]
}

/** "after Coder's report": what started an answer nobody wrote to (0.1.14, `Run.woken`) - null for any other turn. */
export function wokeBy(conv: ConvState, run: Run | undefined): string | null {
  if (!run?.woken) return null
  const names = reporters(conv, run.id)
  if (!names.length) return 'after an agent’s report'
  const who = names.length === 1 ? names[0] : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
  return `after ${who}’s ${names.length === 1 ? 'report' : 'reports'}`
}

/** The reports that wait for the chat's next answer: an agent's, left for the Orchestrator of an answer to your message
 *  (or one its agents woke) that ended, not read yet - as the next answer takes them (`_waiting_notes`). */
export function reportsWaiting(conv: ConvState): number {
  const plain = new Set(
    conv.runs
      .filter(run => ENDED.has(run.status) && (run.by_user || run.woken) && !run.task_id && !run.plan_turn)
      .map(run => run.id),
  )
  const leads = new Set(conv.agents.filter(one => one.depth === 0).map(one => one.id))
  return conv.messages.filter(
    m => m.role === 'agent' && m.from_agent_id && !m.delivered_at && plain.has(m.run_id) && leads.has(m.agent_id ?? ''),
  ).length
}
