import type { Agent } from '../api/types'
import { atLimit } from './failure'

/** K-isimler: what the screen calls the chat's top agent; its role and record stay "Lead" (roles.py `title_of`). */
export const ORCHESTRATOR = 'Orchestrator'

/** What the screen calls an agent or role by its name: the Lead is the Orchestrator, anyone else its name (an old chat's team lead too). */
export function titleOf(name: string): string {
  return name === 'Lead' ? ORCHESTRATOR : name
}

/** What waits for the user's word, wherever it is said: an agent, a command, a turn, a conversation. */
export const WAITS = 'waits for you'

/** An agent whose own model summarises its older history before its next step (slice 59b). */
export const SUMMARISING = 'Summarising its earlier work…'

/**
 * How an agent's state reads, and the colour that goes with it: in the chat's rows, on the
 * Board and - the colour - on its node. `waiting_approval` is a lead whose turn waits for you;
 * `proposed`, a sub-agent that waits to be let start.
 */
export const AGENT_STATUS: Record<Agent['status'] | 'waiting_approval', [label: string, color: string]> = {
  proposed: [WAITS, 'var(--warn)'],
  waiting_approval: [WAITS, 'var(--warn)'],
  queued: ['waiting for its turn', 'var(--muted)'],
  running: ['working', 'var(--accent)'],
  waiting: ['waiting', 'var(--accent)'],
  // For a file another agent holds: it asks nothing of the user.
  blocked: ['waiting for a file', 'var(--muted)'],
  completed: ['done', 'var(--ok)'],
  failed: ['failed', 'var(--del)'],
  cancelled: ['stopped', 'var(--muted)'],
  rejected: ['rejected', 'var(--warn)'],
  interrupted: ['interrupted', 'var(--warn)'],
}

/** How an agent stands, as `AGENT_STATUS` has it - one stopped at its plan's limit apart from one that failed. */
export const standsAs = (agent: { status: keyof typeof AGENT_STATUS; failure?: Agent['failure'] }) =>
  agent.status === 'failed' && atLimit(agent) ? LIMITED : AGENT_STATUS[agent.status]
// (muted, as one stopped: the warning colour reads as a failure's red)
const LIMITED: [label: string, color: string] = ['stopped at its limit', 'var(--muted)']

export const AT_WORK: ReadonlySet<Agent['status']> = new Set(['proposed', 'queued', 'running', 'waiting', 'blocked'])

/** It ended without finishing its work: what it changed may be half done. */
export const endedShort = (status: Agent['status'] | undefined) =>
  status === 'failed' || status === 'cancelled' || status === 'interrupted'

// 89d: words go into Claude Code's, Codex's, (0.1.11, measured 1.0.114) Copilot's and (0.2.3, 1.6.2) agy's own turn.
const STEERED = new Set(['claude_cli', 'codex_cli', 'copilot_cli', 'agy_cli'])
/** Whether an agent's CLI hears nothing more while it works (`mode`: how its provider ran; `kind`: the provider's). */
export const hearsNothing = (mode: string | null | undefined, kind: string | undefined) =>
  mode === 'reads' || (mode === 'native' && !STEERED.has(kind ?? ''))
