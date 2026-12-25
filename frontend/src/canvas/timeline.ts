import { AGENT_STATUS, AT_WORK, titleOf } from '../agents/agentStatus'
import { homeOf, isOwnSubAgent, ownSubAgentTask, subAgentIds } from '../agents/ownWork'
import type { Agent, Merge, Run, ToolCall } from '../api/types'
import { isKept } from '../changes/copies'
import { SAW, TOOL_STATUS } from '../chat/ToolRow'
import { partTokens, turnTokens } from '../shell/tokens'
import type { ConvState } from '../state/applyEvent'
import { answersOf, workOf } from './turns'

/** A stretch of the turn, in ms since the epoch. */
export interface Span {
  from: number
  to: number
}

/** Something an agent waited for: whose word ("you", another agent's name; null: nobody on record) and on what. A time not on record is null. */
export interface Wait {
  from: number | null
  to: number | null
  who: string | null
  what: string
  /** It still waits: it runs to now. */
  open: boolean
  /** Of one that still waits for you: its row's key on Ready for you (`waitingOf`), where it is answered. */
  key?: string
}

export interface Mark {
  at: number
  what: string
}

/** One row of the timeline: an agent of KOLONİ's, or one of a CLI's own sub-agents (`cli`). */
export interface Lane {
  id: string
  /** Whose window a click opens: a CLI's own sub-agent shows in its agent's. */
  agentId: string
  name: string
  depth: number
  cli: boolean
  /** The lane that opened it, and when (the line between them is drawn there). */
  parent: string | null
  opened: number | null
  /** Its bar: started to ended; while at work, to now. Null where not on record (never started; ended with no time). */
  from: number | null
  to: number | null
  atWork: boolean
  status: [label: string, color: string]
  calls: (Span & { name: string; status: ToolCall['status'] })[]
  waits: Wait[]
  marks: Mark[]
}

export interface Timeline extends Span {
  /** The turn's own length: started to its last end (`lastEnd`), or to now while at work; null where not known. */
  length: number | null
  /** Something in it is at work: what is drawn grows with the time. */
  atWork: boolean
  /** The sub-agents that ran, as the details under the answer count them. */
  agents: number
  tokens: Pick<Run, 'input_tokens' | 'output_tokens'>
  /** Its tokens where a part of them is not known (`partTokens`); null: all of them are, or none. */
  partOfTokens: string | null
  lanes: Lane[]
  /** What happened to the turn itself, not to one agent: its budget ran out. */
  marks: Mark[]
}

const time = (iso: string | null | undefined) => (iso ? Date.parse(iso) : null)
const RUN_AT_WORK: ReadonlySet<Run['status']> = new Set(['queued', 'running', 'waiting_approval'])
/** What ended within this of beginning did not wait: no wait is drawn for it (a change approved at once, a sub-agent started at once). */
const NO_WAIT_MS = 1000

/** Where a time lies on the turn's line, as a share in percent (0 to 100). */
export function place(at: number, line: Span): number {
  const length = line.to - line.from
  return length > 0 ? Math.min(100, Math.max(0, ((at - line.from) / length) * 100)) : 0
}

/** How long something took, as it is read: "12s", "3m 05s", "1h 02m"; not known, a dash. */
export function took(ms: number | null): string {
  if (ms === null || ms < 0) return '–'
  if (ms < 1000) return ms > 0 ? '<1s' : '0s'
  const s = Math.round(ms / 1000)
  const two = (n: number) => String(n).padStart(2, '0')
  if (s < 60) return `${s}s`
  if (s < 3600) return `${Math.floor(s / 60)}m ${two(s % 60)}s`
  return `${Math.floor(s / 3600)}h ${two(Math.floor(s / 60) % 60)}m`
}

const lengthOf = (from: number | null, to: number | null) => (from !== null && to !== null ? to - from : null)

