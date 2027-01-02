import { AT_WORK } from '../agents/agentStatus'
import type { Agent, CanvasThing } from '../api/types'
import { placesOf, type CrewData } from './bestWay'
import type { AgentData, GraphEdge, GraphNode } from './deriveGraph'
import { type Point, isGroupOf, isOfWork, overlap, past } from './drawn'
import { type Layout, NODE_H, NODE_W, PUT, withPut } from './layout'
import { isMap, mapSize } from './planLayout'
import type { StepData, StepLook } from './planMap'
import type { Rect, Size } from './viewport'

/**
 * The boxes of the work on the Canvas as the Orchestrator and the user put them (app/canvas.py): in a group, or somewhere on
 * the map, folded or marked. What a box says is the record's (deriveGraph.ts, planMap.ts); here is only which stand where.
 */

interface Graph {
  nodes: GraphNode[]
  edges: GraphEdge[]
}
type Stands = NonNullable<CanvasThing['holds']>

/** A box of the work that stands in a group; `own`: what was said of it, where that put it there; `hidden`: folded away. */
export type Box = CanvasThing & { in: string; own?: string; hidden: boolean }

// (A step left out is in no group: it neither waits nor was done.)
const STEP: Record<StepLook, Stands | null> = {
  wait: 'waiting',
  asks: 'waiting',
  begun: 'working',
  run: 'working',
  done: 'done',
  out: null,
}
const AGENT: Record<AgentData['status'], Stands> = {
  proposed: 'waiting',
  waiting_approval: 'waiting',
  queued: 'waiting',
  running: 'working',
  waiting: 'working',
  blocked: 'working',
  completed: 'done',
  failed: 'done',
  cancelled: 'done',
  rejected: 'done',
  interrupted: 'done',
}

/** How a box stands, as a group that fills itself asks it; null: as none of them does. */
export function standsAs({ kind, data }: GraphNode): Stands | null {
  if (kind === 'step') return STEP[(data as StepData).look]
  if (kind === 'agent') return AGENT[(data as AgentData).status]
  if (kind !== 'crew') return null
  const looks = (data as CrewData).team.map(one => one.look)
  return looks.includes('asks') ? 'waiting' : looks.includes('run') ? 'working' : 'done'
}

/** At work, or waiting for the user: always seen, whatever is folded. `asking`: the nodes of the agents whose changes or
 *  question wait for the user, over or not. */
function isLive({ id, kind, data, holds = [] }: GraphNode, asking: Set<string>): boolean {
  if ([id, ...holds].some(one => asking.has(one))) return true
  if (kind === 'step') return (data as StepData).running || (data as StepData).look === 'begun'
  if (kind === 'crew') return (data as CrewData).team.some(one => one.look === 'run' || one.look === 'asks')
  const { status } = data as AgentData
  return status === 'waiting_approval' || AT_WORK.has(status as Agent['status'])
}

/** What was said of a node: by its own id, or by an agent's or a step's it stands for. */
export const saidOf = (node: GraphNode, records: CanvasThing[]): CanvasThing | undefined =>
  records.find(one => one.id === node.id) ?? records.find(one => node.holds?.includes(one.id))

/** One that may stand in a group: a step, those side by side, an agent - not the Orchestrator, whom the map hangs on. */
export const isMovable = (node: GraphNode, agents: Agent[]) =>
  node.kind === 'step' ||
  node.kind === 'crew' ||
  (node.kind === 'agent' && agents.some(one => one.id === node.agentId && one.depth > 0))

/** The boxes that stand in a group: the one they were put in, else - unless they were given a place on the map - the one
 *  that takes in what stands as they do. Those `picked` are seen in a folded one too. */
