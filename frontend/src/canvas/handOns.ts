import { ORCHESTRATOR } from '../agents/agentStatus'
import {
  type Finding,
  type FoundLook,
  foundShort,
  foundState,
  isMended,
  mustChange,
  plural,
} from '../agents/foundWords'
import type { Agent, FileChange } from '../api/types'
import { isBeside, withoutTrials } from '../changes/copies'
import { MADE } from '../chat/toolRuns'
import type { ConvState } from '../state/applyEvent'
import { headsOf } from './turns'

/** What an agent found, on its way back to the one that mends it. */
export interface HandOn {
  from: string
  to: string
  /** How many must change, as the box of the one that found them counts them. */
  found: number
  /** What went this way, suggestions too. */
  which: Finding[]
  /** The one they went to is at work on them now. */
  active: boolean
  at: string
  /** The Orchestrator mends it itself: drawn on the map of the steps, whose ticks say when it is over. */
  own?: boolean
  /** Which look found it: that report's place on the record. */
  look: number
  /** It was looked at again since, or nothing of it is left to do: only the map of the steps still shows it. */
  over?: boolean
}

const ANSWERS = new Set<string>(['report', 'reply'])

type Read = Pick<ConvState, 'agents' | 'channelMessages' | 'fileChanges' | 'runs'>
/** What one agent found: each with the agents it can be for. */
interface Open {
  from: Agent
  found: { one: Finding; to: Set<string> }[]
}

const known = new WeakMap<Read['channelMessages'], { of: Read; all: HandOn[] }>()

/** Whose findings went back to whom, one for each two agents. Worked out once for a record: the canvas and its map of steps
 *  both ask, at every piece of an answer that comes in. */
export function handOns({ agents, channelMessages, fileChanges, runs }: Read): HandOn[] {
  const last = known.get(channelMessages)
  if (last?.of.agents === agents && last.of.fileChanges === fileChanges && last.of.runs === runs) return last.all
  const of = { agents, channelMessages, fileChanges, runs }
  const now = read(of)
  const names = new Set(now.map(nameOf))
  // (Looked at by another that said nothing of findings: it is still on its way.)
  const all = [...past(of).filter(one => !names.has(nameOf(one))), ...now]
  known.set(channelMessages, { of, all })
  return all
}

const nameOf = (one: HandOn) => [one.from, one.to, one.look].join('|')

/** Whether it is `its` that mended what `from` found, in the Orchestrator's word.
 *  shortcut: a mark from before 30 Dec 2026 has the name alone, which one opened after it may have too: the finder's own name
 *  is the finder, any other the first given work since. Drop that once no such chat is looked at. */
const mendedBy = ({ by, by_id: id }: Finding, from: Agent, its: Agent) =>
  id ? id === its.id : by === its.name && (by !== from.name || its.id === from.id)

/** A suggestion counts once it is mended: before that nobody has to take it up. */
const counts = (one: Finding) => mustChange(one) || isMended(one)

/** What the Orchestrator said became of them leaves nothing to be mended. */
const isOver = (which: Finding[]) => which.some(one => one.became) && !which.some(one => mustChange(one) && !one.became)

/** How many must change of what a line carries on its way, and what it says: that, and once something was said of them how far
 *  their mending is; `over`: so is the request, and nobody goes on with them. */
export function onTheWay(
  all: HandOn[],
  over: boolean,
): { found: number; said: string; look: FoundLook; whys?: string } {
  const which = all.flatMap(one => one.which)
  const found = all.reduce((sum, one) => sum + one.found, 0)
  if (!over && !which.some(one => one.became)) return { found, said: plural(found, 'finding'), look: 'mending' }
  if (!which.length) return { found, said: `${plural(found, 'finding')}, ${found > 1 ? 'all ' : ''}open`, look: 'open' }
  const stand = { on: new Set(which), over }
  const { look, whys } = foundState(which, stand)
  return { found, said: foundShort(which, stand), look, whys }
}

/** The agents one goes on from, answer by answer. */
function goesOnFrom({ continues_id }: Agent, byId: Map<string, Agent>): Set<string> {
  const its = new Set<string>()
  for (let id = continues_id; id && !its.has(id); id = byId.get(id)?.continues_id ?? null) its.add(id)
  return its
}

