import { atLimit } from '../agents/failure'
import type { Message, Run } from '../api/types'
import { headsOf } from '../canvas/turns'
import type { ConvState } from '../state/applyEvent'
import { nameIn } from './questionNote'

const ENDED: ReadonlySet<Run['status']> = new Set(['completed', 'failed', 'cancelled', 'interrupted'])

/** What ended, where a message is KOLONİ's note of an end; null for any other. */
const endOf = (m: Message) =>
  m.ci_watch
    ? `GitHub’s checks of ${m.ci_watch}`
    : m.command_over
      ? `“${m.command_over}”`
      : m.learning_over
        ? `Learning ${m.learning_over}`
        : null

/** The agents whose reports or questions (`asked`) woke an answer, in the order it read them: what it read first, and the
 *  others of that kind; none where KOLONİ's note of an
 *  end did (`over`: of GitHub's checks it watched, a command that went on after its answer, or a source it had learned).
 *  An agent it opened itself woke nothing. */
export function wokenFrom(conv: ConvState, run: Run): { ids: string[]; asked: boolean; over: string | null } {
  const own = new Set(conv.agents.filter(a => a.run_id === run.id).map(a => a.id))
  const from = (m: Message) => m.from_agent_id ?? m.question?.asker_id
  const read = conv.messages.filter(
    m => m.run_id === run.id && m.role === 'agent' && (from(m) || m.question || endOf(m)) && !own.has(from(m) ?? ''),
  )
  const over = read[0] && endOf(read[0])
  if (over) return { ids: [], asked: false, over }
  const asked = !!read[0] && !read[0].from_agent_id
  const ids = read.map(m => (asked ? m.question?.asker_id : m.from_agent_id)).filter(id => !!id) as string[]
  return { ids: [...new Set(ids)], asked, over: null }
}

/** KOLONİ's line over an answer that goes on after a plan's limit (`plan_wait.IS_BACK`, `go_on.WENT_ON`, `PRESSED`), or as
 *  you put in the work the rest waited for (`plan_wait.PUT_IN`, `PUT_IN_ALONE`). */
export const PLAN_OVER =
  /^(?:(.+'s plan) is back, so the work goes on|You (?:went on with .+|pressed Go on|(put .+ work in), so the .+))\.$/s

/** ...where it alone says why the answer started: no report or end was read first. */
export function planOver(conv: ConvState, run: Run | undefined): Message | undefined {
  if (!run?.woken) return undefined
  const { ids, over } = wokenFrom(conv, run)
  return ids.length || over
    ? undefined
    : conv.messages.find(m => m.run_id === run.id && m.role === 'koloni' && PLAN_OVER.test(m.content))
}

/** What started an answer nobody wrote to (0.2.0, `Run.woken`), as its small line says it: "Tester reported", "Coder and
 *  Tester reported", "Tester failed", "Coder asked", "GitHub's checks of #12 ended", "“pytest -q” ended" - null for any other turn. It is what the answer read
 *  first (`wokenFrom`), and the others of that kind, by name, in the order they came; `at`: when that came; `failed`: an
 *  agent of them did, not only for its plan's limit. */
export function wokeBy(conv: ConvState, run: Run | undefined): Woke | null {
  return run?.woken ? (planWoke(conv, run) ?? noteWoke(conv, run)) : null
}

interface Woke {
  who: string
  did: string
  at: string
  failed: boolean
}

/** "Claude Code's plan is back", "You went on", "You put Coder's work in". */
function planWoke(conv: ConvState, run: Run): Woke | null {
  const line = planOver(conv, run)
  if (!line) return null
  const [, plan, put] = PLAN_OVER.exec(line.content)!
  return { who: plan ?? 'You', did: plan ? 'is back' : (put ?? 'went on'), at: line.created_at, failed: false }
}

function noteWoke(conv: ConvState, run: Run): Woke {
  const { ids, asked, over } = wokenFrom(conv, run)
  const at = conv.messages.find(m => m.run_id === run.id && m.role === 'agent')?.created_at ?? run.created_at
  if (over) return { who: over, did: 'ended', at, failed: false }
  const names = [...new Set(ids.map(id => nameIn(conv, id)))]
  const who = names.length > 1 ? `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}` : names[0]
  const ended = asked ? [] : conv.agents.filter(one => ids.includes(one.id) && one.status === 'failed')
  const [failed, red] = [ended.length, ended.some(one => !atLimit(one))]
  const how = red ? 'failed' : 'stopped at a limit'
  const did = asked
    ? 'asked'
    : failed === 0
      ? 'reported'
      : failed === ids.length
        ? how
        : `reported, ${failed === 1 ? 'one' : failed} ${how}`
  return { who: who ?? 'An agent', did, at, failed: red }
}

/**
 * The woken answers that go on their request's talk: right under an answer of the same request, with nothing of the
 * user's between them or in them - by run, with the run they go on from. (`shown`: the runs drawn as answers, in order.)
 */
export function goesOnFrom(conv: ConvState, ordered: Message[], shown: ReadonlySet<string>): Map<string, string> {
  const heads = headsOf(conv.runs)
  const woken = new Set(conv.runs.filter(run => run.woken).map(run => run.id))
  const spoken = new Set(ordered.filter(m => m.role === 'user' || m.role === 'trigger').map(m => m.run_id))
  const on = new Map<string, string>()
  ordered.forEach((message, i) => {
    const [id, before] = [message.run_id, ordered[i - 1]?.run_id]
    if (!before || before === id || !woken.has(id) || spoken.has(id) || !shown.has(id) || !shown.has(before)) return
    if (heads.get(id) === heads.get(before)) on.set(id, before)
  })
  return on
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
      (m.from_agent_id || endOf(m)) &&
      !m.delivered_at &&
      plain.has(m.run_id) &&
      leads.has(m.agent_id ?? ''),
  ).length
}
