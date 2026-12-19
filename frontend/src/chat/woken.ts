import type { Run } from '../api/types'
import { titleOf } from '../agents/agentStatus'
import type { ConvState } from '../state/applyEvent'

const ENDED: ReadonlySet<Run['status']> = new Set(['completed', 'failed', 'cancelled', 'interrupted'])

/** The agents a turn read reports of, or - KOLONİ's note of it, `question` - questions of, by name, in the order they came. */
function senders(conv: ConvState, runId: string, of: (m: ConvState['messages'][number]) => string | null | undefined) {
  const named = (id: string) => {
    const one = conv.agents.find(agent => agent.id === id)
    return titleOf(one?.name || one?.role_name || 'an agent')
  }
  const ids = conv.messages.filter(m => m.run_id === runId && m.role === 'agent').map(of)
  return [...new Set(ids.filter(id => !!id).map(id => named(id as string)))]
}

/** "after Tester's report", "after Coder's question": what started an answer nobody wrote to (0.2.0, `Run.woken`) - null
 *  for any other turn. */
export function wokeBy(conv: ConvState, run: Run | undefined): string | null {
  if (!run?.woken) return null
  const reports = senders(conv, run.id, m => m.from_agent_id)
  const names = reports.length ? reports : senders(conv, run.id, m => m.question?.asker_id)
  if (!names.length) return 'after an agent’s report'
  const who = names.length === 1 ? names[0] : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
  const what = reports.length ? 'report' : 'question'
  return `after ${who}’s ${names.length === 1 ? what : `${what}s`}`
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
