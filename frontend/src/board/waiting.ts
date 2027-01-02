import type { Board, Run } from '../api/types'
import { when } from '../chat/planLimits'
import { TERMINAL } from '../state/applyEvent'

type BoardConversation = Board['conversations'][number]

type Row = Pick<BoardConversation, 'agents' | 'merges_pending' | 'turn'>

/** Its work to take in or discard - none while its answer or an agent is at work: the Orchestrator may take it in itself. */
export const toTakeIn = (row: Row) =>
  row.agents.length > 0 || (row.turn && !TERMINAL.has(row.turn.status)) ? 0 : row.merges_pending

/**
 * Count questions and secrets, at least one for each waiting agent, plus each set of changes
 * to take in or discard (`toTakeIn`) and a plan that waits for a yes.
 */
export function waitCount(conversation: Row): number {
  // (`?? 0`: a server older than the page counts no kind)
  const asking = conversation.agents.reduce((sum, agent) => {
    const known = (agent.questions ?? 0) + (agent.secrets ?? 0)
    return sum + (agent.status === 'waiting_approval' ? Math.max(known, 1) : known)
  }, 0)
  return toTakeIn(conversation) + asking + (conversation.turn?.plan_waits ? 1 : 0)
}

/** Its work stands at its plan's limit, and nothing starts it by itself: it waits for your "Go on". */
const stands = (row: BoardConversation) => !!row.at_limit && !row.at_limit.at

/** It waits for what no card says (`waitCount` counts cards): a question in a message, or your "Go on". */
export const waitsUncarded = (row: BoardConversation) => !!row.asked || stands(row)

/** What a plan's limit does to a chat's work, in two parts: when it goes on, or that it waits for you. */
export const limitSaid = ({ plan, at }: NonNullable<BoardConversation['at_limit']>): [stands: string, why: string] => [
  at ? `Goes on ${when(at)}` : 'Waits for you to go on',
  `${plan}’s limit is reached`,
]

/** It waits for you, works, or how its last turn ended; null before its first turn or before the Board is read. */
export function standingOf(on?: BoardConversation): 'waits' | 'working' | Run['status'] | null {
  if (!on) return null
  if (waitCount(on) > 0 || waitsUncarded(on)) return 'waits'
  const turn = on.turn
  if (on.agents.length > 0 || (turn && !TERMINAL.has(turn.status))) return 'working'
  return turn?.status ?? null
}

/** What waits for the user in every conversation of the project, and on its backlog: the rail's badge. */
export const waitingTotal = (board: Board | null) =>
  board ? board.conversations.reduce((sum, c) => sum + waitCount(c), board.backlog_waiting) : 0

/** What waits for the user in one conversation, as the Board says it: the Workspace tab's number (slices 42c, 42d). */
export const waitingIn = (board: Board | null, conversationId: string | undefined) => {
  const row = board?.conversations.find(c => c.conversation_id === conversationId)
  return row ? waitCount(row) : null
}
