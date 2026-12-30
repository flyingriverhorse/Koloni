import type { Agent, BoardPost, Run, ToolCall, View } from '../api/types'
import { titleOf } from '../agents/agentStatus'
import { writerOf } from '../chat/talk'
import type { ConvState } from '../state/applyEvent'
import type { GraphEdge, GraphNode } from './deriveGraph'

/** In a block, at most so many rows of each kind; the rest is "+N more notes" - a click unfolds the block (`foldGraph`). */
export const OF_A_KIND = 2

/** A row of a block: what it is, and what it says. */
export interface SharedRow {
  /** (K-belge-ciktilari: 'output', a file an agent made - `outputCards`.) */
  kind: 'notebook' | 'memory' | 'more' | 'output'
  text: string
  /** An output's path in the project. */
  path?: string
  /** An output's kind of view: what its badge says. */
  what?: View['kind']
  /** A note's id, and on hover the note in full: who wrote it, in which turn and when; a memory row's, what was written to it. */
  note?: string
  title?: string
}

/** K-shared-bagli (mockup Z3): what one agent - or everyone - noted and remembered in a turn. */
export interface SharedData {
  /** Whose: "Everyone" (the Lead's, the user's), an agent. */
  who: string | null
  /** An output card's head says it after the name: "5 outputs". */
  count?: string
  colour: string
  projectId: string | null
  runId: string
  rows: SharedRow[]
  /** K-belge-ciktilari: an output card's rows unfolded, where `rows` holds only the first of them (`foldGraph`). */
  all?: SharedRow[]
}

const add = <T>(map: Map<string, T[]>, key: string, value: T) => map.set(key, [...(map.get(key) ?? []), value])
const plural = (count: number, one: string) => `${count} ${one}${count === 1 ? '' : 's'}`
/** A `remember` call as its row's hover says it: "Orchestrator: the words · notes.md:2-3 · put forward". */
function noted(state: ConvState, call: ToolCall): string {
  let args: Record<string, unknown> = {}
  try {
    const read: unknown = JSON.parse(call.arguments || '{}')
    if (read && typeof read === 'object' && !Array.isArray(read)) args = read as Record<string, unknown>
  } catch {
    // not readable: nothing is made up for it
  }
  const { text, file, start_line: start, end_line: end } = args
  const where =
    typeof file === 'string' && typeof start === 'number'
      ? `${file}:${start}-${typeof end === 'number' ? end : start}`
      : null
  const who = titleOf(state.agents.find(a => a.id === call.agent_id)?.name || 'Agent')
  return [
    `${who}: ${typeof text === 'string' ? text : '(not readable)'}`,
    where,
    args.propose === true && 'put forward',
  ]
    .filter(Boolean)
    .join(' · ')
}

const time = (at: string) => new Date(at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })

/**
 * What the turn's agents noted and remembered (K-shared-bagli; cards, batch-26): a card for each agent that wrote to the
 * notebook or the project's memory - or read from it - joined to its box. What is everyone's - the Lead's, the user's - is
 * the card beside the Lead, joined to it. Nothing used, no card. (An old chat's write_shared calls stay plain tool rows.)
 * `nodes`: the turn's, as drawn so far.
 */
export function sharedColumn(
  state: ConvState,
  run: Run,
  turn: number | null,
  nodes: GraphNode[],
): { nodes: GraphNode[]; edges: GraphEdge[] } {
  const own = nodes.filter(n => n.runId === run.id)
  const lead = state.agents.find(a => a.run_id === run.id && a.depth === 0)
  // Whose an agent's use is: the Lead's (or the user's) everyone's; else its own box.
  const anchorOf = (agentId: string | null): string => {
    const node = own.find(n => n.id === `agent:${agentId}`)
    return !agentId || agentId === lead?.id || !node ? 'top' : node.id
  }
  const calls = state.toolCalls.filter(t => t.run_id === run.id).sort((a, b) => a.seq - b.seq)

  const notes = new Map<string, BoardPost[]>()
  // The notebook: each note by whoever wrote it (KOLONİ's own are in Talk alone).
  for (const post of state.boardPosts.filter(p => p.run_id === run.id && !p.koloni).sort((a, b) => a.seq - b.seq))
    add(notes, anchorOf(post.agent_id), post)
  const used: Used = { state, run, turn, notes, memory: memoryUsed(state, run, calls, anchorOf) }

  const added: GraphNode[] = []
  const lines: GraphEdge[] = []
  topCard(used, own, lead, added, lines)
  agentCards(used, own, added, lines)
  return { nodes: added, edges: lines }
}

/** What a turn used, by whose it is (`anchorOf`: a frame's id, an agent's box's, 'top' for everyone's), and what its cards are made with. */
interface Used {
  state: ConvState
  run: Run
  turn: number | null
  notes: Map<string, BoardPost[]>
  memory: Map<string, { facts: Set<string>; lookups: number; written: string[] }>
}
type AnchorOf = (agentId: string | null) => string

