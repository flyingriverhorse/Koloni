import { checksSize } from './checksLoop'
import type { ChecksData } from './checksNode'
import type { AgentData, GraphEdge, GraphNode, GroupData, TeamData } from './deriveGraph'
import type { SharedData } from './sharedColumn'

/** How the lines that are not plain are dashed: on the canvas, and in its legend. */
export const DASH = {
  waits: '3 4',
  talk: '2 5',
  spawn: '6 5',
  findings: '8 3',
  handed: '5 4',
  talkLine: '1 5',
  request: '7 4',
  shared: '2 3',
  plan: '4 4',
  po: '4 2 1 2',
}

export const NODE_W = 220
// The user's (5 Nov): every node is small, three lines at most - its name, its state, what it did, counted; the rest is
// in the side panel. One height for all of them (canvas.css .node-head and .node-body).
export const NODE_H = 80
export const COL_GAP = 70
export const ROW_GAP = 28
/** How far a line keeps beside another of other ends it would run along (`route`'s `taken`): apart, not on top. */
export const LINE_STEP = 10
/**
 * Under a Judge, before the next round of its Evolve: room for two lines across, LINE_STEP apart (the owner's, 11 Dec: the
 * work kept's line into the next round and the picked one's into Checks ran 4 px apart, one line to the eye).
 */
export const JUDGE_GAP = ROW_GAP + 2 * LINE_STEP
/** Between two boxes one under the other that a findings line joins: room for the line to be seen. */
export const FOUND_GAP = 64

// The box of the files attached to a message: its head, and its files stacked under it.
export const GROUP_PAD = 14
export const IN_GAP = 14
export const TALL: ReadonlySet<string> = new Set(['discussion'])
// A chat team's frame (slice 84b-2): drawn round its agents' boxes, with its header (name, recipe, step strip) above
// them and, once its recipe is at its end, a line of what it did under them. Folded, it is one box of its own.
export const TEAM_HEAD = 76
export const TEAM_PAD = 16
export const TEAM_FOOT = 30
export const TEAM_W = 2 * NODE_W + COL_GAP
export const TEAM_SHUT_H = 96
// K-canvas-dili (W): in a frame, room left of its first column for the fork from its door; above and under its rows
// for a findings arc; and between two frames for a line across, with its label.
export const DOOR_PAD = 40
export const ARC_ROOM = 48
/** Between two findings arcs of a frame on one side - a loop's rounds -, and so as much more room. */
export const ARC_STEP = 18
export const FRAME_GAP = 44
/** Around the agents of steps at once, a dashed box: this much round them, and over them for its name. */
export const AT_ONCE_PAD = 10
export const AT_ONCE_HEAD = 22
/** How many agents of steps at once stand side by side in a row. */
export const AT_ONCE_ROW = 3
// The user's (4 Nov): in a step with rounds, an earlier round's line - as wide as two agents side by side - and a
// finished agent of the newest round, a chip. (canvas.css draws them.)
export const ROUND_W = 2 * NODE_W + ROW_GAP
export const ROUND_H = 32
export const CHIP_H = 32
/** The Orchestrator's checked strip under its box's lines ("✓ checked · 1 round"; canvas: `.node-strip`), which makes it taller. */
export const STRIP_H = 26
// KOLONİ's Checks node of lines (no loop) shows every line, one row each, cut not wrapped: canvas.css .node-head 30 px, .node-body
// padding 6 px over and under and 4 px between its rows, .node-line 11.5 px (--text-mono) × body's line-height 1.45 = 16.675 px.
const HEAD_H = 30
const BODY_PAD = 6
const LINE_GAP = 4
const LINE_H = 16.675
/** The Checks node of `rows` lines: as tall as the browser draws it (4 lines: 120.7 px), never less than a node. */
const linesH = (rows: number) =>
  Math.max(NODE_H, Math.ceil(HEAD_H + 2 * BODY_PAD + rows * LINE_H + (rows - 1) * LINE_GAP))
/** An agent's box: a chip in a round, else a node - taller by its checked strip where it has one. */
const agentH = (data: AgentData) => (data.chip ? CHIP_H : NODE_H + (data.checked ? STRIP_H : 0))

// K-shared-bagli, batch-26 (the user's): what a team shared, noted and remembered is a small card at its frame's
// top-right - its width, a line for whose it is, a row for each thing, its padding and border - joined by a very short
// line; the gap between a frame and its card, and between two cards. (canvas.css draws them.)
export const CARD_W = 234
export const BLOCK_WHO = 18
export const BLOCK_ROW = 20
export const BLOCK_PAD = 6
const CARD_EDGE = 1
export const CARD_GAP = 24
/** Where a frame's line to Ready for you leaves it - its dot's middle - over its foot (canvas.css .team-out), and room over that for its handle. */
export const TEAM_OUT = 18
const OUT_ROOM = 12
/** Where the lines come into Ready for you, under its top (canvas.css .ready-door); the discussions' lane starts under that. */
const READY_DOOR = 24
const LANE_UNDER = 2 * ROW_GAP
/** Where a member's line comes into a discussion in the lane: at its left dot, half way down (21 Nov: it came in by its
 * header, 20 px over an empty dot). */
const MEMBER_IN = NODE_H / 2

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
  /** K-shared-bagli: a card's line - from its team's frame (or agent's box), or a contract's arm - by the line's id; none where none is drawn. */
  lines: Record<string, Line>
}

type Line = { x1: number; y1: number; x2: number; y2: number }

/** Discussions in the order they began; one with no time on record keeps its place (a stable sort's tie). */
const began = (a: GraphNode, b: GraphNode) => (a.at && b.at ? a.at.localeCompare(b.at) : 0)

