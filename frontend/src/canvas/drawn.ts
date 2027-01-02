import { Position } from '@xyflow/react'
import type { CanvasChart, CanvasThing } from '../api/types'
import type { GraphNode } from './deriveGraph'
import { type Layout, NODE_H, NODE_W, farthest } from './layout'
import { STEP_W, isMap } from './planLayout'
import type { Rect, Size } from './viewport'

export type Point = Pick<Rect, 'x' | 'y'>

/**
 * Where what is drawn on the Canvas stands (0.2.6): text and groups as the Orchestrator and the user put them
 * (app/canvas.py), in an area of their own beside the map of the work, counted from that area's corner - inside a group
 * from the group's.
 */

/** Before a drawn thing's id, where it is a node or a line of the canvas: no agent, step or file is called so. */
export const DRAWN = 'drawn:'
export const isDrawn = (id: string) => id.startsWith(DRAWN)
export const idOf = (node: string) => node.slice(DRAWN.length)

/** The node an arrow is let go of on, anywhere on it: no need to hit a side. */
export function underPointer(event: MouseEvent | TouchEvent): string | undefined {
  const { clientX, clientY } = 'changedTouches' in event ? event.changedTouches[0] : event
  const on = document.elementFromPoint(clientX, clientY)?.closest('.react-flow__node')
  return on?.getAttribute('data-id') ?? undefined
}
export const isGroupOf = (thing: CanvasThing) => thing.title != null
/** What is said of a box of the work (work.ts), not a thing drawn: by its node's id, which has a colon as no drawn thing's. */
export const isOfWork = (thing: CanvasThing) => thing.id.includes(':')
export const isArrow = (thing: CanvasThing) => thing.from != null

/** How small a thing can be made (app/canvas.py `SIZES`): smaller, a chart's numbers lie over each other. */
export const leastOf = (thing: CanvasThing): Size =>
  thing.chart ? { width: 240, height: 180 } : { width: 80, height: 80 }
export const MOST = 4000

/** Clear of the work, and of the lines that run beside it. */
const AREA_GAP = 160
const UNDER_GAP = 64
const GAP = 32
/** Things with no place of their own stand side by side, and go on in the next row past this. */
const ROW = 1000
/** Inside a group: its padding, and its title over what it holds. */
const PAD = 16
const HEAD = 44
const LEAST: Size = { width: 240, height: 120 }
/** One that fills itself is a column, from the start as wide as a step in it; a folded one its title. */
const COLUMN: Size = { width: STEP_W + 2 * PAD, height: 120 }
const FOLDED: Size = { width: 240, height: HEAD + PAD }

const touch = (a: Rect, b: Rect) =>
  a.x < b.x + b.width + GAP && b.x < a.x + a.width + GAP && a.y < b.y + b.height + GAP && b.y < a.y + a.height + GAP

export const overlap = (a: Rect, b: Rect) =>
  a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height

/** The first free place from `at` to the right, and how far down what stood in the way reaches. */
export function past(taken: Rect[], at: Point, size: Size): { at: Rect; low: number } {
  const here = { ...at, ...size }
  let low = at.y
  for (let hit = taken.find(r => touch(here, r)); hit; hit = taken.find(r => touch(here, r))) {
    here.x = hit.x + hit.width + GAP
    low = Math.max(low, hit.y + hit.height + GAP)
  }
  return { at: here, low }
}

/** Where a new thing of this size goes in `seen`: as near its middle as nothing of `taken` is in the way, else where it
 *  covers the least; left of `left` only where nothing else is free. (The nearest free place has each side at the middle,
 *  at the edge of `seen` or beside something.) */
export function freeIn(seen: Rect, taken: Rect[], size: Size, left = -Infinity): Point {
  // (A pixel more than `touch` asks: on whole pixels it still pushes nothing aside.)
  const gap = GAP + 1
  const near = taken.filter(one => overlap(one, seen))
  const middle = { x: seen.x + (seen.width - size.width) / 2, y: seen.y + (seen.height - size.height) / 2 }
  const along = (at: 'x' | 'y', by: 'width' | 'height') => {
    const last = seen[at] + seen[by] - size[by]
    const sides = near.flatMap(one => [one[at] + one[by] + gap, one[at] - size[by] - gap])
    const edges = at === 'x' ? [left, seen.x, last] : [seen.y, last]
    return [middle[at], ...[...sides, ...edges].filter(one => one >= seen[at] && one <= last)]
  }
  const shared = (from: number, far: number, other: number, its: number) =>
    Math.max(0, Math.min(from + far, other + its + gap) - Math.max(from, other - gap))
  const covered = (at: Point) =>
    near.reduce(
      (sum, one) => sum + shared(at.x, size.width, one.x, one.width) * shared(at.y, size.height, one.y, one.height),
      0,
    )
  const far = (at: Point) => Math.hypot(at.x - middle.x, at.y - middle.y)
  // (`left` is a whole pixel, the middle may be a part of one before it.)
  const isLeft = (at: Point) => Number(at.x < left - 1)
  const ys = along('y', 'height')
  const [best] = along('x', 'width')
    .flatMap(x => ys.map(y => ({ x, y })))
    .map(at => ({ at, covers: Math.round(covered(at)), far: far(at) }))
    .sort((a, b) => a.covers - b.covers || isLeft(a.at) - isLeft(b.at) || a.far - b.far)
  return best.at
}

