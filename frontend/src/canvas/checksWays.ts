import type { GraphEdge, GraphNode, GroupData } from './deriveGraph'
import { type Box, PORT, ROW_GAP, type Side, SIDES, TEAM_FOOT, TEAM_PAD, route, same, stacked, wallsOf } from './layout'

type Rect = { x: number; y: number; width: number; height: number }
type Point = { x: number; y: number }
type Way = { source: string; target: string; points: Point[] }
/** A line drawn in a frame (`frameRoutes`): its ends, and its legs. */
export type Drawn = { source: string; target: string; legs: { x1: number; y1: number; x2: number; y2: number }[] }

/** The foot a frame writes its done line in, once its recipe is finished (`wallsOf`). */
export const footOf = (frame: GraphNode | undefined) =>
  (frame?.data as GroupData | undefined)?.finished ? TEAM_FOOT : 0

/** The strip over a finished frame's foot, under its last row: a box with no lanes of its own. */
const stripOver = (f: Rect): Box => ({
  x: f.x,
  y: f.y + f.height - TEAM_FOOT - TEAM_PAD,
  width: f.width,
  height: TEAM_PAD,
  quiet: true,
})

/** The side of `r` a point of a line is on; null: none. */
function sideAt(r: Rect, p: Point): Side | null {
  if (Math.abs(p.x - r.x) < 0.5) return 'left'
  if (Math.abs(p.x - r.x - r.width) < 0.5) return 'right'
  if (Math.abs(p.y - r.y) < 0.5) return 'top'
  return Math.abs(p.y - r.y - r.height) < 0.5 ? 'foot' : null
}

/**
 * The sides of a card other lines come in at - several leaving by one side is how React Flow fans them (the review, 9 Dec: the
 * Orchestrator's arrow went round over its own header) -, and an approved plan's or the Scout's line's end: a line that goes
 * round by its corners (`routed`) where it meets the card; one of two cards one over the other at its top (or foot); any
 * other, as React Flow draws it, at its left side (its right, from a card right of it).
 */
function takenSides(
  id: string,
  edges: GraphEdge[],
  rect: (id: string) => Rect,
  routed: Record<string, Way>,
  out = false,
) {
  const taken = new Set<Side | null>()
  for (const e of edges.filter(f => (f.target === id || (f.source === id && (out || f.plan))) && !f.shared)) {
    const way = routed[e.id]
    if (way) taken.add(sideAt(rect(id), way.source === id ? way.points[0] : way.points[way.points.length - 1]))
    else taken.add(defaultSide(e, id === e.source, rect))
  }
  return taken
}

/** The side a line React Flow draws leaves (`out`) or comes into its card at. */
function defaultSide(e: GraphEdge, out: boolean, rect: (id: string) => Rect): Side {
  const [s, t] = [rect(e.source), rect(e.target)]
  if (e.plan || stacked(s, t)) return out === (e.plan || t.y > s.y) ? 'foot' : 'top'
  return out === t.x >= s.x ? 'right' : 'left'
}

/**
 * The lines into a Checks box from whose work it checked (the owner's, 9 Dec: none behind a card): each square, round every card
 * of its turn - in a recipe's turn with both ends in its frame, of its frame, and the frame's walls and foot -, out of the card's
 * right side or foot where no other line of it meets it (never its left, where it is opened; one with another right beside it in
 * its row from below), the nearest first, the rest into the side it came in at: the ones of a row or a column share their last
 * leg. Where `rect` has each end; `routed`: the lines already going round. A frame's own line into it, at its door, is the frame's.
 * shortcut: each line is a search over every card of the turn, again at each frame of a drag (~6 ms for 10 changed agents, ~60 ms
 * for 30); bound the cards a line goes round to those between its ends if a big turn is seen to drag slowly.
 */
