import { AT_WORK, ORCHESTRATOR, titleOf } from '../agents/agentStatus'
import { atLimit } from '../agents/failure'
import type { Agent, MergeFile, Run } from '../api/types'
import { firstLine, isLeadAsk } from '../chat/chatLine'
import { type PlanStep, planParts, planSteps, waitingPlan } from '../chat/planText'
import { type StepList, doneOf, shownBy, showsSteps, standing, stepLists } from '../chat/stepList'
import { MADE } from '../chat/toolRuns'
import { isBeside, isIn, isKept, withoutTrials } from '../changes/copies'
import { knownModel } from '../shell/modelName'
import { type ConvState, type PlanPoint, type PlanRow, TERMINAL } from '../state/applyEvent'
import { type Crew, type CrewData, type Stood, type WayMark, crewsOf, holdsOf, stood, told } from './bestWay'
import {
  type AgentData,
  type GraphEdge,
  type GraphNode,
  activityOf,
  askedLine,
  statusOf,
  wantsSecret,
} from './deriveGraph'
import { didBefore } from './doingNow'
import { type FoundRow, type Look, countedIn, foundFor, isAnswered, looksOf, looksSaid } from '../agents/foundLooks'
import {
  type Finding,
  type FoundLook,
  foundShort,
  foundState,
  isLeft,
  mustChange,
  outcomes,
  plural,
} from '../agents/foundWords'
import { type HandOn, handOns, onTheWay } from './handOns'
import type { SharedData } from './sharedColumn'
import { lastEnd, took } from './timeline'
import { answersOf, atWorkIn, endedOf, overIn, workedOn } from './turns'
import { type Gone, goneFrom } from './wentOn'

/**
 * A request's list of steps, drawn as a map of them (0.2.4): the message, the Orchestrator beside it, and each step one box
 * under those it waits for. The order, what is done and when it all is are the Orchestrator's word; who is at work, for how
 * long and with what files is KOLONİ's record, and goes before it. It shows, and holds nobody to it.
 */

/** wait: not begun · begun: said to be under way, or its agent is back and the Orchestrator has not said it is done · run: an
 *  agent is at work on it · asks: one waits for the user · done · out: left out. */
export type StepLook = 'wait' | 'begun' | 'run' | 'asks' | 'done' | 'out'

/** What went back from one box to another, how it stands, and what is said of it: `said` while it is on its way; `past`: it is
 *  over, and how all of it stands; `whys`: for the pointer, then each round of it, and why some was left. */
export type Back = Pick<HandOn, 'from' | 'to' | 'found' | 'active'> & Words
type Words = { past?: string; said?: string; look: FoundLook; whys?: string }

/** An agent of a step: a box of its own, hanging under the step's. */
export interface Worker {
  id: string
  name: string
  model: string | null
  since: string | null
  until: string | null
  /** What it does now, or came to; `look`: at work, waiting for the user, over, or over before its end. */
  line: string
  /** At work: the last one or two things it got done; null: none yet. */
  before?: string | null
  /** `limit`: its plan is full, so nothing broke and it is not red (`atLimit`). */
  look: 'run' | 'asks' | 'done' | 'limit' | 'lost'
  /** How what it found stands, where `line` says that; and all its looks, where there was more than one. */
  found?: FoundLook
  looks?: string
  /** Why some of it was left. */
  whys?: string
  /** How deep it hangs under another of them, which opened it: 0, the Orchestrator opened it. */
  under: number
  /** It is one of the ways of a round. */
  way?: WayMark
}

export interface StepData {
  n: number
  name: string
  look: StepLook
  /** Which row of the map it stands in. */
  row: number
  /** Those opened for it, in their order, but the ways it was tried and those after them (`CrewData`); `more` says how many
   *  are not shown. */
  team: Worker[]
  /** What one of `team` found, on its way back to another. */
  back: Back[]
  /** How it stands, in words; `said`: what of it its box says, beside what its agents' boxes do. */
  line: string
  said: string
  /** Ticked, though its agent failed or was stopped: `line` says how it ended. */
  lost: boolean
  /** Those that did something for it and were sent on with another step. */
  gone: Gone[]
  more: number
  /** An agent works on it: kept in view as any at work. */
  running: boolean
  /** What its agents noted, remembered and made: in the step's panel, no cards of their own on a map. */
  shared: SharedData[]
}

export interface GoalData {
  points: PlanPoint[]
  /** Every step is done: a point not met was not shown. */
  over: boolean
  /** Work of one of its steps was undone since, or thrown away by the user. */
  undone: boolean
  /** KOLONİ measured something of the job's ways. */
  measured: boolean
  /** What was found on the way and what became of it, once the answer is over. */
  found: FoundRow[]
}