/** Somebody put it where it is - not only the page, which keeps the place of what was let stand (`laidNow`). */
const isPut = (thing: CanvasThing) => !!thing.placed_by && !thing.near

/** Those that share one corner: first where each was put, what only the page had there making way, then each `near` another
 *  right beside it, the rest in rows of at most `wide`. For what of the work stands among them (`work`) all make way. */
function lay(
  things: CanvasThing[],
  sizeOf: (thing: CanvasThing) => Size,
  corner: Point,
  wide = ROW,
  work: Rect[] = [],
): Map<string, Rect> {
  const placed = new Map<string, Rect>()
  const put = (thing: CanvasThing, at: Rect) => void placed.set(thing.id, at)
  const taken = () => [...work, ...placed.values()]
  // (And what was put, for what made way.)
  const firm = [...work]
  // (A group that fills itself grows by itself: what the page had beside it goes aside, not the group.)
  const rank = (thing: CanvasThing) => (isPut(thing) ? 0 : thing.holds ? 1 : 2)
  for (const thing of things.filter(one => one.at).sort((a, b) => rank(a) - rank(b))) {
    const size = sizeOf(thing)
    // (A group's own edge holds them; the area goes on to every side.)
    const at = {
      x: Math.max(thing.at![0], corner.x || -Infinity),
      y: Math.max(thing.at![1], corner.y || -Infinity),
      ...size,
    }
    const makesWay = (isPut(thing) ? firm : taken()).some(one => overlap(one, at))
    const stands = makesWay ? past(taken(), at, size).at : at
    if (makesWay) firm.push(stands)
    put(thing, stands)
  }
  let row = corner.y
  const begun = new Set<string>()
  const place = (thing: CanvasThing) => {
    if (placed.has(thing.id) || begun.has(thing.id)) return
    begun.add(thing.id)
    const size = sizeOf(thing)
    const target = things.find(one => one.id === thing.near)
    if (target) place(target)
    const beside = target && placed.get(target.id)
    if (beside) return put(thing, past(taken(), { x: beside.x + beside.width + GAP, y: beside.y }, size).at)
    let free = past(taken(), { x: corner.x, y: row }, size)
    while (free.at.x > corner.x && free.at.x + size.width > corner.x + wide) {
      row = free.low
      free = past(taken(), { x: corner.x, y: row }, size)
    }
    put(thing, free.at)
  }
  things.forEach(place)
  return placed
}

/** Where each text and group stands, and how big it is: a group at least as big as what it holds. `work`: the boxes of the
 *  work that were put among them. */
export function arrange(
  things: CanvasThing[],
  sizeOf: (thing: CanvasThing) => Size,
  work: Rect[] = [],
): Map<string, Rect> {
  const boxes = things.filter(thing => !isArrow(thing))
  const groups = new Set(boxes.filter(isGroupOf).map(group => group.id))
  const inside = new Map<string, Rect>()
  const big = new Map<string, Size>()
  for (const group of boxes.filter(isGroupOf)) {
    const its = boxes.filter(thing => thing.in === group.id)
    const held = lay(
      // (Folded, what is still seen in it stands right under its title.)
      group.fold ? its.map(thing => ({ ...thing, at: undefined, near: undefined })) : its,
      sizeOf,
      { x: PAD, y: HEAD },
      group.fold || group.holds ? 0 : ROW,
    )
    for (const [id, at] of held) inside.set(id, at)
    const least = group.fold ? FOLDED : group.holds ? COLUMN : LEAST
    const [width, height] = (!group.fold && group.size) || [least.width, least.height]
    big.set(group.id, {
      width: Math.max(width, ...[...held.values()].map(r => r.x + r.width + PAD)),
      height: Math.max(height, ...[...held.values()].map(r => r.y + r.height + PAD)),
    })
  }
  const top = boxes.filter(thing => !groups.has(thing.in ?? ''))
  return new Map([...lay(top, thing => big.get(thing.id) ?? sizeOf(thing), { x: 0, y: 0 }, ROW, work), ...inside])
}

