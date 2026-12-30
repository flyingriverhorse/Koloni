/**
 * Where each line's 💬 count sits (the owner's, 10 Dec: three counts round two agents one under the other sat on each
 * other in the gap between the columns) - and, on a map of steps, what its findings lines say. A pure function of the
 * lines - their corners and where each would sit -, and a small board the lines put themselves on as they are drawn, from
 * which each reads its place.
 */

export type Pt = { x: number; y: number }
/** A line with a count on it: its corners, where its count would sit (on it), and the count's size. */
export type ChipLine = { id: string; points: Pt[]; at: Pt; width: number; height: number }

/** Room kept between two counts, and how far a count slides along its line a step. */
const GAP = 4
const STEP = 4

/** How many points a curve is read at. */
const CURVE = 8

/**
 * A path as `edges.tsx` and React Flow write it (M, L, Q, C), as points on it: its corners, and each curve read at a few
 * points along it - never its control points, which lie off the line drawn.
 */
export function pointsOf(path: string): Pt[] {
  const points: Pt[] = []
  for (const [, op, rest] of path.matchAll(/([MLQC])([^MLQC]*)/g)) {
    const n = [...rest.matchAll(/-?\d+(?:\.\d+)?(?:e-?\d+)?/g)].map(Number)
    const given = Array.from({ length: Math.floor(n.length / 2) }, (_, at) => ({ x: n[2 * at], y: n[2 * at + 1] }))
    const from = points[points.length - 1]
    if ((op === 'Q' || op === 'C') && from) points.push(...curve([from, ...given]))
    else points.push(...given)
  }
  return points
}

/** A Bézier curve through its control points (the first its start), read at `CURVE` points after its start. */
function curve(controls: Pt[]): Pt[] {
  return Array.from({ length: CURVE }, (_, at) => {
    const t = (at + 1) / CURVE
    let row = controls
    while (row.length > 1)
      row = row.slice(1).map((p, i) => ({ x: row[i].x + (p.x - row[i].x) * t, y: row[i].y + (p.y - row[i].y) * t }))
    return row[0]
  })
}

/**
 * A line that goes round outside both its ends (out of a card's right side and back into one on its left): the middle of
 * its outermost upright leg - the side it goes round on, where the line is seen to be its own -; null for any other line.
 */
export function outerSpot(points: Pt[]): Pt | null {
  if (points.length < 2) return null
  const ends = Math.max(points[0].x, points[points.length - 1].x)
  let best: { x: number; from: number; to: number } | null = null
  for (let at = 0; at < points.length - 1;) {
    let end = at
    while (end + 1 < points.length && Math.abs(points[end + 1].x - points[at].x) < 1) end++
    const leg = { x: points[at].x, from: points[at].y, to: points[end].y }
    if (end > at && leg.x > ends + 4 && Math.abs(leg.to - leg.from) >= 16 && (!best || leg.x > best.x)) best = leg
    at = Math.max(end, at + 1)
  }
  return best && { x: best.x, y: (best.from + best.to) / 2 }
}

/** The point `s` along a line's corners, and how long the line is. */
function along(points: Pt[], s: number): Pt {
  let left = s
  for (let at = 0; at < points.length - 1; at++) {
    const [a, b] = [points[at], points[at + 1]]
    const long = Math.hypot(b.x - a.x, b.y - a.y)
    if (left <= long && long > 0) return { x: a.x + ((b.x - a.x) * left) / long, y: a.y + ((b.y - a.y) * left) / long }
    left -= long
  }
  return points[points.length - 1]
}

const lengthOf = (points: Pt[]) =>
  points.slice(1).reduce((sum, p, at) => sum + Math.hypot(p.x - points[at].x, p.y - points[at].y), 0)

/** How far along its line a point is (its nearest place on it). */
function sOf(points: Pt[], p: Pt): number {
  let [best, bestD, gone] = [0, Infinity, 0]
  for (let at = 0; at < points.length - 1; at++) {
    const [a, b] = [points[at], points[at + 1]]
    const long = Math.hypot(b.x - a.x, b.y - a.y)
    const t = long ? Math.max(0, Math.min(1, ((p.x - a.x) * (b.x - a.x) + (p.y - a.y) * (b.y - a.y)) / long ** 2)) : 0
    const d = Math.hypot(a.x + (b.x - a.x) * t - p.x, a.y + (b.y - a.y) * t - p.y)
    if (d < bestD) [best, bestD] = [gone + t * long, d]
    gone += long
  }
  return best
}

