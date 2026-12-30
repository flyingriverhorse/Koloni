import type { Agent, ChannelMessage } from '../api/types'
import { handOns } from '../canvas/handOns'
import { answersOf, overIn } from '../canvas/turns'
import type { ConvState } from '../state/applyEvent'
import { AT_WORK } from './agentStatus'
import { type Finding, type FoundLook, type Stand, foundShort, foundState } from './foundWords'

/** What one look of an agent found, and how that stands. */
export interface Look extends Stand {
  id: string
  findings: Finding[]
  /** When it was said; null: not on record. */
  at: string | null
}

const says = ({ kind, findings }: ChannelMessage) => (kind === 'report' || kind === 'reply') && !!findings

/** The request an agent worked for is over: its answers, and all who worked for them. */
export function isAnswered(state: ConvState, agent: Agent): boolean {
  const run = state.runs.find(one => one.id === agent.run_id)
  return !!run && overIn(state, answersOf(state, run))
}

/** Each look of an agent that said what it found, the first one first. What is still open it writes again at its next look, in
 *  other words maybe: which are the same is not guessed, an earlier look only points on. One of before they were kept apart
 *  (0.2.5) has its newest alone, and an agent the Orchestrator did not open reports to another: nothing is missing there. */
export function looksOf(state: ConvState, agent: Agent): Look[] {
  const rows = state.channelMessages.filter(row => row.from_agent_id === agent.id && says(row))
  const over = isAnswered(state, agent)
  if (!rows.length)
    return agent.findings
      ? [{ id: agent.id, at: null, findings: agent.findings, over, on: onOf(state, agent, agent.findings), aside: '' }]
      : []
  // (Gone on with in a later answer: that look stands under its row there.)
  const goneOn = state.agents.some(one => one.continues_id === agent.id && one.findings)
  return rows.map((row, i) => {
    const look = { id: row.id, at: row.created_at, findings: row.findings! }
    if (goneOn || i < rows.length - 1) return { ...look, aside: 'see its next look' }
    return { ...look, over, on: onOf(state, agent, look.findings), ...(agent.depth !== 1 && { aside: '' }) }
  })
}

/** All its looks in one line, how it stands first: "3 findings, all mended", "All 8 mended · looked 3 times". */
export function looksSaid(looks: Look[]): { look: FoundLook; words: string } {
  const newest = looks.at(-1)!
  const all = looks.flatMap(one => one.findings)
  const { look, words } = foundState(newest.findings, newest)
  if (looks.length < 2) return { look, words }
  const short = all.length && all.every(one => one.became) ? foundShort(all) : words
  return {
    look,
    words: `${/^\d+ mended$/.test(short) && all.length > 1 ? `All ${short}` : short} · looked ${looks.length} times`,
  }
}

/** Those of its newest look that somebody is on: handed to who mends them, or - it looks again - all of them. */
function onOf(state: ConvState, agent: Agent, newest: Finding[]): Set<Finding> {
  if (AT_WORK.has(agent.status)) return new Set(newest)
  const handed = new Set(handOns(state).flatMap(one => (one.from === agent.id && !one.over ? one.which : [])))
  // (The record has them twice, on the agent and on what it said: the same ones by their place.)
  return new Set(newest.filter((_, i) => agent.findings?.[i] && handed.has(agent.findings[i])))
}
