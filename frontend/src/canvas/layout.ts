import { type CrewData, placesOf } from './bestWay'
import type { AgentData, GraphEdge, GraphNode } from './deriveGraph'
import {
  LEAST_ROW,
  STEP_W,
  TWO_STEPS,
  backRoom,
  crewOf,
  draggedLine,
  inRow,
  isMap,
  mapSize,
  planLayout,
} from './planLayout'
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
  step: '5 5',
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
// Room beside a box for a line that goes round it.
export const DOOR_PAD = 40
// K-shared-bagli, batch-26 (the user's): what an agent shared, noted and remembered is a small card - its width, a line
// for whose it is, a row for each thing, its padding and border - joined by a short line; the gap between two cards.
// (canvas.css draws them.)
export const CARD_W = 234
/** Going down it stands beside its agent, narrower, so that two agents with cards still go side by side on a small canvas;
 *  the next so close under it. Where fewer than `PER_ROW` have room it takes no width: under its agent (`UNDER_W`), right of
 *  the line that leaves its foot. */
const SIDE_W = 150
export const CARD_STEP = 14
const UNDER_X = NODE_W / 2 + 8
const UNDER_W = NODE_W - UNDER_X + 6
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
  /** Going down, the lines that go past a row of agents, by the line's id: each its way round them. */
  ways: Record<string, Way>
  /** Going down, the lines to and from those opened together that take more than one row, by the line's id: the corners. */
  trunks: Record<string, Point[]>
  groups: Group[]
}
/** Going down, those `next` that `from` opened, in more than one row, with all that stands there for them; and the free
 *  columns between them, last the one left of all. */
interface Group {
  from: string
  next: string[]
  holds: string[]
  gaps: number[]
}

/** A line's way round the boxes: so far under its source, up or down the free column at `x`, in so far over its target -
 *  a file's first out so far beside it, as the next file stands under it. */
export interface Way {
  beside?: number
  x: number
  under: number
  over: number
}
/** Going down, the free column left of the rows, by what stands in a second row or later. */
type Gutters = Record<string, number>

type Line = { x1: number; y1: number; x2: number; y2: number }

/** Discussions in the order they began; one with no time on record keeps its place (a stable sort's tie). */
const began = (a: GraphNode, b: GraphNode) => (a.at && b.at ? a.at.localeCompare(b.at) : 0)

/** What is laid out so far, and what a tree is placed with. */
interface Laying {
  axis: Axis
  /** How many stand side by side at most, going down. */
  columns: number
  positions: Record<string, Point>
  gutters: Gutters
  groups: Group[]
  box: (group: GraphNode) => Size
  /** Whether a findings line joins two. */
  found: (a: GraphNode, b: GraphNode) => boolean
  /** What stands in the step after an agent, in order: the discussions it opened, then its sub-agents. */
  nextOf: (agent: GraphNode) => GraphNode[]
  /** The answers that agents under this one woke together, in order: each after all of what is under it. */
  joinsOf: (agent: GraphNode) => GraphNode[]
  /** The agents whose reports woke an answer. */
  wakersOf: (answer: GraphNode) => GraphNode[]
  /** Your words, and their files, sent into the answers this agent's report woke, beside it - going down, into this
   *  answer, over it. */
  wordsOf: (agent: GraphNode) => GraphNode[]
  /** How high what stands beside an agent is: everyone's card by a Lead - going down, all its own, one under the other. */
  cardRoom: (agent: GraphNode) => number
  /** Going down, whether they stand under it: where fewer than five have room, or the lines to its row meet its sides. */
  cardsUnder: (agent: GraphNode) => boolean
  /** Every node of the tree, in the order it was placed. */
  placed: string[]
}
/** How much of each way a part of the tree takes. */
interface Room {
  main: number
  cross: number
}

/** A turn's message, its plan and its files, in the columns they stand in: each its own - going down, the files in one,
 *  or under the message where fewer than five have room. */
function headOf({ axis: { down }, columns }: Laying, own: GraphNode[]) {
  const under = down && columns < PER_ROW
  const order = under ? ['request', 'file', 'plan'] : ['request', 'plan', 'file']
  const nodes = order.flatMap(part => own.filter(n => !n.parent && headPart(n) === part))
  return nodes.reduce<GraphNode[][]>((stacks, node, i) => {
    const last = nodes[i - 1] && headPart(nodes[i - 1])
    if (down && headPart(node) === 'file' && (last === 'file' || (under && last === 'request')))
      stacks[stacks.length - 1].push(node)
    else stacks.push([node])
    return stacks
  }, [])
}
const stackAlong = ({ axis, box }: Laying, stack: GraphNode[]) =>
  stack.reduce((sum, node) => sum + axis.along(sizeOf(node, box)) + IN_GAP, -IN_GAP)
const placeStack = (laying: Laying, stack: GraphNode[], main: number, cross: number) =>
  stack.forEach((node, i) => {
    const over = i && stackAlong(laying, stack.slice(0, i)) + IN_GAP
    laying.positions[node.id] = laying.axis.at(main + over, cross)
  })

/** Going down, how much wider an agent's cards beside it make its place. */
const aside = ({ axis, cardsUnder, cardRoom }: Laying, one: GraphNode) =>
  axis.down && !cardsUnder(one) && cardRoom(one) ? CARD_GAP + SIDE_W : 0

/** The sizes of an agent and of what stands beside it: how far they reach, and where each of its words goes. */
function besideAgent(laying: Laying, agent: GraphNode) {
  const { axis, box, wordsOf, cardRoom, cardsUnder } = laying
  const { down, along, across, side } = axis
  const size = box(agent)
  let cross = across(size)
  const main = along(size)
  if (down) {
    const cards = cardRoom(agent)
    const deep = cardsUnder(agent) ? main + (cards && CARD_STEP + cards) : Math.max(main, cards)
    return { main: deep, cross: cross + aside(laying, agent), words: [] }
  }
  const words = wordsOf(agent).map(word => {
    const at = cross + side
    cross = at + across(sizeOf(word, box))
    return { word, at }
  })
  return { main, cross, words }
}

/** Going down, your words sent into this answer from `y`, their files close under them; returns where the answer starts:
 *  a step under the last, or at `y`. */