export function boxesIn(
  nodes: GraphNode[],
  things: CanvasThing[],
  agents: Agent[],
  asking: Set<string>,
  picked: (string | null)[] = [],
): Box[] {
  const groups = things.filter(isGroupOf)
  if (groups.length === 0) return []
  const records = things.filter(isOfWork)
  return nodes.flatMap((node): Box[] => {
    if (!isMovable(node, agents)) return []
    const own = saidOf(node, records)
    const named = groups.find(group => group.id === own?.in)
    const group = named ?? (own?.at ? undefined : groups.find(one => one.holds && one.holds === standsAs(node)))
    if (!group) return []
    const isPicked = picked.some(one => one !== null && (node.id === one || !!node.holds?.includes(one)))
    const hidden = !!group.fold && !isLive(node, asking) && !isPicked
    return [
      { id: node.id, in: group.id, hidden, ...(named && { own: own!.id, at: own!.at, placed_by: own!.placed_by }) },
    ]
  })
}

/** How big the layout makes a box: an agent's and those side by side; a step is as big as its words. */
export function boxSize(node: GraphNode, sizes: Record<string, Size>, down: boolean): Size {
  if (node.kind === 'agent') return { width: NODE_W, height: NODE_H }
  if (node.kind === 'crew') return placesOf(node.data as CrewData, down).size
  return sizes[node.id] ?? mapSize(node)
}

/** A folded step: its name alone - not while it is at work, or waits for the user. */
function shut(node: GraphNode, asking: Set<string>): GraphNode {
  if (node.kind !== 'step' || isLive(node, asking)) return node
  return { ...node, data: { ...(node.data as StepData), team: [], back: [], gone: [], said: '', more: 0 } }
}

/** What is left of the graph without some of its boxes. (Without its last step a map is laid out as one all the same.) */
function without({ nodes, edges }: Graph, away: Set<string>): Graph {
  const lead = isMap(nodes) && nodes.find(node => node.kind === 'agent')
  const left = nodes.filter(({ id }) => !away.has(id)).map(node => (node === lead ? { ...node, isMap: true } : node))
  const ids = new Set(left.map(node => node.id))
  return { nodes: left, edges: edges.filter(edge => ids.has(edge.source) && ids.has(edge.target)) }
}

/** The graph as it is drawn: without what is folded away, and the cards of an agent that is folded or stands in a group. */
export function asPut({ nodes, edges }: Graph, records: CanvasThing[], boxes: Box[], asking: Set<string>): Graph {
  const folded = new Set(nodes.filter(node => saidOf(node, records)?.fold).map(node => node.id))
  if (folded.size === 0 && boxes.length === 0) return { nodes, edges }
  const bare = new Set([...folded, ...boxes.map(box => box.id)])
  const gone = new Set(boxes.filter(box => box.hidden).map(box => box.id))
  for (const edge of edges) if (edge.shared && bare.has(edge.source)) gone.add(edge.target)
  return without({ nodes: nodes.map(node => (folded.has(node.id) ? shut(node, asking) : node)), edges }, gone)
}

/** What of the graph the map lays out: all but what stands in a group. (The place of one the user put in a group stays
 *  empty: nothing else moves as they let go of it.) */
export function onMap(graph: Graph, boxes: Box[]): Graph {
  const away = new Set(boxes.filter(box => box.placed_by !== 'user').map(box => box.id))
  return away.size === 0 ? graph : without(graph, away)
}

/** Where places on the map are counted from: the Orchestrator's box as it is laid out, so that a box put beside the work
 *  stays beside it as that grows. */
export function anchorOf(nodes: GraphNode[], layout: Layout): Point {
  const lead = nodes.find(node => node.kind === 'agent')
  return (lead && layout.positions[lead.id]) ?? { x: 0, y: 0 }
}

/** Where those put on the map by hand stand, by their node. */
function putByHand(nodes: GraphNode[], layout: Layout, records: CanvasThing[]): Record<string, Point> {
  const from = anchorOf(nodes, layout)
  return Object.fromEntries(
    nodes.flatMap((node): [string, Point][] => {
      const own = saidOf(node, records)
      if (!own?.at || own.in || !layout.positions[node.id]) return []
      const [x, y] = own.at
      return [[node.id, node.parent ? { x, y } : { x: from.x + x, y: from.y + y }]]
    }),
  )
}

/** Where the boxes put on the map by hand stand; and, moved off to the right, those the layout set on one of them.
 *  shortcut: an agent's card that one is put on stays under it; move it too if that is missed. */