/** What was on its way when it was looked at again: read from the record as it stood before each new look. */
function past(state: Read): HandOn[] {
  const { agents, channelMessages: rows, fileChanges } = state
  const byId = new Map(agents.map(one => [one.id, one]))
  const { lookOf } = teams(state, byId)
  /** By agent, what its last look found; and those that found something. */
  const [said, open] = [new Map<string, Finding[]>(), new Set<Agent>()]
  const all = new Map<string, HandOn>()
  for (const [i, row] of rows.entries()) {
    const from = byId.get(row.from_agent_id)
    if (!from || !ANSWERS.has(row.kind) || from.parent_agent_id !== row.to_agent_id) continue
    // (One gone on with looks again at what it found before, on whatever step; another of its role only on the same one.)
    const its = goesOnFrom(from, byId)
    const isAgain = (one: Agent) => its.has(one.id) || lookOf(one) === lookOf(from)
    if ([...open].some(isAgain)) {
      const then = read({
        runs: state.runs,
        agents: agents
          .filter(one => one.created_at <= row.created_at)
          .map(one => ({ ...one, findings: said.get(one.id) ?? null })),
        channelMessages: rows.slice(0, i),
        fileChanges: fileChanges.filter(one => one.created_at < row.created_at),
      })
      for (const one of then)
        if (isAgain(byId.get(one.from)!)) all.set(nameOf(one), { ...one, active: false, over: true })
    }
    if (!row.findings) continue
    said.set(from.id, row.findings)
    if (row.findings.some(counts)) open.add(from)
  }
  return [...all.values()]
}

/**
 * Read from the record: handed to a new agent with its task (`findings`), or an agent sent back to work by its opener's
 * message after another one's report. None once they were looked at again: by the one that found them, or by one of its role
 * opened for its step since (the server's `_looked_after`).
 * shortcut: what a message is about is not on record: one that only asks something, or gives other work, counts as sent back
 * with what was found, and the answer to it as a look. So where a check is a step of its own and two makers are sent back, the
 * first gets all of it; and a finder whose own step has a maker draws nothing to one of another step. Say on the record what
 * a message is about if that is missed.
 */
function read(state: Read): HandOn[] {
  const { agents, channelMessages: rows } = state
  const byId = new Map(agents.map(one => [one.id, one]))
  const { openOf, lookOf } = teams(state, byId)
  const { looked, anew, quiet } = looks(rows, byId, lookOf)
  const all = new Map<string, Omit<HandOn, 'active'> & { row: number }>()
  /** By agent, the row that handed it something last: what it is at work on. */
  const latest = new Map<string, number>()
  // (What one agent was sent back with is not on its way to the next that hears a word.)
  const given = new Set<Finding>()
  const hand = (from: Agent, to: Agent, row: number, its: Finding[], handedOn = its.filter(mustChange).length) => {
    if ((!handedOn && !its.some(isMended)) || (looked.get(from.id) ?? -1) > row) return
    // (What it wrote down for its own role, such as what it could not try, is counted with the rest: nobody is sent it.)
    const own = (from.findings ?? []).filter(
      one =>
        one.role === from.role_name &&
        !given.has(one) &&
        !its.includes(one) &&
        (!isMended(one) || mendedBy(one, from, to)),
    )
    const which = [...its, ...own]
    const must = handedOn + own.filter(mustChange).length
    latest.set(to.id, row)
    for (const one of which) given.add(one)
    if ((anew.get(lookOf(from)) ?? -1) > row) return
    const pair = `${from.id}>${to.id}`
    const was = all.get(pair)
    const look = looked.get(from.id) ?? -1
    all.set(pair, {
      ...{ from: from.id, to: to.id, at: rows[row].created_at, look, row },
      found: must + (was?.found ?? 0),
      which: [...(was?.which ?? []), ...which],
    })
  }
  for (const [i, row] of rows.entries()) {
    const [by, to] = [byId.get(row.from_agent_id), byId.get(row.to_agent_id)]
    if (!by || !to) continue
    if (row.kind === 'findings') {
      // (Handed to it, and mended by another in the Orchestrator's word: that is not its own.)
      const handed = namedIn(by, to)
      const its = handed.filter(one => !isMended(one) || mendedBy(one, by, to))
      const others = handed.filter(one => mustChange(one) && !its.includes(one)).length
      hand(by, to, i, its, Math.max(0, carried(row.content) - others))
    }
    const back = sendsBack(row.kind, to)
    if (by.id !== to.parent_agent_id || !(back || row.kind === 'task')) continue
    for (const { from, found } of openOf(to))
      if (looked.has(from.id) && !isApart(rows, row.kind, from, to))
        hand(
          from,
          to,
          i,
          // (A new one's task says not what it is about: only what the Orchestrator said it mended.)
          found.filter(f => f.to.has(to.id) && !given.has(f.one) && (back || isMended(f.one))).map(f => f.one),
        )
  }
  const mended = ownMends(state, byId, openOf, ({ from }) => {
    const since = looked.get(from.id)
    if (since === undefined) return null
    const left = from.findings!.filter(one => !given.has(one) && !(isMended(one) && one.by !== ORCHESTRATOR))
    return { since, left, quiet: quiet.has(from.id), anew: anew.get(lookOf(from)) ?? -1 }
  })
  /** Sent for another look since: the finder itself, or a new one of its role. */
  const sentAgain = (from: string, row: number) =>
    rows.slice(row + 1).some(({ kind, to_agent_id }) => {
      const to = byId.get(to_agent_id)
      return ['message', 'task'].includes(kind) && !!to && lookOf(to) === lookOf(byId.get(from)!)
    })
  return [
    ...[...all.values()].map(({ row, ...one }) => {
      const over = isOver(one.which)
      const works = byId.get(one.to)?.status === 'running' && latest.get(one.to) === row
      return { ...one, ...(over && { over }), active: !over && works }
    }),
    ...mended.map(({ row, ...one }) => ({
      ...one,
      active: !one.over && byId.get(one.to)?.status === 'running' && !sentAgain(one.from, row),
    })),
  ]
}