// The memory: the facts its agents were given as they started, what they looked up and wrote.
function memoryUsed(state: ConvState, run: Run, calls: ToolCall[], anchorOf: AnchorOf): Used['memory'] {
  const memory = new Map<string, { facts: Set<string>; lookups: number; written: string[] }>()
  const used = (anchor: string) =>
    memory.get(anchor) ?? memory.set(anchor, { facts: new Set(), lookups: 0, written: [] }).get(anchor)!
  for (const agent of state.agents.filter(a => a.run_id === run.id))
    for (const fact of agent.facts_given ?? []) used(anchorOf(agent.id)).facts.add(fact)
  for (const call of calls) {
    if (call.name === 'recall') used(anchorOf(call.agent_id)).lookups++
    // What was written, as the removed inspector said it: who, the words, the lines they rest on, put forward. (A refused one is not.)
    if (call.name === 'remember' && call.status === 'succeeded')
      used(anchorOf(call.agent_id)).written.push(noted(state, call))
  }
  return memory
}

// (Folded: so many of a kind and "+N more notes"; unfolded, `all`: every row.)
const kept = (rows: SharedRow[], what: string, newest = false, all = false): SharedRow[] =>
  all || rows.length <= OF_A_KIND
    ? rows
    : [
        ...(newest ? rows.slice(-OF_A_KIND) : rows.slice(0, OF_A_KIND)),
        { kind: 'more' as const, text: `+${plural(rows.length - OF_A_KIND, `more ${what}`)}` },
      ]

/** The rows of one card: its notes and its use of the memory. */
function rowsOf({ state, turn, notes, memory }: Used, anchor: string, all = false): SharedRow[] {
  const part = memory.get(anchor)
  const said =
    part &&
    [
      part.facts.size && `${part.facts.size} given`,
      part.lookups && plural(part.lookups, 'lookup'),
      part.written.length && `${part.written.length} written`,
    ]
      .filter(Boolean)
      .join(' · ')
  return [
    ...kept(
      (notes.get(anchor) ?? []).map(post => {
        const who = writerOf(state, post)
        const head = [who, turn && `answer ${turn}`, time(post.created_at), 'to the notebook']
          .filter(Boolean)
          .join(' · ')
        return {
          kind: 'notebook' as const,
          // (An agent's own card says whose it is.)
          text: `${anchor === 'top' ? `${who}: ` : ''}“${post.content.split('\n')[0]}”`,
          note: post.id,
          title: `${head}\n${post.content}`,
        }
      }),
      'note',
      true,
      all,
    ),
    ...(said
      ? [{ kind: 'memory' as const, text: said, ...(part.written.length && { title: part.written.join('\n') }) }]
      : []),
  ]
}

// (A block with rows left out unfolds in place, as an output card does: its "+N more" rows and "Fewer" fold it again.)
const block = (
  { state, run }: Used,
  anchor: string,
  who: string | null,
  colour: string,
  rows: SharedRow[],
  all?: SharedRow[],
): GraphNode => ({
  id: `shared:${run.id}:${anchor}`,
  kind: 'shared',
  runId: run.id,
  refId: run.id,
  data: {
    who,
    colour,
    projectId: state.conversation.project_id,
    runId: run.id,
    rows,
    ...(all && rows.some(r => r.kind === 'more') && { all: [...all, { kind: 'more' as const, text: 'Fewer' }] }),
  } satisfies SharedData,
})

/** Everyone's card, where it has rows. */
function topCard(used: Used, own: GraphNode[], lead: Agent | undefined, added: GraphNode[], lines: GraphEdge[]) {
  const top = rowsOf(used, 'top')
  if (top.length) {
    const one = block(used, 'top', 'Everyone', 'var(--accent)', top, rowsOf(used, 'top', true))
    added.push(one)
    // Joined to the Lead's box (the user, 28 Oct: with no line it read as no one's).
    if (lead && own.some(n => n.id === `agent:${lead.id}`))
      lines.push({
        id: `shared:${one.id}`,
        source: `agent:${lead.id}`,
        target: one.id,
        active: false,
        shared: { colour: 'var(--accent)', dotted: false },
      })
  }
}

/** A card for each agent's box that has rows, joined to it by a dotted line. */
function agentCards(used: Used, own: GraphNode[], added: GraphNode[], lines: GraphEdge[]) {
  for (const node of own.filter(n => n.kind === 'agent')) {
    const who = used.state.agents.find(a => a.id === node.agentId)?.name ?? 'Agent'
    const rows = rowsOf(used, node.id)
    if (!rows.length) continue
    const one = block(used, node.id, who, 'var(--accent)', rows, rowsOf(used, node.id, true))
    added.push(one)
    lines.push({
      id: `shared:${one.id}`,
      source: node.id,
      target: one.id,
      active: false,
      shared: { colour: 'var(--accent)', dotted: true },
    })
  }
}
