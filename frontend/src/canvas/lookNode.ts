import { turnTeams } from '../agents/teamRun'
import type { Agent, ChatTeamState, Run } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { takeOut } from './checksLoop'
import { PROOF_CALL } from './checksNode'
import type { GraphEdge, GraphNode, TeamData } from './deriveGraph'

type Look = NonNullable<ChatTeamState['look_rounds']>[number]
type Row = { team_id: string; state: ChatTeamState }

/** The Reviewer's look before a pick at one candidate (0.1.12): who looked and what came of it, short. */
export interface LookData extends Record<string, unknown> {
  /** The candidate looked at, as KOLONİ names it. */
  name: string
  /** Who looked: each look agent's id and name - a click opens its window, as in the Checks box. */
  by: { id: string; name: string }[]
  /** "MERGE", "HOLD" ("… in the part it saw" where it was shown part), "not looked at: …" in KOLONİ's words, "looking…". */
  said: string
  /** Its verdict with KOLONİ's sentence of what it was not shown, under the pointer; null: it saw all of it. */
  seen: string | null
}

/** How a look's record says it is under way (`candidates_review.LOOKING`): the record is written as it starts. */
const LOOKING = 'the look did not end'
const AT_WORK: ReadonlySet<Agent['status']> = new Set(['proposed', 'queued', 'running', 'waiting', 'blocked'])
const NAME_MOST = 32
const cut = (text: string) => ([...text].length > NAME_MOST ? `${[...text].slice(0, NAME_MOST - 1).join('')}…` : text)

/** A look's agents: those the record names, and those KOLONİ's own call opened on its candidate's answer - while it looks too. */
function lookers(state: ConvState, look: Look): Agent[] {
  const calls = new Set(
    state.toolCalls.filter(c => c.agent_id === look.agent && c.provider_call_id.startsWith(PROOF_CALL)).map(c => c.id),
  )
  return state.agents.filter(a => look.by.includes(a.id) || calls.has(a.tool_call_id ?? ''))
}

/** Every look's agents of a turn (`lookers`): the timeline strip says their lanes are the look's. */
export function lookAgents(state: ConvState, runId: string): Set<string> {
  const looks = turnTeams(state, runId).flatMap(row => row.state.look_rounds ?? [])
  return new Set(looks.flatMap(look => lookers(state, look).map(a => a.id)))
}

/** The card's words of a look. */
export function lookData(look: Look, by: Agent[], running: boolean): LookData {
  const seen = look.seen ? `${look.verdict ?? ''}${look.seen}`.trim() : null
  const looking = by.some(a => AT_WORK.has(a.status)) || (running && look.why === LOOKING)
  const said = look.verdict
    ? `${look.verdict}${seen ? ' in the part it saw' : ''}`
    : looking
      ? 'looking…'
      : `not looked at: ${look.why ?? LOOKING}`
  return { name: cut(look.name || 'a candidate'), by: by.map(a => ({ id: a.id, name: cut(a.name) })), said, seen }
}

/**
 * Where the Reviewer looked at a candidate before its pick, in a turn's frames: a node in its frame right under that candidate
 * (in an Evolve, in its round - folded with it), a line from the candidate into it. The look's own agents are drawn in it, not as
 * cards of their own: their nodes are taken out, and their ids returned (their lines go with them).
 */
export function lookNodes(state: ConvState, run: Run, rows: Row[], nodes: GraphNode[], edges: GraphEdge[]): string[] {
  const gone: string[] = []
  for (const row of rows)
    for (const look of row.state.look_rounds ?? []) gone.push(...lookNode(state, run, row, look, nodes, edges))
  return [...takeOut(nodes, new Set(gone))]
}

function lookNode(state: ConvState, run: Run, row: Row, look: Look, nodes: GraphNode[], edges: GraphEdge[]) {
  const by = lookers(state, look)
  const frame = `team:${run.id}:${row.team_id}`
  const from = `agent:${look.agent}`
  const anchor = nodes.find(n => n.id === from)
  if (!anchor) return [] // (its candidate not drawn: its agents stay drawn, as before - a Reviewer at work is somewhere)
  // (By its frame and its candidate - one look a candidate: the same across reloads, so a card dragged stays with it.)
  const id = `look:${frame}:${look.agent}`
  const data = lookData(look, by, run.status === 'running')
  nodes.push({
    id,
    kind: 'look',
    runId: run.id,
    refId: run.id,
    team: frame,
    ...(anchor.round && { round: anchor.round }),
    data,
  })
  // Right under its candidate, in the candidates' column (and in their round where the step has rounds).
  const column = (nodes.find(n => n.id === frame)?.data as TeamData | undefined)?.columns?.find(one =>
    one.ids.includes(from),
  )
  for (const ids of [column?.ids, column?.rounds?.find(one => one.includes(from))])
    if (ids) ids.splice(ids.indexOf(from) + 1, 0, id)
  edges.push({ id: `${from}>${id}`, source: from, target: id, active: data.said === 'looking…' })
  return by.map(a => `agent:${a.id}`)
}
