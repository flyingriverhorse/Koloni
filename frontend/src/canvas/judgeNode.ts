import type { ChatTeamState, Run } from '../api/types'
import type { AgentData, GraphEdge, GraphNode, TeamData } from './deriveGraph'

type JudgeRound = NonNullable<ChatTeamState['judge_rounds']>[number]
type Pick = NonNullable<ChatTeamState['pick_rounds']>[number]
type Row = { team_id: string; state: ChatTeamState }

/** The Judge asked at a pick of a step's candidates (0.1.12): what its card says, short - all of it under the pointer. */
export interface JudgeData extends Record<string, unknown> {
  /** The model asked; null: not on record. */
  model: string | null
  /** Each one it read by its name, with its scores - "Coder 2: 90 · 90, Coder: 40 · 40"; null: none kept. */
  scores: string | null
  /** How many readings, and KOLONİ's line where they did not count ("it scored them level"). */
  said: string
}

/** What a model or an agent wrote is cut so on the card (its names, KOLONİ's line): plain text, never markup. */
const NAME_MOST = 32
const LINE_MOST = 160
const cut = (text: string, most: number) => {
  const chars = [...text]
  return chars.length > most ? `${chars.slice(0, most - 1).join('')}…` : text
}

/** Whose word a pick was, as the agent's card says it: the Judge never picks - KOLONİ does, on its word (its one reading). */
const BY: Record<Pick['by'], string> = {
  user: 'you',
  orchestrator: 'the Orchestrator',
  koloni: 'KOLONİ',
  judge: "KOLONİ, on the Judge's word",
}
/** A pick that did not beat the work kept from a round before (Checked's "… did not beat the work kept"): that went on. */
export const KEPT_WENT_ON = 'did not beat the work kept, which went on'

/** The card's words of a Judge round. */
export function judgeData(judged: JudgeRound): JudgeData {
  const name = (id: string) =>
    cut(judged.names[id] ?? 'a candidate', NAME_MOST) + (id === judged.kept ? ' (the work kept)' : '')
  const count = judged.readings.length
  const scores = count
    ? judged.read
        .filter(id => judged.readings.every(one => id in one))
        .map(id => `${name(id)}: ${judged.readings.map(one => one[id]).join(' · ')}`)
        .join(', ')
    : null
  const readings = count === 1 ? 'one reading' : count === 2 ? 'two readings' : count ? `${count} readings` : ''
  const line = judged.line ? cut(judged.line, LINE_MOST) : ''
  return { model: judged.model ?? null, scores, said: [readings, line].filter(Boolean).join(' · ') }
}

/**
 * The work a pick of these agents' pass sent on (`pick_rounds`): the one picked, or the work kept from a round before that
 * it did not beat; null before a pick (its card waits).
 */
export function wentOn(state: ChatTeamState | undefined, agents: string[]): string | null {
  return state?.pick_rounds?.findLast(pick => agents.includes(pick.agent))?.goes_on ?? null
}

/**
 * Where the Judge was asked at a pick in a turn's frames: a Judge node in its frame, under the candidates it read (in an
 * Evolve, in that round - folded with it), a line into it from each of the round's own it read (none from the work kept of a
 * round before, which its card names). Where it was due but not asked: none (its
 * card says why). And each pick: its candidate marked, and the work line on from its step leaves the work that went on
 * alone - where that is the work kept of a round before, from that work's card.
 */
export function judgeNodes(run: Run, rows: Row[], nodes: GraphNode[], edges: GraphEdge[]) {
  for (const row of rows) {
    const frame = `team:${run.id}:${row.team_id}`
    for (const judged of row.state.judge_rounds ?? []) if (judged.asked) judgeNode(run, frame, judged, nodes, edges)
    for (const pick of row.state.pick_rounds ?? []) picked(row.state, pick, nodes, edges)
  }
}

function judgeNode(run: Run, frame: string, judged: JudgeRound, nodes: GraphNode[], edges: GraphEdge[]) {
  const at = (id: string) => `agent:${id}`
  const own = judged.read.filter(id => id !== judged.kept && nodes.some(n => n.id === at(id)))
  const anchor = nodes.find(n => n.id === at(own[0] ?? ''))
  if (!anchor) return
  // (By its frame and the first it read: the same across reloads, so a card dragged or a round folded stays with it.)
  const id = `judge:${frame}:${own[0]}`
  nodes.push({
    id,
    kind: 'judge',
    runId: run.id,
    refId: run.id,
    team: frame,
    ...(anchor.round && { round: anchor.round }),
    data: judgeData(judged),
  })
  // In the candidates' column, under them (and in their round where the step has rounds).
  const column = (nodes.find(n => n.id === frame)?.data as TeamData | undefined)?.columns?.find(one =>
    one.ids.includes(anchor.id),
  )
  for (const ids of [column?.ids, column?.rounds?.find(one => one.includes(anchor.id))])
    if (ids) ids.splice(Math.max(...own.map(one => ids.indexOf(at(one)))) + 1, 0, id)
  // (Not from the work kept of a round before, which it read too: its card names it - the owner's, 11 Dec: those lines ran
  // from round to round down the frame.)
  for (const one of own) edges.push({ id: `${at(one)}>${id}`, source: at(one), target: id, active: false })
}

/** A pick: its candidate's card says so, and the work line out of its pass leaves only the work that went on. */
function picked(state: ChatTeamState, pick: Pick, nodes: GraphNode[], edges: GraphEdge[]) {
  const card = nodes.find(n => n.id === `agent:${pick.agent}`)
  const kept = pick.goes_on === pick.agent ? '' : ` · ${KEPT_WENT_ON}`
  // (Since 0.2.0 KOLONİ's own why - "because it has the highest score" -, the pick's record.)
  const why = pick.said ? ` - ${pick.said}` : ''
  if (card) (card.data as AgentData).picked = `picked by ${BY[pick.by]}${why}${kept}`
  const pass = state.passes.find(one => one.agents.includes(pick.agent))
  if (!pass || !nodes.some(n => n.id === `agent:${pick.goes_on}`)) return
  const ours = new Set(pass.agents.map(one => `agent:${one}`))
  const from = `agent:${pick.goes_on}`
  const out = edges.filter(e => e.work && ours.has(e.source) && !ours.has(e.target))
  for (const e of out) edges.splice(edges.indexOf(e), 1)
  for (const target of new Set(out.map(e => e.target))) {
    const was = out.find(e => e.target === target)!
    edges.push({ ...was, id: `work:${from}>${target}`, source: from })
  }
}
