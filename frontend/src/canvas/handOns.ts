import type { Agent } from '../api/types'
import { isBeside } from '../changes/copies'
import { MADE } from '../chat/toolRuns'
import type { ConvState } from '../state/applyEvent'
import { headsOf } from './turns'

/** What an agent found, on its way back to the one that mends it. */
export interface HandOn {
  from: string
  to: string
  /** How many: what must change, as the box of the one that found them counts it. */
  found: number
  /** The one they went to is at work on them now. */
  active: boolean
  at: string
}

/**
 * Whose findings went back to whom, one for each two agents, read from the record: handed to a new agent with its task
 * (`findings`), or an agent sent back to work by its opener's message after another one's report. None once the one that
 * found them has looked again: what it found before is off its record, and what it finds now is not handed on yet.
 * shortcut: its answer to a mere question counts as such a look, so the line goes early; say on the record which it was if
 * that is missed.
 */
export function handOns(state: ConvState): HandOn[] {
  const { agents, channelMessages: rows } = state
  const byId = new Map(agents.map(one => [one.id, one]))
  const heads = headsOf(state.runs)
  /** Who opened it; the Orchestrator of each answer of a request is one. */
  const openerOf = ({ parent_agent_id, run_id }: Agent) =>
    byId.get(parent_agent_id ?? '')?.depth ? parent_agent_id : heads.get(run_id)
  const { looked, sent } = lastOf(rows, byId)
  const all = new Map<string, HandOn>()
  // (What one agent was sent back with is not on its way to the next that hears a word.)
  const given = new Set<Finding>()
  const hand = (from: Agent, to: Agent, i: number, which: Finding[], found = which.length) => {
    const pair = `${from.id}>${to.id}`
    if (!found || (looked.get(from.id) ?? -1) > i || all.has(pair)) return
    const active = to.status === 'running' && (sent.get(to.id) ?? -1) <= i
    all.set(pair, { from: from.id, to: to.id, found, active, at: rows[i].created_at })
    for (const one of which) given.add(one)
  }
  for (const [i, row] of rows.entries()) {
    const [by, to] = [byId.get(row.from_agent_id), byId.get(row.to_agent_id)]
    if (!by || !to) continue
    if (row.kind === 'findings') hand(by, to, i, namedIn(by, to), carried(row.content))
    if (by.id !== to.parent_agent_id || !sendsBack(row.kind, to)) continue
    const here = agents.filter(one => openerOf(one) === openerOf(to))
    for (const from of here.filter(one => looked.has(one.id)))
      hand(
        from,
        to,
        i,
        meantFor(state, here, from, to).filter(one => !given.has(one)),
      )
  }
  return [...all.values()]
}

/** By agent, the place among the rows (two of one moment have one time) of its last report, and of the last word sent to it. */
function lastOf(rows: ConvState['channelMessages'], byId: Map<string, Agent>) {
  const [looked, sent] = [new Map<string, number>(), new Map<string, number>()]
  for (const [i, { kind, from_agent_id: from, to_agent_id: to }] of rows.entries()) {
    if ((kind === 'report' || kind === 'reply') && byId.get(from)?.parent_agent_id === to) looked.set(from, i)
    if (kind === 'message' || kind === 'task') sent.set(to, i)
  }
  return { looked, sent }
}

type Finding = NonNullable<Agent['findings']>[number]

/** The findings that name an agent's role; all of them where none does (as the server hands them, `_carried`). */
function namedIn({ findings }: Agent, { role_name }: Agent): Finding[] {
  const its = findings?.filter(one => one.role === role_name)
  return its?.length ? its : (findings ?? [])
}

/** A message to an agent that is over sends it back to work; so does the task of one that goes on with an earlier answer's. */
const sendsBack = (kind: string, to: Agent) => kind === 'message' || (kind === 'task' && !!to.continues_id)

/** Of the lines handed with a task, those that must change: all, where they are only suggestions. */
function carried(content: string): number {
  const lines = content.split('\n').filter(line => line.startsWith('- '))
  return lines.filter(line => !line.endsWith('| suggestion')).length || lines.length
}

/** What must change of an agent's findings that is for this one: what names its role - and where it made changes, and is no
 *  checker itself, what names nobody who is `here`. */
function meantFor(state: ConvState, here: Agent[], from: Agent, to: Agent): Finding[] {
  const its = [to.id, to.continues_id]
  if (its.includes(from.id) || here.some(one => one.continues_id === from.id && one.findings)) return []
  const maker =
    state.fileChanges.some(f => its.includes(f.agent_id) && MADE.has(f.status) && !isBeside(f)) &&
    !here.some(one => its.includes(one.id) && one.findings)
  const nobodys = (role: string | null) => maker && !here.some(one => one.role_name === role)
  return (from.findings ?? []).filter(f => f.blocking !== false && (f.role === to.role_name || nobodys(f.role)))
}