/**
 * Left-to-right, one block per run: the request, then the agent tree. Every agent is a
 * box sized from what is inside it (tools, own sub-agents, commands, files, top to
 * bottom). The boxes of its sub-agents stand in the next column, level with it and one
 * under the other. Discussions between teams stand in a lane of their own right of the turn, in the order they began. What the turn's
 * teams shared (K-shared-bagli) is a card at each frame's top-right; everyone's beside the Lead. The canvas draws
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
  // batch-26: a frame as tall as its card at its top-right and the line to Ready for you under it (`TEAM_OUT`).
  const cardRoom = (frame: GraphNode) => {
    const card = nodes.find(n => n.id === `shared:${frame.runId}:${frame.id}`)
    return card ? blockSize(card.data as SharedData).height + TEAM_OUT + OUT_ROOM : 0
  }
  const inside = insideOf(nodes)

  /** Size a box and place what is inside it: an agent is one node (a chip in a round), a frame folded one box, the
   * files of a message their box. */
  const box = (group: GraphNode): Size => {
    const held = inside.get(group.id) ?? []
    let size: Size
    if (group.kind === 'agent') size = { width: NODE_W, height: agentH(group.data as AgentData) }
    else if (group.kind === 'team')
      size = { width: TEAM_W, height: Math.max(TEAM_SHUT_H, cardRoom(group)) } // (only a folded one is placed as a box)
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
    // A folded team frame stands where its agents would, under the Lead.
    const agents = own.filter(n => n.kind === 'agent' || (n.kind === 'team' && (n.data as GroupData).open === false))
    const key = (agent: GraphNode) => agent.agentId ?? agent.id
    const parentOf = (agent: GraphNode) => (agent.data as Partial<AgentData>).parentId ?? null
    const roots = agents.filter(a => !agents.some(p => key(p) === parentOf(a)))
    // The shared places: discussions by their opener. One between teams (its lines `member`) is in the lane (below): by
    // its opener, its lines to members in other frames ran through the frames between (the user, 4 Nov). In the order
    // they began.
    const lane = own.filter(n => TALL.has(n.kind) && edges.some(e => e.member && e.target === n.id)).sort(began)
    const talks = own.filter(n => n.kind === 'discussion' && !lane.includes(n)).sort(began)
    // One whose opener is not drawn stands by the turn's first agent.
    const opener = (talk: GraphNode) =>
      agents.some(a => key(a) === talk.agentId) ? talk.agentId : roots[0] && key(roots[0])
    const byId = new Map(own.map(n => [n.id, n]))
    // An open frame whose work line is known (K-canvas-dili): laid out by it, not as a tree.
    const columnsOf = (team?: string) =>
      team ? ((byId.get(team)?.data as Partial<TeamData> | undefined)?.columns ?? []) : []
    const lanedFrames = new Set<string>()
    // Room above and under a frame's rows for an arc between two of its agents (findings back, talk); above them, for the name of a
    // dashed box of steps at once.
    // (Its arcs each on a band of their own: as much more room for each.)
    const arcOf = (team?: string) => {
      const arcs = edges.filter(
        e => team && arced(e) && byId.get(e.source)?.team === team && byId.get(e.target)?.team === team,
      ).length
      return arcs ? ARC_ROOM + (arcs - 1) * ARC_STEP : 0
    }
    // Everyone's card: beside the Lead - each side's, in a compare turn -, level with it, on a short line from it; what
    // hangs off the Lead starts under it.
    const everyone = everyoneCards(own, edges, roots, runId)
    const head = (team: string) =>
      TEAM_HEAD + Math.max(arcOf(team), columnsOf(team).some(column => column.atOnce) ? AT_ONCE_HEAD : 0)
    const foot = (team: string) => TEAM_PAD + TEAM_FOOT + arcOf(team)

    /** A frame laid out by its work line: a column for each of its steps, left to right; returns the height used. */
    const lanes = (team: string, x: number, y: number): number => {
      lanedFrames.add(team)
      let [left, bottom] = [x, y]
      for (const { ids, rounds, atOnce } of columnsOf(team)) {
        // A row a node; in a step with rounds (the user's, 4 Nov; B-391: Evolve's candidates) an agent beside the one before
        // it of its round, two to a row, and the agents of steps at once (the user's, 5 Nov) side by side, AT_ONCE_ROW to a
        // row - a helper on a row of its own under them -, and a round's line a row of its own. (A line that would run
        // through a card beside goes round it: `laneLine`.)
        const rows = rowsOf(
          ids.flatMap(id => byId.get(id) ?? []),
          ids,
          new Set(rounds?.flat()),
          atOnce,
        )
        let [top, width, end, pair] = [y, NODE_W, y, 0]
        for (const row of rows) {
          // (A Judge under the candidates it read side by side - an Evolve's round -: centred under the pair, so that both
          // lines come straight down into its top - the owner's, 11 Dec: under the first alone, the second's bent round it.)
          let [x, height] = [left + (row[0].kind === 'judge' && pair ? (pair - NODE_W) / 2 : 0), 0]
          for (const node of row) {
            positions[node.id] = { x, y: top }
            const size =
              node.kind === 'agent'
                ? box(node)
                : node.kind === 'round'
                  ? (sizes[node.id] = { width: ROUND_W, height: ROUND_H })
                  : { width: NODE_W, height: NODE_H }
            x += size.width + ROW_GAP
            height = Math.max(height, size.height)
          }
          end = top + height
          top = end + (row[0].kind === 'round' ? IN_GAP : row[0].kind === 'judge' ? JUDGE_GAP : ROW_GAP)
          width = Math.max(width, x - ROW_GAP - left)
          pair = row.length > 1 ? x - ROW_GAP - left : 0
        }
        if (rows.length === 0) continue // (none of it drawn)
        bottom = Math.max(bottom, end)
        left += width + COL_GAP
      }
      return bottom - y
    }

    /** The room everyone's card takes under the Lead's box, beside which it stands; none under any other. */
    const underEveryone = (agent: GraphNode) => {
      const card = everyone.find(([lead]) => lead === agent)?.[1]
      return card ? blockSize(card.data as SharedData).height + ROW_GAP : 0
    }
    /** The room between `before` and a child not of its team: the foot of the frame that ends, the header of the one that starts. */
    const frameRoom = (before: GraphNode | null, child: GraphNode) =>
      (before?.team ? foot(before.team) + (child.team ? FRAME_GAP : 0) : 0) + (child.team ? head(child.team) : 0)
    /** A child laid out - with its frame, where that is laid out by its work line; returns the height used. */
    const laid = (child: GraphNode, x: number, y: number): number =>
      child.team && columnsOf(child.team).length ? lanes(child.team, x, y) : place(child, x, y)

    /** Place an agent's box and, right of it, all that hangs off it; returns the height used. */
    const place = (agent: GraphNode, x: number, y: number): number => {
      positions[agent.id] = { x, y }
      const { width, height } = box(agent)
      const next = x + width + COL_GAP
      let below = y + underEveryone(agent)
      let before: GraphNode | null = null
      const talk = (node: GraphNode) => {
        positions[node.id] = { x: next, y: below }
        below += NODE_H + ROW_GAP
      }
      // (One in a team's frame stands at the head of the frame, below.)
      for (const one of talks.filter(t => opener(t) === key(agent) && !t.team)) {
        talk(one)
        before = one
      }
      // B-152: one team's together, in the order the teams came - a team's frame is round all of its own, so a team
      // opened again after another's (a request's lead) would draw its frame over the other's.
      const children = agents.filter(a => parentOf(a) === key(agent) && a !== agent)
      const teamsIn = [...new Set(children.map(a => a.team))]
      children.sort((a, b) => teamsIn.indexOf(a.team) - teamsIn.indexOf(b.team))
      for (const child of children) {
        if (child.team && lanedFrames.has(child.team)) continue // (laid out with its frame)
        // Room for a team frame's foot where one ends, and for its header where one starts; between two, for a line across.
        if (child.team !== before?.team) {
          below += frameRoom(before, child)
          // A discussion among a team's agents only: at the head of its frame, over
          // its agents, whoever opened it. (In a frame laid out by its work line, in its column.)
          if (child.team && !columnsOf(child.team).length)
            talks.filter(t => t.team === child.team && !positions[t.id]).forEach(talk)
        }
        if (before && found(before, child)) below += FOUND_GAP - ROW_GAP
        below += laid(child, next, below) + ROW_GAP
        before = child
      }
      if (before?.team) below += foot(before.team)
      return Math.max(height, below - ROW_GAP - y)
    }

    let used = 0
    for (const root of roots) used += place(root, NODE_W + COL_GAP, top + used) + ROW_GAP
    used += checksInFrame(own, positions, sizes)
    // An agent opened by one of a frame laid out by its work line, not in that frame (one the user declined): under the rest.
    for (const agent of agents.filter(a => !positions[a.id]))
      used += place(agent, NODE_W + COL_GAP, top + used) + ROW_GAP
    for (const node of own) {
      if (node.kind === 'request') positions[node.id] = { x: 0, y: top }
      // A plan turn's plan stands under its request: at the turn's start.
      if (node.id === `plan:${runId}`) positions[node.id] = { x: 0, y: top + NODE_H + ROW_GAP }
    }
    // Each open team frame round its agents' boxes; where the teams meet, right of all of it.
    for (const frame of own.filter(n => n.kind === 'team' && (n.data as GroupData).open !== false)) {
      const members = own.filter(n => n.team === frame.id && positions[n.id])
      if (members.length === 0) continue
      const right = (n: GraphNode) => positions[n.id].x + (sizes[n.id]?.width ?? NODE_W)
      const bottom = (n: GraphNode) => positions[n.id].y + (sizes[n.id]?.height ?? NODE_H)
      // (Left of its agents, room for the fork from its door.)
      const [x, y] = [
        Math.min(...members.map(n => positions[n.id].x)) - DOOR_PAD,
        Math.min(...members.map(n => positions[n.id].y)) - head(frame.id),
      ]
      positions[frame.id] = { x, y }
      const done = (frame.data as GroupData).finished ? TEAM_FOOT : 0
      sizes[frame.id] = {
        width: Math.max(TEAM_W, Math.max(...members.map(right)) + TEAM_PAD + arcOf(frame.id) - x),
        height: Math.max(Math.max(...members.map(bottom)) + TEAM_PAD + done + arcOf(frame.id) - y, cardRoom(frame)),
      }
    }
    // K-shared-bagli, batch-26: the cards - before what stands right of the turn, so that it stands right of them.
    // Everyone's beside the Lead. A team's at its frame's top-right, its line straight across from the frame's right
    // edge, level with the frame's header. An agent's, with no team, right of the turn level with its row: its line at
    // the first height in its box that crosses no box. A contract's on an arm from its request's line, low in the gap.
    // Each card, where it would lie on a box or another card, moves right past it.
    // shortcut: a line that would still cross a box is not drawn (the card stays); route it round if that is met.
    used = sharedCards({ own, edges, positions, sizes, lines, byId, top }, everyone, used)
    used = besideTurn(own, talks, lane, top, used, positions, sizes)
    used += checksUnder(own, top + used, positions, sizes)
    used += poUnder(own, top + used, positions)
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
 * beside (of `roots`; none: no agent is drawn). A compare turn has one for each side's Lead (21 Nov): found by its line,
 * as it keeps its own run's id.
 */
function everyoneCards(
  own: GraphNode[],
  edges: GraphEdge[],
  roots: GraphNode[],
  runId: string,
): [GraphNode | undefined, GraphNode][] {
  const first = own.find(n => n.kind === 'shared' && n.id === `shared:${runId}:top`)
  if (!roots.length) return first ? [[undefined, first]] : []
  const lineTo = (root: GraphNode) =>
    own.find(
      n =>
        n.kind === 'shared' &&
        n.id.endsWith(':top') &&
        edges.some(e => e.shared && e.source === root.id && e.target === n.id),
    )
  const pairs: [GraphNode, GraphNode][] = []
  for (const root of roots) {
    const card = lineTo(root) ?? (root === roots[0] ? first : undefined)
    if (card) pairs.push([root, card])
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
  const arm = (card: GraphNode) => Boolean(lineOf(card)?.shared?.arm)
  for (const card of others.filter(card => !arm(card) && fromOf(card)?.kind === 'team')) {
    const line = lineOf(card)!
    const from = rectOf(line.source)
    const spot = put(card, { x: from.x + from.width + CARD_GAP, y: from.y })
    const y = spot.y + blockSize(card.data as SharedData).door
    draw(line.id, { x1: from.x + from.width, y1: y, x2: spot.x, y2: y }, line.source)
  }
  agentCards(
    laying,
    others.filter(card => !arm(card) && fromOf(card)?.kind !== 'team'),
  )
  armCards(laying, others.filter(arm))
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
  // Its short line from the Lead's right edge, level with the card's name, as a team's card has.
  const line = lineOf(everyone)
  if (line && positions[line.source]) {
    const from = rectOf(line.source)
    const y = spot.y + blockSize(everyone.data as SharedData).door
    draw(line.id, { x1: from.x + from.width, y1: y, x2: spot.x, y2: y }, line.source)
  }
}

// An agent's, with no team: right of all of it, one under the other. (One whose box is not drawn: there, with no line.)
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

// A request's contract: low in the gap between the two frames, right of both, on an arm from the request's line.
// shortcut: frames stand one under the other here (every team's lead hangs off the Lead, a request's too), so a
// request between two has its arm. Two side by side - a layout that makes them - would leave its contract's card
// at the turn's top, right of the frames, with no line; give it one then.
function armCards({ edges, positions, byId, top, boxesBut, put, lineOf, rectOf, draw }: Cards, cards: GraphNode[]) {
  for (const card of cards) {
    const line = lineOf(card)!
    const request = edges.find(e => e.id === line.shared!.arm)
    const ask =
      request && positions[request.source] && positions[request.target]
        ? requestLine(
            rectOf(request.source),
            rectOf(request.target),
            boxesBut(request.source, request.target),
            requestFrom(request, edges),
          )
        : null
    const ends = request
      ? [request.source, request.target]
          .map(id => byId.get(id)?.team ?? id)
          .filter(id => positions[id])
          .map(rectOf)
      : []
    const right = Math.max(0, ...ends.map(r => r.x + r.width)) + CARD_GAP
    const low = ask && ask.x1 === ask.x2 ? Math.max(ask.y1, ask.y2) - BLOCK_PAD : null
    const spot = put(card, { x: right, y: low === null ? top : low - blockSize(card.data as SharedData).door })
    if (ask && low !== null) draw(line.id, { x1: ask.x1, y1: low, x2: spot.x, y2: low })
  }
}

/** What stands right of a turn's boxes and cards: `talks` not placed yet, the discussions' `lane`, Ready for you, a night's jobs; returns the height the turn uses, from `used`. */
function besideTurn(
  own: GraphNode[],
  talks: GraphNode[],
  lane: GraphNode[],
  top: number,
  used: number,
  positions: Record<string, Point>,
  sizes: Record<string, Size>,
): number {
  // A shared place opened by an agent of a frame laid out by its work line, and not in that frame: right of the turn.
  const unplaced = talks.filter(t => !positions[t.id])
  if (unplaced.length > 0) {
    const placed = own.filter(n => positions[n.id] && !n.parent)
    const x = Math.max(...placed.map(n => positions[n.id].x + (sizes[n.id]?.width ?? NODE_W))) + COL_GAP
    unplaced.forEach((talk, i) => (positions[talk.id] = { x, y: top + i * (NODE_H + ROW_GAP) }))
  }
  // The discussions' lane: one column right of the frames and their cards, left of Ready for you (the user, 4 Nov), one
  // under the other in the order they began (deriveGraph's); their members' lines and Ready's come down the gap left of
  // it (`memberLine`, CanvasView). Under the height the lines come into Ready at, so that they pass over it.
  if (lane.length > 0) {
    const placed = own.filter(n => positions[n.id] && !n.parent)
    const x = Math.max(...placed.map(n => positions[n.id].x + (sizes[n.id]?.width ?? NODE_W))) + COL_GAP
    const first = own.some(n => n.kind === 'ready') ? READY_DOOR + LANE_UNDER : 0
    lane.forEach((talk, i) => (positions[talk.id] = { x, y: top + first + i * (NODE_H + ROW_GAP) }))
    used = Math.max(used, first + lane.length * (NODE_H + ROW_GAP))
  }
  for (const ready of own.filter(n => n.kind === 'ready')) {
    const placed = own.filter(n => positions[n.id] && !n.parent)
    // (Right of the cards too: the frames' lines to it leave their frames low, under their cards - canvas.css.)
    positions[ready.id] = {
      x: Math.max(...placed.map(n => positions[n.id].x + (sizes[n.id]?.width ?? NODE_W))) + COL_GAP,
      y: top,
    }
  }
  // A night while you were away (slice 106): its jobs one under the other right of the turn, its report right of them.
  const jobs = own.filter(n => n.kind === 'awayjob')
  if (jobs.length > 0) {
    const placed = own.filter(n => positions[n.id] && !n.parent)
    const x = Math.max(...placed.map(n => positions[n.id].x + (sizes[n.id]?.width ?? NODE_W))) + COL_GAP
    jobs.forEach((job, i) => (positions[job.id] = { x, y: top + i * (NODE_H + ROW_GAP) }))
    for (const report of own.filter(n => n.kind === 'away')) positions[report.id] = { x: x + NODE_W + COL_GAP, y: top }
    used = Math.max(used, jobs.length * (NODE_H + ROW_GAP))
  }
  return used
}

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
    positions[node.id] = { x: 0, y: under }
    under += (node.kind === 'files' ? box(node).height : FILE_H) + IN_GAP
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

/**
 * The Scout asked once the turn ended (`po:`): under all of the turn, in its Lead's column - its line straight down
 * from the Lead; returns the room it takes.
 * shortcut: another agent with no opener stands under the Lead in that column and the line runs over it; route it round if
 * such a turn is seen with a Scout.
 */
function poUnder(own: GraphNode[], top: number, positions: Record<string, Point>): number {
  const po = own.find(n => n.kind === 'po')
  if (!po) return 0
  positions[po.id] = { x: NODE_W + COL_GAP, y: top }
  return NODE_H + ROW_GAP
}

/**
 * KOLONİ's Checks node (`checks:`), before the Scout; returns the room it adds under the turn. Its box of agents
 * (`checksBeside`) right of the Orchestrator's work. Its node of lines alone under all of the turn: under the Orchestrator
 * in its column, its line straight down from it; where the Orchestrator's own agents stand right of it, in their column under
 * them, with no line. (In a recipe's turn it is in the frame: `checksInFrame`.)
 */
function checksUnder(
  own: GraphNode[],
  bottom: number,
  positions: Record<string, Point>,
  sizes: Record<string, Size>,
): number {
  const checks = own.find(n => n.kind === 'checks')
  if (!checks || positions[checks.id]) return 0
  const { leadId, loop } = checks.data as ChecksData
  const size = sized(checks, sizes)
  const kids = own.filter(n => n.kind === 'agent' && (n.data as AgentData).parentId === leadId && positions[n.id])
  if (loop)
    return checksBeside(
      checks,
      own,
      kids.length ? kids : own.filter(n => n.id === `agent:${leadId}` && positions[n.id]),
      bottom,
      positions,
      sizes,
    )
  positions[checks.id] = {
    x: (positions[`agent:${leadId}`]?.x ?? NODE_W + COL_GAP) + (kids.length ? NODE_W + COL_GAP : 0),
    y: bottom,
  }
  return size.height + ROW_GAP
}

/**
 * tuval-kontrol-dongusu (the sketch's state 1): the box right of the Orchestrator's work - its own agents, else itself -, its
 * middle level with theirs, its arrow from them (`settleChecks`); past anything else of the turn in its rows. Returns the room
 * it adds under the turn.
 */
function checksBeside(
  checks: GraphNode,
  own: GraphNode[],
  work: GraphNode[],
  bottom: number,
  positions: Record<string, Point>,
  sizes: Record<string, Size>,
): number {
  const size = sizes[checks.id]
  const rect = (n: GraphNode) => ({ ...positions[n.id], ...(sizes[n.id] ?? { width: NODE_W, height: NODE_H }) })
  if (!work.length) {
    positions[checks.id] = { x: NODE_W + COL_GAP, y: bottom }
    return size.height + ROW_GAP
  }
  const boxes = work.map(rect)
  const [high, low] = [Math.min(...boxes.map(b => b.y)), Math.max(...boxes.map(b => b.y + b.height))]
  const y = Math.max(high, high + (low - high - size.height) / 2)
  const level = (b: Size & Point) => b.y < y + size.height && b.y + b.height > y
  const placed = own
    .filter(n => n.id !== checks.id && !n.parent && positions[n.id])
    .map(rect)
    .filter(level)
  positions[checks.id] = { x: Math.max(...[...boxes, ...placed].map(b => b.x + b.width)) + COL_GAP, y }
  return Math.max(0, y + size.height + ROW_GAP - bottom)
}

/** The Checks node's size, put down where its loop or its lines make it bigger than a node. */
function sized(checks: GraphNode, sizes: Record<string, Size>): Size {
  const data = checks.data as ChecksData
  const size = checksSize(data) ?? { width: NODE_W, height: linesH(data.lines.length + (data.running ? 1 : 0)) }
  if (size.height > NODE_H || data.loop) sizes[checks.id] = size
  return size
}

/**
 * S5c, tuval-kontrol-dongusu (the recipe case): in a recipe's turn its Checks node - the box of KOLONİ's looks and fixes, or its
 * lines - is the frame's last part: right of the recipe's own steps, inside the frame (drawn round it after), its middle level
 * with theirs where it is not taller; returns the room it adds under them.
 */
function checksInFrame(own: GraphNode[], positions: Record<string, Point>, sizes: Record<string, Size>): number {
  const checks = own.find(n => n.kind === 'checks' && n.team)
  const members = checks ? own.filter(n => n.team === checks.team && n.id !== checks.id && positions[n.id]) : []
  if (!checks || !members.length) return 0
  const size = sized(checks, sizes)
  const boxes = members.map(n => ({ ...positions[n.id], ...(sizes[n.id] ?? { width: NODE_W, height: NODE_H }) }))
  const [high, low] = [Math.min(...boxes.map(b => b.y)), Math.max(...boxes.map(b => b.y + b.height))]
  const y = Math.max(high, high + (low - high - size.height) / 2)
  positions[checks.id] = { x: Math.max(...boxes.map(b => b.x + b.width)) + COL_GAP, y }
  return Math.max(0, y + size.height - low)
}

/** A column's nodes in rows: an agent of a round or of steps at once beside the one before it of its round, so many to a row. */
function rowsOf(nodes: GraphNode[], ids: string[], inRounds: Set<string>, atOnce: boolean): GraphNode[][] {
  const rows: GraphNode[][] = []
  const rowOf = new Map<string | undefined, GraphNode[]>()
  const most = atOnce ? AT_ONCE_ROW : 2
  for (const node of nodes) {
    const side =
      node.kind === 'agent' &&
      (atOnce || inRounds.has(node.id)) &&
      !ids.includes(`agent:${(node.data as AgentData).parentId}`)
    const row = side ? rowOf.get(node.round) : undefined
    if (row && row.length < most) row.push(node)
    else {
      rows.push([node])
      if (side) rowOf.set(node.round, rows[rows.length - 1])
    }
  }
  return rows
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

/** Where along the two frames' span a request's line runs: asked both ways, the second way at 30%, not on the first. */
export const requestFrom = (e: GraphEdge, edges: GraphEdge[]) =>
  e.source > e.target && edges.some(f => f.request && f.source === e.target && f.target === e.source) ? 0.3 : 0.7

/**
 * A member's line to a discussion in the lane (the user, 4 Nov: joined by lines, none through a frame): out of its frame's
 * right edge low, under its card, where its line to Ready leaves - or, an agent with no frame, out of its right side
 * near its top and up beside it over the turn at `over` (21 Nov: up from its top it ran through an approved plan over the
 * Orchestrator; near the top, clear of the Everyone card's line) - across to a bus in the gap left of the lane, down (or
 * up) it and in at the discussion's left dot.
 * shortcut: an agent with no frame under another in its column, or under a frame, goes up through it; route it round if met.
 */
export function memberLine(from: Point & Size, framed: boolean, to: Point, over: number): Point[] {
  const [side, high] = [from.x + from.width, from.y + 8]
  const start = framed
    ? [{ x: side, y: from.y + from.height - TEAM_OUT }]
    : [
        { x: side, y: high },
        { x: side + DOOR_PAD / 2, y: high },
        { x: side + DOOR_PAD / 2, y: over },
      ]
  const [bus, y] = [to.x - DOOR_PAD, to.y + MEMBER_IN]
  return [...start, { x: bus, y: start[start.length - 1].y }, { x: bus, y }, { x: to.x, y }]
}

/**
 * A recipe's Checks box's line to Ready for you, where straight across from its middle it would cross its frame's card (opened to
 * all its rows): out of its right to the gap past the frame, down it to where the frame's own line leaves (`TEAM_OUT`, under the
 * card), across to the bus left of Ready and in at its door. Null where the straight line is clear.
 */
export function checksOutLine(
  box: Point & Size,
  frame: Point & Size,
  card: (Point & Size) | null,
  ready: Point,
  bus = ready.x - DOOR_PAD / 2,
): Point[] | null {
  const [side, y, door] = [box.x + box.width, box.y + box.height / 2, ready.y + READY_DOOR]
  if (!card || !crosses({ x1: side, y1: y, x2: bus, y2: y }, [card])) return null
  const [gap, low] = [frame.x + frame.width + CARD_GAP / 2, frame.y + frame.height - TEAM_OUT]
  return [
    { x: side, y },
    { x: gap, y },
    { x: gap, y: low },
    { x: bus, y: low },
    { x: bus, y: door },
    { x: ready.x, y: door },
  ]
}

/**
 * The Checks boxes' lines to Ready for you that go round their frame's card (`checksOutLine`), by where `rect` has each end -
 * moved, where it was dragged -, on the bus left of the discussions' lane where there is one.
 */
export function checksOutWays(
  nodes: GraphNode[],
  edges: GraphEdge[],
  rect: (id: string) => Point & Size,
  placed: (id: string) => boolean,
) {
  const byId = new Map(nodes.map(n => [n.id, n]))
  const lane = Math.min(...edges.filter(e => e.member).map(e => rect(e.target).x))
  const bus = lane < Infinity ? lane - DOOR_PAD / 2 : undefined
  return edges.flatMap(e => {
    const box = byId.get(e.source)
    if (box?.kind !== 'checks' || !box.team || byId.get(e.target)?.kind !== 'ready' || !placed(box.team)) return []
    const card = `shared:${box.runId}:${box.team}`
    const points = checksOutLine(rect(e.source), rect(box.team), placed(card) ? rect(card) : null, rect(e.target), bus)
    return points ? [{ id: e.id, source: e.source, target: e.target, points }] : []
  })
}

/**
 * The frame a member's line to the lane leaves (`memberLine`): its agent's (`frameOf`), or - folded - the frame that
 * stands for it (`kindOf` says so): out of its side, not up through the frames over it (21 Nov). None: an agent of no frame.
 */
export const memberFrame = (
  id: string,
  frameOf: (id: string) => string | undefined,
  kindOf: (id: string) => string | undefined,
) => frameOf(id) ?? (kindOf(id) === 'team' ? id : undefined)

/** Where a request's line keeps from a frame's corner, so it never runs along an edge of either frame; and its step. */
export const REQUEST_INSET = 24
const REQUEST_STEP = 16

/**
 * K-takimlar-arasi: a request between two teams' frames - one short straight line in the gap between them, frame edge to
 * frame edge: down (or up) where one stands over the other, across where they stand side by side, at the first place
 * along their shared span (from 70% of it, the mockup's - or `from` that share of it) that crosses none of `boxes`. Null:
 * no such place. (K-shared-bagli: an agent's line to its card, from the top of the span.)
 * shortcut: frames that overlap, or stand neither over nor beside each other, get no line (the badges still say who
 * asked whom). (Several one way are one line - deriveGraph; the other way, `requestFrom`.)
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

/**
 * Of a frame's line between two of its nodes, one over the other (a round's line over the next round's two cards, a
 * helper under its opener): it goes out of the foot and into the top - round the side it ran back under the line it left
 * and behind the card beside (the user, 5 Nov).
 */
export const stacked = (s: Point & Size, t: Point & Size) => t.x < s.x + s.width && s.x < t.x + t.width

/** K-canvas-dili: a frame's lines drawn on an arc over or under its work line - findings handed back, and talk between two of its agents (the user, 6 Nov: never under a card). */
export const arced = (e: GraphEdge) => e.findings !== undefined || (!!e.talk && !!e.messages)

// How far an arc goes out right of its agent (in the room the layout leaves, ARC_ROOM), and how round it turns.
export const ARC_HOOK = 40
const ARC_TURN = 16
// (Half way between a column and the fork into it, DOOR_PAD / 2 left of it.)
const ARC_SIDE = DOOR_PAD / 4

/**
 * An arc of a frame (`arced`): which way it is drawn - talk from the end further right, so its hook never turns back on
 * it -, the band it runs on - over the work line to the top agent of a column, under it to any other: into its top, its
 * foot, or with agents over and under it, its side -, and which band out it is: the one from the agent nearest the line
 * nearest it, so rounds of a loop and talk lie apart; `turned`, drawn from its target. `rect`: where the layout put a node;
 * `frameOf`: the frame it is in.
 */
export function arcWay(
  e: GraphEdge,
  nodes: GraphNode[],
  edges: GraphEdge[],
  rect: (id: string) => Point & Size,
  frameOf: (id: string) => string | undefined,
) {
  const way = (f: GraphEdge) =>
    f.messages && rect(f.target).x > rect(f.source).x ? { ...f, source: f.target, target: f.source } : f
  const frame = frameOf(e.source)
  const column = (f: GraphEdge, above: boolean) =>
    nodes.some(
      n =>
        frameOf(n.id) === frame &&
        !n.parent &&
        n.id !== f.target &&
        Math.abs(rect(n.id).x - rect(f.target).x) < 1 &&
        rect(n.id).y < rect(f.target).y === above,
    )
  const arcs = edges.filter(f => arced(f) && frameOf(f.source) === frame && frameOf(f.target) === frame).map(way)
  const me = way(e)
  const [box, over, under] = [rect(frame ?? ''), !column(me, true), !column(me, false)]
  const ring = arcs
    .filter(f => !column(f, true) === over)
    .sort((a, b) => (rect(b.source).y - rect(a.source).y) * (over ? -1 : 1))
    .findIndex(f => f.id === e.id)
  const [room, foot] = [
    ARC_ROOM + (arcs.length - 1) * ARC_STEP,
    (nodes.find(n => n.id === frame)?.data as GroupData | undefined)?.finished ? TEAM_FOOT : 0,
  ]
  const band = over
    ? box.y + TEAM_HEAD + room - (ARC_ROOM * 3) / 4 - ring * ARC_STEP
    : box.y + box.height - TEAM_PAD - foot - room + ARC_ROOM / 2 + ring * ARC_STEP
  return {
    source: me.source,
    target: me.target,
    turned: me !== e,
    band,
    ring,
    into: over ? ('top' as const) : under ? ('foot' as const) : ('side' as const),
  }
}

/**
 * Where a line across bends (edges.tsx `LaneEdge`): on its bus (a line to Ready for you), else just left of the column it
 * goes to. The Orchestrator's dot stands about 21 px from an open frame's door, so React Flow's 20 px stubs crossed there
 * and stepped back (21 Nov): a line that close goes straight to the door, bent half way - and two or three teams' lines
 * share that trunk. (Only rightward: a line drawn leftward keeps its bend, never under the cards.)
 */
export function bendOf(sourceX: number, targetX: number, bus?: number): { centerX: number; offset?: number } {
  const gap = targetX - sourceX
  if (bus === undefined && gap > 0 && gap < DOOR_PAD) return { centerX: sourceX + gap / 2, offset: 0 }
  return { centerX: bus ?? targetX - DOOR_PAD / 2 }
}

/**
 * An arc's path: out of the right of the agent it starts at, up (or down) beside it, back over (or under) the work line on
 * its band, and down (or up) into the other - or, `side`, up beside it, between its column and the fork into it.
 * shortcut: the hook goes ARC_HOOK out right whatever stands there - an agent beside it in a round's row, or a far band's
 * hook past COL_GAP into the next column; leave room right of the agent if that is seen.
 */
export function arcPath(
  sourceX: number,
  sourceY: number,
  targetX: number,
  targetY: number,
  band: number,
  ring: number,
  side: boolean,
): string {
  // (An arc on a band further out goes out further: it passes beside those inside it, not over them.)
  const [hook, turn] = [sourceX + ARC_HOOK + ring * ARC_TURN, Math.sign(targetY - band) * ARC_TURN]
  const into = side
    ? `L ${targetX - ARC_SIDE} ${band} L ${targetX - ARC_SIDE} ${targetY} L ${targetX} ${targetY}`
    : `L ${targetX + ARC_TURN} ${band} Q ${targetX} ${band}, ${targetX} ${band + turn} L ${targetX} ${targetY}`
  return `M ${sourceX} ${sourceY} C ${hook} ${sourceY}, ${hook} ${band}, ${sourceX} ${band} ${into}`
}

type Rect = Point & Size

/** A frame's header - its name, recipe, step strip and buttons -: no line crosses it. Right of where its door line turns in. */
export const headOf = (frame: Rect): Rect => ({
  x: frame.x + DOOR_PAD / 2,
  y: frame.y,
  width: frame.width - DOOR_PAD / 2,
  height: TEAM_HEAD,
})

/**
 * What a frame's own line goes round besides its cards: its header, and its outline - thin, just outside it (B-97) -; and, `foot`
 * high, the foot a finished frame writes its done line in (9 Dec: a line ran 4 px over its rule), with no lanes of its own.
 */
export const wallsOf = (f: Rect, foot = 0): Box[] => [
  ...(foot ? [{ x: f.x, y: f.y + f.height - foot, width: f.width, height: foot, quiet: true }] : []),
  headOf(f),
  { x: f.x - EDGE, y: f.y - EDGE, width: f.width + 2 * EDGE, height: EDGE },
  { x: f.x - EDGE, y: f.y + f.height, width: f.width + 2 * EDGE, height: EDGE },
  { x: f.x - EDGE, y: f.y, width: EDGE, height: f.height },
  { x: f.x + f.width, y: f.y, width: EDGE, height: f.height },
]

/**
 * The legs of a frame's line as React Flow draws it (`LaneEdge`), straight, between its handles: one node over the other
 * (`stacked`) from the middle of the one's foot to the middle of the other's top (or top to foot, the other above),
 * across half way; else out of the right side - a frame's door, 38px down its left edge, too - across to DOOR_PAD / 2
 * left of the target, and in at its left.
 */
export function laneLegs(s: Rect, t: Rect, door: boolean): Line[] {
  const side = (b: Rect) => b.y + b.height / 2
  if (!door && stacked(s, t)) {
    const [sx, tx] = [s.x + s.width / 2, t.x + t.width / 2]
    const [out, into] = t.y > s.y ? [s.y + s.height, t.y] : [s.y, t.y + t.height]
    const mid = (out + into) / 2
    return [
      { x1: sx, y1: out, x2: sx, y2: mid },
      { x1: sx, y1: mid, x2: tx, y2: mid },
      { x1: tx, y1: mid, x2: tx, y2: into },
    ]
  }
  const [sx, sy, cx, ty] = [door ? s.x : s.x + s.width, door ? s.y + 38 : side(s), t.x - DOOR_PAD / 2, side(t)]
  return [
    { x1: sx, y1: sy, x2: cx, y2: sy },
    { x1: cx, y1: sy, x2: cx, y2: ty },
    { x1: cx, y1: ty, x2: t.x, y2: ty },
  ]
}

/**
 * A frame's line between two of its nodes (the user's, 5 Nov: none under a card, nor over the frame's header): as React
 * Flow draws it (`laneLegs`) - null - or, where that would cross one of `boxes`, its way round them (`route`). One that
 * stands beside another in its row (steps at once) is gone into from above and left from below.
 */
export function laneLine(s: Rect, t: Rect, door: boolean, boxes: Rect[], taken: Line[] = []): Point[] | null {
  const way = laneWay(s, t, door, boxes, [])
  const legs = way
    ? way.slice(1).map((q, k) => ({ x1: way[k].x, y1: way[k].y, x2: q.x, y2: q.y }))
    : laneLegs(s, t, door)
  if (!taken.length || (!way && !legs.some(leg => alongAny(leg, taken)))) return way
  // Beside the lines drawn before it (`taken`) - its way round again with lanes beside them, so off them - where that way comes
  // into the same dot: not round to another side of its card (the review, 11 Dec: a door's line went round to its card's far
  // side); else as it was. (One React Flow draws clear of them stays so.)
  const kept = laneWay(s, t, door, boxes, taken)
  const end = legs[legs.length - 1]
  const last = kept?.[kept.length - 1]
  return last && Math.abs(last.x - end.x2) < 0.5 && Math.abs(last.y - end.y2) < 0.5 ? kept : way
}

/** `laneLine`'s way, off `taken`: null where React Flow's is clear; none found off `taken`, null too. */
function laneWay(s: Rect, t: Rect, door: boolean, boxes: Rect[], taken: Line[]): Point[] | null {
  const others = boxes.filter(b => !same(b, s) && !same(b, t))
  // (In its row, ROW_GAP from it: of its step, not of the next column - COL_GAP away.)
  const beside = (b: Rect) =>
    others.some(
      o => Math.abs(o.y - b.y) < 1 && Math.min(Math.abs(o.x - b.x - b.width), Math.abs(b.x - o.x - o.width)) <= ROW_GAP,
    )
  const [out, into] = [!door && beside(s), beside(t)]
  // (One right over the other goes into its top as drawn - a round's line into the cards of its row: f470d2d3.)
  const plain = (leg: Line) => !crosses(leg, others) && !alongAny(leg, taken)
  if ((stacked(s, t) || (!out && !into)) && laneLegs(s, t, door).every(plain)) return null
  // (From a door: out of a point on the frame's left edge, inward. Where no way goes so - a round's line right over the
  // card - by any side.)
  const from = door ? { x: s.x, y: s.y + 38, width: 0, height: 0 } : s
  const sides: Side[] | undefined = door ? ['right'] : undefined
  return (
    route(from, t, others, PORT, out ? ['foot'] : sides, wayIn(s, t, others, into), taken) ??
    route(from, t, others, PORT, sides, SIDES, taken)
  )
}

/**
 * Whether a leg runs along one of `legs` - in line with it, closer than LINE_STEP, for more than a pixel (the owner's, 11 Dec:
 * an Evolve's lines down one channel on top of each other, which went where unreadable). Crossing one is not running along it.
 */
export function alongAny(leg: Line, legs: Line[]): boolean {
  const upright = leg.x1 === leg.x2
  const span = (a: number, b: number, c: number, d: number) =>
    Math.min(Math.max(a, b), Math.max(c, d)) - Math.max(Math.min(a, b), Math.min(c, d))
  return legs.some(l =>
    upright
      ? l.x1 === l.x2 && Math.abs(l.x1 - leg.x1) < LINE_STEP && span(leg.y1, leg.y2, l.y1, l.y2) > 1
      : l.y1 === l.y2 && Math.abs(l.y1 - leg.y1) < LINE_STEP && span(leg.x1, leg.x2, l.x1, l.x2) > 1,
  )
}

/**
 * Where a frame's line routed round comes into `t`: one under another card of its column (a round's candidates past its first
 * row) by its side, from the gap down the row - its top is under the card over it, whose own line leaves from below (the
 * review's four candidates, 9 Dec); one `beside` another in its row from above; else any side.
 */
function wayIn(s: Rect, t: Rect, others: Rect[], beside: boolean): Side[] | undefined {
  if (stacked(s, t) && others.some(o => stacked(o, t) && o.y >= s.y + s.height && o.y + o.height <= t.y))
    return ['left', 'right']
  return beside ? ['top'] : undefined
}

export const same = (a: Point & Partial<Size>, b: Point & Partial<Size>) =>
  a.x === b.x && a.y === b.y && a.width === b.width && a.height === b.height

/**
 * Talk between agents of two frames (the user's, 5 Nov): out of its frame by its right side, along the margin right of the
 * frames, and in at the other's right side to its agent - never through a frame between, a header or a card; its label
 * on the longest leg outside both frames. `cards`: every node not a frame; `i`: which such line it is, so that they lie apart.
 */
export function crossTalk(
  a: Rect,
  b: Rect,
  frameA: Rect,
  frameB: Rect,
  frames: Rect[],
  cards: Rect[],
  i: number,
): { points: Point[]; at: Point } | null {
  const edges = (f: Rect) => [
    headOf(f),
    { ...f, height: EDGE },
    { ...f, y: f.y + f.height - EDGE, height: EDGE },
    { ...f, width: EDGE },
  ]
  const boxes = [
    ...cards.filter(c => !same(c, a) && !same(c, b)),
    ...edges(frameA),
    ...edges(frameB),
    ...frames.filter(f => !same(f, frameA) && !same(f, frameB)),
  ]
  // (Apart from the lines before it where there is room; where a frame's foot leaves none, as close as any.)
  const points = route(a, b, boxes, PORT + i * TALK_STEP) ?? route(a, b, boxes, PORT) ?? route(a, b, boxes, PORT / 3)
  if (!points) return null
  const inside = (p: Point, f: Rect) => p.x > f.x && p.x < f.x + f.width && p.y > f.y && p.y < f.y + f.height
  const legs = points.slice(1).map((p, k) => [points[k], p] as const)
  const outside = legs.filter(
    ([p, q]) => ![frameA, frameB].some(f => inside({ x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 }, f)),
  )
  const [p, q] = (outside.length ? outside : legs).reduce((x, y) => (len(y) > len(x) ? y : x))
  return { points, at: { x: (p.x + q.x) / 2, y: (p.y + q.y) / 2 } }
}

const len = ([p, q]: readonly [Point, Point]) => Math.abs(p.x - q.x) + Math.abs(p.y - q.y)
/** How far a line keeps from a box, and goes straight out of one before it turns; two talk lines across lie this far apart. */
export const PORT = 12
const TALK_STEP = 8
/** A frame's edge, as thin as a box: a line across between two frames leaves and comes in by a side, not by its top or foot. */
const EDGE = 2
/** What a turn costs a line, as so much length: few turns, a line easy to follow. */
const BEND = 40

export type Side = 'right' | 'left' | 'top' | 'foot'
export const SIDES: Side[] = ['right', 'left', 'top', 'foot']
const OUT: Record<Side, Point> = {
  right: { x: 1, y: 0 },
  left: { x: -1, y: 0 },
  top: { x: 0, y: -1 },
  foot: { x: 0, y: 1 },
}
const port = (b: Rect, side: Side): Point => ({
  x: side === 'right' ? b.x + b.width : side === 'left' ? b.x : b.x + b.width / 2,
  y: side === 'top' ? b.y : side === 'foot' ? b.y + b.height : b.y + b.height / 2,
})

/** A box a line goes round; `quiet`, one that leaves no lanes of its own (a frame's foot, where its done line is written). */
export type Box = Rect & { quiet?: boolean }

/**
 * A square line from a side of `from` to a side of `to` that crosses none of `boxes`, keeping `gap` from them: the
 * shortest, a turn counted as BEND more, over the lanes each box's sides leave (a small grid; Dijkstra). Null: none.
 * `sides`, `into`: where it may leave `from` and come into `to` - any side where not said. Where that way runs along a box
 * closer than half a gap (9 Dec: 2 px over a card, in the strip under a round's line), it is looked for again with the lanes
 * of such strips down their middle - and only then: a way that was clear stays as it was.
 */
export function route(
  from: Rect,
  to: Rect,
  boxes: Box[],
  gap = PORT,
  sides: Side[] = SIDES,
  into: Side[] = SIDES,
  taken: Line[] = [],
): Point[] | null {
  const way = search({ from, to, boxes, gap, sides, into, middles: false, taken })
  if (!way || !way.slice(1).some((q, k) => hugs(way[k], q, [...boxes, from, to], gap))) return way
  return search({ from, to, boxes, gap, sides, into, middles: true, taken }) ?? way
}

/** `taken`: the legs of lines already drawn that this one may cross but not run along - beside each, LINE_STEP off, a lane. */
type Search = {
  from: Rect
  to: Rect
  boxes: Box[]
  gap: number
  sides: Side[]
  into: Side[]
  middles: boolean
  taken: Line[]
}

/** The lanes beside lines already drawn (`Search`'s `taken`), along `axis` - none closer than half a gap to a box's side. */
function besideTaken(taken: Line[], axis: 'x' | 'y', boxes: Rect[], gap: number): number[] {
  const [at, size] = axis === 'x' ? (['x', 'width'] as const) : (['y', 'height'] as const)
  const upright = (l: Line) => (axis === 'x' ? l.x1 === l.x2 : l.y1 === l.y2)
  const clear = (v: number) => !boxes.some(b => Math.min(Math.abs(b[at] - v), Math.abs(b[at] + b[size] - v)) < gap / 2)
  return taken
    .filter(upright)
    .flatMap(l => [l[`${axis}1`] - LINE_STEP, l[`${axis}1`] + LINE_STEP])
    .filter(clear)
}

/** `route`'s search: the lanes by `laneBy` with `middles` (and a leg along a box then costs a turn more), else `gap` out. */
function search({ from, to, boxes, gap, sides, into, middles, taken }: Search): Point[] | null {
  const all = [...boxes, from, to]
  // (With `middles`, out of a side into a narrow strip only to its middle: 9 Dec, a candidate's foot 4 px over the frame's foot.)
  const stub = (b: Rect, side: Side) => {
    const p = port(b, side)
    if (!middles) return { x: p.x + OUT[side].x * gap, y: p.y + OUT[side].y * gap }
    const [before, after] = laneBy(b, all, gap, OUT[side].x ? 'x' : 'y')
    const at = OUT[side].x + OUT[side].y > 0 ? after : before
    return OUT[side].x ? { x: at, y: p.y } : { x: p.x, y: at }
  }
  const free = (p: Point, q: Point) => {
    const leg = { x1: p.x, y1: p.y, x2: q.x, y2: q.y }
    return !crosses(leg, all) && !alongAny(leg, taken)
  }
  const starts = sides.filter(side => free(port(from, side), stub(from, side)))
  const ends = into.filter(side => free(stub(to, side), port(to, side)))
  const tips = [...starts.map(s => stub(from, s)), ...ends.map(s => stub(to, s))]
  const lanes = (axis: 'x' | 'y') =>
    [
      ...new Set([
        ...tips.map(p => p[axis]),
        ...boxes.filter(b => !b.quiet).flatMap(b => (middles ? laneBy(b, all, gap, axis) : laneOut(b, gap, axis))),
        ...besideTaken(taken, axis, all, gap),
      ]),
    ].sort((p, q) => p - q)
  const grid = new Grid(lanes('x'), lanes('y'))
  for (const side of starts) grid.push(grid.keyOf(stub(from, side), SIDES.indexOf(side)), 0)
  for (let next = grid.pop(); next; next = grid.pop()) {
    const state = grid.at(next.k)
    const { p, d } = state
    const end = ends.find(side => same(stub(to, side), p) && inward(SIDES[d], side))
    if (end) {
      const points = grid.back(next.k)
      return straight([
        port(
          from,
          starts.find(s => same(stub(from, s), points[0]))!,
        ),
        ...points,
        port(to, end),
      ])
    }
    for (const { k, q, n } of grid.around(state)) {
      if (!free(p, q)) continue
      const along = middles && hugs(p, q, all, gap) ? BEND : 0
      grid.push(k, next.c + Math.abs(q.x - p.x) + Math.abs(q.y - p.y) + (n === d ? 0 : BEND) + along, next.k)
    }
  }
  return null
}

/** The lanes either side of a box along `axis`, `gap` out. */
const laneOut = (b: Rect, gap: number, axis: 'x' | 'y') =>
  axis === 'x' ? [b.x - gap, b.x + b.width + gap] : [b.y - gap, b.y + b.height + gap]

/** Whether a leg runs along a box closer than half a gap: it reads as the box's edge. */
function hugs(p: Point, q: Point, boxes: Rect[], gap: number): boolean {
  const near = (v: number, lo: number, hi: number) => (v < lo && lo - v < gap / 2) || (v > hi && v - hi < gap / 2)
  const flat = p.y === q.y
  const [a, b, at] = flat
    ? [Math.min(p.x, q.x), Math.max(p.x, q.x), p.y]
    : [Math.min(p.y, q.y), Math.max(p.y, q.y), p.x]
  return boxes.some(box =>
    flat
      ? a < box.x + box.width && b > box.x && near(at, box.y, box.y + box.height)
      : a < box.y + box.height && b > box.y && near(at, box.x, box.x + box.width),
  )
}

/**
 * The lanes either side of a box along `axis`, `gap` out - or, where another box (not a frame's thin wall) faces it across a
 * strip narrower than two gaps (a round's line and the cards 14 px under it), down the strip's middle.
 */
function laneBy(b: Rect, all: Rect[], gap: number, axis: 'x' | 'y'): number[] {
  const [at, size, across, span] =
    axis === 'y' ? (['y', 'height', 'x', 'width'] as const) : (['x', 'width', 'y', 'height'] as const)
  const facing = all.filter(
    o => Math.min(o.width, o.height) > EDGE && o[across] < b[across] + b[span] && b[across] < o[across] + o[span],
  )
  const end = b[at] + b[size]
  // (A strip of under half a gap is no lane: a line in it would run along both edges.)
  const narrow = (width: number) => width >= gap / 2 && width < 2 * gap
  const next = facing.map(o => o[at] - end).filter(narrow)
  const before = facing.map(o => b[at] - o[at] - o[size]).filter(narrow)
  return [
    before.length ? b[at] - Math.min(...before) / 2 : b[at] - gap,
    next.length ? end + Math.min(...next) / 2 : end + gap,
  ]
}

/** Come in straight: the last leg goes in the way it comes - the way out of the side it comes in at, turned round. */
const inward = (way: Side, side: Side) => OUT[way].x === -OUT[side].x && OUT[way].y === -OUT[side].y

/**
 * `route`'s search: a state is a point of the grid of lanes and the way it was come to (0-3, as SIDES), by its key; its
 * cost so far, where it came from, and the states still to look at, cheapest first (a binary heap).
 */
class Grid {
  private cost = new Map<number, number>()
  private from = new Map<number, number>()
  private heap: { c: number; k: number }[] = []
  private xs: number[]
  private ys: number[]
  constructor(xs: number[], ys: number[]) {
    this.xs = xs
    this.ys = ys
  }

  key(i: number, j: number, d: number) {
    return (i * this.ys.length + j) * 4 + d
  }

  /** A point's key, its lane found by its place (only where a search starts). */
  keyOf(p: Point, d: number) {
    return this.key(this.xs.indexOf(p.x), this.ys.indexOf(p.y), d)
  }

  at(k: number) {
    const [i, j] = [Math.floor(k / 4 / this.ys.length), Math.floor(k / 4) % this.ys.length]
    return { i, j, d: k % 4, p: { x: this.xs[i], y: this.ys[j] } }
  }

  /** The next points of the grid each way from a state: each one's key (come to that way), the point, and the way. */
  around({ i, j }: { i: number; j: number }): { k: number; q: Point; n: number }[] {
    const steps = [
      [1, 0],
      [-1, 0],
      [0, -1],
      [0, 1],
    ].map(([di, dj], n) => [n, i + di, j + dj] as const)
    return steps
      .filter(([, x, y]) => x >= 0 && y >= 0 && x < this.xs.length && y < this.ys.length)
      .map(([n, x, y]) => ({ k: this.key(x, y, n), q: { x: this.xs[x], y: this.ys[y] }, n }))
  }

  push(k: number, c: number, from?: number) {
    if (c >= (this.cost.get(k) ?? Infinity)) return
    this.cost.set(k, c)
    if (from !== undefined) this.from.set(k, from)
    const heap = this.heap
    heap.push({ c, k })
    for (let n = heap.length - 1, up = (n - 1) >> 1; n > 0 && heap[up].c > heap[n].c; n = up, up = (n - 1) >> 1)
      [heap[n], heap[up]] = [heap[up], heap[n]]
  }

  /** The cheapest state left (one pushed again cheaper is passed over); none: the search is over. */
  pop(): { c: number; k: number } | undefined {
    let top = this.take()
    while (top && top.c > (this.cost.get(top.k) ?? Infinity)) top = this.take()
    return top
  }

  /** The top of the heap, taken off it. */
  private take() {
    const heap = this.heap
    const top = heap[0]
    const last = heap.pop()
    if (heap.length && last) {
      heap[0] = last
      this.sink()
    }
    return top
  }

  private sink() {
    const heap = this.heap
    for (let n = 0, m = this.least(n); m !== n; n = m, m = this.least(n)) [heap[n], heap[m]] = [heap[m], heap[n]]
  }

  /** Of a node of the heap and its two children, the cheapest. */
  private least(n: number) {
    return [2 * n + 1, 2 * n + 2]
      .filter(c => c < this.heap.length)
      .reduce((a, c) => (this.heap[c].c < this.heap[a].c ? c : a), n)
  }

  /** The points a state was come to by, from the first. */
  back(k: number): Point[] {
    const points: Point[] = []
    for (let n: number | undefined = k; n !== undefined; n = this.from.get(n)) {
      const { p } = this.at(n)
      if (!points.length || !same(points[0], p)) points.unshift(p)
    }
    return points
  }
}

/** Without the points a line only passes through straight. */
function straight(points: Point[]): Point[] {
  return points.filter((p, k) => {
    const [a, b] = [points[k - 1], points[k + 1]]
    return !a || !b || !((a.x === p.x && p.x === b.x) || (a.y === p.y && p.y === b.y))
  })
}

/**
 * A frame's own line - from its door, or between two of its nodes, not on an arc - as the canvas draws it: its ends (a
 * line to a node of an earlier column - a member's to its discussion, a helper's spawn line - is drawn from that one, `turned`:
 * its arrow at its start), and its points where it goes round a card (`laneLine`); none: React Flow draws it from its
 * handles (`laneLegs`). `boxes`: the frame's nodes and its walls (`wallsOf`).
 */
export function frameLine(
  e: GraphEdge,
  rect: (id: string) => Point & Size,
  door: boolean,
  boxes: (Point & Size)[],
  taken: Line[] = [],
): { source: string; target: string; points: Point[] | null; turned: boolean } {
  const [s, t] = [rect(e.source), rect(e.target)]
  const turned = !door && !stacked(s, t) && t.x < s.x
  const [source, target] = turned ? [e.target, e.source] : [e.source, e.target]
  return { source, target, points: laneLine(rect(source), rect(target), door, boxes, taken), turned }
}
