import type { Agent, ChannelMessage } from '../api/types'
import { answersOf, overIn } from '../canvas/turns'
import type { ConvState } from '../state/applyEvent'

export type Finding = NonNullable<Agent['findings']>[number]

/** What one look of an agent found; `unsaid`: what stands at a finding of which nothing is said. */
export interface Look {
  id: string
  findings: Finding[]
  unsaid: string
}

export const isMended = (one: Finding) => one.became === 'mended'

const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

/** How much was found, "3 findings, 1 suggestion" - and, once the Orchestrator said it, how many of all are mended. */
export function foundWords(findings: Finding[]): string {
  const mended = findings.filter(isMended).length
  if (mended) return `${plural(findings.length, 'finding')}, ${mended} mended`
  const faults = findings.filter(one => one.blocking !== false).length
  const ideas = findings.length - faults
  return [faults && plural(faults, 'finding'), ideas && plural(ideas, 'suggestion')].filter(Boolean).join(', ')
}

/** What became of a finding, in the Orchestrator's word (mark_findings). */
export function becameWords({ became, by, why }: Finding, unsaid: string): string {
  if (became === 'mended') return `mended by ${by}`
  if (became === 'left') return why ? `left: ${why}` : 'left'
  return unsaid
}

const says = ({ kind, findings }: ChannelMessage) => (kind === 'report' || kind === 'reply') && !!findings

/** Each look of an agent that said what it found, the first one first. What is still open it writes again at its next look, in
 *  other words maybe: which are the same is not guessed, an earlier look only points on. One of before they were kept apart
 *  (0.2.5) has its newest alone, and an agent the Orchestrator did not open reports to another: nothing is missing there. */
export function looksOf(state: ConvState, agent: Agent): Look[] {
  const rows = state.channelMessages.filter(row => row.from_agent_id === agent.id && says(row))
  if (!rows.length) return agent.findings ? [{ id: agent.id, findings: agent.findings, unsaid: '' }] : []
  const run = state.runs.find(one => one.id === agent.run_id)
  const ended = agent.depth === 1 && !!run && overIn(state, answersOf(state, run))
  // (Gone on with in a later answer: that look stands under its row there.)
  const goneOn = state.agents.some(one => one.continues_id === agent.id && one.findings)
  const newest = goneOn ? 'see its next look' : ended ? 'nothing said about it' : ''
  return rows.map((row, i) => ({
    id: row.id,
    findings: row.findings!,
    unsaid: i < rows.length - 1 ? 'see its next look' : newest,
  }))
}
