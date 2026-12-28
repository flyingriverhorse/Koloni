import type { GraphEdge, GraphNode, GroupData } from './deriveGraph'
import type { SharedData } from './sharedColumn'

/** The groups the user opened (true) or closed (false) by hand, by node id. */
export type Folds = Record<string, boolean>

interface Graph {
  nodes: GraphNode[]
  edges: GraphEdge[]
}

export const isGroup = (node: GraphNode) => node.kind === 'files'

/**
 * Whether a group shows what is inside it. The user's own choice comes first. Otherwise many files of a message are one
 * box, "N files", until the user opens it (slice 85b).
 */
function opens(node: GraphNode, folds: Folds): boolean {
  const data = node.data as GroupData
  if (data.inside === 0) return true // nothing to hide
  return folds[node.id] ?? false
}

/**
 * The graph as it is drawn: what sits inside a closed box of files is left out, and a line to it is drawn from the box -
 * one of a kind each way. (Which turn is drawn is decided before: the canvas hands in one turn's graph.)
 */
export function foldGraph(graph: Graph, folds: Folds): Graph {
  // What is hidden in a closed box, by the box: every line of it is drawn to that.
  const folded = new Map<string, string>()
  const nodes = drawnNodes(graph.nodes, folds, folded)
  return { nodes, edges: drawnEdges(graph.edges, nodes, folded) }
}

/** The nodes that are drawn; what is hidden is put down in `folded`, by the box it is hidden in. */
function drawnNodes(all: GraphNode[], folds: Folds, folded: Map<string, string>): GraphNode[] {
  const shut = new Set<string>()
  const nodes: GraphNode[] = []
  for (const node of all) {
    // A box comes before what is inside it.
    if (node.parent && shut.has(node.parent)) {
      folded.set(node.id, node.parent)
      continue
    }
    if (!isGroup(node)) {
      nodes.push(withRows(node, folds))
      continue
    }
    const open = opens(node, folds)
    if (!open) shut.add(node.id)
    nodes.push({ ...node, data: { ...(node.data as GroupData), open } as GraphNode['data'] })
  }
  return nodes
}

function withRows(node: GraphNode, folds: Folds): GraphNode {
  // K-belge-ciktilari: an output card the user unfolded shows all its rows.
  const all = node.kind === 'shared' && folds[node.id] ? (node.data as SharedData).all : undefined
  return all ? { ...node, data: { ...(node.data as SharedData), rows: all } } : node
}

/** The lines that are drawn between the nodes that are (`nodes`): one from what is hidden goes from its box. */
function drawnEdges(all: GraphEdge[], nodes: GraphNode[], folded: Map<string, string>): GraphEdge[] {
  const drawn = new Set(nodes.map(n => n.id))
  const edges: GraphEdge[] = []
  for (const e of all) {
    // (A copy: what is added up on it is not added to the graph it was folded from.)
    if (drawn.has(e.source) && drawn.has(e.target)) edges.push({ ...e })
    else boxLine(e, drawn, folded, edges)
  }
  return edges
}

/** A line with an end in a closed box, added to `edges` (21 Nov: one line from the box to each agent). */
function boxLine(e: GraphEdge, drawn: Set<string>, folded: Map<string, string>, edges: GraphEdge[]) {
  const [source, target] = [e.source, e.target].map(id => (drawn.has(id) ? id : folded.get(id)))
  if (!source || !target || source === target) return
  const same = edges.find(one => one.source === source && one.target === target && !one.spawn === !e.spawn)
  if (!same) edges.push({ ...e, id: `${e.id}@${source}>${target}`, source, target })
  else same.active ||= e.active
}

/** Every group of the graph that has something inside, opened or closed. */
export function foldAll(graph: Graph, open: boolean): Folds {
  const groups = graph.nodes.filter(n => isGroup(n) && (n.data as GroupData).inside > 0)
  return Object.fromEntries(groups.map(n => [n.id, open]))
}

/** The node a selection stands for: the node of that id, or the step or Orchestrator that stands for it. (A call, a command or a file is its agent's: `agentOf`.) */
export function nodeOf(graph: Graph, selected: string): GraphNode | undefined {
  return graph.nodes.find(n => n.id === selected) ?? graph.nodes.find(n => n.holds?.includes(selected))
}

type Owned = { id: string; agent_id: string }[]

/**
 * A call, a command or a file selected elsewhere ("call:", "command:", "file:" and its id) is no node of its own (the
 * user's, 5 Nov): it is drawn as its agent's node, by that node's id. Any other selection as it is.
 */
export function agentOf(
  state: { toolCalls: Owned; commands: Owned; fileChanges: Owned } | null,
  selected: string,
): string {
  const [kind, id] = selected.split(/:(.*)/s)
  if (!state) return selected
  const records =
    kind === 'call' ? state.toolCalls : kind === 'command' ? state.commands : kind === 'file' ? state.fileChanges : []
  const agent = records.find(r => r.id === id)?.agent_id
  return agent ? `agent:${agent}` : selected
}

/** The turn (by its id) a selection is in; null when it is no node of the graph. */
export function turnOf(graph: Graph, selected: string): string | null {
  return nodeOf(graph, selected)?.runId ?? null
}

/**
 * The folds with which what is selected is drawn: every closed box around it is opened,
 * and put down as the user's choice - they picked the node. The same folds are handed back
 * when it is drawn already, or is no node of the graph.
 */
export function unfold(graph: Graph, folds: Folds, selected: string): Folds {
  const node = nodeOf(graph, selected)
  if (!node) return folds
  const next = { ...folds }
  let changed = false
  const around: GraphNode[] = []
  for (let box = graph.nodes.find(n => n.id === node.parent); box; box = graph.nodes.find(n => n.id === box?.parent))
    around.push(box)
  for (const box of around) {
    if (!opens(box, folds)) {
      next[box.id] = true
      changed = true
    }
  }
  return changed ? next : folds
}

const KEY = 'koloni-canvas-groups'

/** What was opened and closed by hand in a conversation; kept in this browser only. */
export function readFolds(conversationId: string): Folds {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(`${KEY}:${conversationId}`) ?? '{}')
    if (!stored || typeof stored !== 'object' || Array.isArray(stored)) return {}
    return Object.fromEntries(Object.entries(stored).filter(([, open]) => typeof open === 'boolean')) as Folds
  } catch {
    return {} // storage is closed to the page, or holds something else
  }
}

export function writeFolds(conversationId: string, folds: Folds): void {
  try {
    localStorage.setItem(`${KEY}:${conversationId}`, JSON.stringify(folds))
  } catch {
    // Not remembered, then; the canvas works without it.
  }
}
