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

/** Going down: from a row's foot to the next. */
export const STEP_DOWN = 64

/** Which way the work goes on the canvas: from the message down, or to its right. */
export type Direction = 'down' | 'right'
const NODE: Size = { width: NODE_W, height: NODE_H }

/**
 * A direction as the layout reads it: `main` is the way the work goes, `cross` the way what was opened together stands
 * side by side. The gaps between them: a step of the work, two of one step, two that a findings line joins.
 */
const axisOf = (direction: Direction) =>
  direction === 'down'
    ? {
        down: true,
        at: (main: number, cross: number): Point => ({ x: cross, y: main }),
        along: (size: Size) => size.height,
        across: (size: Size) => size.width,
        gap: STEP_DOWN,
        side: BESIDE,
        found: 100,
      }
    : {
        down: false,
        at: (main: number, cross: number): Point => ({ x: main, y: cross }),
        along: (size: Size) => size.width,
        across: (size: Size) => size.height,
        gap: COL_GAP,
        side: ROW_GAP,
        found: FOUND_GAP,
      }
type Axis = ReturnType<typeof axisOf>

/** Going down, how many agents stand side by side at most before the next go under them; and between two of them. */
const PER_ROW = 5
const BESIDE = 40
/** How many of them can be read side by side in so much of the turn's own width, a column for the lines past them beside. */
export const columnsIn = (width: number) =>
  Math.max(1, Math.min(PER_ROW, Math.floor((width + BESIDE / 2) / (NODE_W + BESIDE))))
/** `n` of them in rows of at most `columns`, as even as they come: six as three and three, not five and one. */
const perRow = (n: number, columns: number) => Math.ceil(n / Math.ceil(n / columns))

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
  /** Going down, what stands in a second row or later: whom it hangs off, and the free column its line goes down in. */
  gutters: Record<string, { from: string; x: number }>
}

type Line = { x1: number; y1: number; x2: number; y2: number }

/** Discussions in the order they began; one with no time on record keeps its place (a stable sort's tie). */
const began = (a: GraphNode, b: GraphNode) => (a.at && b.at ? a.at.localeCompare(b.at) : 0)

/** What is laid out so far, and what a tree is placed with. */
interface Laying {
  axis: Axis
  /** How many stand side by side at most, going down. */
  columns: number
  positions: Record<string, Point>
  gutters: Layout['gutters']
  box: (group: GraphNode) => Size
  /** Whether a findings line joins two. */
  found: (a: GraphNode, b: GraphNode) => boolean
  /** What stands in the step after an agent, in order: the discussions it opened, then its sub-agents. */
  nextOf: (agent: GraphNode) => GraphNode[]
  /** Your words sent into the answers an agent's report woke, and their files. */
  wordsOf: (agent: GraphNode) => GraphNode[]
  /** Everyone's card, beside a Lead. */
  cardOf: (agent: GraphNode) => Size | null
  /** Every node of the tree, in the order it was placed. */
  placed: string[]
}
/** How much of each way a part of the tree takes. */
interface Room {
  main: number
  cross: number
}

/** The sizes of an agent and of what stands beside it: how far they reach, and where each of its words goes. */
function besideAgent({ axis, box, wordsOf, cardOf }: Laying, agent: GraphNode) {
  const { down, along, across, side } = axis
  const size = box(agent)
  const card = down ? cardOf(agent) : null
  let cross = across(size) + (card ? COL_GAP + card.width : 0)
  let main = Math.max(along(size), card?.height ?? 0)
  const words = wordsOf(agent).map(word => {
    const [held, at] = [sizeOf(word, box), cross + side]
    cross = at + across(held)
    if (down) main = Math.max(main, held.height)
    return { word, at }
  })
  return { main, cross, words }
}

