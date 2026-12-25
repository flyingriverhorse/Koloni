import type { AgentData, GraphEdge, GraphNode } from './deriveGraph'
import type { SharedData } from './sharedColumn'

/** How the lines that are not plain are dashed: on the canvas, and in its legend. */
export const DASH = {
  waits: '3 4',
  talk: '2 5',
  spawn: '6 5',
  findings: '8 3',
  handed: '5 4',
  talkLine: '1 5',
  shared: '2 3',
  plan: '4 4',
}

export const NODE_W = 220
// The user's (5 Nov): every node is small, three lines at most - its name, its state, what it did, counted; the rest is
// in the side panel. One height for all of them (canvas.css .node-head and .node-body).
export const NODE_H = 80
export const COL_GAP = 70
export const ROW_GAP = 28
/** Between two boxes one under the other that a findings line joins: room for the line to be seen. */
export const FOUND_GAP = 64

// The box of the files attached to a message: its head, and its files stacked under it.
export const GROUP_PAD = 14
export const IN_GAP = 14
export const TALL: ReadonlySet<string> = new Set(['discussion'])
// Room beside a box for a line that goes round it, and above and under a row for a findings arc.
export const DOOR_PAD = 40
export const ARC_ROOM = 48
/** Between two findings arcs of a frame on one side - a loop's rounds -, and so as much more room. */
export const ARC_STEP = 18
// K-shared-bagli, batch-26 (the user's): what an agent shared, noted and remembered is a small card - its width, a line
// for whose it is, a row for each thing, its padding and border - joined by a short line; the gap between two cards.
// (canvas.css draws them.)
export const CARD_W = 234
export const BLOCK_WHO = 18
export const BLOCK_ROW = 20
export const BLOCK_PAD = 6
const CARD_EDGE = 1
export const CARD_GAP = 24
/** A card's height; and how far down it its line comes in: by whose it is, or by its first row. */
export const blockSize = (data: SharedData) => ({
  height: (data.who ? BLOCK_WHO : 0) + data.rows.length * BLOCK_ROW + 2 * (BLOCK_PAD + CARD_EDGE),
  door: CARD_EDGE + BLOCK_PAD + (data.who ? BLOCK_WHO : BLOCK_ROW) / 2,
})

// A file attached to a message (slice 85b): a small node under its request, or in the box of them.
export const FILE_H = 52
export const FILES_HEAD = 40

interface Point {
  x: number
  y: number
}
interface Size {
  width: number
  height: number
}

export interface Layout {
  /** Where each node stands: on the canvas, or - inside a box - from the box's corner. */
  positions: Record<string, Point>
  /**
   * How big each box is. Every other node is as big as it is drawn: what a node holds
   * opens in a panel over the canvas, and never makes the node, or its box, any bigger.
   */
  sizes: Record<string, Size>
  /** K-shared-bagli: a card's line - from an agent's box, or the Lead's - by the line's id; none where none is drawn. */
  lines: Record<string, Line>
}

type Line = { x1: number; y1: number; x2: number; y2: number }

/** Discussions in the order they began; one with no time on record keeps its place (a stable sort's tie). */
const began = (a: GraphNode, b: GraphNode) => (a.at && b.at ? a.at.localeCompare(b.at) : 0)

/**
 * Left-to-right, one block per run: the request, then the agent tree. Every agent is a
 * box sized from what is inside it (tools, own sub-agents, commands, files, top to
 * bottom). The boxes of its sub-agents stand in the next column, level with it and one
 * under the other. Discussions stand by their opener, in the order they began. What an agent shared (K-shared-bagli)
 * is a card right of the turn; everyone's beside the Lead. The canvas draws
 * one turn at a time; handed more, each run starts below everything the one before used.
 */
