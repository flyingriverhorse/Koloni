import { AT_WORK } from '../agents/agentStatus'
import type { Message, Run } from '../api/types'
import { shortWords, waitingPlan } from '../chat/planText'
import { asksSecret } from '../chat/toolSummary'
import { isBeside, isKept, withoutTrials } from '../changes/copies'
import { type ConvState, TERMINAL } from '../state/applyEvent'
import type { GraphEdge, GraphNode } from './deriveGraph'

/** How a turn stands, by its own record: an outcome nobody has put down yet is "working", as its agents say. */
export type TurnEnded = 'queued' | 'working' | 'done' | 'failed' | 'over budget' | 'stopped' | 'interrupted'

/** The colour each of them is said in: in the turn list, and on a turn's box beside the canvas's turn. */
export const ENDED_COLOR: Record<TurnEnded, string> = {
  queued: 'var(--muted)',
  working: 'var(--accent)',
  done: 'var(--ok)',
  failed: 'var(--del)',
  'over budget': 'var(--del)',
  stopped: 'var(--muted)',
  interrupted: 'var(--warn)',
}

/** One turn of a conversation as the turn list shows it: a message, its answer, those its agents' reports woke, and those
 *  to what you wrote into that work. */
export interface TurnRow {
  runId: string
  /** A trigger started it, and nobody was there to be asked. */
  unattended: boolean
  /** The first line of the message that started it, cut. */
  text: string
  /** The trigger that started it, by the name it had then; null for a turn of the user's. */
  triggerName: string | null
  /** Its work (slice 107): the sub-agents it opened, and the files it changed in the project. */
  agents: number
  files: number
  ended: TurnEnded
  /** Its agents that work on though no answer of it does. */
  atWork: number
  /** The answer to the message itself is at work - not one an agent's report woke. */
  answering: boolean
  /** Something in it waits for the user's decision or answer. */
  waits: boolean
  /** A working copy of it was kept on disk and is not decided yet: the turn is over, and its changes are still yours to take in or discard. */
  kept: boolean
  /** When it was put on record. */
  at: string
}

// Reuse formatters for this batch of renders. The system time zone or locale may change between updates.
let formats: { clock: Intl.DateTimeFormat; day: Intl.DateTimeFormat } | undefined
function localFormats() {
  if (!formats) {
    formats = {
      clock: new Intl.DateTimeFormat(undefined, { hour: '2-digit', minute: '2-digit' }),
      day: new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' }),
    }
    queueMicrotask(() => {
      formats = undefined
    })
  }
  return formats
}

/** The time of day, with the day before it when it was not today. */
export function when(iso: string, now = new Date()): string {
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return ''
  const { clock, day } = localFormats()
  const time = clock.format(at)
  return at.toDateString() === now.toDateString() ? time : `${day.format(at)} ${time}`
}

/** How much of the message a row shows. */
export const TEXT_CHARS = 60

export const ENDED: Record<Run['status'], TurnEnded> = {
  queued: 'queued',
  running: 'working',
  waiting_approval: 'working',
  completed: 'done',
  failed: 'failed',
  cancelled: 'stopped',
  interrupted: 'interrupted',
}

function waitsIn(state: ConvState, run: Run): boolean {
  const here = <T extends { run_id: string }>(records: T[]) => records.filter(r => r.run_id === run.id)
  return Boolean(
    run.status === 'waiting_approval' ||
    (run.plan && waitingPlan(state.runs) === run) ||
    here(state.commands).some(c => c.status === 'proposed') ||
    here(state.questions).some(q => q.status === 'pending') ||
    here(state.toolCalls).some(asksSecret),
  )
}

const heads = new WeakMap<Run[], Map<string, string>>()

/** By answer, the one to your message that led to it, by whose agent's report woke it or whose work your message went into
 *  (`woken_by`, always an earlier answer) - as far back as the page has it. Worked out once for each list of runs: every answer of a chat asks. */
export function headsOf(runs: Run[]): Map<string, string> {
  let known = heads.get(runs)
  if (!known) {
    heads.set(runs, (known = new Map()))
    for (const run of runs) known.set(run.id, known.get(run.woken_by ?? '') ?? run.id)
  }
  return known
}

/** The answers of one request, oldest first: the one to your message, those its agents' reports woke, and those to what
 *  you wrote into that work. */
export function answersOf(state: Pick<ConvState, 'runs'>, run: Run): Run[] {
  const known = headsOf(state.runs)
  return state.runs.filter(one => known.get(one.id) === known.get(run.id))
}