/** Place an agent's box and, a step on, all that hangs off it; returns the room it took. */
function place(laying: Laying, agent: GraphNode, main: number, cross: number): Room {
  const { axis, positions, placed, nextOf, cardOf } = laying
  const { down, at, gap, side } = axis
  const own = besideAgent(laying, agent)
  // (Going right, everyone's card stands beside the Lead, in the next column: what hangs off it starts under it.)
  const over = down ? 0 : (cardOf(agent)?.height ?? -side) + side
  const next = nextOf(agent)
  const rows = placeRows(laying, agent, next, main + own.main + gap, cross + over)
  // Going down, over the middle of what stands under it.
  const [first, last] = [next[0], next[rows.first - 1]].map(one => one && positions[one.id].x)
  const mine = down && next.length ? Math.max(cross, (first + last) / 2) : cross
  positions[agent.id] = at(main, mine)
  placed.push(agent.id)
  for (const { word, at: beside } of own.words) {
    positions[word.id] = at(main, mine + beside)
    placed.push(word.id)
  }
  return {
    main: next.length ? rows.end - main : own.main,
    cross: Math.max(mine - cross + own.cross, rows.wide - cross),
  }
}

/** `next` placed side by side from (`main`, `from`) - going down, in rows; returns how many are in the first, how far the
 *  widest reaches, and where the last ends. */
function placeRows(laying: Laying, agent: GraphNode, next: GraphNode[], main: number, from: number) {
  const { axis, columns, positions, gutters, placed, found } = laying
  const { down, at, along, across, gap, side } = axis
  const per = down ? perRow(next.length, columns) : Infinity
  // (As wide as its boxes, and one findings line between two of them.)
  const most = from + columns * (NODE_W + side) - side + (axis.found - side)
  const all = placed.length
  let [row, deep, cross, wide, count, first] = [main, 0, from, from - side, 0, next.length]
  next.forEach((one, i) => {
    if (count && found(next[i - 1], one)) cross += axis.found - side
    const since = placed.length
    let took: Room
    if (one.kind === 'discussion') {
      positions[one.id] = at(row, cross)
      placed.push(one.id)
      took = { main: along(NODE), cross: across(NODE) }
    } else took = place(laying, one, row, cross)
    if (count && (count === per || (down && cross + took.cross > most))) {
      first = Math.min(first, i)
      moveBy(laying, placed.slice(since), { x: from - cross, y: deep + gap })
      ;[row, deep, cross, count] = [row + deep + gap, 0, from, 0]
    }
    deep = Math.max(deep, took.main)
    wide = Math.max(wide, cross + took.cross)
    cross += took.cross + side
    count += 1
  })
  // Beside the lines that go down there within what it holds, never on one of them.
  const inner = placed.slice(all).flatMap(id => (gutters[id]?.x < from ? [gutters[id].x - 8] : []))
  for (const one of next.slice(first)) gutters[one.id] = { from: agent.id, x: Math.min(from - side / 2, ...inner) }
  return { first, wide, end: row + deep }
}

/** A part of the tree moved: to the row under. */
function moveBy({ positions, gutters }: Laying, ids: string[], by: Point) {
  for (const id of ids) {
    positions[id] = { x: positions[id].x + by.x, y: positions[id].y + by.y }
    if (gutters[id]) gutters[id].x += by.x
  }
}

/**
 * A turn's message, its plan and its files (of `own`), side by side, and a step on what the message started: `roots`.
 * An approved plan a work turn carries out (`planned:`) stands before its Lead. Returns where the turn starts now, and the
 * height used by its trees and by its `head` where that stands beside them.
 */
function placeTurn(laying: Laying, own: GraphNode[], roots: GraphNode[], top: number) {
  const { positions, box } = laying
  const { down, at, along, across, gap, side } = laying.axis
  const head = ['request', 'plan', 'file'].flatMap(part => own.filter(n => !n.parent && headPart(n) === part))
  const planned = own.find(n => n.id.startsWith('planned:'))
  const before = across(NODE) + side
  const start = (down ? 0 : top) + (planned ? before : 0)
  const lead = down ? top + Math.max(0, ...head.map(n => along(sizeOf(n, box)))) + gap : NODE_W + COL_GAP
  let [cross, end] = [start, lead]
  for (const root of roots) {
    const took = place(laying, root, lead, cross)
    cross += took.cross + side
    end = Math.max(end, lead + took.main + side)
  }
  const [first, last] = roots.length
    ? [roots[0], roots[roots.length - 1]].map(({ id }) => (down ? positions[id].x : positions[id].y))
    : [start, start]
  if (planned) positions[planned.id] = at(lead, first - before)
  let beside = down ? (first + last) / 2 : start
  for (const node of head) {
    positions[node.id] = at(down ? top : 0, beside)
    beside += across(sizeOf(node, box)) + (headPart(node) === 'file' ? IN_GAP : side)
  }
  return down ? { top, used: end - top, head: 0 } : { top: start, used: cross - start, head: beside - start }
}