export function layoutGraph(nodes: GraphNode[], edges: GraphEdge[] = []): Layout {
  const positions: Record<string, Point> = {}
  const sizes: Record<string, Size> = {}
  const lines: Record<string, Line> = {}
  // shortcut: only a findings line between two boxes stacked next to each other opens the gap; one that skips a box crosses it.
  const found = (a: GraphNode, b: GraphNode) =>
    edges.some(
      e => e.findings !== undefined && [e.source, e.target].includes(a.id) && [e.source, e.target].includes(b.id),
    )
  const inside = insideOf(nodes)

  /** Size a box and place what is inside it: an agent is one node, the files of a message their box. */
  const box = (group: GraphNode): Size => {
    const held = inside.get(group.id) ?? []
    let size: Size
    if (group.kind === 'agent') size = { width: NODE_W, height: NODE_H }
    else if (held.length === 0)
      size = { width: NODE_W, height: FILES_HEAD } // ("6 files", folded)
    else {
      let y = FILES_HEAD
      for (const node of held) {
        positions[node.id] = { x: GROUP_PAD, y }
        y += FILE_H + IN_GAP
      }
      size = { width: NODE_W + 2 * GROUP_PAD, height: y - IN_GAP + GROUP_PAD }
    }
    sizes[group.id] = size
    return size
  }

  let top = 0
  for (const runId of new Set(nodes.map(n => n.runId))) {
    const own = nodes.filter(n => n.runId === runId)
    top += planAbove(own, top, positions)
    const agents = own.filter(n => n.kind === 'agent')
    const key = (agent: GraphNode) => agent.agentId ?? agent.id
    const parentOf = (agent: GraphNode) => (agent.data as Partial<AgentData>).parentId ?? null
    const roots = agents.filter(a => !agents.some(p => key(p) === parentOf(a)))
    // The shared places: discussions by their opener, in the order they began.
    const talks = own.filter(n => n.kind === 'discussion').sort(began)
    // One whose opener is not drawn stands by the turn's first agent.
    const opener = (talk: GraphNode) =>
      agents.some(a => key(a) === talk.agentId) ? talk.agentId : roots[0] && key(roots[0])
    const byId = new Map(own.map(n => [n.id, n]))
    // Everyone's card: beside the Lead - each side's, in a compare turn -, level with it, on a short line from it; what
    // hangs off the Lead starts under it.
    const everyone = everyoneCards(own, edges, agents, runId)

    /** The room everyone's card takes under the Lead's box, beside which it stands; none under any other. */
    const underEveryone = (agent: GraphNode) => {
      const card = everyone.find(([lead]) => lead === agent)?.[1]
      return card ? blockSize(card.data as SharedData).height + ROW_GAP : 0
    }

    /** Place an agent's box and, right of it, all that hangs off it; returns the height used. */
    const place = (agent: GraphNode, x: number, y: number): number => {
      positions[agent.id] = { x, y }
      const { width, height } = box(agent)
      const next = x + width + COL_GAP
      let under = height
      let below = y + underEveryone(agent)
      let before: GraphNode | null = null
      for (const one of talks.filter(t => opener(t) === key(agent))) {
        positions[one.id] = { x: next, y: below }
        below += NODE_H + ROW_GAP
        before = one
      }
      for (const child of agents.filter(a => parentOf(a) === key(agent) && a !== agent)) {
        if (before && found(before, child)) below += FOUND_GAP - ROW_GAP
        below += place(child, next, below) + ROW_GAP
        before = child
        // Your words sent into the answer it woke, and their files: under it, left of that answer's Orchestrator.
        for (const word of own.filter(n => n.into === key(child) && !n.parent)) {
          positions[word.id] = { x, y: y + under + ROW_GAP }
          under += ROW_GAP + heightOf(word, box)
        }
      }
      return Math.max(under, below - ROW_GAP - y)
    }

    let used = 0
    for (const root of roots) used += place(root, NODE_W + COL_GAP, top + used) + ROW_GAP
    for (const node of own) {
      if (node.kind === 'request') positions[node.id] ??= { x: 0, y: top }
      // A plan turn's plan stands under its request: at the turn's start.
      if (node.id === `plan:${runId}`) positions[node.id] = { x: 0, y: top + NODE_H + ROW_GAP }
    }
    // K-shared-bagli, batch-26: the cards - before what stands right of the turn, so that it stands right of them.
    // Everyone's beside the Lead. An agent's right of the turn level with its row: its line at the first height in its
    // box that crosses no box. Each card, where it would lie on a box or another card, moves right past it.
    // shortcut: a line that would still cross a box is not drawn (the card stays); route it round if that is met.
    used = sharedCards({ own, edges, positions, sizes, lines, byId, top }, everyone, used)
    used = besideTurn(own, talks, top, used, positions, sizes)
    const under = filesUnder(own, runId, top, positions, box)
    top += Math.max(under - top, used)
  }
  return { positions, sizes, lines }
}