export function putOnMap(
  { nodes, edges }: Graph,
  layout: Layout,
  records: CanvasThing[],
  sizeOf: (id: string) => Size,
): Record<string, Point> {
  const puts = putByHand(nodes, layout, records)
  if (Object.keys(puts).length === 0) return puts
  const { positions } = withPut(nodes, edges, layout, puts)
  const boxes = nodes.filter(node => positions[node.id] && !node.parent)
  const rects = new Map(boxes.map(({ id }): [string, Rect] => [id, { ...positions[id], ...sizeOf(id) }]))
  const fixed = [...rects].filter(([id]) => puts[id]).map(([, rect]) => rect)
  // (What belongs to a box that was put went with it.)
  const isLaid = (id: string) =>
    !puts[id] && positions[id].x === layout.positions[id].x && positions[id].y === layout.positions[id].y
  for (const { id } of boxes.filter(node => node.kind !== 'shared' && isLaid(node.id))) {
    const rect = rects.get(id)!
    if (!fixed.some(one => overlap(one, rect))) continue
    const others = [...rects].filter(([other]) => other !== id).map(([, other]) => other)
    const { at } = past(others, rect, rect)
    rects.set(id, at)
    puts[id] = { x: at.x, y: at.y }
  }
  return puts
}

/** What the drawings make way for, from their `corner`: what stands on the map where it was put, went along or made way. */
export function inWay(
  { nodes, edges }: Graph,
  layout: Layout,
  puts: Record<string, Point>,
  by: { boxes: Box[]; corner: Point; sizeOf: (id: string) => Size },
): Rect[] {
  const { positions } = withPut(nodes, edges, layout, puts)
  return nodes.flatMap(({ id, parent }) => {
    const [at, laid] = [positions[id], layout.positions[id]]
    // (One in a group is drawn there, not in the place the map keeps for it.)
    if (!at || parent || by.boxes.some(box => box.id === id)) return []
    if (!puts[id] && at.x === laid.x && at.y === laid.y) return []
    return [{ x: at.x - by.corner.x, y: at.y - by.corner.y, ...by.sizeOf(id) }]
  })
}

/** The layout with what made way where it went: the drawings begin beside that too - not beside one that was put, which may
 *  be put among them. */
export function madeWay(
  nodes: GraphNode[],
  layout: Layout,
  records: CanvasThing[],
  puts: Record<string, Point>,
): Layout {
  const moved = nodes.filter(node => puts[node.id] && !saidOf(node, records)?.at).map(({ id }) => [id, puts[id]])
  return { ...layout, positions: { ...layout.positions, ...Object.fromEntries(moved) } }
}

/** Where a box was let go of, in what is kept of it (app/canvas.py); null: it was not moved. */
export function letGo(
  node: GraphNode,
  to: Point,
  by: {
    own: CanvasThing | undefined
    stood: Point
    /** The group it was dropped on, and that group's own place on the canvas. */
    group: (CanvasThing & { place: Point }) | undefined
    anchor: Point
  },
): Pick<CanvasPut, 'in' | 'at'> | null {
  const { own, stood, group } = by
  // (A click can move one a pixel.)
  if (!own?.at && Math.hypot(to.x - stood.x, to.y - stood.y) < PUT) return null
  // (A group that fills itself takes it as it stands, or leaves it on the map.)
  if (group?.holds) return own?.at || own?.in ? { in: null, at: null } : null
  if (group?.fold) return { in: group.id, at: null }
  const from = group ? group.place : node.parent ? { x: 0, y: 0 } : by.anchor
  return { in: group?.id ?? null, at: [Math.round(to.x - from.x), Math.round(to.y - from.y)] }
}
/** What is sent of a thing: null takes a field away. */
export type CanvasPut = { [K in keyof CanvasThing]?: CanvasThing[K] | null } & { id: string }

/** Whether a line is drawn: one to a box in a group only while an end of it is picked - the groups are read by themselves. */
export const isLine = (edge: GraphEdge, boxes: Box[], picked: string | undefined) =>
  edge.source === picked ||
  edge.target === picked ||
  !boxes.some(box => box.id === edge.source || box.id === edge.target)
