import { AGENT_STATUS, WAITS } from '../agents/agentStatus'
import type { Board, Run } from '../api/types'
import { TERMINAL } from '../state/applyEvent'

type BoardConversation = Board['conversations'][number]

type Row = Pick<BoardConversation, 'agents' | 'merges_pending' | 'turn'>

/** Its work to take in or discard - none while its answer or an agent is at work: the Orchestrator may take it in itself. */
export const toTakeIn = (row: Row) =>
  row.agents.length > 0 || (row.turn && !TERMINAL.has(row.turn.status)) ? 0 : row.merges_pending

/**
 * How many things of a conversation wait for the user, as its chat's cards do: each change to
 * approve, question and secret (its agent works on) an agent asks for, an agent that asks something else (a
 * command), each set of changes to take in or discard (`toTakeIn`), and a plan that waits for a yes.
 * shortcut: what an agent asks that the Board has no kind for (a command, a folder) counts once, and not
 * at all beside a change or a question of its; give it a kind on the server (app/api/board.py) if missed.
 */
export function waitCount(conversation: Row): number {
  // (`?? 0`: a server older than the page counts no kind)
  const asking = conversation.agents.reduce((sum, agent) => {
    const known = (agent.changes_to_approve ?? 0) + (agent.questions ?? 0) + (agent.secrets ?? 0)
    return sum + (agent.status === 'waiting_approval' ? Math.max(known, 1) : known)
  }, 0)
  return toTakeIn(conversation) + asking + (conversation.turn?.plan_waits ? 1 : 0)
}

/** It waits for you, works, or how its last turn ended; null before its first turn or before the Board is read. */
export function standingOf(on?: BoardConversation): 'waits' | 'working' | Run['status'] | null {
  if (!on) return null
  if (waitCount(on) > 0) return 'waits'
  const turn = on.turn
  if (on.agents.length > 0 || (turn && !TERMINAL.has(turn.status))) return 'working'
  return turn?.status ?? null
}

/** How it stands, in the words and colour the rest of the app uses: its row in the list, its tab (slice 86d). */
export function standingSaid(on?: BoardConversation): readonly [label: string, color: string] | null {
  const standing = standingOf(on)
  if (!on || !standing) return null
  if (standing === 'waits') return [`${WAITS} · ${waitCount(on)}`, AGENT_STATUS.waiting_approval[1]]
  return AGENT_STATUS[standing === 'working' ? 'running' : standing]
}

/** What waits for the user in every conversation of the project, and on its backlog: the rail's badge. */
export const waitingTotal = (board: Board | null) =>
  board ? board.conversations.reduce((sum, c) => sum + waitCount(c), board.backlog_waiting) : 0

/** What waits for the user in one conversation, as the Board says it: the Workspace button's number (slices 42c, 42d). */
export const waitingIn = (board: Board | null, conversationId: string | undefined) => {
  const row = board?.conversations.find(c => c.conversation_id === conversationId)
  return row ? waitCount(row) : null
}