/** What each box holds, by the box. */
function insideOf(nodes: GraphNode[]): Map<string, GraphNode[]> {
  const inside = new Map<string, GraphNode[]>()
  for (const node of nodes) {
    if (node.parent) inside.set(node.parent, [...(inside.get(node.parent) ?? []), node])
  }
  return inside
}

/** One turn as its cards are placed: its nodes (`own`, `byId`), where it starts, and the layout so far. */
interface Placing {
  own: GraphNode[]
  edges: GraphEdge[]
  positions: Record<string, Point>
  sizes: Record<string, Size>
  lines: Record<string, Line>
  byId: Map<string, GraphNode>
  top: number
}

/** The cards as they are put down, one after the other: those `taken`, and what a card is put and its line drawn with. */
interface Cards extends Placing {
  taken: (Point & Size)[]
  rectOf: (id: string) => Point & Size
  boxesBut: (...ids: string[]) => (Point & Size)[]
  put: (card: GraphNode, at: Point) => Point & Size
  lineOf: (card: GraphNode) => GraphEdge | undefined
  draw: (id: string, line: Line, ...but: string[]) => void
}

/**
 * Everyone's card - the Lead's, contracts/, decisions/, or only the way to all the shared files - with the Lead it stands
 * beside (of `agents`; none: no agent is drawn). A turn of several answers has one for each's Lead (21 Nov): found by its line,
 * as it keeps its own run's id.
 */
function everyoneCards(
  own: GraphNode[],
  edges: GraphEdge[],
  agents: GraphNode[],
  runId: string,
): [GraphNode | undefined, GraphNode][] {
  const first = own.find(n => n.kind === 'shared' && n.id === `shared:${runId}:top`)
  if (!agents.length) return first ? [[undefined, first]] : []
  const lineTo = (root: GraphNode) =>
    own.find(
      n =>
        n.kind === 'shared' &&
        n.id.endsWith(':top') &&
        edges.some(e => e.shared && e.source === root.id && e.target === n.id),
    )
  const pairs: [GraphNode, GraphNode][] = []
  for (const lead of agents) {
    const card = lineTo(lead) ?? (lead === agents[0] ? first : undefined)
    if (card) pairs.push([lead, card])
  }
  return pairs
}

/** The turn's cards placed (`everyone`: everyone's cards, each with its Lead); returns the height the turn uses, from `used`. */
function sharedCards(placing: Placing, everyone: [GraphNode | undefined, GraphNode][], used: number): number {
  const { own, edges, positions, sizes, lines, byId, top } = placing
  const cards = own.filter(n => n.kind === 'shared')
  if (!cards.length) return used
  const rectOf = (id: string) => ({ ...positions[id], ...(sizes[id] ?? { width: NODE_W, height: NODE_H }) })
  const placed = own.filter(n => positions[n.id] && !n.parent && n.kind !== 'shared')
  const boxesBut = (...ids: string[]) => placed.filter(n => !ids.includes(n.id)).map(n => rectOf(n.id))
  const taken: (Point & Size)[] = []
  const put = (card: GraphNode, at: Point): Point & Size => {
    const spot = { ...at, width: CARD_W, height: blockSize(card.data as SharedData).height }
    const hits = () => [...boxesBut(), ...taken].filter(b => overlaps(spot, b))
    for (let hit = hits(); hit.length; hit = hits()) spot.x = Math.max(...hit.map(b => b.x + b.width)) + CARD_GAP
    positions[card.id] = { x: spot.x, y: spot.y }
    sizes[card.id] = { width: CARD_W, height: spot.height }
    taken.push(spot)
    return spot
  }
  const lineOf = (card: GraphNode) => edges.find(e => e.target === card.id && e.shared)
  // (The card just put is where the line ends: not one it could cross.)
  const draw = (id: string, line: Line, ...but: string[]) => {
    if (!crosses(line, [...boxesBut(...but), ...taken.slice(0, -1)])) lines[id] = line
  }
  const laying: Cards = { ...placing, taken, rectOf, boxesBut, put, lineOf, draw }
  for (const [lead, card] of everyone) everyoneCard(laying, card, lead)
  const fromOf = (card: GraphNode) => byId.get(lineOf(card)?.source ?? '')
  const others = cards
    .filter(card => !everyone.some(([, one]) => one === card))
    .sort((a, b) => (positions[fromOf(a)?.id ?? '']?.y ?? Infinity) - (positions[fromOf(b)?.id ?? '']?.y ?? Infinity))
  agentCards(laying, others)
  return Math.max(used, ...taken.map(card => card.y + card.height - top))
}