type Step = PlanRow & { n: number }
interface Graph {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

/** A list shorter than this is drawn only where it is an approved plan's. */
const LEAST = 3
/** Of a step's agents, the most that are shown. */
const ROWS = 4

const and = (all: (string | number)[]) =>
  all.length > 1 ? `${all.slice(0, -1).join(', ')} and ${all[all.length - 1]}` : String(all[0] ?? '')

const numbered = (steps: PlanRow[]): Step[] =>
  steps.flatMap(step => (step.id === undefined ? [] : [{ ...step, n: step.id }]))

/** What each step waits for: a number no step has and one that closes a circle dropped, the rest kept. */
export function waitsOf(steps: Step[]): Map<number, number[]> {
  const waits = new Map<number, number[]>(steps.map(step => [step.n, []]))
  for (const { n, after = [] } of steps)
    for (const one of after)
      if (waits.has(one) && one !== n && !waits.get(n)!.includes(one) && !reached(waits, one).has(n))
        waits.get(n)!.push(one)
  return waits
}

/** The steps step `from` waits for, and those they wait for in turn: past each of them, or only past those `through`. */
function reached(waits: Map<number, number[]>, from: number, through = (_: number) => true): Set<number> {
  const seen = new Set<number>()
  const go = (n: number) => {
    for (const one of waits.get(n)!) {
      if (seen.has(one)) continue
      seen.add(one)
      if (through(one)) go(one)
    }
  }
  go(from)
  return seen
}

/** The lines to draw: what waits for a step left out waits for what that one did, and one another line leads to already is
 *  not drawn. */
export function drawnWaits(steps: Step[]): Map<number, number[]> {
  const waits = waitsOf(steps)
  const out = new Set(steps.filter(step => step.status === 'left_out').map(step => step.n))
  const kept = new Map(
    steps.map(({ n }) => [n, [...reached(waits, n, one => out.has(one))].filter(one => !out.has(one))]),
  )
  const past = new Map(steps.map(({ n }) => [n, reached(kept, n)]))
  return new Map(
    [...kept].map(([n, from]) => [
      n,
      from.filter(one => !from.some(other => other !== one && past.get(other)!.has(one))),
    ]),
  )
}

/** The steps as they are drawn: one of which nobody said what it waits for (models say it of some) comes after those before
 *  it in the list - not after one whose agents were at work at the same time. The first of a list that says it of others wait
 *  for nothing, unless one was begun when the other was over. */
function inOrder(of: Reading): Step[] {
  const { steps, on } = of
  const first = steps.findIndex(step => step.after !== undefined)
  const times = (step: Step) => {
    const round = roundsOf(of, on.get(step.n) ?? [])[0]
    const over = round?.map(agent => overAt(of, agent))
    return round && { from: round[0].created_at, to: over!.every(Boolean) ? over!.at(-1)! : '~' }
  }
  return steps.map((step, i) => {
    if (step.after !== undefined) return step
    const own = times(step)
    const isBefore = (other: Step) => {
      const its = times(other)
      return own && its ? its.to <= own.from : i > first
    }
    return {
      ...step,
      after: steps
        .slice(0, i)
        .filter(isBefore)
        .map(one => one.n),
    }
  })
}

/** The row of each step: under the lowest it waits for. */
function rowsOf(steps: Step[], waits: Map<number, number[]>): Map<number, number> {
  const rows = new Map<number, number>()
  const rowOf = (n: number): number => {
    if (!rows.has(n)) rows.set(n, Math.max(-1, ...waits.get(n)!.map(rowOf)) + 1)
    return rows.get(n)!
  }
  steps.forEach(step => rowOf(step.n))
  return rows
}

/** What a map is read from. */
interface Reading {
  state: ConvState
  list: StepList
  steps: Step[]
  runs: Run[]
  /** The Orchestrator's agents, of each answer: one box. */
  leads: Agent[]
  /** The agents of each step, by its number. */
  on: Map<number, Agent[]>
  /** The agents no step has. */
  loose: Agent[]
  /** What went back to the one that mends it; `over` once its step is done again. */
  back: HandOn[]
  /** By step, those that were on it and are on another now. */
  gone: Map<number, Gone[]>
  /** The ways that were tried, by their agents; and how they, and those after them, stand together (bestWay.ts). */
  ways: Map<string, Tried>
  crews: Crew[]
}

function reading(state: ConvState, list: StepList): Reading {
  const steps = numbered(list.steps)
  const runs = state.runs.filter(run => list.runIds.includes(run.id))
  const agents = state.agents.filter(agent => list.runIds.includes(agent.run_id))
  const byId = new Map(agents.map(agent => [agent.id, agent]))
  // (Of a plan that waits, nobody works on a step yet.)
  const known = new Set(list.look === 'proposed' ? [] : steps.map(step => step.n))
  // (One a step's agent opened works on that step.)
  const stepOf = (agent: Agent | undefined): number | null =>
    !agent ? null : agent.step && known.has(agent.step) ? agent.step : stepOf(byId.get(agent.parent_agent_id ?? ''))
  const on = new Map<number, Agent[]>()
  const loose: Agent[] = []
  for (const agent of agents.filter(one => one.depth > 0)) {
    const step = stepOf(agent)
    if (step === null) loose.push(agent)
    else on.set(step, [...(on.get(step) ?? []), agent])
  }
  const leads = agents.filter(one => one.depth === 0)
  // (With no steps, all of it is of the request: over as that is.)
  const back = backTo(state, list, steps, steps.length ? on : new Map([[0, loose]]))
  const gone = goneFrom(state, leads, on)
  const of: Reading = { state, list, steps, runs, leads, on, loose, back, gone, ways: new Map(), crews: [] }
  return agents.some(one => one.try_round) ? { ...of, ...triedIn(of) } : of
}

/** The findings that went back to a step not done again since, nor begun anew by another of that role - and to one at work on
 *  them, whatever is ticked. Those the Orchestrator mends itself: till it said of each that must
 *  change what became of it, or the request is over, as the finder's own mark (`onOf`): a tick does not end it. The rest is
 *  `over`. */
function backTo(state: ConvState, list: StepList, steps: Step[], on: Map<number, Agent[]>): HandOn[] {
  const over = new Set(steps.filter(step => ['completed', 'left_out'].includes(step.status)).map(step => step.n))
  if (!steps.length && TERMINAL.has(state.runs.findLast(run => list.runIds.includes(run.id))!.status)) over.add(0)
  const stepWith = (id: string) => [...on].find(([, all]) => all.some(one => one.id === id))
  const isLive = ({ from, to, active, at, own }: HandOn) => {
    if (own)
      return !isAnswered(
        state,
        state.agents.find(one => one.id === from)!,
      )
    const [n, agents] = stepWith(to) ?? [0, []]
    const role = agents.find(one => one.id === to)?.role_name
    return active || (!over.has(n) && !agents.some(one => one.role_name === role && one.created_at > at))
  }
  return handOns(state).map(one => (one.over || isLive(one) ? one : { ...one, active: false, over: true }))
}

/** What went from one box to another, as one: what is on its way now, or else how all of it stands, each round of it for the
 *  pointer. */
function together({ state, runs }: Reading, all: HandOn[]): Pick<Back, 'found' | 'active'> & Words {
  const now = overIn(state, runs) ? [] : all.filter(one => !one.over)
  if (now.length) return { ...onTheWay(now, false), active: now.some(one => one.active) }
  const rounds: HandOn[][] = []
  // (A round is a look: of an agent, or of the next one of its role.)
  const looks = new Map<string, number[]>()
  const roleOf = ({ from }: HandOn) => state.agents.find(({ id }) => id === from)!.role_name
  for (const one of [...all].sort((a, b) => a.look - b.look)) {
    const its = looks.get(roleOf(one)) ?? []
    if (!its.includes(one.look)) looks.set(roleOf(one), [...its, one.look])
    const round = looks.get(roleOf(one))!.indexOf(one.look)
    rounds[round] = [...(rounds[round] ?? []), one]
  }
  const { look, which, whys } = pastState(state, all)
  const newest = all.filter(one => looks.get(roleOf(one))!.at(-1) === one.look)
  const said = rounds.map(round => lookSaid(whichOf(round), countOf(round)))
  const more = [...(said.length > 1 ? [roundsSaid(said)] : []), ...(whys ? [whys] : [])]
  return { active: false, look, ...pastSaid(which, newest, look), ...(more.length && { whys: more.join('\n') }) }
}

const whichOf = (all: HandOn[]) => all.flatMap(one => one.which)
const countOf = (all: HandOn[]) => all.reduce((sum, one) => sum + one.found, 0)

/** In one line of words: "39 mended, 15 left" - or, where nothing was said of any, the newest: "2 open", "1 finding". */
function pastSaid(which: Finding[], newest: HandOn[], look: FoundLook): { found: number; past: string } {
  const [all, must] = [which.length, countOf(newest)]
  if (which.some(one => one.became))
    return { found: all, past: which.every(isLeft) ? `${all} left` : outcomes(foundShort(which, { over: true })) }
  if (look !== 'open') return { found: must, past: plural(must, 'finding') }
  const open = whichOf(newest).length || must
  return { found: open, past: `${open} open` }
}

const WORST: FoundLook[] = ['open', 'mending', 'quiet', 'left', 'done']

/** How what went back and is over stands, and which of it: all that something was said of; of the rest what is open at the
 *  last its finder said - not where that has nothing open any more, or what of it was seen again. The mark is the finder's own
 *  where not all of it was dealt with. */
function pastState(state: ConvState, all: HandOn[]) {
  const ownOf = (one: HandOn) => lastOf(state, one.from)
  const boxes = new Map(all.map(one => [ownOf(one), foundBox(state, ownOf(one))?.look]))
  const isOpen = (one: HandOn) =>
    !['done', 'left'].includes(boxes.get(ownOf(one)) ?? '') &&
    all.every(other => ownOf(other) !== ownOf(one) || other.look <= one.look)
  const isSaid = whichOf(all).some(one => one.became)
  const which = isSaid ? all.flatMap(one => one.which.filter(({ became }) => became || isOpen(one))) : whichOf(all)
  const own = foundState(which, { over: true })
  if (own.look === 'done' || own.look === 'left') return { ...own, which }
  return { ...own, which, look: WORST.find(one => [...boxes.values()].includes(one)) ?? own.look }
}

/** An agent, or the one that went on from it last in a later answer. */
function lastOf(state: ConvState, id: string): Agent {
  const next = state.agents.find(one => one.continues_id === id)
  return next ? lastOf(state, next.id) : state.agents.find(one => one.id === id)!
}

/** "2 findings, then 1, then none", or in the words of a round. */
function roundsSaid(found: (number | string)[]): string {
  const first = found.findIndex(n => typeof n === 'number' && n > 0)
  return found.map((n, i) => (!n ? 'none' : i === first ? plural(Number(n), 'finding') : String(n))).join(', then ')
}

/** When an agent was over: its first report. (What it is sent after that moves its `ended_at`.) */
const overAt = ({ state }: Reading, { id, ended_at }: Agent): string | null =>
  state.channelMessages.find(m => m.kind === 'report' && m.from_agent_id === id)?.created_at ?? ended_at

/** Those the Orchestrator opened for a step, round by round: a round is opened once all before it are over. */
function roundsOf(of: Reading, agents: Agent[]): Agent[][] {
  const rounds: Agent[][] = []
  // (One gone on with in a later answer is that answer's.)
  const goneOn = new Set(agents.map(agent => agent.continues_id))
  for (const agent of agents.filter(one => one.depth === 1 && !goneOn.has(one.id))) {
    const last = rounds[rounds.length - 1]
    if (!last || last.every(one => (overAt(of, one) ?? '~') <= agent.created_at)) rounds.push([agent])
    else last.push(agent)
  }
  return rounds
}

/** An agent, before it the one it goes on from in a later answer, and so on. */
function lineOf(of: Pick<Reading, 'state'>, agent: Agent): Agent[] {
  const before = of.state.agents.find(one => one.id === agent.continues_id)
  return [agent, ...(before ? lineOf(of, before) : [])]
}

// A continuation may have the original try's values and files on the earlier agent.
function waysOf(of: Reading, rounds: Agent[][]) {
  return rounds.flat().flatMap(agent => {
    const line = lineOf(of, agent)
    const origin = line.findLast(one => one.try_round)
    if (!origin) return []
    const cards = of.state.merges.filter(one => line.some(each => each.id === one.agent_id))
    const taken = cards.find(isIn)
    const tried = cards.findLast(card => card.taken?.tried)?.taken?.tried
    return [{ agent, origin, cards, line, taken, tried }]
  })
}

type Tried = ReturnType<typeof waysOf>[number]

function triedIn(of: Reading): Pick<Reading, 'ways' | 'crews'> {
  const all = [...of.on, [0, of.loose] as const].map(([step, agents]) => ({ step, rounds: roundsOf(of, agents) }))
  const ways = new Map(all.flatMap(({ rounds }) => waysOf(of, rounds)).map(way => [way.agent.id, way]))
  const opened = all.flatMap(({ step, rounds }) =>
    rounds.flat().map(agent => {
      const [first, way] = [lineOf(of, agent).at(-1)!, ways.get(agent.id)]
      return {
        id: agent.id,
        step,
        run: first.run_id,
        from: first.created_at,
        to: overAt(of, first),
        round: way?.origin.try_round ?? null,
        // (Undone since, it ended its round as well.)
        taken: way?.cards.find(card => card.status === 'applied')?.decided_at ?? null,
      }
    }),
  )
  return { ways, crews: crewsOf(opened.sort((a, b) => a.from.localeCompare(b.from))) }
}

// A new list can reuse the numbers from one it shares no steps with.
function historyOf({ list }: Pick<Reading, 'list'>, step: Step) {
  const all = list.calls.map(call => numbered(shownBy(call)?.steps ?? []))
  const goesOn = (steps: Step[], i: number) => !i || steps.some(one => all[i - 1].some(old => old.step === one.step))
  const start = Math.max(
    0,
    all.findLastIndex((steps, i) => !goesOn(steps, i)),
  )
  return all
    .map((steps, i) => ({
      status: steps.find(one => one.n === step.n)?.status,
      at: list.calls[i].ended_at ?? list.calls[i].started_at,
    }))
    .slice(start)
}

function timesBack(was: ReturnType<typeof historyOf>): number {
  return was.filter(({ status }, i) => i && was[i - 1].status === 'completed' && status && status !== 'completed')
    .length
}

const ROUNDS = ['Second', 'Third', 'Fourth', 'Fifth']
const roundName = (back: number) => (ROUNDS[back - 1] ? `${ROUNDS[back - 1]} round` : `Round ${back + 1}`)
/** (Of a step tried several ways: the frames under it count rounds, so this is not called one.) */
export const takenUp = (back: number) => (back > 1 ? `Taken up again, ${back} times` : 'Taken up again')
const againOf = ({ crews }: Reading, { n }: Step, back: number) =>
  crews.some(crew => crew.round !== null && crew.steps.includes(n)) ? takenUp(back) : roundName(back)

/** What a look found, as one of several: how many must change - or, of suggestions alone or once something was said of them, in
 *  words. */
function lookSaid(findings: Finding[], must = findings.filter(mustChange).length): number | string {
  if (!findings.length || (must && !findings.some(one => one.became))) return must
  return foundShort(findings)
}

/** Each look of an agent, those before it was gone on with too. */
const allLooks = (state: ConvState, agent: Agent): Look[] =>
  lineOf({ state }, agent)
    .reverse()
    .flatMap(one => looksOf(state, one))

/** How what an agent found stands; `looks`: look by look, where there was more than one. Null: it said nothing of findings. */
function foundBox(
  state: ConvState,
  agent: Agent,
): { look: FoundLook; line: string; looks?: string; whys?: string } | null {
  const all = allLooks(state, agent)
  if (!all.length) return null
  const { look, words: line, whys } = looksSaid(all)
  if (all.length < 2 || !all.some(one => one.findings.length)) return { look, line, whys }
  const looks = `Looked ${all.length} times: ${roundsSaid(all.map(one => lookSaid(one.findings)))}`
  return { look, line, looks, whys }
}

/** How what these found stands, as one, counted as in the box of each; null: none said anything of findings. */
function foundByAll(state: ConvState, agents: Agent[]): string | null {
  const each = agents.map(agent => allLooks(state, agent)).filter(looks => looks.length)
  if (!each.length) return null
  const newest = each.map(looks => looks.at(-1)!)
  const on = new Set(newest.flatMap(one => [...(one.on ?? [])]))
  return foundState(each.flatMap(countedIn), { over: newest[0].over, on }).words
}

/** What an agent's work came to: what it found, else its files, else what it says it did not find, else its report's first
 *  words; null: nothing is known. */
function cameTo(of: Reading, agents: Agent[]): string | null {
  const { state } = of
  const looked = agents.length === 1 && foundBox(state, agents[0])
  if (looked && (looked.looks || agents[0].findings?.length)) return looked.line
  const made = withoutTrials(state.fileChanges).filter(f => MADE.has(f.status) && !isBeside(f))
  // (A way by its last card: what it wrote and deleted on the way is no part of it.)
  const changes = agents.flatMap<Pick<MergeFile, 'path' | 'additions' | 'deletions'>>(
    ({ id }) => of.ways.get(id)?.cards.at(-1)?.files ?? made.filter(f => f.agent_id === id),
  )
  if (changes.length) {
    // shortcut: a card has the lines of its first 30 files (`MOST_BRANCH_DIFFS`), so of a larger way they are too few.
    const sum = (key: 'additions' | 'deletions') => changes.reduce((n, change) => n + (change[key] ?? 0), 0)
    const lines = changes.some(f => f.additions != null) ? `, +${sum('additions')} −${sum('deletions')}` : ''
    return plural(new Set(changes.map(f => f.path)).size, 'file') + lines
  }
  if (looked) return looked.line
  return foundByAll(state, agents) ?? reported(agents)
}

// (Not a line that only opens a list, nor a heading where words follow: boxes said "ran:" and "Done".)
function reported(agents: Agent[]): string | null {
  const report = agents.at(-1)?.report ?? ''
  const words = report.split('\n').filter(line => !/^\s*(#{1,6}\s.*|.*:\s*)?$/.test(line))
  return firstLine(words[0] ?? report).replace(/^[#*\-\s]+|\.$/g, '') || null
}

const foundBy = (agents: Agent[]) => agents.flatMap(agent => agent.findings ?? []).filter(mustChange).length

const byLead = (who: string | undefined) => !!who && /^(the )?(orchestrator|lead)$/i.test(who.trim())

/** "For a Coder, after 3 and 4": who is meant for it, and those not done yet that it waits for. */
function waitLine(step: Step, waits: number[]): string {
  const who = step.who?.trim() ?? ''
  const role = byLead(who)
    ? `For the ${ORCHESTRATOR}`
    : who &&
      `For ${/^(?!(the|an?|you|your|both|two|three)\b)[\p{L} ]+(?<!s)$/iu.test(who) ? `${/^[aeio]/i.test(who) ? 'an' : 'a'} ` : ''}${who}`
  const after = waits.length ? `${role ? 'after' : 'After'} ${and(waits)}` : ''
  return [role, after].filter(Boolean).join(', ') || 'Not begun'
}

/** A step under way again, by what sent it back: the findings handed to its agent, else the Orchestrator's reason. */
const againLine = (of: Reading, back: number, found: number, step: Step, now: string) =>
  `${againOf(of, step, back)}: ${found ? `mends ${plural(found, 'finding')}` : (step.why ?? now)}`

const runOf = ({ runs }: Reading, agent: Agent) => runs.find(run => run.id === agent.run_id)!

/** What an agent asked the Orchestrator and waits to be told (`lead_questions.py`); null: nothing. */
function askedLead({ state }: Reading, agent: Agent): string | null {
  const call = state.toolCalls.findLast(
    one => one.agent_id === agent.id && one.name === 'ask_user' && one.status === 'running',
  )
  try {
    return call ? firstLine((JSON.parse(call.arguments) as { question: string }).question) : null
  } catch {
    return null
  }
}

/** Who of a step's agents is at work, and who waits for the user: for their word itself, or for the Orchestrator's while
 *  that waits for theirs. */
function atIt(of: Reading, agents: Agent[]) {
  const passedOn = of.leads.some(lead => askedLine(lead, of.state) !== undefined)
  const waits = (agent: Agent) => statusOf(agent, runOf(of, agent), of.state) === 'waiting_approval'
  return {
    asking: agents.find(agent => waits(agent) || (passedOn && askedLead(of, agent) !== null)),
    working: agents.filter(agent => AT_WORK.has(agent.status)),
  }
}

/** The Orchestrator itself is on this step: it says so, it works, and nobody else could be meant. */
const leadOn = ({ runs, state, list }: Reading, { status, who }: Step) =>
  status === 'inProgress' &&
  runs.at(-1)?.status === 'running' &&
  (who ? byLead(who) : atWorkIn(state, list.runIds) === 0)

interface Stand {
  look: StepLook
  line: string
  lost?: boolean
}

/** What an agent at work does now, and what one that waits for the user asks. */
function nowOf(of: Reading, agent: Agent): string {
  const asked = askedLead(of, agent)
  if (asked) return `Asks the ${ORCHESTRATOR}: ${asked}`
  const run = runOf(of, agent)
  const works = statusOf(agent, run, of.state) === 'running' && !wantsSecret(agent, of.state)
  return (works && looksAgain(of, agent)) || activityOf(agent, run, of.state)
}

/** One at work again after it said what must change: at how many. */
function looksAgain(of: Reading, agent: Agent): string | null {
  const found = foundBy(
    lineOf(of, agent)
      .filter(one => one.findings)
      .slice(0, 1),
  )
  return found ? `Looks again at ${plural(found, 'finding')}` : null
}
function asksLine(of: Reading, agent: Agent): string {
  const asked = askedLine(agent, of.state) ?? askedLead(of, agent)
  return asked ? `Asks: ${asked}` : nowOf(of, agent)
}

/** How a step stands, and what is said of it. */
function standsAs(of: Reading, step: Step, undone: number[], found: number): Stand {
  const out = step.status === 'left_out' ? 'Left out. ' : ''
  const agents = of.on.get(step.n) ?? []
  const { asking, working } = atIt(of, agents)
  if (asking) return { look: 'asks', line: out + asksLine(of, asking) }
  const back = timesBack(historyOf(of, step))
  if (working.length) {
    const line = nowOf(of, working.find(agent => agent.depth === 1) ?? working[0])
    return { look: 'run', line: out + (back && !out ? againLine(of, back, found, step, line) : line) }
  }
  if (out) return { look: 'out', line: `Left out: ${step.why ?? 'no reason given'}` }
  return notAtWork(of, step, undone, back)
}

function notAtWork(of: Reading, step: Step, undone: number[], back: number): Stand {
  const last = roundsOf(of, of.on.get(step.n) ?? []).at(-1) ?? []
  const result = resultOf(of, last)
  if (step.status === 'completed') return ticked(of, step, last, result, back)
  if (last.length && !byLead(step.who)) return cameBack(of, step, last, result, undone)
  if (leadOn(of, step)) {
    const line = `The ${ORCHESTRATOR} works on it`
    return { look: 'run', line: back ? againLine(of, back, 0, step, line) : line }
  }
  if (step.status === 'inProgress') {
    const to = of.gone.get(step.n)?.at(-1)?.to
    return { look: 'begun', line: to ? `Its agent went on with step ${to}` : `Begun, the ${ORCHESTRATOR} says` }
  }
  const added = step.added ? '. Added on the way' : ''
  return {
    look: 'wait',
    line: (['working', 'proposed'].includes(of.list.look) ? waitLine(step, undone) : NOT_SAID) + added,
  }
}

/** What they came to; of several ways, the one that was taken. */
function resultOf(of: Reading, last: Agent[]): string | null {
  const kept = last.filter(({ id }) => !of.ways.has(id) || of.ways.get(id)!.taken)
  return kept.length || !last.length ? cameTo(of, kept) : null
}

/** How an agent's work ended, in the words of its own box. */
const endedAs = (of: Reading, agent: Agent) => activityOf(agent, runOf(of, agent), of.state)

/** What a step the Orchestrator ticked came to: how its agents ended, where none of them got to its end. */
function ticked(of: Reading, step: Step, last: Agent[], result: string | null, back: number): Stand {
  const lost = last.length > 0 && last.every(agent => agent.status !== 'completed')
  const came = lost ? endedAs(of, last.at(-1)!) : result
  const how = came ?? (byLead(step.who) && !last.length ? `By the ${ORCHESTRATOR}` : (doneBefore(of, step) ?? 'Done'))
  const gone = takenBack(of, last)
  const said = gone ? `${how}. ${gone}` : how
  return { look: 'done', line: back ? `${said}, ${againOf(of, step, back).toLowerCase()}` : said, lost }
}

/** Of a step nobody of this request was on, who did it in the last request before it that had it: told by its words.
 *  shortcut: the names only, and only of what the page holds (not of messages not shown yet). */
function doneBefore({ state, list, on }: Reading, step: Step): string | null {
  const lists = mapped(state)
  const earlier = lists.slice(
    0,
    lists.findIndex(one => one.runIds[0] === list.runIds[0]),
  )
  if (on.has(step.n)) return null
  for (const { steps, runIds } of earlier.reverse()) {
    const same = numbered(steps).find(one => plainWords(one.step) === plainWords(step.step))
    const by = state.agents.filter(one => same && one.depth === 1 && one.step === same.n && runIds.includes(one.run_id))
    if (by.length) return `Done before, by ${and([...new Set(by.map(one => titleOf(one.name || one.role_name)))])}`
  }
  return null
}

/** What became of their work after all, by its last card: nothing of it is in the project. */
function takenBack({ state }: Reading, last: Agent[]) {
  const ids = new Set(last.flatMap(agent => lineOf({ state }, agent)).map(one => one.id))
  const card = state.merges.findLast(one => ids.has(one.agent_id))
  return card?.status === 'rejected' ? 'Thrown away by you' : card?.commit?.undone && 'Undone since'
}

const NOT_SAID = 'Not said to be done'

/** Work still in a copy. (Rows say so still where the last card of that agent's line was thrown away.) */
function stillWaits(state: ConvState, last: Agent[], made: ConvState['fileChanges']): boolean {
  return last.some(agent => {
    const ids = new Set(lineOf({ state }, agent).map(one => one.id))
    if (state.merges.findLast(card => ids.has(card.agent_id))?.status === 'discarded') return false
    return made.some(one => ids.has(one.agent_id) && one.status === 'in_copy')
  })
}

/** Where the work of a step stands whose agents are back, from KOLONİ's record. */
function backSaid({ state, runs }: Reading, last: Agent[]): string {
  const ids = new Set(last.flatMap(agent => lineOf({ state }, agent)).map(one => one.id))
  const made = withoutTrials(state.fileChanges).filter(one => ids.has(one.agent_id) && !isBeside(one))
  const cards = state.merges.filter(one => ids.has(one.agent_id))
  if (cards.at(-1)?.status === 'pending') return 'Back, waits to be taken in'
  // (Undone since by a commit, its files still say that they went in.)
  const undone = cards.at(-1)?.commit?.undone
  const wentIn = cards.some(isIn) || (!undone && made.some(one => ['applied', 'merged'].includes(one.status)))
  // (One cut short: what went in may be from an earlier turn of its, before it was sent on.)
  if (wentIn && last.every(one => one.status === 'completed')) return 'Its work is in the project'
  if (stillWaits(state, last, made)) return 'Back, waits to be taken in'
  if (last.some(agent => foundBox(state, agent)?.look === 'mending')) return 'What it found is being mended'
  return runs.at(-1)?.status === 'running' ? `The ${ORCHESTRATOR} reads it` : `Back. ${NOT_SAID}`
}

/** Its agents are back, and it is not ticked: it waits to be gone over again, or for the Orchestrator's word. */
function cameBack(of: Reading, step: Step, last: Agent[], result: string | null, undone: number[]) {
  const ended = last.at(-1)!
  const said = ended.status === 'completed' ? result : endedAs(of, ended)
  const after = undone.length ? ` after ${and(undone)}` : ''
  if (step.status === 'pending' && of.list.look === 'working')
    return { look: 'wait' as const, line: `${said ?? 'Done once'}. ${foundBy(last) ? 'Looks' : 'Runs'} again${after}` }
  return { look: 'begun' as const, line: [said, backSaid(of, last)].filter(Boolean).join('. ') }
}

interface Nested {
  agent: Agent
  /** The one that opened it last, before it the one that opened that, and so on. */
  over: Agent[]
}

/** Each of `agents`, and right under it those it opened. (Of one gone on with in a later answer: under the one that goes
 *  on.) */
function nested(of: Reading, agents: Agent[]): Nested[] {
  const lines = agents.map(agent => ({ agent, ids: lineOf(of, agent).map(one => one.id) }))
  const openers = new Map(
    agents.map(one => [one, lines.find(({ ids }) => ids.includes(one.parent_agent_id ?? ''))?.agent]),
  )
  const under = (opener: Agent | undefined, over: Agent[]): Nested[] =>
    agents
      .filter(one => openers.get(one) === opener)
      .flatMap(agent => [{ agent, over }, ...under(agent, [...over, agent])])
  return under(undefined, [])
}

const lookOf = (agent: Agent, asks: boolean): Worker['look'] =>
  asks
    ? 'asks'
    : AT_WORK.has(agent.status)
      ? 'run'
      : agent.status === 'completed'
        ? 'done'
        : atLimit(agent)
          ? 'limit'
          : 'lost'

function asWorker(of: Reading, agent: Agent, under: number): Worker {
  const works = AT_WORK.has(agent.status)
  const look = lookOf(agent, atIt(of, [agent]).asking !== undefined)
  const ended = () => (agent.status === 'completed' ? (cameTo(of, [agent]) ?? 'Done') : endedAs(of, agent))
  const line = look === 'asks' ? asksLine(of, agent) : works ? nowOf(of, agent) : ended()
  const found = foundBox(of.state, agent)
  return {
    id: agent.id,
    name: titleOf(agent.name || agent.role_name),
    model: knownModel(agent.model_id),
    since: agent.started_at,
    until: works ? null : agent.ended_at,
    line,
    before: look === 'run' ? didBefore(agent, of.state) : null,
    ...(found &&
      [found.line, looksAgain(of, agent)].includes(line) && {
        found: found.look,
        looks: found.looks,
        whys: found.whys,
      }),
    under,
    look,
  }
}

/** A step's agents, round after round, and under each those it opened; where not all fit, those at work, those that mend
 *  what others found and the newest - none without the one that opened it. */
function teamOf(of: Reading, agents: Agent[]): Pick<StepData, 'team' | 'more'> {
  const goneOn = new Set(agents.map(agent => agent.continues_id))
  const standing = agents.filter(agent => !goneOn.has(agent.id))
  const all = nested(of, standing)
  const first = (one: Agent) => (AT_WORK.has(one.status) ? 2 : of.back.some(({ to }) => to === one.id) ? 1 : 0)
  const shown = new Set<Agent>()
  for (const one of [...standing].reverse().sort((a, b) => first(b) - first(a))) {
    const both = new Set([...shown, ...all.find(({ agent }) => agent === one)!.over, one])
    if (both.size <= ROWS) both.forEach(agent => shown.add(agent))
  }
  return {
    team: all.filter(({ agent }) => shown.has(agent)).map(({ agent, over }) => asWorker(of, agent, over.length)),
    more: all.length - shown.size,
  }
}

/** The agent a step is opened at: the one that waits for the user or works, else the last. */
function namedOn(of: Reading, agents: Agent[]): Agent | undefined {
  const { asking, working } = atIt(of, agents)
  return asking ?? working.find(one => one.depth === 1) ?? working[0] ?? roundsOf(of, agents).at(-1)?.at(-1)
}

/** What of a step's line its agents' boxes do not say: "1 file, +19 −0, second round" is "Second round" over that file. */
function besideTeam(line: string, team: Worker[]): string {
  const own = team.reduce((said, one) => {
    if (said === one.line) return ''
    if (said.endsWith(`: ${one.line}`)) return said.slice(0, -one.line.length - 2)
    return said.startsWith(one.line) ? said.slice(one.line.length).replace(/^[.,] /, '') : said
  }, line)
  return own && own[0].toUpperCase() + own.slice(1)
}

/** All of it done, what was left out aside, and nobody at work for it still, of a step or of none. */
const isOver = ({ steps, loose }: Reading, boxes: StepData[]) =>
  standing(steps).length > 0 &&
  boxes.every(box => ['done', 'out'].includes(box.look)) &&
  !loose.some(agent => AT_WORK.has(agent.status))

/** How many are at work, and how many wait for the user: agents, and the Orchestrator on a step of its own. */
function busy(of: Reading, boxes: StepData[]): string[] {
  const agents = [...of.on.values(), of.loose].flat()
  const asks = agents.filter(agent => atIt(of, [agent]).asking).length
  const alone = boxes.filter(box => box.look === 'run' && !atIt(of, of.on.get(box.n) ?? []).working.length).length
  const work = agents.filter(agent => AT_WORK.has(agent.status)).length - asks + alone
  return [work && `${work} at work`, asks && `${asks} ${asks === 1 ? 'waits' : 'wait'} for you`].filter(
    said => typeof said === 'string',
  )
}

/** "1 of 6 done, 3 at work", from the boxes under it. */
function summary(of: Reading, boxes: StepData[]): string {
  const { list, steps, state, runs } = of
  if (list.look === 'proposed') return 'Waits for your yes'
  const [done, all] = [doneOf(steps), standing(steps).length]
  if (isOver(of, boxes)) {
    const [from, to] = [Date.parse(runs[0]?.started_at ?? ''), lastEnd(state, runs)]
    return `All ${all} done${list.look !== 'working' && to && from ? `, in ${took(to - from)}` : ''}`
  }
  const now = busy(of, boxes)
  if (!all) return ['Every step left out', ...now].join(', ')
  return !done && !now.length
    ? `${plural(all, 'step')}, none ${boxes.some(box => box.look === 'begun') ? 'done' : 'started'}`
    : [`${done} of ${all} done`, ...now].join(', ')
}

/** Of a map of no steps: how much was tried. */
function tries({ list, state, ways, crews }: Reading): string {
  if (list.runIds.includes(waitingPlan(state.runs)?.id ?? '')) return 'Waits for your yes'
  return `${plural(ways.size, 'way')} in ${plural(crews.filter(crew => crew.round !== null).length, 'round')}`
}

const plainWords = (words: string) => words.trim().replace(/\s+/g, ' ').replace(/\.+$/, '').toLowerCase()

/** The steps sent beside a plan by their places on its card, `after` too: a step put between others has the next number, and
 *  the others keep theirs (seen live: 1, 2, 5, 3, 4). None where they are not as many, a number is missing, there twice or
 *  waited for and none of theirs, or one has the words of another place: nothing is guessed. (Once approved, the server
 *  goes by the same: `_by_place`, app/agent/plan_list.py.) */
function byPlace(card: PlanStep[], sent: PlanRow[]): PlanRow[] {
  const now = new Map(sent.map(({ id }, i) => [id, i + 1]))
  const words = card.map(one => plainWords(one.words))
  const elsewhere = sent.some(({ step }, i) => plainWords(step) !== words[i] && words.includes(plainWords(step)))
  const known = sent.every(({ id, after = [] }) => id !== undefined && after.every(on => now.has(on)))
  if (sent.length !== card.length || now.size !== card.length || !known || elsewhere) return []
  return card.map(({ title }, i) => {
    const { after, who } = sent[i]
    return { id: i + 1, step: title, status: 'pending', after: after?.map(on => now.get(on)!), who }
  })
}

/** The steps of the plan that waits on its card, as the Orchestrator sent them with it (`PLAN_MAP`, app/told): the
 *  card's words, and of each what it waits for and who is meant for it. None where it sent none that are the card's
 *  (`byPlace`). */
function proposed(state: ConvState): StepList[] {
  const run = waitingPlan(state.runs)
  const plan = run?.plan
  if (!run || !plan) return []
  const lead = state.agents.find(one => one.run_id === (plan.of ?? run.id) && one.depth === 0)
  const calls = state.toolCalls.filter(
    one => one.agent_id === lead?.id && showsSteps(one) && one.status === 'succeeded',
  )
  const sent = shownBy(calls.sort((a, b) => a.seq - b.seq).at(-1))?.steps ?? []
  const steps = byPlace(planSteps(planParts(plan.text).plain) ?? [], sent)
  if (!steps.length) return []
  const runIds = answersOf(state, run).map(one => one.id)
  return [{ steps, points: [], look: 'proposed', turns: false, runIds, calls: [] }]
}

/** Every list there is a map of: the requests' own, and that of the plan that waits, where its request has none. */
function mapped(state: ConvState): StepList[] {
  const own = [...stepLists(state).lists.values()]
  return [...own, ...proposed(state).filter(list => !own.some(one => one.runIds[0] === list.runIds[0]))]
}

/** Whether a list is drawn: a plan's, approved or waiting, or one of three steps and more. One nobody
 *  numbered - a chat's of before 0.2.4, a CLI's own plan - is none: no agent can say which step of it is its own. */
export function drawn(state: ConvState, { steps, runIds, look }: StepList): boolean {
  const at = state.runs.findIndex(run => run.id === runIds[0])
  if (at < 0 || !numbered(steps).length) return false
  return look === 'proposed' || steps.length >= LEAST || state.runs[at - 1]?.plan?.status === 'approved'
}

/** The graph with each request's list of steps as its map; the rest of it as it was. */
export function withPlanMaps(state: ConvState, graph: Graph): Graph {
  const lists = mapped(state).filter(list => drawn(state, list))
  return [...lists, ...unlisted(state, lists)].reduce((all, list) => withMap(all, reading(state, list)), graph)
}

/** The requests with ways that were tried and no list that is drawn: each a map of no steps. */
function unlisted(state: ConvState, lists: StepList[]): StepList[] {
  const tried = new Set(state.agents.filter(one => one.try_round).map(one => one.run_id))
  const answers = state.runs.filter(run => tried.has(run.id)).map(run => answersOf(state, run))
  const requests = new Map(answers.map(all => [all[0].id, all.map(one => one.id)]))
  for (const { runIds } of lists) requests.delete(runIds[0])
  return [...requests.values()].map(runIds => ({
    steps: [],
    points: [],
    look: 'working',
    turns: false,
    runIds,
    calls: [],
  }))
}

/** The boxes under the Orchestrator's. */
interface Places {
  steps: GraphNode[]
  crews: GraphNode[]
}

function withMap(graph: Graph, of: Reading): Graph {
  const head = of.list.runIds[0]
  const own = graph.nodes.filter(node => node.runId === head)
  const lead = own.findLast(node => of.leads.some(one => node.id === `agent:${one.id}`))
  if (!lead) return graph
  const waits = drawnWaits(inOrder(of))
  const cards = own.filter(node => node.kind === 'shared')
  const madeBy = (ids: string[]) =>
    cards.filter(card => graph.edges.some(edge => edge.target === card.id && ids.includes(edge.source)))
  const rows = rowsOf(of.steps, waits)
  const placed = crewNodes(of, head, rows)
  const steps = stepNodes(of, head, rows, placed).map(node => ({
    ...node,
    data: { ...(node.data as StepData), shared: madeBy(node.holds ?? []).map(card => card.data as SharedData) },
  }))
  const boxes = steps.map(step => step.data as StepData)
  const { points } = of.list
  const measured = [...of.ways.values()].some(way => stood(way.tried, 'now').length)
  const undone = [...of.on.values()].some(agents => !!takenBack(of, agents))
  const data: GoalData = { points, over: isOver(of, boxes), undone, measured, found: foundFor(of.state, of.runs) }
  const goal: GraphNode[] = points.length ? [{ id: `goal:${head}`, kind: 'goal', runId: head, refId: head, data }] : []
  const inCrew = boxInCrew(of, placed)
  const loose = nested(
    of,
    of.loose.filter(agent => !inCrew.has(`agent:${agent.id}`)),
  )
  const framed = placed.map((node, i) => {
    const hidden = steps.filter(
      ({ data }) => isOnlyWays(of, of.crews[i]) && of.crews[i].steps.includes((data as StepData).n),
    )
    return {
      ...node,
      holds: [...node.holds!, ...hidden.map(({ id }) => id)],
      data: { ...(node.data as CrewData), hidden },
    }
  })
  const lines = stepLines(of, lead.id, waits, { steps, crews: framed }, goal[0]?.id)
  const crews = framed.map(node => ({
    ...node,
    data: { ...node.data, joins: lines.some(one => one.source === node.id) },
  }))
  const shown = steps.filter(step => !crews.some(({ data }) => data.hidden.includes(step)))
  const beside = [
    ...loose.flatMap(({ agent }) => own.find(node => node.id === `agent:${agent.id}`) ?? []),
    ...own.filter(node => node.kind === 'discussion'),
  ]
  const first = own.filter(node => ['request', 'files', 'attachment'].includes(node.kind))
  // (The ways before their steps: what holds an agent is looked for in this order.)
  const held = [leadNode(of, lead, boxes), ...beside, ...crews, ...shown]
  const placeOf = (id: string) =>
    [...crews, ...shown, ...beside, held[0]].find(node => node.id === id || node.holds?.includes(id))?.id
  // What an agent of no step made stands by its box - of a way, in its window alone.
  const free = crews.filter(({ data }, i) => data.round === null && of.crews[i].steps.includes(0))
  const kept = [...beside.map(node => [node.id]), ...free.map(node => node.holds)].flatMap(madeBy)
  const nodes = [...first, ...held, ...goal, ...kept]
  const gone = new Set(own.map(node => node.id))
  return {
    nodes: [...graph.nodes.filter(node => node.runId !== head), ...nodes],
    edges: [
      ...graph.edges.filter(edge => !gone.has(edge.source) && !gone.has(edge.target)),
      ...first.filter(node => node.kind === 'request').map(node => line(node.id, lead.id, { active: leadWorks(of) })),
      ...beside.map(node => besideLine(loose, beside, lead, node)),
      ...lines,
      // (Of those side by side, to and from the box of each: `ends`.)
      ...backLines(of, id => inCrew.get(id) ?? placeOf(id)).map(edge => ({
        ...edge,
        source: placeOf(edge.source)!,
        target: placeOf(edge.target)!,
        ends: [edge.source, edge.target].some(id => inCrew.has(id)) ? ([edge.source, edge.target] as const) : undefined,
      })),
      ...graph.edges
        .filter(edge => edge.shared && kept.some(card => card.id === edge.target))
        .map(edge => ({ ...edge, source: placeOf(edge.source)! })),
    ],
  }
}

const leadWorks = (of: Reading) => of.runs.at(-1)?.status === 'running'

const line = (source: string, target: string, more: Partial<GraphEdge> = {}): GraphEdge => ({
  id: `${source}>${target}`,
  source,
  target,
  active: false,
  ...more,
})

/** To one of no step: from the one that opened it, else from the Orchestrator. */
function besideLine(loose: Nested[], beside: GraphNode[], lead: GraphNode, node: GraphNode): GraphEdge {
  if (node.kind === 'discussion') return line(lead.id, node.id, { talk: true })
  const { agent, over } = loose.find(one => one.agent.id === node.refId)!
  const opener = beside.find(one => one.refId === over.at(-1)?.id) ?? lead
  return line(opener.id, node.id, { spawn: true, active: AT_WORK.has(agent.status) })
}

/** The Orchestrator, one box for all its answers: how far the list is. */
function leadNode(of: Reading, lead: GraphNode, boxes: StepData[]): GraphNode {
  const { list, state, runs } = of
  const run = runs.at(-1)!
  const data = lead.data as AgentData
  const left = data.finished ? workedOn(endedOf(run), atWorkIn(state, list.runIds)) : null
  return {
    ...lead,
    holds: of.leads.map(agent => `agent:${agent.id}`),
    data: { ...data, left, job: boxes.length ? summary(of, boxes) : tries(of) },
  }
}

export const stepId = (head: string, n: number) => `step:${head}:${n}`

export function stepDetails(state: ConvState, node: GraphNode) {
  const box = node.data as StepData
  const list = mapped(state).find(one => one.runIds[0] === node.runId)!
  const of = reading(state, list)
  const step = of.steps.find(one => one.n === box.n)!
  const agents = of.on.get(step.n) ?? []
  const rounds = roundsRead(of)
  // (Each with how the project stood before its round, as the frame says it.)
  const ways = waysOf(of, roundsOf(of, agents)).map(way => ({
    ...way,
    before: rounds[of.crews.findIndex(crew => crew.round !== null && crew.ids.includes(way.agent.id))]?.before ?? [],
  }))
  const waits = drawnWaits(of.steps).get(step.n)!
  const history = historyOf(of, step)
  const leadAsked = agents.some(agent => askedLead(of, agent) !== null)
  const questions = state.questions.filter(q => {
    if (q.status !== 'pending') return false
    if (agents.some(agent => agent.id === q.agent_id)) return true
    return leadAsked && list.runIds.includes(q.run_id) && isLeadAsk(state, q)
  })
  return {
    box,
    step,
    orchestrator: byLead(step.who),
    agents,
    ways,
    round: timesBack(history),
    history,
    waits: of.steps.filter(one => waits.includes(one.n)),
    questions,
    findings: state.channelMessages.filter(m => m.kind === 'findings' && agents.some(a => a.id === m.to_agent_id)),
  }
}

export type StepDetails = ReturnType<typeof stepDetails>

const isOrdered = (steps: Step[]) => steps.some(step => step.after !== undefined)

function lastSteps(steps: Step[], waits: Map<number, number[]>): number[] {
  const left = steps.filter(step => step.status !== 'left_out').map(step => step.n)
  return isOrdered(steps) ? left.filter(n => !left.some(one => waits.get(one)!.includes(n))) : left.slice(-1)
}

/** The last of those that stand under a step - 0: under the Orchestrator - and over this row: lines to it leave from there. */
const crewUnder = (of: Reading, crews: GraphNode[], n: number, row = Infinity) =>
  crews.findLast((crew, i) => of.crews[i].steps.includes(n) && (crew.data as CrewData).row < row)?.id

/** Each round of ways, and those opened after one: a row of its own, under what they were opened for and before what waits
 *  for that. */
function crewNodes(of: Reading, head: string, rows: Map<number, number>): GraphNode[] {
  if (!of.crews.length) return []
  const agents = [...of.on.values(), of.loose].flat()
  const goneOn = new Set(agents.map(agent => agent.continues_id))
  const all = nested(
    of,
    agents.filter(agent => !goneOn.has(agent.id)),
  )
  const lowest = new Map(rows)
  const rounds = roundsRead(of)
  return of.crews.map((crew, i) => {
    const row = Math.max(...crew.steps.map(n => lowest.get(n) ?? -1)) + 0.01
    for (const n of crew.steps) lowest.set(n, row)
    const its = crew.ids.flatMap(id => all.filter(({ agent, over }) => (over[0] ?? agent).id === id))
    const read = rounds[i]
    const team = its.map(({ agent, over }) => {
      const way = read && of.ways.get(agent.id)
      const step = isOnlyWays(of, crew) && of.steps.find(({ n }) => of.on.get(n)?.includes(agent))
      const worker = asWorker(of, agent, over.length)
      if (!way) return worker
      const mark = markOf(way, read, step ? step.step : way.origin.job)
      // (Not the one chosen, but not thrown away: its card is there to be decided.)
      const waits = mark.left && way.cards.some(isKept) ? ', waits on its card' : ''
      return { ...worker, way: mark, line: worker.line + waits }
    })
    const running = team.some(one => ['run', 'asks'].includes(one.look))
    const data: CrewData = {
      round: crew.round,
      note: read?.note ?? '',
      whole: read?.whole ?? '',
      team,
      hidden: [],
      row,
      running,
      joins: false,
    }
    const holds = its.flatMap(({ agent }) => lineOf(of, agent)).map(one => `agent:${one.id}`)
    return { id: `crew:${head}:${i}`, kind: 'crew', runId: head, refId: '', holds, data }
  })
}

/** By each agent - also as it was in an earlier answer - that stands in one of `crews`: whose box is its. */
const boxInCrew = (of: Reading, crews: GraphNode[]) =>
  new Map<string, string>(
    crews
      .flatMap(node => (node.data as CrewData).team)
      .flatMap(({ id }) =>
        lineOf(
          of,
          of.state.agents.find(one => one.id === id)!,
        ).map(was => [`agent:${was.id}`, `agent:${id}`] as const),
      ),
  )

/** Whether the plan has a step for each way of a round, and nothing else in it: then the ways are those steps. */
const isOnlyWays = (of: Reading, { round, steps, ids }: Crew) =>
  round !== null &&
  steps.length > 1 &&
  steps.length === ids.length &&
  steps.every(n => roundsOf(of, of.on.get(n) ?? []).flat().length === 1)

/** What is on record of a round. */
interface Round {
  round: number
  /** What was measured of the project as it began, and as it ended. */
  before: Stood[]
  after: Stood[]
  /** The thing measured that its frame and its boxes say. */
  what?: string
  /** One of it was taken - or none was, and it is over. */
  taken: boolean
  none: boolean
  note: string
  whole: string
}

/** How each round of ways stands, by its place among those side by side. */
function roundsRead(of: Reading): (Round | undefined)[] {
  let was: Round | undefined
  return of.crews.map((crew, i) => {
    const read = crew.round === null ? undefined : roundOf(of, crew, i, was)
    was = read ?? was
    return read
  })
}

/** Whether a round is over, and none of it was taken. (With nothing to take in that is not known: a plan's ways only read.) */
function noneTaken(of: Reading, ways: Tried[], { steps }: Crew, i: number): boolean {
  const over =
    of.crews.slice(i + 1).some(crew => crew.round !== null) ||
    TERMINAL.has(of.runs.at(-1)!.status) ||
    steps.every(n => of.steps.find(step => step.n === n)?.status === 'completed')
  return over && ways.some(way => way.cards.length) && !ways.some(way => way.taken || AT_WORK.has(way.agent.status))
}

function roundOf(of: Reading, crew: Crew, i: number, was: Round | undefined): Round {
  const round = crew.round!
  const ways = crew.ids.map(id => of.ways.get(id)!)
  const taken = ways.findLast(way => way.taken)
  const none = noneTaken(of, ways, crew, i)
  const goesOn = was && was.round < round ? was : undefined
  const { before, what } = beforeOf(ways, goesOn)
  const plans = of.runs.find(run => run.id === ways[0].origin.run_id)?.plan_turn && 'plans'
  const says = (all: string[]) => [plans, ...all, none && 'none taken'].filter(Boolean).join(' · ')
  const [note, whole] = [says(told(before.filter(one => one.what === what))), says(told(before))]
  const after = taken ? stood(taken.tried, 'now') : before
  return { round, before, what, after, taken: !!taken, none, note, whole }
}

/** How the project stood before a round, as the server recorded it with its ways - with nothing on record yet, as the last
 *  round left it - and the one thing the round is told by: the first that was measured of a way of it. */
function beforeOf(ways: Tried[], was: Round | undefined): Pick<Round, 'before' | 'what'> {
  const kept = ways.flatMap(way => way.tried?.values ?? [])
  const own = ways.map(way => stood(way.tried, 'before')).find(all => all.length) ?? []
  const before = kept.length ? own : (was?.after ?? [])
  return { before, what: (kept.find(one => one.now) ?? before[0])?.what }
}

const markOf = (way: Tried, round: Round, job?: string | null): WayMark => ({
  what: job || null,
  now: stood(way.tried, 'now'),
  seen: stood(way.tried, 'now').find(one => one.what === round.what),
  holds: holdsOf(way.tried, !!way.taken),
  taken: !!way.taken,
  why: way.taken?.taken?.tried?.why ?? null,
  left: !way.taken && way.agent.status === 'completed' && (round.taken || round.none),
})

function stepNodes(of: Reading, head: string, rows: Map<number, number>, crews: GraphNode[]): GraphNode[] {
  const inCrew = new Set(crews.flatMap(node => node.holds ?? []))
  const done = new Set(of.steps.filter(step => step.status === 'completed').map(step => step.n))
  const said = drawnWaits(of.steps)
  // (Under one done, what that waited for may have been begun anew.)
  const undoneOf = (n: number) => [...reached(said, n, one => done.has(one))].filter(one => !done.has(one))
  return of.steps.map(step => {
    const agents = of.on.get(step.n) ?? []
    const mends = of.back.filter(({ to, active }) => active && agents.some(one => one.id === to))
    const found = mends.reduce((sum, one) => sum + one.found, 0)
    const { look, line, lost = false } = standsAs(of, step, undoneOf(step.n), found)
    const { team, more } = teamOf(
      of,
      agents.filter(agent => !inCrew.has(`agent:${agent.id}`)),
    )
    const below = crews.filter((_, i) => of.crews[i].steps.includes(step.n)).map(node => (node.data as CrewData).team)
    const data: StepData = {
      n: step.n,
      name: step.step,
      look,
      row: rows.get(step.n)!,
      team,
      back: backIn(of, team),
      line,
      said: besideTeam(line, [...team, ...below.flat()]),
      lost,
      more,
      gone: of.gone.get(step.n) ?? [],
      running: look === 'run' || look === 'asks',
      shared: [],
    }
    return {
      id: stepId(head, step.n),
      kind: 'step' as const,
      runId: head,
      refId: namedOn(of, agents)?.id ?? '',
      holds: agents.map(one => `agent:${one.id}`),
      data,
    }
  })
}

function grouped(all: HandOn[], by: (one: HandOn) => string): HandOn[][] {
  const groups = new Map<string, HandOn[]>()
  for (const one of all) groups.set(by(one), [...(groups.get(by(one)) ?? []), one])
  return [...groups.values()]
}

/** What went back from one of a step's agents to another: one for each two. */
function backIn(of: Reading, team: Worker[]): Back[] {
  const its = of.back.filter(({ from, to }) => [from, to].every(id => team.some(one => one.id === id)))
  return grouped(its, ({ from, to }) => `${from}>${to}`).map(all => ({
    from: all[0].from,
    to: all[0].to,
    ...together(of, all),
  }))
}

/** From the Orchestrator to those that wait for nothing, from each step to those that wait for it - whole once it is done -,
 *  and from those nothing waits for to when it is done. What was tried several ways stands between a step and what waits for
 *  it. */
function stepLines(of: Reading, lead: string, waits: Map<number, number[]>, places: Places, goal?: string) {
  const { steps, crews } = places
  const placeOf = (id: string) =>
    crews.find(({ data }) => (data as CrewData).hidden.some(one => one.id === id))?.id ?? id
  const idOf = new Map([[0, lead], ...steps.map(({ id, data }) => [(data as StepData).n, placeOf(id)] as const)])
  const dataOf = new Map(steps.map(({ data }) => [(data as StepData).n, data as StepData]))
  const lookOf = (n: number) => dataOf.get(n)!.look
  const footOf = (n: number, row?: number) => crewUnder(of, crews, n, row) ?? idOf.get(n)!
  const lines = new Map<string, GraphEdge>()
  // (Two that end in one round of ways have one line from it: whole once both are done.)
  const draw = (source: string, target: string, whole: boolean) => {
    if (source === target) return // (between the steps a frame stands for)
    const drawn = line(source, target, { step: whole ? 'done' : 'waits' })
    if (lines.get(drawn.id)?.step !== 'waits') lines.set(drawn.id, drawn)
  }
  for (const [i, { id, data }] of crews.entries())
    for (const n of of.crews[i].steps) draw(footOf(n, (data as CrewData).row), id, true)
  const ordered = isOrdered(of.steps)
  for (const [i, { n }] of of.steps.entries()) {
    const from = waits.get(n)!
    const begun = !['wait', 'out'].includes(lookOf(n))
    // (The ways of a plan that waits wrote it.)
    if (!from.length && (ordered || i === 0))
      draw(of.list.look === 'proposed' ? footOf(0, dataOf.get(n)!.row) : lead, idOf.get(n)!, begun)
    for (const one of from)
      draw(footOf(one, dataOf.get(n)!.row), idOf.get(n)!, lookOf(one) === 'done' && lookOf(n) !== 'out')
  }
  if (goal) for (const n of lastSteps(of.steps, waits)) draw(footOf(n), goal, lookOf(n) === 'done')
  return [...lines.values()]
}

/** From the step whose agents found something - or the box of one of no step - back to the one that mends it: one line for
 *  each two. (Inside a step its own box draws them.) */
function backLines(of: Reading, placeOf: (agentNode: string) => string | undefined): GraphEdge[] {
  const ends = ({ from, to }: HandOn) => [placeOf(`agent:${from}`), placeOf(`agent:${to}`)]
  const drawn = of.back.filter(one => ends(one).every(Boolean) && ends(one)[0] !== ends(one)[1])
  return grouped(drawn, one => ends(one).join('>')).map(all => {
    const [source, target] = ends(all[0]) as [string, string]
    const { found, ...more } = together(of, all)
    // (Of several, the line is the step's.)
    const only = (ids: string[]) => (new Set(ids).size === 1 ? ids[0] : undefined)
    const agents = { from: only(all.map(one => one.from)), to: only(all.map(one => one.to)) }
    return { ...line(source, target, { ...more, agents, findings: found }), id: `findings:${source}>${target}` }
  })
}