/** When the last of a request's answers and of their agents ended; null where one of them has no end on record. */
export function lastEnd(state: ConvState, runs: Run[]): number | null {
  const agents = state.agents.filter(a => a.started_at && runs.some(run => run.id === a.run_id))
  const ends = [...runs, ...agents].map(one => time(one.ended_at))
  return ends.includes(null) ? null : Math.max(...(ends as number[]))
}

/**
 * One turn as time - a request, with the answers its agents' reports woke: its agents as lanes
 * (each sub-agent under the one that opened it), their bars, the calls in them, what they waited
 * for and what happened to them; and the turn's totals. All of it from the records the conversation already has; `now` ends what is at work.
 */
export function timeline(state: ConvState, runId: string, now: number): Timeline | null {
  const run = state.runs.find(r => r.id === runId)
  if (!run) return null
  const runs = answersOf(state, run)
  const ids = new Set(runs.map(r => r.id))
  const here = <T extends { run_id: string }>(records: T[]) => records.filter(r => ids.has(r.run_id))
  const agents = here(state.agents)
  const calls = here(state.toolCalls)
  const subs = subAgentIds(calls)
  const callOf = new Map(calls.map(c => [c.id, c]))
  // A record made by a call inside a CLI's own sub-agent is that sub-agent's.
  const laneOf = (agentId: string, callId: string | null) =>
    homeOf(callId ? callOf.get(callId) : undefined, subs) ?? agentId
  // An end on record; else now, for what still waits or works; else not known.
  const until = (end: string | null, open: boolean) => time(end) ?? (open ? now : null)

  const turn: Turn = { state, runs, now, agents, calls, subs, callOf, here, laneOf, until }
  const lanes = lanesOf(turn)

  const lane = new Map(lanes.map(l => [l.id, l]))
  const wait = waitInto(lane, now)
  askedWaits(turn, wait)
  leaveWaits(turn, wait)
  startWaits(turn, lane, wait)
  const turnMarks = marksOf(turn, lane)

  const byId = new Map(agents.map(a => [a.id, a]))
  for (const l of lanes) settle(l, agents, byId)
  turnMarks.sort((a, b) => a.at - b.at)

  const started = time(run.started_at)
  // (An agent may work on after its answer ended.)
  const atWork = runs.some(r => RUN_AT_WORK.has(r.status)) || lanes.some(l => l.atWork)
  const times = [
    started,
    ...runs.map(r => time(r.ended_at)),
    atWork ? now : null,
    ...lanes.flatMap(l => [l.from, l.to, l.opened, ...l.waits.flatMap(w => [w.from, w.to]), ...l.marks.map(m => m.at)]),
    ...turnMarks.map(m => m.at),
  ].filter((t): t is number => t !== null)
  const from = Math.min(...times)
  return {
    from: Number.isFinite(from) ? from : (time(run.created_at) ?? now),
    to: times.length > 0 ? Math.max(...times) : (time(run.created_at) ?? now),
    length: lengthOf(started, atWork ? now : lastEnd(state, runs)),
    atWork: atWork || lanes.some(l => l.waits.some(w => w.open && w.to !== null)),
    agents: workOf(state, [...ids]).agents,
    tokens: turnTokens(state, run, runs),
    partOfTokens: partTokens(state, run, runs),
    lanes,
    marks: turnMarks,
  }
}

/** A turn's records as its timeline reads them (`timeline`'s own, handed to its parts). */
interface Turn {
  state: ConvState
  /** The answers of the request, oldest first. */
  runs: Run[]
  now: number
  agents: Agent[]
  calls: ToolCall[]
  subs: ReturnType<typeof subAgentIds>
  callOf: Map<string, ToolCall>
  here: <T extends { run_id: string }>(records: T[]) => T[]
  laneOf: (agentId: string, callId: string | null) => string
  until: (end: string | null, open: boolean) => number | null
}