/** Everyone's card: beside the Lead (`lead`), level with it. */
function everyoneCard(
  { positions, sizes, top, put, lineOf, rectOf, draw }: Cards,
  everyone: GraphNode,
  lead: GraphNode | undefined,
) {
  const spot = put(
    everyone,
    lead
      ? { x: positions[lead.id].x + (sizes[lead.id]?.width ?? NODE_W) + COL_GAP, y: positions[lead.id].y }
      : { x: NODE_W + COL_GAP, y: top },
  )
  // Its short line from the Lead's right edge, level with the card's name.
  const line = lineOf(everyone)
  if (line && positions[line.source]) {
    const from = rectOf(line.source)
    const y = spot.y + blockSize(everyone.data as SharedData).door
    draw(line.id, { x1: from.x + from.width, y1: y, x2: spot.x, y2: y }, line.source)
  }
}

// An agent's: right of all of it, one under the other. (One whose box is not drawn: there, with no line.)
function agentCards({ positions, top, taken, boxesBut, put, lineOf, rectOf, draw }: Cards, cards: GraphNode[]) {
  const x = Math.max(...[...boxesBut(), ...taken].map(b => b.x + b.width)) + COL_GAP
  let floor = top
  for (const card of cards) {
    const line = lineOf(card)
    const from = line && positions[line.source] ? rectOf(line.source) : null
    const { door } = blockSize(card.data as SharedData)
    const across =
      from &&
      requestLine(
        from,
        { x, y: floor + door - REQUEST_INSET, width: CARD_W, height: Infinity },
        [...boxesBut(line!.source), ...taken],
        0,
      )
    const spot = put(card, { x, y: across ? across.y1 - door : Math.max(floor, from?.y ?? top) })
    if (across) draw(line!.id, { ...across, x2: spot.x }, line!.source)
    floor = spot.y + spot.height + CARD_GAP
  }
}

/** What stands right of a turn's boxes and cards: `talks` not placed yet; returns the height the turn uses, from `used`. */
function besideTurn(
  own: GraphNode[],
  talks: GraphNode[],
  top: number,
  used: number,
  positions: Record<string, Point>,
  sizes: Record<string, Size>,
): number {
  // A shared place not placed by its opener: right of the turn.
  const unplaced = talks.filter(t => !positions[t.id])
  if (unplaced.length > 0) {
    const placed = own.filter(n => positions[n.id] && !n.parent)
    const x = Math.max(...placed.map(n => positions[n.id].x + (sizes[n.id]?.width ?? NODE_W))) + COL_GAP
    unplaced.forEach((talk, i) => (positions[talk.id] = { x, y: top + i * (NODE_H + ROW_GAP) }))
  }
  return used
}

/** How high a message, one of its files or their box is. */
const heightOf = (node: GraphNode, box: (group: GraphNode) => Size) =>
  node.kind === 'request' ? NODE_H : node.kind === 'files' ? box(node).height : FILE_H

/** The files of a turn's message placed under its request (and plan), with `box`; returns where the last of them ends. */
function filesUnder(
  own: GraphNode[],
  runId: string,
  top: number,
  positions: Record<string, Point>,
  box: (group: GraphNode) => Size,
): number {
  const plans = own.some(n => n.id === `plan:${runId}`) ? 2 : 1
  // The files of its message, under its request (and plan): one under the other, or their box.
  let under = top + plans * (NODE_H + ROW_GAP)
  for (const node of own.filter(n => n.kind === 'files' || (n.kind === 'attachment' && !n.parent))) {
    if (positions[node.id]) continue // (under the agent whose woken answer they were sent into)
    positions[node.id] = { x: 0, y: under }
    under += heightOf(node, box) + IN_GAP
  }
  return under
}

