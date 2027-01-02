import { AT_WORK, titleOf } from '../agents/agentStatus'
import type { Agent, Board, Hold, Run } from '../api/types'
import { standingOf } from '../board/waiting'
import { endedOf } from '../canvas/turns'
import { leadAtLimit } from '../chat/planLimits'
import { koloniAbout, waitingOf } from '../chat/waiting'
import { activeRun, type ConvState, TERMINAL } from '../state/applyEvent'
import { whatWaits } from './NotificationBell'

/** How the state's cell is drawn beside its words. */
export type Look = 'run' | 'wait' | 'ok' | 'stuck' | 'off'

/** The state in words, and where it is: null, the open chat; else the chats elsewhere it is said of. */
export interface Now {
  look: Look
  words: string
  elsewhere: { id: string; project_id: string | null }[] | null
  /** Said of the open chat: the other chats that wait for your word too. */
  others?: Now['elsewhere']
}

const upper = (words: string) => words.replace(/^./, first => first.toUpperCase())
const nameOf = (agent: Agent) => titleOf(agent.name || agent.role_name)
const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

/** The run the top bar reports on: the active one, else the latest that actually ran, else one still queued. */
export function shownRun(conv: ConvState): Run | null {
  return (
    activeRun(conv) ??
    conv.runs.findLast(r => TERMINAL.has(r.status) && r.started_at) ??
    conv.runs.findLast(r => !TERMINAL.has(r.status)) ??
    null
  )
}

/** What waits for your word in this chat, and whether anything does: an answer may wait with nothing asked - on the word on
 *  what an agent changed in its copy. */
function askedIn(conv: ConvState) {
  const all = waitingOf(conv)
  const held = activeRun(conv)?.status === 'waiting_approval'
  const rows = all.filter(row => row.current)
  const proposed = conv.agents.filter(a => a.status === 'proposed').map(a => a.id)
  if (rows.length > 0 || proposed.length > 0) return { rows, proposed, any: true }
  return { rows: held ? all.filter(row => row.what === 'merge') : [], proposed, any: held }
}

/** Who in this chat waits for your word: the agent that asks, or whose work it is; null: nothing waits. */
function waitsIn(conv: ConvState): string | null {
  const { rows, proposed, any } = askedIn(conv)
  if (!any) return null
  const ids = new Set([...rows.map(row => row.agentId), ...proposed])
  const [id] = ids
  if (ids.size > 1) return `${ids.size} ${ids.has(null) ? 'things' : 'agents'} wait for you`
  const agent = conv.agents.find(a => a.id === id)
  if (rows[0]?.what === 'plan') return 'A plan waits for you'
  if (!agent) return 'Waits for you'
  // (KOLONİ's own card about it: the agent itself asks nothing.)
  return rows[0]?.what === 'merge' && koloniAbout(rows[0])
    ? `${nameOf(agent)}’s changes wait for you`
    : `${nameOf(agent)} waits for you`
}

/** Who in this chat is at work - an answer that is over may leave agents working -; null: nobody. */
function worksIn(conv: ConvState): string | null {
  const running = conv.agents.filter(a => a.status === 'running')
  const busy = running.length > 0 ? running : conv.agents.filter(a => AT_WORK.has(a.status) && a.depth > 0)
  if (busy.length === 1) return `${nameOf(busy[0])} at work`
  if (busy.length > 1) return `${busy.length} agents at work`
  return activeRun(conv) ? 'At work' : null
}

const ENDED: Record<string, Look> = { completed: 'ok', failed: 'stuck', interrupted: 'stuck' }

/** How the open chat stands by itself; null: nothing ran in it yet. */
export function nowIn(conv: ConvState | null): Now | null {
  const run = conv && shownRun(conv)
  if (!run) return null
  const said = (look: Look, words: string): Now => ({ look, words, elsewhere: null })
  const waits = waitsIn(conv)
  if (waits) return said('wait', waits)
  const works = worksIn(conv)
  if (works) return said('run', works)
  if (conv.runs.some(one => !TERMINAL.has(one.status))) return said('off', 'Queued')
  if (run.status === 'failed' && leadAtLimit(conv, run)) return said('off', 'Stopped at its limit')
  return said(ENDED[run.status] ?? 'off', upper(endedOf(run)))
}

/** Its answer is queued, with nobody at work in it. */
const queued = (c: Board['conversations'][number]) => c.turn?.status === 'queued' && c.agents.length === 0

/** What waits, else what works, else what is queued, in the other chats, as the Board last said it. */
function nowElsewhere(board: Board | null, openId: string | undefined): Now | null {
  const others = (board?.conversations ?? []).filter(c => c.conversation_id !== openId)
  const going = others.filter(c => standingOf(c) === 'working')
  for (const [found, look, several] of [
    [others.filter(c => standingOf(c) === 'waits'), 'wait', 'wait for you'],
    [going.filter(c => !queued(c)), 'run', 'at work'],
    [going.filter(queued), 'off', 'queued'],
  ] as const) {
    if (found.length === 0) continue
    // (the board's order: the chat changed last first)
    const elsewhere = found.map(c => ({ id: c.conversation_id, project_id: c.project_id ?? null }))
    const [only] = found
    if (found.length > 1) return { look, elsewhere, words: `${found.length} chats ${several}` }
    const does = {
      wait: () => whatWaits(only, undefined),
      run: () => `${only.agents.length ? many(only.agents.length, 'agent') : 'Agents'} at work`,
      off: () => 'Queued',
    }[look]()
    return { look, elsewhere, words: `${does}, in “${only.title}”` }
  }
  return null
}

/** Whether the open chat itself waits, works or is queued: then the state is its own, whatever is read of the others. */
export const goesOn = (own: Now | null) =>
  !!own && (own.look === 'wait' || own.look === 'run' || own.words === 'Queued')

/** The open chat's own state, with the other chats that wait. */
const withOthers = (own: Now, other: Now | null): Now =>
  other?.look === 'wait' ? { ...own, others: other.elsewhere } : own

/**
 * The state the top bar says: the open chat's while something of it waits or works, else what waits or works in another
 * chat - and only then how the open chat's last answer ended. Never "Done" while anything goes on: what the server counts as
 * running (`hold.running`, once read `fresh`) and no chat is known for yet is said as such, and before the other chats and
 * what is held were `read` once, that it is being read.
 */
export function nowOf(
  conv: ConvState | null,
  board: Board | null,
  hold: Hold | null,
  { fresh, read }: { fresh: boolean; read: boolean },
): Now {
  const own = nowIn(conv)
  const other = nowElsewhere(board, conv?.conversation.id)
  if (own && goesOn(own)) return withOthers(own, other)
  if (other) return other
  if (fresh && hold && hold.running > 0) return { look: 'run', words: 'At work in another chat', elsewhere: [] }
  if (hold?.held && own?.words !== 'Stopped') return { look: 'off', words: 'Held', elsewhere: null }
  if (!read || !board) return { look: 'off', words: 'Reading…', elsewhere: null }
  return own ?? { look: 'off', words: 'Nothing at work', elsewhere: null }
}