/** The turn's lanes: each agent with no opener in the turn, and under it all it opened. */
function lanesOf(turn: Turn): Lane[] {
  const { agents } = turn
  const lanes: Lane[] = []
  const known = new Set(agents.map(a => a.id))
  for (const a of agents.filter(a => !a.parent_agent_id || !known.has(a.parent_agent_id)))
    addAgent(turn, lanes, a, null)
  return lanes
}

function addLane(turn: Turn, lanes: Lane[], lane: Omit<Lane, 'calls' | 'waits' | 'marks'>) {
  const { agents, calls, subs, until } = turn
  // A call left running by an agent that is over is not drawn growing.
  const working = AT_WORK.has(agents.find(a => a.id === lane.agentId)!.status)
  const own = calls.filter(
    c => !isOwnSubAgent(c) && c.agent_id === lane.agentId && homeOf(c, subs) === (lane.cli ? lane.id : null),
  )
  lanes.push({
    ...lane,
    calls: own.flatMap(c => {
      const [from, to] = [time(c.started_at), until(c.ended_at, working && c.status === 'running')]
      // (The call that opened an agent in the background ends with it: that time is the agent's own lane's.)
      return from !== null && to !== null
        ? [{ from, to: Math.min(to, lane.to ?? to), name: c.name, status: c.status }]
        : []
    }),
    waits: [],
    marks: [],
  })
  // The CLI's own sub-agents opened here, then the agents this one opened, each under it.
  for (const sub of calls.filter(
    c => subs.has(c.id) && c.agent_id === lane.agentId && homeOf(c, subs) === (lane.cli ? lane.id : null),
  )) {
    const at = working && (sub.status === 'running' || sub.status === 'pending')
    addLane(turn, lanes, {
      id: sub.id,
      agentId: sub.agent_id,
      name: ownSubAgentTask(sub) || 'sub-agent',
      depth: lane.depth + 1,
      cli: true,
      parent: lane.id,
      opened: time(sub.started_at),
      from: time(sub.started_at),
      to: until(sub.ended_at, at),
      atWork: at,
      status: TOOL_STATUS[sub.status],
    })
  }
  if (lane.cli) return
  for (const kid of agents.filter(a => a.parent_agent_id === lane.id)) addAgent(turn, lanes, kid, lane)
}

function addAgent(turn: Turn, lanes: Lane[], a: Agent, parent: Pick<Lane, 'id' | 'depth'> | null) {
  const at = AT_WORK.has(a.status)
  addLane(turn, lanes, {
    id: a.id,
    agentId: a.id,
    name: titleOf(a.name || a.role_name),
    depth: parent ? parent.depth + 1 : 0,
    cli: false,
    parent: parent?.id ?? null,
    opened: parent ? time(a.created_at) : null,
    from: time(a.started_at),
    to: a.started_at ? turn.until(a.ended_at, at) : null,
    atWork: at,
    status: AGENT_STATUS[a.status],
  })
}

const you = 'you'
type AddWait = (
  laneId: string,
  begun: string | null | undefined,
  end: string | null,
  open: boolean,
  who: string | null,
  what: string,
  asked?: boolean,
  key?: string,
) => void

/** One that ended within NO_WAIT_MS never was; nor one with no end that is not open and was never asked. */
const neverWas = (from: number, to: number | null, open: boolean, asked: boolean) =>
  (to !== null && to - from < NO_WAIT_MS) || (to === null && !open && !asked)

/**
 * A wait from `begun` to `end`; while `open`, to now. One that ended within NO_WAIT_MS never was.
 * One `asked` (a record that always asks you) and left with no end is said with no length; any
 * other with no end was never asked: your settings let it through.
 */
// `key`: the record's, as Ready for you keys its row - one that still waits for you leads there.
function waitInto(lane: Map<string, Lane>, now: number): AddWait {
  return (laneId, begun, end, open, who, what, asked = false, key) => {
    const [from, to] = [time(begun), time(end)]
    if (from === null || neverWas(from, to, open, asked)) return
    const still = to === null && open
    lane.get(laneId)?.waits.push({
      from,
      to: to ?? (open ? now : null),
      who,
      what,
      open: still,
      ...(still && who === you && key ? { key } : {}),
    })
  }
}