/** The turn a run is listed and drawn as: a request's answers are one turn, its first's (0.2.3). */
export function turnOf(state: Pick<ConvState, 'runs'>, runId: string): string {
  const run = state.runs.find(one => one.id === runId)
  return run ? turnOfRun(state, run) : runId
}

/** Use the run already in hand when iterating over a whole conversation. */
export function turnOfRun(state: Pick<ConvState, 'runs'>, run: Run): string {
  return headsOf(state.runs).get(run.id)!
}

/** What these runs did that is work, not only words: the sub-agents opened, and the files changed in the project. */
export function workOf(
  state: Pick<ConvState, 'agents' | 'fileChanges'>,
  runIds: string[],
): { agents: number; files: number } {
  const changed = withoutTrials(state.fileChanges).filter(
    f => runIds.includes(f.run_id) && !isBeside(f) && (f.status === 'applied' || f.status === 'merged'),
  )
  return {
    agents: state.agents.filter(a => runIds.includes(a.run_id) && a.depth > 0 && a.started_at).length,
    files: new Set(changed.map(f => f.path)).size,
  }
}

/** The agents these runs' answers opened that are at work now. */
export const atWorkIn = (state: Pick<ConvState, 'agents'>, runIds: string[]): number =>
  state.agents.filter(a => runIds.includes(a.run_id) && a.depth > 0 && AT_WORK.has(a.status)).length

/** Whether these answers are over and no agent of them is at work: what they took and spent can be added up. */
export const overIn = (state: Pick<ConvState, 'agents'>, runs: Run[]): boolean =>
  runs.every(run => TERMINAL.has(run.status)) &&
  atWorkIn(
    state,
    runs.map(run => run.id),
  ) === 0

/** "answered · 2 agents at work", "stopped · 1 agent at work": an answer that is over while agents of it work on; null: none does. */
export const workedOn = (ended: TurnEnded, atWork: number): string | null =>
  atWork > 0 && ended !== 'working' && ended !== 'queued'
    ? `${ended === 'done' ? 'answered' : ended} · ${atWork} agent${atWork === 1 ? '' : 's'} at work`
    : null

/** "2 agents · 3 files" ("3 files changed"), or "" for a message with no work. */
export function workText({ agents, files }: { agents: number; files: number }, changed = false): string {
  const count = (n: number, one: string) => (n > 0 ? `${n} ${one}${n === 1 ? '' : 's'}` : null)
  return [count(agents, 'agent'), files > 0 && `${count(files, 'file')}${changed ? ' changed' : ''}`]
    .filter(Boolean)
    .join(' · ')
}

export const endedOf = (run: Run): TurnEnded =>
  run.status === 'failed' && (run.error ?? '').startsWith('budget:') ? 'over budget' : ENDED[run.status]

/** How a turn stands by its runs: at work while one is; else as its newest answer ended. */
function standing(runs: Run[]): TurnEnded {
  const each = runs.map(endedOf)
  if (each.includes('working') || (each.includes('queued') && each.some(e => e !== 'queued'))) return 'working'
  return each[each.length - 1]
}

/** The first user or trigger message starts a run. Later messages can arrive while it works. */
export function requestsByRun(messages: Message[]) {
  const requests = new Map<string, Message>()
  for (const m of messages) {
    if ((m.role === 'user' || m.role === 'trigger') && !requests.has(m.run_id)) requests.set(m.run_id, m)
  }
  return requests
}

/** The turns of a conversation, oldest first. A message taken out of the queue never became one. */
export function turnRows(state: ConvState): TurnRow[] {
  const requests = requestsByRun(state.messages)
  const turns = new Map<string, Run[]>()
  for (const run of state.runs) {
    const turn = turnOfRun(state, run)
    const same = turns.get(turn)
    if (same) same.push(run)
    else turns.set(turn, [run])
  }
  return state.runs
    .filter(run => !(run.status === 'cancelled' && !run.started_at) && turns.has(run.id))
    .map(run => {
      const runs = turns.get(run.id)!
      const ids = runs.map(one => one.id)
      const ended = standing(runs)
      const asked = requests.get(run.id)
      const line =
        shortWords(asked?.content ?? '')
          .split('\n')
          .map(part => part.trim())
          .find(Boolean) ?? ''
      return {
        runId: run.id,
        unattended: run.unattended,
        text: line.length > TEXT_CHARS ? `${line.slice(0, TEXT_CHARS)}…` : line,
        triggerName: run.unattended ? run.trigger_name : null,
        ...workOf(state, ids),
        ended,
        atWork: atWorkIn(state, ids),
        answering: ended === 'working' && !runs[runs.length - 1].woken,
        waits: runs.some(one => waitsIn(state, one)),
        kept: state.merges.some(m => ids.includes(m.run_id) && isKept(m)),
        // (the message's own time, as the chat says it: one clock for both)
        at: asked?.created_at ?? run.created_at,
      }
    })
}