/** The approved plan a work turn carries out (`planned:`), over where its Lead stands; returns the room it takes. */
function planAbove(own: GraphNode[], top: number, positions: Record<string, Point>): number {
  const plan = own.find(n => n.id.startsWith('planned:'))
  if (!plan) return 0
  positions[plan.id] = { x: NODE_W + COL_GAP, y: top }
  return NODE_H + ROW_GAP
}

const overlaps = (a: Point & Size, b: Point & Size) =>
  a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height

/** Whether a straight line crosses any of the boxes (touching a box's edge is not crossing it). */
export function crosses(line: Line, boxes: (Point & Size)[]): boolean {
  const [left, right, top, bottom] = [
    Math.min(line.x1, line.x2),
    Math.max(line.x1, line.x2),
    Math.min(line.y1, line.y2),
    Math.max(line.y1, line.y2),
  ]
  return boxes.some(box => left < box.x + box.width && right > box.x && top < box.y + box.height && bottom > box.y)
}

export const REQUEST_INSET = 24
const REQUEST_STEP = 16

/**
 * One short straight line in the gap between two boxes, edge to edge: down (or up) where one stands over the other,
 * across where they stand side by side, at the first place along their shared span (from 70% of it - or `from` that
 * share of it) that crosses none of `boxes`. Null: no such place. (K-shared-bagli: an agent's line to its card, from
 * the top of the span.)
 * shortcut: boxes that overlap, or stand neither over nor beside each other, get no line.
 */
export function requestLine(a: Point & Size, b: Point & Size, boxes: (Point & Size)[], from = 0.7): Line | null {
  const down = b.y >= a.y + a.height || a.y >= b.y + b.height
  const across = b.x >= a.x + a.width || a.x >= b.x + b.width
  if (down === across) return null
  // Along the span both frames share (x for a line down, y for one across), keeping off their edges.
  const [lo, hi] = down
    ? [Math.max(a.x, b.x), Math.min(a.x + a.width, b.x + b.width)]
    : [Math.max(a.y, b.y), Math.min(a.y + a.height, b.y + b.height)]
  const [low, high] = [lo + REQUEST_INSET, hi - REQUEST_INSET]
  if (low > high) return null
  const first = Math.max(low, Math.min(high, lo + (hi - lo) * from))
  const tries = [...Array(Math.ceil((high - low) / REQUEST_STEP) + 1).keys()]
    .flatMap(i => [first - i * REQUEST_STEP, first + i * REQUEST_STEP])
    .filter(at => at >= low && at <= high)
  for (const at of tries) {
    const line = edgeToEdge(a, b, down, at)
    if (!crosses(line, boxes)) return line
  }
  return null
}

/** The straight line between two frames' facing edges at `at` along their shared span: `down`, or across. */
const edgeToEdge = (a: Point & Size, b: Point & Size, down: boolean, at: number): Line =>
  down
    ? { x1: at, y1: a.y < b.y ? a.y + a.height : a.y, x2: at, y2: a.y < b.y ? b.y : b.y + b.height }
    : { x1: a.x < b.x ? a.x + a.width : a.x, y1: at, x2: a.x < b.x ? b.x : b.x + b.width, y2: at }

/** A place inside a box of this size for a node of that size: the nearest to where it was. */
export function keepInside(position: Point, size: Size, within: Size, head = 0): Point {
  return {
    x: Math.max(0, Math.min(position.x, within.width - size.width)),
    // Never over the box's header: that is where it is folded and dragged from.
    y: Math.max(head, Math.min(position.y, within.height - size.height)),
  }
}

/** Two boxes one over the other (their columns meet): a line between them goes round their right. */
export const stacked = (s: Point & Size, t: Point & Size) => t.x < s.x + s.width && s.x < t.x + t.width

// How far a line round two cards' right goes out right of them.
export const ARC_HOOK = 40
/**
 * Where a line across bends (edges.tsx `LaneEdge`): just left of the column it goes to. Where the two ends are about
 * 21 px apart React Flow's 20 px stubs crossed and stepped back (21 Nov): a line that close is bent half way. (Only
 * rightward: a line drawn leftward keeps its bend, never under the cards.)
 */
export function bendOf(sourceX: number, targetX: number): { centerX: number; offset?: number } {
  const gap = targetX - sourceX
  if (gap > 0 && gap < DOOR_PAD) return { centerX: sourceX + gap / 2, offset: 0 }
  return { centerX: targetX - DOOR_PAD / 2 }
}