/** What an agent asked you, changed and ran: its questions, its changes, its commands. */
function askedWaits({ state, here, laneOf, callOf }: Turn, wait: AddWait) {
  for (const q of here(state.questions))
    wait(
      laneOf(q.agent_id, q.tool_call_id),
      q.created_at,
      q.answered_at,
      q.status === 'pending',
      you,
      'question',
      true,
      q.id,
    )
  // A change the CLI made was not asked about; one made in a working copy is asked about through its merge.
  const copied = new Set(here(state.merges).map(m => m.agent_id))
  for (const f of here(state.fileChanges).filter(f => f.origin === 'koloni' && !copied.has(f.agent_id)))
    wait(
      laneOf(f.agent_id, f.tool_call_id),
      f.created_at,
      f.decided_at,
      f.status === 'proposed',
      you,
      f.path,
      false,
      f.id,
    )
  // B-316: at Full auto a command runs on no card, and what it waited for was its start - its working copy made, a place.
  // shortcut: a command has no decision time; its start stands for it, and one is taken as asked where it waits now, or its
  // card had a reason (`danger`, its call's `why_asked`) - upgrade if commands get a decided_at.
  // shortcut: a search's card (its `danger` said only while it waits) is read, once decided, as no card; a command run at
  // Auto-edit (gone in 0.2.1) and decided on its card is read so too - record the level on the command if that misleads.
  for (const c of here(state.commands).filter(c => c.origin !== 'cli')) {
    const asked = c.status === 'proposed' || !!c.danger || !!callOf.get(c.tool_call_id)?.why_asked
    wait(
      laneOf(c.agent_id, c.tool_call_id),
      c.created_at,
      c.started_at,
      c.status === 'proposed',
      asked ? you : null,
      c.command,
      false,
      c.id,
    )
  }
}

/** Whose word a card waits, or waited, for: the Orchestrator's where it decided it, or may yet - the card left for its
 * take_in, the request at work (`going`) -; nobody's on record for one taken back as its agent went on; else yours. */
function decides(merge: Merge, going: boolean): string | null {
  const { taken } = merge
  if (taken?.by === 'orchestrator' || (taken?.waits && isKept(merge) && going)) return 'the Orchestrator'
  return taken?.waits && merge.status === 'discarded' && !merge.files.length ? null : you
}

/** What waited for your leave, or the Orchestrator's: changes to take in, the web, a call outside the folder or to a
 * secret file. 0.2.0: a finished agent's work is kept on its card at once, undecided. */
function leaveWaits({ state, runs, agents, calls, here, laneOf }: Turn, wait: AddWait) {
  const going = runs.some(r => RUN_AT_WORK.has(r.status)) || agents.some(a => AT_WORK.has(a.status))
  for (const m of here(state.merges)) {
    // (A kept card's decided_at is when it was kept; it is taken in or discarded later.)
    const kept = isKept(m)
    wait(
      m.agent_id,
      m.created_at,
      kept ? null : m.decided_at,
      kept || m.status === 'pending',
      decides(m, going),
      'changes to take in',
      true,
      m.id,
    )
  }
  for (const w of here(state.webRequests))
    wait(
      laneOf(w.agent_id, w.tool_call_id),
      w.created_at,
      w.decided_at,
      w.status === 'proposed',
      you,
      'web request',
      true,
      w.id,
    )
  // (A command's why_asked - run_command's, run_skill_script's - is its card's reason: its wait is its command's, above.
  // A judged file step's - "KOLONİ saw: …", 0.2.1's k-yol-kartsiz - is no card: nothing waited for you.)
  const commanded = new Set(state.commands.map(c => c.tool_call_id))
  const carded = (c: ToolCall) => !!c.why_asked && !c.why_asked.startsWith(SAW) && !commanded.has(c.id)
  for (const c of calls.filter(c => c.outside_folder || carded(c))) {
    // shortcut: an approval to reach outside the folder has no record of its own; it is taken to start with the call's message, which may be a little earlier - upgrade if the call gets an asked_at.
    const asked = state.messages.find(m => m.id === c.message_id)
    wait(
      laneOf(c.agent_id, c.id),
      asked?.created_at,
      c.started_at,
      c.status === 'pending',
      you,
      c.outside_folder ?? 'a secret file',
      true,
      c.id,
    )
  }
}