/** What the Orchestrator mends itself: it changed files after a report whose findings nobody else was given, or says that it
 *  mended one.
 *  shortcut: which finding a change is for is not on record; one for another step counts too, till the finder's is ticked. */
function ownMends(
  { channelMessages: rows, fileChanges }: Read,
  byId: Map<string, Agent>,
  openOf: (to: Agent) => Open[],
  standing: (one: Open) => { since: number; left: Finding[]; quiet: boolean; anew: number } | null,
) {
  const changes = new Map<Open[], FileChange[]>()
  for (const one of byId.values()) if (!one.depth) changes.set(openOf(one), [])
  for (const change of withoutTrials(fileChanges)) {
    const by = byId.get(change.agent_id)
    if (!by || by.depth || !MADE.has(change.status) || isBeside(change)) continue
    changes.get(openOf(by))?.push(change)
  }
  return [...changes].flatMap(([open, its]) =>
    open.flatMap((one): (HandOn & { row: number })[] => {
      const stands = standing(one)
      if (!stands) return []
      const { since, left, anew } = stands
      const after = stands.quiet ? [] : its.filter(change => change.created_at > rows[since].created_at)
      const at = after[0]?.created_at ?? rows[since].created_at
      const row = after.length ? rows.findLastIndex(said => said.created_at < at) : since
      // (Looked at by a new one of its role before that: the changes are for something else.)
      const must = after.length && anew <= row ? left.filter(mustChange).length : 0
      if (!must && !left.some(isMended)) return []
      const to = after.at(-1)?.agent_id ?? rows[since].to_agent_id
      const mine = { from: one.from.id, to, found: must, which: left, own: true, look: since }
      return [{ ...mine, active: false, at, row, ...(isOver(left) && { over: true }) }]
    }),
  )
}

/** Those that work together - whom one agent opened, or the Orchestrator in all answers of a request: what they found that is
 *  still to be handed on (`openOf`), and which of them look at the same (`lookOf`). */
