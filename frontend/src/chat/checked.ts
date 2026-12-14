import type { Message } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { isFrame } from './AgentSaid'

type Row = NonNullable<Message['checked']>[number]

/**
 * "Keep N as the count": where a whole suite passed with fewer tests than the project's last green run (its row's code
 * "removed") - and the work is in the project (no "not_taken" row, an old record's held work) - the count that run made
 * - N; null where there is none.
 */
export function keptCount(rows: Row[]): number | null {
  return rows.some(row => row.kind === 'not_taken') ? null : dropCount(rows)
}

/** The count of the whole suite whose drop the rows say (a "tests" row failed, its code "removed"); null: none. */
export function dropCount(rows: Row[]): number | null {
  const drop = rows.find(
    row => row.kind === 'tests' && row.state === 'failed' && row.reason === 'removed' && row.command,
  )
  const counts = drop && rows.find(row => row.command === drop.command && row.counts)?.counts
  return counts ? counts.passed + counts.failed : null
}

/** What the chat lists of a conversation's messages: the Lead's - not a sub-agent's, a discussion's, a note's -, no frame of a report, not what KOLONİ checked (`CheckedSection`). */
export function chatMessages(state: ConvState): Message[] {
  const subAgents = new Set(state.agents.filter(a => a.depth > 0).map(a => a.id))
  return state.messages.filter(
    m =>
      !m.discussion_id &&
      !m.board_post_id &&
      (!m.agent_id || !subAgents.has(m.agent_id)) &&
      !isFrame(m) &&
      m.role !== 'checked',
  )
}

/** The chat's newest answer, as the chat draws it: the run of its last message that starts none - its Checked section's buttons are offered under it alone. */
export function newestTurn(state: ConvState): string | undefined {
  const turn = new Map(state.runs.map((r, index) => [r.id, index]))
  const at = (m: Message) => turn.get(m.run_id ?? '') ?? Infinity
  const said = chatMessages(state).filter(m => m.role !== 'user' && m.role !== 'trigger')
  return (
    said.reduce<Message | undefined>((last, m) => (!last || at(m) >= at(last) ? m : last), undefined)?.run_id ??
    undefined
  )
}

/** An answer's "checked" message: what was checked of its work - run_checks' rows, or an old end check's - drawn by `CheckedSection`. */
export const checkedOf = (state: ConvState, runId: string): Message | undefined =>
  state.messages.find(m => m.run_id === runId && m.role === 'checked')

/** What of a turn still stands in the project, or in its copy. */
const STANDS = new Set(['applied', 'in_copy', 'merged'])

/**
 * N10b: whether the turn a section's failing lines come from - its own, or back through the turns that said them again
 * (N1, "unchanged", an old record's) - was undone, nothing of it left: Keep N as the count would keep a count of what is gone.
 */
export function originUndone(state: ConvState, runId: string): boolean {
  let at = state.runs.findIndex(r => r.id === runId)
  while (at > 0 && checkedOf(state, state.runs[at].id)?.checked?.[0]?.kind === 'unchanged') at -= 1
  const changes = state.fileChanges.filter(c => c.run_id === state.runs[at]?.id)
  return changes.some(c => c.status === 'reverted') && !changes.some(c => STANDS.has(c.status))
}

/**
 * S6: when a test run of the chat's newest checked answer started (its row is "running" with a start); null where none
 * runs. The status line reads it - and a canvas Checks node can.
 */
export function testsRunningSince(state: ConvState): string | null {
  const note = state.messages.findLast(m => m.role === 'checked')
  return note?.checked?.find(row => row.state === 'running' && row.started_at)?.started_at ?? null
}

/** How long since `since`, as "2:14" - a running test run's clock. */
export function runClock(since: string, now: number): string {
  const seconds = Math.max(0, Math.floor((now - Date.parse(since)) / 1000))
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
}
