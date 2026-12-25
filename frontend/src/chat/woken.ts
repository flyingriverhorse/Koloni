import type { Run } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { nameIn } from './questionNote'

const ENDED: ReadonlySet<Run['status']> = new Set(['completed', 'failed', 'cancelled', 'interrupted'])

/** "after Tester's report", "after Coder's question": what started an answer nobody wrote to (0.2.0, `Run.woken`) - null
 *  for any other turn. It is what the answer read first: an agent's report, or KOLONİ's note of an agent's question
 *  (`question`) - and the others of that kind, by name, in the order they came -, or of how GitHub's checks it watched
 *  ended (`ci_watch`), or a command that went on after its answer (`command_over`). */
export function wokeBy(conv: ConvState, run: Run | undefined): string | null {
  if (!run?.woken) return null
  const named = (id: string) => nameIn(conv, id)
  const read = conv.messages.filter(
    m => m.run_id === run.id && m.role === 'agent' && (m.from_agent_id || m.question || m.ci_watch || m.command_over),
  )
  if (read[0]?.ci_watch) return `after GitHub’s checks of ${read[0].ci_watch}`
  if (read[0]?.command_over) return `after “${read[0].command_over}” ended`
  const asked = !!read[0] && !read[0].from_agent_id
  const ids = read.map(m => (asked ? m.question?.asker_id : m.from_agent_id)).filter(id => !!id) as string[]
  const names = [...new Set(ids.map(named))]
  if (!names.length) return 'after an agent’s report'
  const who = names.length === 1 ? names[0] : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`
  const what = asked ? 'question' : 'report'
  return `after ${who}’s ${names.length === 1 ? what : `${what}s`}`
}

/** The reports that wait for the chat's next answer: an agent's, left for the Orchestrator of an answer to your message
 *  (or one its agents woke) that ended, or how GitHub's checks it had watched ended - not read yet - as the next answer takes them (`_waiting_notes`). */
export function reportsWaiting(conv: ConvState): number {
  const plain = new Set(
    conv.runs
      .filter(run => ENDED.has(run.status) && (run.by_user || run.woken) && !run.task_id && !run.plan_turn)
      .map(run => run.id),
  )
  const leads = new Set(conv.agents.filter(one => one.depth === 0).map(one => one.id))
  return conv.messages.filter(
    m =>
      m.role === 'agent' &&
      (m.from_agent_id || m.ci_watch || m.command_over) &&
      !m.delivered_at &&
      plain.has(m.run_id) &&
      leads.has(m.agent_id ?? ''),
  ).length
}
