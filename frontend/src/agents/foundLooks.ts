import type { Agent, ChannelMessage, Run } from '../api/types'
import { handOns } from '../canvas/handOns'
import { answersOf, overIn } from '../canvas/turns'
import type { ConvState } from '../state/applyEvent'
import { AT_WORK, titleOf } from './agentStatus'
import { type Finding, type FoundLook, type Stand, becameWords, foundShort, foundState } from './foundWords'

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

/** What is counted of all its looks: all that something was said of; the rest of an earlier look stands at the newest. While
 *  there is still work on that, it alone. */
export function countedIn(looks: Look[]): Finding[] {
  const newest = looks.at(-1)!
  const before = looks.slice(0, -1).flatMap(one => one.findings)
  const isTotal = newest.over || [...before, ...newest.findings].every(one => one.became)
  return [...(isTotal ? before.filter(one => one.became) : []), ...newest.findings]
}

/** All its looks in one line, how all of it stands first: "3 findings, all mended", "All 8 mended · looked 3 times". */
export function looksSaid(looks: Look[]): ReturnType<typeof foundState> {
  const newest = looks.at(-1)!
  const all = countedIn(looks)
  const state = foundState(all, newest)
  if (looks.length < 2) return state
  const isAll = all.length > 1 && all.length === looks.reduce((sum, one) => sum + one.findings.length, 0)
  const words = state.look === 'done' && all.length ? `${isAll ? 'All ' : ''}${foundShort(all)}` : state.words
  return { ...state, words: `${words} · looked ${looks.length} times` }
}

/** A finding in the list of all that was found on a job (FoundList.tsx): who found it, and what became of it. */
export interface FoundRow {
  id: string
  by: string
  one: Finding
  look: FoundLook
  became: string
}

const FIRST: FoundLook[] = ['open', 'quiet', 'left', 'done']

/** All that was found on a job, once its answers are over: what is open first, then what was left, then what is mended.
 *  shortcut: one that a later look found again, and was said of twice, stands there twice; which are the same is not on
 *  record. */
export function foundFor(state: ConvState, answers: Run[]): FoundRow[] {
  if (!overIn(state, answers)) return []
  const ids = new Set(answers.map(run => run.id))
  const rows = state.agents
    .filter(agent => agent.depth > 0 && ids.has(agent.run_id))
    .flatMap(agent => {
      const by = titleOf(agent.name || agent.role_name)
      return looksOf(state, agent).flatMap(look =>
        look.findings
          .map((one, i) => {
            const id = `${look.id}:${i}`
            return { id, by, one, look: foundState([one], look).look, became: becameWords(one, look) }
          })
          // (An earlier look's stand at the newest, and of an old chat's nobody could say.)
          .filter(({ one }) => one.became || look.aside === undefined),
      )
    })
  return rows.sort((a, b) => FIRST.indexOf(a.look) - FIRST.indexOf(b.look))
}

/** Those of its newest look that somebody is on: handed to who mends them, or - it looks again - all of them. */
function onOf(state: ConvState, agent: Agent, newest: Finding[]): Set<Finding> {
  if (AT_WORK.has(agent.status)) return new Set(newest)
  const handed = new Set(handOns(state).flatMap(one => (one.from === agent.id && !one.over ? one.which : [])))
  // (The record has them twice, on the agent and on what it said: the same ones by their place.)
  return new Set(newest.filter((_, i) => agent.findings?.[i] && handed.has(agent.findings[i])))
}
