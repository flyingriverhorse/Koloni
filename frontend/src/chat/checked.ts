import type { Message } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { isFrame } from './AgentSaid'

/** Whether the chat draws `m`: not KOLONİ's reminder or end of an agent's question - its row and KOLONİ's line say that. */
export const drawn = (m: Message) => m.role !== 'agent' || !m.question || m.question.part === 'asked'

/** What the chat lists of a conversation's messages: the Lead's - not a sub-agent's, a discussion's, a note's -, no frame of a report, nor KOLONİ's reminder or end of an agent's question (the question's row and KOLONİ's line say it), not what KOLONİ checked (`CheckedSection`). */
export function chatMessages(state: ConvState): Message[] {
  const subAgents = new Set(state.agents.filter(a => a.depth > 0).map(a => a.id))
  return state.messages.filter(
    m =>
      !m.discussion_id &&
      !m.board_post_id &&
      (!m.agent_id || !subAgents.has(m.agent_id)) &&
      !isFrame(m) &&
      drawn(m) &&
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