export function checksInWays(
  nodes: GraphNode[],
  edges: GraphEdge[],
  rect: (id: string) => Rect,
  placed: (id: string) => boolean,
  routed: Record<string, Way> = {},
  drawn: Map<string, Drawn[]> = new Map(),
) {
  const byId = new Map(nodes.map(n => [n.id, n]))
  const cards = nodes.filter(n => !n.parent && n.kind !== 'team' && placed(n.id))
  const into = edges.filter(e => {
    const box = byId.get(e.target)
    return (
      box?.kind === 'checks' && !e.plan && byId.get(e.source)?.kind !== 'team' && placed(e.source) && placed(box.id)
    )
  })
  if (!into.length) return []
  const box = byId.get(into[0].target)!
  const t = rect(box.id)
  const centre = (r: Rect) => [r.x + r.width / 2, r.y + r.height / 2]
  const far = (id: string) => Math.hypot(centre(rect(id))[0] - centre(t)[0], centre(rect(id))[1] - centre(t)[1])
  // (Every line into the box shares its sides - a frame's own too: the review's two frames.)
  // shortcut: a box whose every side another line meets gets no way (null): none such is drawn today; let them share then.
  const free = SIDES.filter(
    side =>
      !takenSides(
        box.id,
        edges.filter(e => e.target !== box.id),
        rect,
        routed,
        true,
      ).has(side),
  )
  let side: Side | null = null
  return [...into]
    .sort((a, b) => far(a.source) - far(b.source))
    .flatMap(e => {
      const points = wayIn(
        e.source,
        box,
        { cards, frame: byId.get(box.team ?? ''), rect, edges, routed, drawn },
        side ? [side] : free,
        free,
      )
      if (points && !side) side = sideAt(t, points[points.length - 1])
      return points ? [{ id: e.id, source: e.source, target: e.target, points }] : []
    })
}

type Turn = {
  cards: GraphNode[]
  frame?: GraphNode
  rect: (id: string) => Rect
  edges: GraphEdge[]
  routed: Record<string, Way>
  drawn: Map<string, Drawn[]>
}

/** One card's line into the box (`checksInWays`): into `into`, else any of `free`. */
function wayIn(source: string, box: GraphNode, turn: Turn, into: Side[], free: Side[]): Point[] | null {
  const { cards, frame, rect, edges, routed, drawn } = turn
  const [s, t] = [rect(source), rect(box.id)]
  const f = box.team ? rect(box.team) : null
  const inside = (r: Rect) =>
    !!f && r.x >= f.x && r.y >= f.y && r.x + r.width <= f.x + f.width && r.y + r.height <= f.y + f.height
  // (One end dragged out of its frame: the frame's walls would shut every way - round every card of the turn.)
  const framed = inside(s) && inside(t)
  const boxes: Box[] = framed
    ? [...cards.filter(n => n.team === box.team).map(n => rect(n.id)), ...wallsOf(f!, footOf(frame))]
    : cards.map(n => rect(n.id))
  const others = boxes.filter(b => !same(b, s) && !same(b, t))
  // (One with another right beside it in its row leaves from below - not up the gap over the row, where its round's lines run.)
  const hemmed = others.some(o => Math.abs(o.y - s.y) < 1 && o.x >= s.x + s.width && o.x - s.x - s.width <= ROW_GAP)
  const taken = takenSides(
    source,
    edges.filter(e => e.target !== box.id),
    rect,
    routed,
  )
  // (Its right or foot; where other lines use both - the Orchestrator's spawn line and the Scout's -, a side they leave free.)
  const open = (['right', 'foot', 'top', 'left'] as const).filter(side => !taken.has(side))
  const ahead = open.filter(side => side === 'right' || side === 'foot')
  // (Hemmed, where its foot is shut - a finished frame's last row, `stripOver` - or taken by a line: over the row.)
  const sides: Side[] = hemmed ? ['foot', 'top'] : ahead.length ? ahead : open.length ? open : ['right', 'foot']
  // (Beside the frame's own lines of other ends, not on them - `frameRoutes` -, and round the strip over a finished frame's
  // foot - the owner's, 11 Dec: the line into Checks ran along its done line.)
  const near = framed
    ? { legs: legsBut(drawn.get(box.team!) ?? [], source, box.id), strip: footOf(frame) ? [stripOver(f!)] : [] }
    : { legs: [], strip: [] }
  return firstWay(s, t, others, sides, [into, free], near)
}

/** `wayIn`'s way: off the lines and round the strip `near` it, into `into` else any of `free`; then through the strip, then on them. */
function firstWay(
  s: Rect,
  t: Rect,
  others: Box[],
  sides: Side[],
  [into, free]: [Side[], Side[]],
  { legs, strip }: { legs: Drawn['legs']; strip: Box[] },
): Point[] | null {
  const tries: [number, Side[], Drawn['legs'], Box[]][] = [
    [PORT, into, legs, strip],
    [PORT, free, legs, strip],
    [PORT, into, legs, []],
    [PORT, free, legs, []],
    [PORT, into, [], []],
    [PORT, free, [], []],
    [PORT / 3, free, [], []],
  ]
  for (const [gap, ways, beside, shut] of tries) {
    const way = route(s, t, [...others, ...shut], gap, sides, ways, beside)
    if (way) return way
  }
  return null
}

/** The legs of the lines drawn in a frame, but those of a line out of `source` or into `target`: a fork, a join. */
export const legsBut = (drawn: Drawn[], source: string, target: string) =>
  drawn.filter(one => one.source !== source && one.target !== target).flatMap(one => one.legs)