/** By its middle. */
export type Box = Pt & { width: number; height: number }
const meets = (a: Box, b: Box) =>
  Math.abs(a.x - b.x) < (a.width + b.width) / 2 + GAP && Math.abs(a.y - b.y) < (a.height + b.height) / 2 + GAP

/** The places on a line a few px apart, the nearest to where its count would sit first. */
function spotsOf({ points, at }: ChipLine): Pt[] {
  const [long, s0] = [lengthOf(points), sOf(points, at)]
  return Array.from({ length: Math.floor(long / STEP) + 1 }, (_, step) => [s0 - step * STEP, s0 + step * STEP])
    .flat()
    .filter(s => s >= 0 && s <= long)
    .map(s => along(points, s))
}

const legsOf = (points: Pt[]): Box[] =>
  points.slice(1).map((to, i) => ({
    x: (points[i].x + to.x) / 2,
    y: (points[i].y + to.y) / 2,
    width: Math.abs(to.x - points[i].x),
    height: Math.abs(to.y - points[i].y),
  }))

/**
 * Each line's count, by its id: where it would sit, unless one placed before it or one of `boxes` is within a few px of
 * it - then it slides along its own line to the nearest free place, first where it runs by itself; where its line has
 * none, it stays where it would sit. The line with the least room beside the boxes first (then by id): the same lines give
 * the same places in any order.
 */
export function chipPlaces(lines: ChipLine[], boxes: Box[] = []): Record<string, Pt> {
  const taken = [...boxes]
  const legs: Box[] = []
  const out: Record<string, Pt> = {}
  const all = lines.map(line => {
    const clearOf = (others: Box[]) => (p: Pt) =>
      !others.some(box => meets(box, { ...p, width: line.width, height: line.height }))
    return { line, clearOf, spots: spotsOf(line).filter(clearOf(boxes)) }
  })
  all.sort((a, b) => a.spots.length - b.spots.length || (a.line.id < b.line.id ? -1 : 1))
  for (const { line, clearOf, spots } of all) {
    let at = line.at
    if (!clearOf(taken)(at)) {
      const free = spots.filter(clearOf(taken))
      at = free.find(clearOf(legs)) ?? free[0] ?? at
    }
    out[line.id] = at
    taken.push({ ...at, width: line.width, height: line.height })
    legs.push(...legsOf(line.points))
  }
  return out
}

/**
 * The counts of a canvas, as its lines are drawn: each puts its line on (`put`) and takes it off when gone (`drop`); its
 * place is read with `at` - none yet, where it would sit. Placed again only where a line changed.
 */
export class ChipBoard {
  private lines = new Map<string, ChipLine>()
  private boxes: Box[] = []
  private places: Record<string, Pt> = {}
  private told = new Set<() => void>()

  put(line: ChipLine) {
    const was = this.lines.get(line.id)
    if (was && JSON.stringify(was) === JSON.stringify(line)) return
    this.lines.set(line.id, line)
    this.settle()
  }

  /** The boxes none may cover. */
  stand(boxes: Box[]) {
    if (JSON.stringify(boxes) === JSON.stringify(this.boxes)) return
    this.boxes = boxes
    this.settle()
  }

  drop(id: string) {
    if (this.lines.delete(id)) this.settle()
  }

  at = (id: string): Pt | undefined => this.places[id]

  subscribe = (tell: () => void) => {
    this.told.add(tell)
    return () => {
      this.told.delete(tell)
    }
  }

  private settle() {
    const next = chipPlaces([...this.lines.values()], this.boxes)
    // (A place that did not move keeps its object: a count reads no change for it.)
    for (const [id, p] of Object.entries(next)) {
      const was = this.places[id]
      if (was && was.x === p.x && was.y === p.y) next[id] = was
    }
    this.places = next
    for (const tell of this.told) tell()
  }
}