/** Whether groups that fill themselves take in all the work, whatever it stands at: little is left on the map then. */
export const takesAll = (things: CanvasThing[]) =>
  (['waiting', 'working', 'done'] as const).every(how => things.some(thing => thing.holds === how))

/** Where that area begins with no work drawn. */
export const NOWHERE: Point = { x: 0, y: 0 }
/** Where the area of what is drawn begins: right of the turn's work as it is laid out, level with its top; `under`: below
 *  it, from its left - groups that hold all the work are then seen with what is left of the map. */
export function besideWork(nodes: GraphNode[], layout: Layout, sizes: Record<string, Size>, under = false): Point {
  const boxes = nodes.flatMap(({ id, parent }) => {
    const at = parent ? undefined : layout.positions[id]
    return at ? [{ ...at, ...(layout.sizes[id] ?? sizes[id] ?? { width: NODE_W, height: NODE_H }) }] : []
  })
  if (boxes.length === 0) return NOWHERE
  const lines = isMap(nodes) ? farthest(nodes, layout) : { x: 0, y: 0 }
  const [left, top] = [Math.min(...boxes.map(b => b.x)), Math.min(...boxes.map(b => b.y))]
  if (under) return { x: left, y: Math.max(lines.y, ...boxes.map(b => b.y + b.height)) + UNDER_GAP }
  return { x: Math.max(lines.x, ...boxes.map(b => b.x + b.width)) + AREA_GAP, y: top }
}

/** What stands over a chart. */
export const calledChart = ({ title, y, file }: CanvasChart) => title ?? `${y.join(', ')} in ${file}`

/** What a thing is called where it is not seen: its first words, without the signs of Markdown. */
export const firstWords = (thing: CanvasThing | undefined) =>
  (thing?.title ?? thing?.text ?? (thing?.chart ? calledChart(thing.chart) : ''))
    .replace(/[|#*`>-]+/g, ' ')
    .trim()
    .split(/\s+/)
    .slice(0, 6)
    .join(' ')

/** A thing's place counted from the area's corner, whatever it is in. */
export function across(things: CanvasThing[], places: Map<string, Rect>, id: string): Rect | undefined {
  const at = places.get(id)
  const box = places.get(things.find(one => one.id === id)?.in ?? '')
  return at && box ? { ...at, x: at.x + box.x, y: at.y + box.y } : at
}

/** The group a thing dropped at `at` (from the area's corner) is in: the one its middle is over. */
export function groupAt(things: CanvasThing[], places: Map<string, Rect>, at: Rect): string | undefined {
  const [x, y] = [at.x + at.width / 2, at.y + at.height / 2]
  return things.filter(isGroupOf).find(({ id }) => {
    const box = places.get(id)
    return box && x >= box.x && x <= box.x + box.width && y >= box.y && y <= box.y + box.height
  })?.id
}

/** The places of those that have none of their own, as they are drawn now: sent with a move, so that only what was moved
 *  moves. Not of what stands in a folded group, or was put in one by nobody. `own`: what a box of the work is kept as. */
export const laidNow = (things: (CanvasThing & { own?: string })[], places: Map<string, Rect>, but: string[]) =>
  Object.fromEntries(
    things.flatMap(thing => {
      const at = places.get(thing.id)
      const group = things.find(one => one.id === thing.in)
      const isLoose = !at || thing.at || but.includes(thing.id) || group?.fold || (group?.holds && isOfWork(thing))
      return isLoose ? [] : [[thing.own ?? thing.id, [Math.round(at.x), Math.round(at.y)]]]
    }),
  )

/** The sides an arrow leaves and comes in at: those that face each other. */
export function sidesOf(from: Rect, to: Rect): [Position, Position] {
  const dx = to.x + to.width / 2 - from.x - from.width / 2
  const dy = to.y + to.height / 2 - from.y - from.height / 2
  // (One over the other, whatever lies between: by their foot and top.)
  const over = from.x < to.x + to.width && to.x < from.x + from.width
  if (!over) return dx > 0 ? [Position.Right, Position.Left] : [Position.Left, Position.Right]
  return dy > 0 ? [Position.Bottom, Position.Top] : [Position.Top, Position.Bottom]
}