function teams({ agents, fileChanges, runs }: Read, byId: Map<string, Agent>) {
  const heads = headsOf(runs)
  const openerOf = ({ parent_agent_id, run_id }: Agent) =>
    (byId.get(parent_agent_id ?? '')?.depth ? parent_agent_id : heads.get(run_id)) ?? ''
  const before = (one: Agent) => byId.get(one.continues_id ?? '')
  const stepOf = (one: Agent) => one.step ?? before(one)?.step
  const made = new Set(fileChanges.filter(f => MADE.has(f.status) && !isBeside(f)).map(f => f.agent_id))
  /** It made changes, and is no checker itself. */
  const makes = (one: Agent) => {
    const its = [one]
    for (let was = before(one); was; was = before(was)) its.push(was)
    return its.some(it => made.has(it.id)) && !its.some(it => it.findings)
  }
  const team = new Map<string, Agent[]>()
  for (const one of agents) team.set(openerOf(one), [])
  for (const one of agents) team.get(openerOf(one))!.push(one)
  // (Gone on with in a later answer: what it finds there stands.)
  const goneOn = new Set(agents.filter(one => one.findings).map(one => one.continues_id))
  const open = new Map<string, Open[]>()
  for (const [opener, here] of team) {
    const makers = here.filter(makes)
    /** Those of the role a finding names - what names nobody here is for one that made changes -, on its step if there are. */
    const isFor = (role: string | null, step: number | null | undefined) => {
      const named = here.filter(one => one.role_name === role)
      const its = named.length ? named : makers
      const near = step ? its.filter(one => stepOf(one) === step) : []
      return new Set((near.length ? near : its).map(one => one.id))
    }
    const finders = here.filter(one => one.findings?.length && !goneOn.has(one.id))
    open.set(
      opener,
      finders.map(from => ({
        from,
        found: from.findings!.map(one => ({
          one,
          // (Said to be mended: by whom is said too.)
          to: isMended(one)
            ? new Set(here.filter(its => mendedBy(one, from, its)).map(its => its.id))
            : one.role === from.role_name
              ? new Set<string>()
              : isFor(one.role, stepOf(from)),
        })),
      })),
    )
  }
  return {
    openOf: (to: Agent) => open.get(openerOf(to)) ?? [],
    lookOf: (one: Agent) => [openerOf(one), one.role_name, stepOf(one) ?? ''].join('|'),
  }
}

/** By agent, the row of its last report (two rows of one moment have one time); by what is looked at, the row that opened the
 *  last one that said what it found; and those whose last look, not their first, said nothing of findings: what is on their
 *  record is what they had found before. */
function looks(rows: Read['channelMessages'], byId: Map<string, Agent>, lookOf: (one: Agent) => string) {
  const [looked, opened, anew] = [new Map<string, number>(), new Map<string, number>(), new Map<string, number>()]
  const quiet = new Set<string>()
  for (const [i, { kind, from_agent_id, to_agent_id, findings }] of rows.entries()) {
    if (kind === 'task') opened.set(to_agent_id, i)
    const from = byId.get(from_agent_id)
    if (!from || !ANSWERS.has(kind) || from.parent_agent_id !== to_agent_id) continue
    if (looked.has(from.id) && !findings) quiet.add(from.id)
    else quiet.delete(from.id)
    looked.set(from.id, i)
    if (!from.findings) continue
    if (from.continues_id) looked.set(from.continues_id, i)
    anew.set(lookOf(from), Math.max(anew.get(lookOf(from)) ?? -1, opened.get(from.id) ?? -1))
  }
  return { looked, anew, quiet }
}

/** The findings that name an agent's role; all of them where none does (as the server hands them, `_carried`). */
function namedIn({ findings }: Agent, { role_name }: Agent): Finding[] {
  const its = findings?.filter(one => one.role === role_name)
  return its?.length ? its : (findings ?? [])
}

/** A message to an agent that is over sends it back to work; so does the task of one that goes on with an earlier answer's. */
const sendsBack = (kind: string, to: Agent) => kind === 'message' || (kind === 'task' && !!to.continues_id)

/** What this one found is not what that row sends `to`: it is its own look, or one it goes on from - or it is handed over in a
 *  row of its own, which comes after the task's. */
const isApart = (rows: Read['channelMessages'], kind: string, from: Agent, to: Agent) =>
  [to.id, to.continues_id].includes(from.id) ||
  (kind === 'task' &&
    rows.some(one => one.kind === 'findings' && one.from_agent_id === from.id && one.to_agent_id === to.id))

/** Of the lines handed with a task, those that must change. */
const carried = (content: string): number =>
  content.split('\n').filter(line => line.startsWith('- ') && !line.endsWith('| suggestion')).length