/**
 * One block per run: the request, then the agent tree, a step of the work after the other - down, or to the right
 * (`direction`). Every agent is a small box. Those it opened stand in the next step, side by side in the order they
 * began, the discussions first - going down, at most `columns` in a row. What an agent shared (K-shared-bagli)
 * is a card right of the turn; everyone's beside the Lead. The canvas draws
 * one turn at a time; handed more, each run starts below everything the one before used.
 */
export function layoutGraph(
  nodes: GraphNode[],
  edges: GraphEdge[] = [],
  direction: Direction = 'right',
  columns = PER_ROW,
): Layout {
  const axis = axisOf(direction)
  const positions: Record<string, Point> = {}
  const sizes: Record<string, Size> = {}
  const lines: Record<string, Line> = {}
  const gutters: Layout['gutters'] = {}
  // shortcut: only a findings line between two boxes next to each other opens the gap; one that skips a box crosses it.
  const found = (a: GraphNode, b: GraphNode) =>
    edges.some(
      e => e.findings !== undefined && [e.source, e.target].includes(a.id) && [e.source, e.target].includes(b.id),
    )
  const inside = insideOf(nodes)

  /** Size a box and place what is inside it: an agent is one node, the files of a message their box. */
  const box = (group: GraphNode): Size => {
    const held = inside.get(group.id) ?? []
    let size: Size
    if (group.kind === 'agent') size = NODE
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
    // Everyone's card: beside the Lead - each side's, in a compare turn -, level with it, on a short line from it.
    const everyone = everyoneCards(own, edges, agents, runId)
    const kidsOf = (agent: GraphNode) => agents.filter(a => parentOf(a) === key(agent) && a !== agent)
    const laying: Laying = {
      axis,
      columns,
      positions,
      gutters,
      box,
      found,
      nextOf: agent => [...talks.filter(t => opener(t) === key(agent)), ...kidsOf(agent)],
      wordsOf: agent => kidsOf(agent).flatMap(child => own.filter(n => n.into === key(child) && !n.parent)),
      cardOf: agent => {
        const card = everyone.find(([lead]) => lead === agent)?.[1]
        return card ? { width: CARD_W, height: blockSize(card.data as SharedData).height } : null
      },
      placed: [],
    }

    const words = new Set(agents.flatMap(laying.wordsOf))
    const room = placeTurn(
      laying,
      own.filter(n => !words.has(n)),
      roots,
      top,
    )
    top = room.top
    let used = room.used
    // K-shared-bagli, batch-26: the cards - before what stands right of the turn, so that it stands right of them.
    // Everyone's beside the Lead. An agent's right of the turn level with its row: its line at the first height in its
    // box that crosses no box. Each card, where it would lie on a box or another card, moves right past it.
    // shortcut: a line that would still cross a box is not drawn (the card stays); route it round if that is met.
    used = sharedCards({ own, edges, positions, sizes, lines, byId, top }, everyone, used)
    used = besideTurn(own, talks, top, used, positions, sizes)
    top += Math.max(room.head, used)
  }
  return { positions, sizes, lines, gutters }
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

/** What a node is of the turn's message: the message itself, its plan or a file of it; null: none of it. */
const headPart = ({ id, kind }: GraphNode) =>
  kind === 'request'
    ? 'request'
    : id.startsWith('plan:')
      ? 'plan'
      : kind === 'files' || kind === 'attachment'
        ? 'file'
        : null

/** How big a message, its plan, one of its files or their box is. */
const sizeOf = (node: GraphNode, box: (group: GraphNode) => Size): Size =>
  node.kind === 'files' ? box(node) : node.kind === 'attachment' ? { width: NODE_W, height: FILE_H } : NODE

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

/** Two boxes of one step of the work (their columns meet; going down, their rows): a line between them goes round them. */
export const abreast = (s: Point & Size, t: Point & Size, down: boolean) =>
  down ? t.y < s.y + s.height && s.y < t.y + t.height : t.x < s.x + s.width && s.x < t.x + t.width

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