/**
 * The turn of the chat's last Best way, where it was open at `at`: something of it was at work then - a way, or an answer
 * that chooses or opens the next round. Null: none was.
 * shortcut: what is written between the last way's end and the answer that chooses counts as after it - a moment, or
 * longer where that answer is held back (a plan that waits, Stop everything); have the server say that a round is open
 * if that is seen.
 */
export function openWays(state: Pick<ConvState, 'agents' | 'runs'>, at: string): string | null {
  const run = state.runs.find(one => one.id === state.agents.findLast(agent => agent.try_round)?.run_id)
  if (!run) return null
  const runs = answersOf(state, run)
  const ids = new Set(runs.map(one => one.id))
  const ends = [...runs, ...state.agents.filter(agent => ids.has(agent.run_id))].map(one =>
    Date.parse(one.ended_at ?? ''),
  )
  const open = !overIn(state, runs) || ends.some(end => end > Date.parse(at))
  return open ? turnOfRun(state, run) : null
}

/** The turns the canvas chooses from by itself: a message written while a Best way was open does not take the canvas from
 *  it, also once it is over - the user reads there what came out -, till the next message; over, it does give way to one
 *  written meanwhile that is at work or waits for the user. */
export function rowsInFront(state: ConvState, rows: TurnRow[]): TurnRow[] {
  const last = rows.findLast(row => !row.unattended)
  const ways = last && openWays(state, last.at)
  if (!ways) return rows
  const after = rows.findIndex(row => row.runId === ways) + 1
  const over = overIn(
    state,
    state.runs.filter(run => turnOfRun(state, run) === ways),
  )
  const goesOn = rows.slice(after).some(row => !row.unattended && (row.waits || row.answering || row.atWork > 0))
  return over && goesOn ? rows : rows.slice(0, after)
}

/**
 * What the canvas has in front while nothing is picked (slice 107): the newest message of the
 * user's that waits for them (a plan to approve too), else the newest being answered (an answer a
 * report wakes takes nothing from the one looked at), else the newest whose work opened sub-agents or
 * changed files. Null: none has - the newest is drawn.
 */
export function frontTurn(rows: TurnRow[]): string | null {
  const own = rows.filter(row => !row.unattended)
  return (
    (
      own.findLast(row => row.waits) ??
      own.findLast(row => row.answering) ??
      own.findLast(row => row.agents > 0 || row.files > 0)
    )?.runId ?? null
  )
}

/**
 * The turn the canvas draws: the one the user picked, while it is a turn of this
 * conversation; otherwise the newest turn the user started - a message still in the queue
 * is not drawn in place of the turn at work. A turn a trigger started is never drawn by
 * itself, unless the conversation has no other.
 */
export function currentTurn(rows: TurnRow[], picked: string | null): string | null {
  if (picked && rows.some(row => row.runId === picked)) return picked
  const own = rows.filter(row => !row.unattended)
  const newest = own.findLast(row => row.ended !== 'queued') ?? own[own.length - 1] ?? rows[rows.length - 1]
  return newest?.runId ?? null
}

/**
 * Whether this news of a turn means a turn of the user's has just started: then the canvas
 * goes to it, whatever was picked - not to an answer an agent's report woke. `before` is the turn
 * as it was known, if it was.
 */
export function startsNewTurn(before: Run | undefined, after: Run): boolean {
  const atWork = (run: Run) => run.status === 'running' || run.status === 'waiting_approval'
  return !after.unattended && !after.woken && atWork(after) && (before === undefined || before.status === 'queued')
}

interface Graph {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

/** One turn's part of a conversation's graph: its nodes, and the lines between them. */
export function oneTurn(graph: Graph, runId: string | null): Graph {
  if (!runId) return { nodes: [], edges: [] }
  const nodes = graph.nodes.filter(n => n.runId === runId)
  const own = new Set(nodes.map(n => n.id))
  return { nodes, edges: graph.edges.filter(e => own.has(e.source) && own.has(e.target)) }
}