/** What each agent waited for before it started, and the file one waits for now. */
function startWaits({ agents }: Turn, lane: Map<string, Lane>, wait: AddWait) {
  for (const a of agents) {
    // Asked about, it waits for you. shortcut: once started, whether it waited for your word or for a slot is not on record, so the wait is said for nobody - upgrade if an agent gets a decided_at.
    if (a.status === 'proposed' || a.status === 'rejected')
      wait(a.id, a.created_at, a.started_at ?? a.ended_at, a.status === 'proposed', you, 'to start', false, a.id)
    else if (a.started_at) wait(a.id, a.created_at, a.started_at, false, null, 'to start')
    // shortcut: a file another agent holds is on record only while it is held, with no time it began; its length is not known - upgrade if claims get a time.
    if (a.status === 'blocked' && a.waiting_for)
      lane.get(a.id)?.waits.push({
        from: null,
        to: null,
        who: titleOf(a.waiting_for.agent_name),
        what: a.waiting_for.path,
        open: true,
      })
  }
}

/** What happened in the turn, put on its agents' lanes; returns what happened to the turn itself (not yet in order). */
function marksOf({ state, runs, agents, here }: Turn, lane: Map<string, Lane>): Mark[] {
  const turnMarks: Mark[] = []
  const mark = (laneId: string | null, at: number | null, what: string) => {
    if (at !== null) (laneId && lane.get(laneId) ? lane.get(laneId)!.marks : turnMarks).push({ at, what })
  }
  for (const d of here(state.discussions)) {
    mark(d.agent_id, time(d.created_at), 'discussion started')
    mark(d.agent_id, time(d.ended_at), 'discussion ended')
  }
  for (const a of agents) {
    const limited = a.failure === 'rate_limited' || a.failure === 'credits_exhausted'
    if (a.status === 'failed') mark(a.id, time(a.ended_at), limited ? 'limit reached' : 'failed')
    if (a.status === 'cancelled') mark(a.id, time(a.ended_at), 'stopped')
  }
  for (const run of runs) if ((run.error ?? '').startsWith('budget:')) mark(null, time(run.ended_at), 'limit reached')
  return turnMarks
}

/** A lane with all its waits and marks on it: how it stands now, both in order, and where its opener's line meets it. */
function settle(l: Lane, agents: Agent[], byId: Map<string, Agent>) {
  // What it waits on now, told apart (B-316): your word - a card of its, which its wait leads to - or the agents it opened.
  const kids =
    l.cli || byId.get(l.id)?.status !== 'waiting'
      ? []
      : agents.filter(a => a.parent_agent_id === l.id && AT_WORK.has(a.status))
  if (l.waits.some(w => w.open && w.who === you)) l.status = AGENT_STATUS.waiting_approval
  else if (kids.length > 0)
    l.status = [`waits for ${kids.map(a => titleOf(a.name || a.role_name)).join(', ')}`, l.status[1]]
  l.waits.sort((a, b) => (a.from ?? Infinity) - (b.from ?? Infinity))
  l.marks.sort((a, b) => a.at - b.at)
  // The line from the agent that opened it meets the first of it that is drawn: what it waited for before it started, or its bar.
  const first = Math.min(l.from ?? Infinity, ...l.waits.map(w => w.from ?? Infinity))
  if (l.parent !== null && Number.isFinite(first)) l.opened = first
}