function placeWords({ axis, positions, placed, box, wordsOf }: Laying, answer: GraphNode, y: number) {
  const words = axis.down ? wordsOf(answer) : []
  let foot = y
  for (const word of words) {
    positions[word.id] = { x: 0, y: foot }
    placed.push(word.id)
    foot += sizeOf(word, box).height + IN_GAP
  }
  return { words, main: words.length ? foot - IN_GAP + axis.gap : y }
}

/** Place an agent's box and, a step on, all that hangs off it; returns the room it took. */
function place(laying: Laying, agent: GraphNode, start: number, cross: number): Room {
  const { axis, positions, placed, nextOf, cardRoom } = laying
  const { down, at, gap, side } = axis
  const { words, main } = placeWords(laying, agent, start)
  const own = besideAgent(laying, agent)
  // (Going right, everyone's card stands beside the Lead, in the next column: what hangs off it starts under it.)
  const beside = down ? 0 : cardRoom(agent)
  const over = beside && beside + side
  const next = nextOf(agent)
  const since = placed.length
  const rows = placeRows(laying, agent, next, main + own.main + gap, cross + over)
  const joined = placeJoins(laying, agent, since, next.length ? rows.end : main + own.main, cross + over)
  // Going down, over the middle of what stands under it.
  const under = next.length ? [next[0], next[rows.first - 1]] : joined.answers.slice(0, 1)
  const [first, last] = [under[0], under[under.length - 1]].map(one => one && positions[one.id].x)
  const mine = down && under.length ? Math.max(cross, (first + last) / 2) : cross
  positions[agent.id] = at(main, mine)
  placed.push(agent.id)
  for (const word of words) positions[word.id].x = mine
  for (const { word, at: beside } of own.words) {
    positions[word.id] = at(main, mine + beside)
    placed.push(word.id)
  }
  return {
    main: joined.end - start,
    cross: Math.max(mine - cross + own.cross, rows.wide + joined.moved - cross, joined.wide - cross),
  }
}

/** The answers several agents under `agent` woke together, each a step after all placed since `since` (which ends at `end`),
 *  going down in the middle of those that woke it (right: in the first one's row): moved there, or - where it is the wider one - they are. */
function placeJoins(laying: Laying, agent: GraphNode, since: number, end: number, from: number) {
  const { axis, positions, placed, joinsOf, wakersOf } = laying
  const { down, at, gap } = axis
  const crossOf = (one: GraphNode) => (down ? positions[one.id].x : positions[one.id].y)
  const answers = joinsOf(agent)
  let [moved, wide] = [0, from]
  for (const answer of answers) {
    const before = placed.slice(since)
    const took = place(laying, answer, end + gap, from)
    const by = wakersOf(answer)
      .filter(one => before.includes(one.id))
      .map(crossOf)
    // (Going right in the first one's row: in the middle it would stand in the way of the others' cards.)
    const middle = down ? (Math.min(...by) + Math.max(...by)) / 2 : by[0]
    const shift = by.length ? middle - crossOf(answer) : 0
    if (shift > 0) moveBy(laying, placed.slice(since + before.length), at(0, shift))
    else if (shift < 0) {
      moveBy(laying, before, at(0, -shift))
      moved -= shift
      wide -= shift
    }
    wide = Math.max(wide, from + Math.max(shift, 0) + took.cross)
    end += gap + took.main
  }
  return { answers, end, moved, wide }
}

/** `next` placed side by side from (`main`, `from`) - going down, in rows; returns how many are in the first, how far the
 *  widest reaches, and where the last ends. */
function placeRows(laying: Laying, agent: GraphNode, next: GraphNode[], main: number, from: number) {
  const { axis, columns, positions, gutters, groups, placed, found } = laying
  const { down, at, along, across, gap, side } = axis
  const per = down ? perRow(next.length, columns) : Infinity
  // (As wide as its boxes with their cards, and one findings line between two of them.)
  let most = from + columns * (NODE_W + side) - side + (axis.found - side)
  const all = placed.length
  let [row, deep, cross, wide, count, first] = [main, 0, from, from - side, 0, next.length]
  next.forEach((one, i) => {
    if (count && found(next[i - 1], one)) cross += axis.found - side
    most += aside(laying, one)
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
  const holds = placed.slice(all)
  const inner = holds.flatMap(id => (gutters[id] < from ? [gutters[id] - 8] : []))
  for (const one of next.slice(first)) gutters[one.id] = Math.min(from - side / 2, ...inner)
  if (first < next.length) groups.push({ from: agent.id, next: next.map(n => n.id), holds, gaps: [] })
  return { first, wide, end: row + deep }
}

/** A part of the tree moved: to the row under. */
function moveBy({ positions, gutters }: Laying, ids: string[], by: Point) {
  for (const id of ids) {
    positions[id] = { x: positions[id].x + by.x, y: positions[id].y + by.y }
    if (gutters[id] !== undefined) gutters[id] += by.x
  }
}

/**
 * A turn's message, its plan and its files (of `own`), side by side (`headOf`), and a step on what the message
 * started: `roots`. An approved plan a work turn carries out (`planned:`) stands before its Lead. Returns where the turn starts now, and the height used by its trees and by its `head` where that stands beside them.
 */
function placeTurn(laying: Laying, own: GraphNode[], roots: GraphNode[], top: number) {
  const { positions, box } = laying
  const { down, at, across, gap, side } = laying.axis
  const head = headOf(laying, own)
  const planned = own.find(n => n.id.startsWith('planned:'))
  const before = across(NODE) + side
  const start = (down ? 0 : top) + (planned ? before : 0)
  const lead = down ? top + Math.max(0, ...head.map(stack => stackAlong(laying, stack))) + gap : NODE_W + COL_GAP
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
  for (const stack of head) {
    placeStack(laying, stack, down ? top : 0, beside)
    beside += across(sizeOf(stack[0], box)) + (headPart(stack[0]) === 'file' ? IN_GAP : side)
  }
  return down ? { top, used: end - top, head: 0 } : { top: start, used: cross - start, head: beside - start }
}

/**
 * One block per run: the request, then the agent tree, a step of the work after the other - down, or to the right
 * (`direction`). Every agent is a small box. Those it opened stand in the next step, side by side in the order they
 * began, the discussions first - going down, at most `columns` in a row. What an agent shared (K-shared-bagli)
 * is a card right of the turn - going down, beside its agent; everyone's beside the Lead. The canvas draws
 * one turn at a time; handed more, each run starts below everything the one before used.
 */
export function layoutGraph(nodes: GraphNode[], edges: GraphEdge[], direction: Direction, columns = PER_ROW): Layout {
  const axis = axisOf(direction)
  const positions: Record<string, Point> = {}
  const sizes: Record<string, Size> = {}
  const lines: Record<string, Line> = {}
  const gutters: Gutters = {}
  const groups: Group[] = []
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

  // (One turn's at a time, as the canvas draws it.)
  if (isMap(nodes)) {
    const size = (node: GraphNode) => {
      if (node.kind === 'crew') sizes[node.id] = placesOf(node.data as CrewData, axis.down).size
      return sizes[node.id] ?? (node.kind === 'agent' ? box(node) : sizeOf(node, box))
    }
    return planLayout(nodes, edges, direction, columns, { sizeOf: size, positions, sizes })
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
    // Everyone's card: beside the Lead, level with it, on a short line from it. Going
    // down each agent's is beside its own box too: right of the turn its line would run through those beside it, and under
    // its box the lines of the work would run behind it.
    const besides = besideCards(own, edges, agents, runId, axis.down)
    const openedBy = (agent: GraphNode) => agents.filter(a => parentOf(a) === key(agent) && a !== agent)
    const { wakersOf, joinOf } = joinsIn(agents, key, parentOf)
    const nextOf = (agent: GraphNode) => [
      ...talks.filter(t => opener(t) === key(agent)),
      ...openedBy(agent).filter(a => !joinOf.has(a)),
    ]
    const inRows = new Set(agents.map(nextOf).flatMap(next => (next.length > columns ? next : [])))
    const cardsUnder = (agent: GraphNode) => columns < PER_ROW || inRows.has(agent)
    const laying: Laying = {
      axis,
      columns,
      positions,
      gutters,
      groups,
      box,
      found,
      nextOf,
      cardsUnder,
      joinsOf: agent => agents.filter(a => joinOf.get(a) === agent),
      wakersOf,
      wordsOf: agent =>
        (axis.down ? [agent] : openedBy(agent)).flatMap(one => own.filter(n => n.into === key(one) && !n.parent)),
      cardRoom: agent =>
        besides
          .filter(([lead]) => lead === agent)
          .reduce((sum, [, card]) => sum + (sum && CARD_STEP) + blockSize(card.data as SharedData).height, 0),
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
    used = sharedCards({ own, edges, positions, sizes, lines, byId, top }, besides, used, axis.down && cardsUnder)
    used = besideTurn(own, talks, top, used, positions, sizes)
    top += Math.max(room.head, used)
  }
  if (!axis.down) return { positions, sizes, lines, ways: {}, trunks: {}, groups }
  const { byId } = boxesOf(nodes, edges, { positions, sizes })
  for (const group of groups) group.gaps = gapsOf(group.holds.flatMap(id => byId.get(id) ?? []))
  const trunks = trunksOf(nodes, edges, { positions, sizes, groups })
  return { positions, sizes, lines, ways: waysOf(nodes, edges, { positions, sizes, gutters, trunks }), trunks, groups }
}

/** The answers several agents woke together, each with the agent it is laid out from: the nearest all of those come from. */
function joinsIn(
  agents: GraphNode[],
  key: (agent: GraphNode) => string,
  parentOf: (agent: GraphNode) => string | null,
) {
  const byKey = new Map(agents.map(a => [key(a), a]))
  const wakersOf = (answer: GraphNode) =>
    ((answer.data as Partial<AgentData>).wokenBy ?? []).flatMap(id => byKey.get(id) ?? [])
  const joinOf = new Map<GraphNode, GraphNode>()
  /** An agent and those it comes from, nearest first. */
  const lineage = (agent: GraphNode | undefined, seen: GraphNode[] = []): GraphNode[] =>
    !agent || seen.includes(agent)
      ? seen
      : lineage(joinOf.get(agent) ?? byKey.get(parentOf(agent) ?? ''), [...seen, agent])
  // (In the order they began: those that woke one are placed before it.)
  for (const answer of agents) {
    const lines = wakersOf(answer).map(one => lineage(one))
    const from = lines.length > 1 && lines[0].find(one => lines.every(line => line.includes(one)))
    if (from && from !== answer) joinOf.set(answer, from)
  }
  return { wakersOf, joinOf }
}

/** How near the edge of the stage a node may be and still count as in view. */
export const EDGE = 8
/** As close as the canvas goes by itself. */
export const FIT_MAX_ZOOM = 1.25
/** The least a picture is drawn at by itself where that brings all its width in: under it names cannot be read. */
export const LEAST_ZOOM = 0.55
/** The least a box's words are read at: a request of several answers, or a map of steps, is not drawn smaller by itself
 *  (viewport.ts `newestEnd`). */
export const READ_ZOOM = 0.7
/** How far the room may change before the rows do. */
const STEADY = 24

/**
 * Going down, how many stand side by side at most in this room: as many as were opened together where all of it is still
 * read so, else as many - two at least, where two can be read - as draw it largest. `now`, while the room is about the same.
 */
export function bestColumns(nodes: GraphNode[], edges: GraphEdge[], room: Size, now: number): number {
  const best = isMap(nodes) ? mapColumns(nodes, edges) : largest(nodes, edges, room)
  return [-STEADY, 0, STEADY].some(by => best(room.width + by) === now) ? now : best(room.width)
}

/** Of a map: as many steps in a row as its rows have room for, `LEAST_ROW` at least - what does not fit is looked at in
 *  parts; and 1 where the message has none beside the Orchestrator, or two steps none beside each other: it stands over it. */
function mapColumns(nodes: GraphNode[], edges: GraphEdge[]) {
  const lead = nodes.find(node => node.kind === 'agent')
  const steps = nodes.filter(inRow)
  const reach = (own: GraphNode[], columns: number) => reachOf(own, layoutGraph(own, edges, 'down', columns)).width
  const map = nodes.filter(node => node === lead || inRow(node) || node.kind === 'goal')
  const rows = [5, 4, LEAST_ROW].map(columns => [columns, reach(map, columns)])
  const head = nodes.filter(node => node === steps[0] || !(inRow(node) || node.kind === 'goal'))
  const least = Math.max(reach(head, LEAST_ROW), TWO_STEPS)
  return (width: number): number => {
    const room = (width - 2 * EDGE) / LEAST_ZOOM
    return least > room ? 1 : (rows.find(([, wide]) => wide <= room)?.[0] ?? LEAST_ROW)
  }
}

function largest(nodes: GraphNode[], edges: GraphEdge[], room: Size) {
  const pictures = Array.from({ length: PER_ROW }, (_, i) => {
    const layout = layoutGraph(nodes, edges, 'down', i + 1)
    return { ...reachOf(nodes, layout), groups: layout.groups.length }
  })
  return (width: number): number => {
    const wide = (columns: number) => (width - 2 * EDGE) / pictures[columns - 1].width
    const zoom = (columns: number) =>
      Math.min(wide(columns), (room.height - 2 * EDGE) / pictures[columns - 1].height, FIT_MAX_ZOOM)
    // (With their cards under them if need be.)
    const oneRow = [PER_ROW, PER_ROW - 1].find(columns => !pictures[columns - 1].groups && wide(columns) >= LEAST_ZOOM)
    if (oneRow) return oneRow
    const readable = Array.from({ length: PER_ROW - 1 }, (_, i) => i + 2).filter(columns => wide(columns) >= LEAST_ZOOM)
    // (Of two as large the one with more side by side.)
    return readable.reduce((most, columns) => (zoom(columns) >= zoom(most) * 0.98 ? columns : most), readable[0] ?? 1)
  }
}

/** How far left of the boxes, and over them, the lines beside them go - on a map with what one says. */
export const nearest = (nodes: GraphNode[], { ways, trunks }: Pick<Layout, 'ways' | 'trunks'>): Point => {
  const corners = Object.values(trunks).flat()
  const left = Math.min(...Object.values(ways).map(way => way.x), ...corners.map(p => p.x))
  return { x: left - (isMap(nodes) ? SAID / 2 : EDGE), y: Math.min(...corners.map(p => p.y)) }
}
/** How far right of the boxes, and under them, a line that goes back to an earlier step runs, with what it says - and one
 *  from an agent of a step to another. */
export const farthest = (nodes: GraphNode[], { positions, trunks }: Pick<Layout, 'positions' | 'trunks'>): Point => {
  const corners = Object.values(trunks).flat()
  const beside = nodes.flatMap(node => (backRoom(node) ? [positions[node.id].x + STEP_W + backRoom(node)] : []))
  return { x: Math.max(...beside, ...corners.map(p => p.x + SAID / 2)), y: Math.max(...corners.map(p => p.y)) }
}
const SAID = 72

/** How much of the canvas a layout takes, the lines beside its rows with it. */
function reachOf(nodes: GraphNode[], { positions, sizes, ways, trunks }: Layout): Size {
  const boxes = nodes
    .filter(n => !n.parent && positions[n.id])
    .map(n => ({ ...positions[n.id], ...(sizes[n.id] ?? sizeOf(n, () => NODE)) }))
  const near = nearest(nodes, { ways, trunks })
  const left = Math.min(...boxes.map(b => b.x), near.x)
  const top = Math.min(...boxes.map(b => b.y), near.y)
  const far = isMap(nodes) ? farthest(nodes, { positions, trunks }) : { x: -Infinity, y: -Infinity }
  return {
    width: Math.max(far.x, ...boxes.map(b => b.x + b.width)) - left,
    height: Math.max(far.y, ...boxes.map(b => b.y + b.height)) - top,
  }
}

/** How far over a box a line turns in to it (half of DOOR_PAD: `bendOf`), and under one it turns out to a column. */
const DOOR = DOOR_PAD / 2
const OUT = STEP_DOWN - DOOR - 8
/** How far a line that is not its opener's runs beside that one: on none of its turns. */
const ASIDE = 8
/** And findings beside talk, whose colours would mix. */
const APART = 6

/** An agent's line to the one whose file it waits for (by its id). */
export const isWait = (e: GraphEdge) => e.id.startsWith('waits:')

/** `card`: how much of its height is under its box: its cards beside it where they reach lower - of your words, their files. */
type Box = Point & Size & { n: GraphNode; card: number }

/** The corners of a line out of a box's foot, across at `under` to `x`, along it, and across at `over` into a box's top. */
export const cornersOf = (from: Point, to: Point, { x, under, over }: Way): Point[] => [
  from,
  { x: from.x, y: from.y + under },
  { x, y: from.y + under },
  { x, y: to.y - over },
  { x: to.x, y: to.y - over },
  to,
]
const clearOf = (points: Point[], boxes: (Point & Size)[]) =>
  points.slice(1).every((p, i) => !crosses({ x1: points[i].x, y1: points[i].y, x2: p.x, y2: p.y }, boxes))

/** A line between two agents - talk, findings, a wait, a member's to its discussion -, not one from what opened its target. */
const isBetween = (e: GraphEdge, s: Box, t: Box) =>
  !(t.n.kind === 'discussion' && t.n.agentId === s.n.agentId) && (!!e.talk || e.findings !== undefined || isWait(e))

/** Whether a line needs no way of its own: as it is drawn without one it runs through none of `boxes`, nor along an
 *  opener's (one between two agents would). */
function straightOn(e: GraphEdge, s: Box, t: Box, boxes: Box[]) {
  const between = isBetween(e, s, t)
  if (!abreast(s, t, true)) {
    const [from, to] = [footOf(s), topOf(t)]
    return !between && clearOf([from, { x: from.x, y: to.y - DOOR }, { x: to.x, y: to.y - DOOR }, to], boxes)
  }
  // (Talk goes round their feet; findings go straight across, to the one beside.)
  if (e.talk || isWait(e)) return !boxes.some(b => b.card && abreast(b, s, true))
  const [x1, x2] = [Math.min(s.x + s.width, t.x + t.width), Math.max(s.x, t.x)]
  return between && !crosses({ x1, y1: s.y + 1, x2, y2: s.y + 1 }, boxes)
}
const footOf = (box: Point & Size): Point => ({ x: box.x + box.width / 2, y: box.y + box.height })
const topOf = (box: Point & Size): Point => ({ x: box.x + box.width / 2, y: box.y })

/** Where a file's line leaves: at its side, clear of its box of files too. */
const sideOf = (s: Box): Pick<Way, 'beside'> =>
  s.n.kind === 'attachment' ? { beside: (s.n.parent ? GROUP_PAD : 0) + DOOR - ASIDE } : {}

/** The way round `all` boxes: the shortest of one straight down, those in `columns`, and - two of one row - beside its target.
 *  A line of the work (`lane`) keeps clear of those between two agents, and takes the last of `columns` only where no other is free.
 *  shortcut: where every one is crossed (a tall card of an old chat between two rows) it goes in the last, the outermost. */
function wayRound(s: Box, t: Box, columns: number[], all: Box[], lane?: number): Way {
  // (A file leaves its message's box of them through that box.)
  const boxes = all.filter(b => b.n.id !== s.n.parent)
  const side = sideOf(s)
  const to = topOf(t)
  const from = side.beside ? { x: s.x + s.width + side.beside, y: s.y + s.height / 2 } : footOf(s)
  const rowOf = (r: Box) => all.filter(b => b.n.kind !== 'shared' && b.y < r.y + r.height && r.y < b.y + b.height)
  // (Under every file of its message.)
  const row = [s, ...all.filter(b => side.beside && b.n.kind === 'attachment' && b.x === s.x && b.n.into === s.n.into)]
  const foot = Math.max(...row.flatMap(rowOf).map(b => b.y + b.height), s.y + s.height)
  const near = lane === undefined ? -ASIDE : 0
  const under = foot + OUT + near + (lane ?? 0) - from.y
  const over = to.y - Math.min(to.y, ...rowOf(t).map(b => b.y)) + DOOR + near
  const far = (x: number) => Math.abs(from.x - x) + Math.abs(to.x - x)
  const doors = abreast(s, t, true) ? [t.x - DOOR + ASIDE, t.x + t.width + DOOR - ASIDE] : []
  // (Straight down a line of the work would need no way.)
  const x = (lane === undefined ? [from.x, ...columns, ...doors] : columns.slice(0, -1))
    .sort((a, b) => far(a) - far(b))
    .find(x => clearOf(cornersOf(from, to, { x, under, over }), boxes))
  // (Drawn from the box's own foot, its card under that.)
  return { ...side, x: x ?? columns[columns.length - 1], under: under + s.card, over }
}

/** Every node as the lines meet it, by its id; and those that no line may run through. */
function boxesOf(nodes: GraphNode[], edges: GraphEdge[], { positions, sizes }: Pick<Layout, 'positions' | 'sizes'>) {
  // (An agent and its cards beside it are one, your words and the files under them too: the lines go on from under those.)
  const cards = edges.filter(e => e.shared && positions[e.target])
  const under = (n: GraphNode) => {
    const message = n.parent ? undefined : messageOf(nodes, n)
    return message && positions[message.id]?.x === positions[n.id]?.x ? message : undefined
  }
  const rectOf = (n: GraphNode): Box => {
    const [at, corner] = [positions[n.id], n.parent ? positions[n.parent] : { x: 0, y: 0 }]
    const { width, height } = sizes[n.id] ?? sizeOf(n, () => NODE)
    const files = n.kind === 'request' ? nodes.filter(one => under(one) === n) : []
    const card =
      Math.max(
        0,
        ...cards
          .filter(e => e.source === n.id)
          .map(({ target }) => positions[target].y + sizes[target].height - at.y - height),
      ) + files.reduce((sum, one) => sum + IN_GAP + sizeOf(one, box => sizes[box.id]).height, 0)
    // (A card beside its agent with its short line.)
    const by = cards.find(e => e.target === n.id)
    const line = by && at.x >= positions[by.source].x + NODE_W ? CARD_GAP : 0
    return { n, x: at.x + corner.x - line, y: at.y + corner.y, width: width + line, height: height + card, card }
  }
  const byId = new Map(nodes.filter(n => positions[n.id]).map(n => [n.id, rectOf(n)]))
  return { byId, boxes: [...byId.values()].filter(b => !b.n.parent && !under(b.n)) }
}

/** The free columns between the boxes, and last the one left of all. */
const gapsOf = (boxes: Box[]) => {
  const beside = boxes.flatMap(sidesOf)
  const [left, right] = [Math.min(...boxes.map(b => b.x)), Math.max(...boxes.map(b => b.x + b.width))]
  return [...new Set(beside.filter(x => x > left && x < right)), left - BESIDE / 2]
}
const sidesOf = (b: Box) => [b.x - BESIDE / 2, b.x + b.width + BESIDE / 2]

/** Where on its side the line to a box meets it, and the line from it; how far beside the first in a gap those to one
 *  answer run, and to another.
 *  shortcut: a third answer's run on the first's - widen the gap if that is met. */
const [SIDE_IN, SIDE_OUT, OUT_LANES] = [26, 54, [10, -10]]
/** A line of the work, with nothing of its own to say but its state: not talk, findings, a wait, a card's, a plan's or a file's. */
const isWork = (e: GraphEdge) => !e.talk && e.findings === undefined && !isWait(e) && !e.shared && !e.plan && !e.handed

/** The way from the side of `box` (`at` so far down it) by the nearest free column, `shift` beside it, to the `end` over or
 *  under all of its group: on to that along `rail`. */
function trunkOf(
  { holds, gaps }: Group,
  boxes: Box[],
  { box, at, shift, end, rail }: { box: Box; at: number; shift: number; end: Point; rail: number },
): Point[] | undefined {
  // (Right under or over it, the next step: straight, as any other line.)
  const [middle, near] = [box.x + box.width / 2, end.y < box.y ? box.y : box.y + box.height]
  if (middle === end.x && Math.abs(end.y - near) <= STEP_DOWN) return undefined
  const y = box.y + at
  const ways = (columns: number[]) =>
    columns.map((column): Point[] => {
      const x = column + shift
      const side = x < middle ? box.x : box.x + box.width
      return [{ x: side, y }, { x, y }, { x, y: rail }, { x: end.x, y: rail }, end]
    })
  const free = (some: Point[][]) =>
    some.filter(way => clearOf(way, boxes)).sort((one, other) => lengthOf(one) - lengthOf(other))[0]
  // (Past another answer that stands between: over it, and down beside it.)
  const past = () => {
    const others = boxes.filter(b => b.y > box.y + box.height && b.y < end.y && !holds.includes(b.n.id))
    return others.flatMap(other => {
      const over = other.y - DOOR - ASIDE
      return ways(gaps).flatMap(([side, turn]) =>
        sidesOf(other).map(x => [
          ...[side, turn, { x: turn.x, y: over }, { x, y: over }],
          ...[{ x, y: rail }, { x: end.x, y: rail }, end],
        ]),
      )
    })
  }
  return free(ways(gaps.slice(0, -1))) ?? free(past()) ?? free(ways(sidesOf(box))) ?? free(ways(gaps.slice(-1)))
}

/**
 * The lines of each of `groups`, as they stand: down one trunk in the gap between their columns, a short branch to the
 * side of each; beside it another, from the side of each whose report woke an answer after them, down to that. None for one
 * right under its opener or over its answer, nor for one that finds no free way (its box was dragged where others stand):
 * drawn as any other line.
 */
function trunksOf(
  nodes: GraphNode[],
  edges: GraphEdge[],
  { positions, sizes, groups }: Pick<Layout, 'positions' | 'sizes' | 'groups'>,
): Layout['trunks'] {
  const trunks: Layout['trunks'] = {}
  if (!groups.length) return trunks
  const { byId, boxes } = boxesOf(nodes, edges, { positions, sizes })
  const isPlace = (id: string) => byId.get(id)?.n.kind === 'discussion'
  for (const group of groups) {
    const { from, next, holds } = group
    const [opener, tops] = [byId.get(from), next.flatMap(id => byId.get(id)?.y ?? [])]
    const into = edges.filter(e => e.source === from && next.includes(e.target) && (isWork(e) || isPlace(e.target)))
    for (const e of opener ? into : []) {
      const [foot, box] = [footOf(opener!), byId.get(e.target)!]
      const line = trunkOf(group, boxes, { box, at: SIDE_IN, shift: 0, end: foot, rail: Math.min(...tops) - DOOR })
      // (Drawn from the opener's own foot, its card under that.)
      if (line) trunks[e.id] = [...line.slice(0, -1), { x: foot.x, y: foot.y - opener!.card }].reverse()
    }
    const out = edges.filter(
      e => isWork(e) && next.includes(e.source) && !holds.includes(e.target) && byId.has(e.target),
    )
    const answers = [...new Set(out.map(e => e.target))]
    for (const e of out) {
      const [box, answer] = [byId.get(e.source)!, byId.get(e.target)!]
      const shift = OUT_LANES[answers.indexOf(e.target) % OUT_LANES.length]
      const line = trunkOf(group, boxes, { box, at: SIDE_OUT, shift, end: topOf(answer), rail: answer.y - DOOR })
      if (line) trunks[e.id] = line
    }
  }
  return trunks
}
const lengthOf = (line: Point[]) =>
  line.slice(1).reduce((sum, p, i) => sum + Math.abs(p.x - line[i].x) + Math.abs(p.y - line[i].y), 0)

/**
 * Going down, the way of every line that would run through a box: out under its row, up or down the nearest free column,
 * and in over its target's row. Lines of the work go between the boxes, those into one box together; lines between two
 * agents beside the rows their ends stand in, or beside all of them.
 */
function waysOf(
  nodes: GraphNode[],
  edges: GraphEdge[],
  { positions, sizes, gutters, trunks }: Pick<Layout, 'positions' | 'sizes' | 'trunks'> & { gutters: Gutters },
): Layout['ways'] {
  const { byId, boxes } = boxesOf(nodes, edges, { positions, sizes })
  // (The free columns: left of the rows, and of your words over an answer - their files' lines go down at the right.)
  const words = boxes.filter(b => b.n.into).map(b => b.x - BESIDE / 2)
  const beside = [...Object.values(gutters), ...words]
  const outer = Math.min(...beside, ...boxes.map(b => b.x - BESIDE / 2))
  const columns = [...beside, outer].map(x => x - ASIDE)
  const apart = columns.map(x => x - APART)
  const gaps = gapsOf(boxes)
  const into: string[] = []
  /** Those into one box together, beside those into another.
   *  shortcut: three beside each other in a gap; a fourth box's run on the first's - widen the gap if that is met. */
  const laneOf = (target: string) => {
    if (!into.includes(target)) into.push(target)
    return into.indexOf(target) % 3
  }
  const ways: Layout['ways'] = {}
  for (const e of edges) {
    const [s, t] = [byId.get(e.source), byId.get(e.target)]
    if (e.shared || e.plan || trunks[e.id] || !s || !t) continue
    if (s.n.kind !== 'attachment' && straightOn(e, s, t, boxes)) continue
    if (s.n.kind === 'attachment' || isBetween(e, s, t)) {
      ways[e.id] = wayRound(s, t, e.findings === undefined ? columns : apart, boxes)
      continue
    }
    const lane = laneOf(e.target)
    ways[e.id] = wayRound(
      s,
      t,
      gaps.map(x => x + [0, ASIDE, -ASIDE][lane]),
      boxes,
      lane * APART,
    )
  }
  return ways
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
  put: (card: GraphNode, at: Point, width?: number) => Point & Size
  lineOf: (card: GraphNode) => GraphEdge | undefined
  draw: (id: string, line: Line, ...but: string[]) => void
}

/**
 * What stands beside an agent's box, on a line from it. Everyone's card - the Lead's, contracts/, decisions/, or only the way to all the shared files - with the Lead it stands
 * beside (of `agents`; none: no agent is drawn). A turn of several answers has one for each's Lead (21 Nov): found by its line,
 * as it keeps its own run's id. Going `down`, an agent's own cards with that agent.
 */
function besideCards(
  own: GraphNode[],
  edges: GraphEdge[],
  agents: GraphNode[],
  runId: string,
  down: boolean,
): [GraphNode | undefined, GraphNode][] {
  const first = own.find(n => n.kind === 'shared' && n.id === `shared:${runId}:top`)
  if (!agents.length) return first ? [[undefined, first]] : []
  const cardsOf = (root: GraphNode) => {
    const its = own.filter(
      n => n.kind === 'shared' && edges.some(e => e.shared && e.source === root.id && e.target === n.id),
    )
    return down ? its : its.filter(n => n.id.endsWith(':top')).slice(0, 1)
  }
  const pairs: [GraphNode, GraphNode][] = []
  for (const lead of agents) {
    const cards = cardsOf(lead)
    if (!cards.length && lead === agents[0] && first) cards.push(first)
    pairs.push(...cards.map((card): [GraphNode, GraphNode] => [lead, card]))
  }
  return pairs
}

/** The turn's cards placed (`besides`: those beside an agent, each with it); returns the height the turn uses, from `used`. */
function sharedCards(
  placing: Placing,
  besides: [GraphNode | undefined, GraphNode][],
  used: number,
  under: false | ((agent: GraphNode) => boolean),
): number {
  const { own, edges, positions, sizes, lines, byId, top } = placing
  const cards = own.filter(n => n.kind === 'shared')
  if (!cards.length) return used
  const rectOf = (id: string) => ({ ...positions[id], ...(sizes[id] ?? { width: NODE_W, height: NODE_H }) })
  const placed = own.filter(n => positions[n.id] && !n.parent && n.kind !== 'shared')
  const boxesBut = (...ids: string[]) => placed.filter(n => !ids.includes(n.id)).map(n => rectOf(n.id))
  const taken: (Point & Size)[] = []
  const put = (card: GraphNode, at: Point, width = CARD_W): Point & Size => {
    const spot = { ...at, width, height: blockSize(card.data as SharedData).height }
    const hits = () => [...boxesBut(), ...taken].filter(b => overlaps(spot, b))
    for (let hit = hits(); hit.length; hit = hits()) spot.x = Math.max(...hit.map(b => b.x + b.width)) + CARD_GAP
    positions[card.id] = { x: spot.x, y: spot.y }
    sizes[card.id] = { width, height: spot.height }
    taken.push(spot)
    return spot
  }
  const lineOf = (card: GraphNode) => edges.find(e => e.target === card.id && e.shared)
  // (The card just put is where the line ends: not one it could cross.)
  const draw = (id: string, line: Line, ...but: string[]) => {
    if (!crosses(line, [...boxesBut(...but), ...taken.slice(0, -1)])) lines[id] = line
  }
  const laying: Cards = { ...placing, taken, rectOf, boxesBut, put, lineOf, draw }
  besides.forEach(([lead, card], i) => {
    if (!under || !lead) return cardBeside(laying, card, lead)
    const [before, above] = besides[i - 1] ?? []
    cardOf(laying, card, lead, before === lead ? above : undefined, under(lead))
  })
  const fromOf = (card: GraphNode) => byId.get(lineOf(card)?.source ?? '')
  const others = cards
    .filter(card => !besides.some(([, one]) => one === card))
    .sort((a, b) => (positions[fromOf(a)?.id ?? '']?.y ?? Infinity) - (positions[fromOf(b)?.id ?? '']?.y ?? Infinity))
  agentCards(laying, others)
  return Math.max(used, ...taken.map(card => card.y + card.height - top))
}

/** Going down, a card beside its agent - or `under` it - on a short line from it, or close under the one `above` it there,
 *  on one from that. */
function cardOf(
  { put, lineOf, rectOf, draw }: Cards,
  card: GraphNode,
  agent: GraphNode,
  above: GraphNode | undefined,
  under: boolean,
) {
  const { x, y, width } = rectOf(agent.id)
  const from = above ? rectOf(above.id) : under ? rectOf(agent.id) : undefined
  const [right, foot] = [x + width, from ? from.y + from.height : 0]
  const spot = put(
    card,
    { x: under ? x + UNDER_X : right + CARD_GAP, y: from ? foot + CARD_STEP : y },
    under ? UNDER_W : SIDE_W,
  )
  const [line, down, door] = [lineOf(card), spot.x + CARD_GAP, spot.y + blockSize(card.data as SharedData).door]
  if (!line) return
  if (from) draw(line.id, { x1: down, y1: foot, x2: down, y2: spot.y }, agent.id)
  else draw(line.id, { x1: right, y1: door, x2: spot.x, y2: door }, agent.id)
}

/** A card beside its agent (`lead`; everyone's: the Lead), level with it. */
function cardBeside(
  { positions, sizes, top, put, lineOf, rectOf, draw }: Cards,
  card: GraphNode,
  lead: GraphNode | undefined,
) {
  const spot = put(
    card,
    lead
      ? { x: positions[lead.id].x + (sizes[lead.id]?.width ?? NODE_W) + COL_GAP, y: positions[lead.id].y }
      : { x: NODE_W + COL_GAP, y: top },
  )
  // Its short line from that one's right edge, level with the card's name.
  const line = lineOf(card)
  if (line && positions[line.source]) {
    const from = rectOf(line.source)
    const y = spot.y + blockSize(card.data as SharedData).door
    draw(line.id, { x1: from.x + from.width, y1: y, x2: spot.x, y2: y }, line.source)
  }
}

// An agent's: right of all of it, one under the other. (One whose box is not drawn: there, with no line.) Where a box
// stands in the way of its line, under its agent if there is room (K46: at the row's end it was taken for another's).
// shortcut: with an agent close under it too it stands at the row's end with no line; make room there if that is met.
function agentCards({ positions, top, taken, boxesBut, put, lineOf, rectOf, draw }: Cards, cards: GraphNode[]) {
  const x = Math.max(...[...boxesBut(), ...taken].map(b => b.x + b.width)) + COL_GAP
  let floor = top
  const feet = new Map<string, number>() // (of the last card under each agent)
  for (const card of cards) {
    const line = lineOf(card)
    const from = line && positions[line.source] ? rectOf(line.source) : null
    const { door, height } = blockSize(card.data as SharedData)
    const across =
      from &&
      requestLine(
        from,
        { x, y: floor + door - REQUEST_INSET, width: CARD_W, height: Infinity },
        [...boxesBut(line!.source), ...taken],
        0,
      )
    if (from && !across) {
      const foot = feet.get(line!.source) ?? from.y + from.height
      const under = { x: from.x, y: foot + CARD_STEP, width: CARD_W, height }
      if (![...boxesBut(), ...taken].some(b => overlaps(under, b))) {
        put(card, under)
        feet.set(line!.source, under.y + height)
        draw(line!.id, { x1: from.x + CARD_GAP, y1: foot, x2: from.x + CARD_GAP, y2: under.y }, line!.source)
        continue
      }
    }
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

/** The message a file, or a box of them, was sent with. */
const messageOf = (nodes: GraphNode[], file: GraphNode) =>
  headPart(file) === 'file'
    ? nodes.find(one => one.kind === 'request' && one.runId === file.runId && one.into === file.into)
    : undefined

/** How big a message, its plan, one of its files or their box, or a step is. */
function sizeOf(node: GraphNode, box: (group: GraphNode) => Size): Size {
  if (node.kind === 'files') return box(node)
  if (node.kind === 'step' || node.kind === 'goal') return mapSize(node)
  return node.kind === 'attachment' ? { width: NODE_W, height: FILE_H } : NODE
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

/** Dragged this far, a box was put where it is (a click can move one a pixel). */
export const PUT = 10

/**
 * The layout with what the user dragged where they put it (`put`, by id). What belongs to a box goes with it, as far as it
 * went: an agent's cards - everyone's by its Orchestrator -, a message's files; not one dragged itself. A card's line goes with
 * both its ends; one that goes round the rows has no way (`ways`) once an end was put elsewhere: it led where that stood. The
 * lines of a group's rows lead to its boxes where they stand now.
 */
export function withPut(nodes: GraphNode[], edges: GraphEdge[], auto: Layout, put: Record<string, Point>): Layout {
  if (!Object.keys(put).length) return auto
  const { positions, sizes } = auto
  const cards = edges.filter(e => e.shared)
  const whose = new Map(cards.map(e => [e.target, e.source]))
  for (const n of nodes.filter(one => headPart(one) === 'file')) {
    const by = n.parent ?? messageOf(nodes, n)?.id
    if (by) whose.set(n.id, by)
  }
  const wentBy = (id: string | undefined): Point => {
    if (!id) return { x: 0, y: 0 }
    const [from, to] = [positions[id], put[id]]
    const own = from && to ? { x: to.x - from.x, y: to.y - from.y } : { x: 0, y: 0 }
    if (Math.hypot(own.x, own.y) >= PUT) return own
    const along = wentBy(whose.get(id))
    return { x: own.x + along.x, y: own.y + along.y }
  }
  const placed = nodes
    // (Inside a box a place is counted from its corner.)
    .filter(n => positions[n.id] && !n.parent)
    .map(({ id }): [string, Point] => {
      const by = wentBy(id)
      return [id, { x: positions[id].x + by.x, y: positions[id].y + by.y }]
    })
  const lines = { ...auto.lines }
  for (const { id, source, target } of cards) {
    const [line, from, to] = [lines[id], wentBy(source), wentBy(target)]
    if (!line) continue
    lines[id] = { x1: line.x1 + from.x, y1: line.y1 + from.y, x2: line.x2 + to.x, y2: line.y2 + to.y }
  }
  const stands = (id: string) => Math.hypot(wentBy(id).x, wentBy(id).y) < PUT
  const drawn = { ...positions, ...put, ...Object.fromEntries(placed) }
  if (isMap(nodes))
    return { ...auto, lines, positions: drawn, trunks: mapLines(nodes, edges, { ...auto, positions: drawn }, stands) }
  const round = edges.filter(e => auto.ways[e.id] && stands(e.source) && stands(e.target))
  return {
    positions: drawn,
    sizes,
    lines,
    groups: auto.groups,
    trunks: trunksOf(nodes, edges, { positions: drawn, sizes, groups: auto.groups }),
    ways: Object.fromEntries(round.map(e => [e.id, auto.ways[e.id]])),
  }
}

/** Your message, and what came with it. */
const MESSAGE = ['request', 'attachment', 'files']

/** A map's lines: as laid out where both ends stand there still, else from box to box. */
function mapLines(
  nodes: GraphNode[],
  edges: GraphEdge[],
  { positions, sizes, trunks }: Layout,
  stands: (id: string) => boolean,
): Layout['trunks'] {
  const byId = new Map(nodes.map(node => [node.id, node]))
  const rect = (id: string) => {
    const box = { ...positions[id], ...(sizes[id] ?? sizeOf(byId.get(id)!, () => NODE)) }
    // (With the cards that still hang under it.)
    const foot = edges
      .filter(e => e.shared && e.source === id && Math.abs(positions[e.target].x - box.x) < 1)
      .map(e => positions[e.target].y + sizes[e.target].height - box.y - box.height)
    return { ...box, under: Math.max(0, ...foot), crew: crewOf(byId.get(id)!) }
  }
  // (Which way the work goes: from the Orchestrator's foot, or its side.)
  const first = edges.find(e => e.step && trunks[e.id])
  const down = !first || trunks[first.id][0].x === trunks[first.id][1].x
  const message = nodes.filter(n => !n.parent && MESSAGE.includes(n.kind)).map(n => rect(n.id))
  const line = (e: GraphEdge) =>
    draggedLine(e, rect(e.source), rect(e.target), {
      down,
      others: nodes
        .filter(n => !n.parent && ![...MESSAGE, 'shared'].includes(n.kind) && ![e.source, e.target].includes(n.id))
        .map(n => rect(n.id)),
      message: byId.get(e.target)!.kind === 'agent' ? message : [],
    })
  return Object.fromEntries(
    edges.filter(e => trunks[e.id]).map(e => [e.id, stands(e.source) && stands(e.target) ? trunks[e.id] : line(e)]),
  )
}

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
