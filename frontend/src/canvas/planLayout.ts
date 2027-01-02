import { FEW } from '../agents/foundWords'
import { type CrewData, placesOf } from './bestWay'
import type { Box as Stood } from './chipPlaces'
import type { GraphEdge, GraphNode } from './deriveGraph'
import { CARD_STEP, type Direction, type Layout, blockSize } from './layout'
import type { GoalData, StepData } from './planMap'
import type { SharedData } from './sharedColumn'

/**
 * Where a map of steps (planMap.ts) stands: the Orchestrator over the middle of it, your message on its one side and what no
 * step has on its other, the steps in their rows, and under them when it is done. Every line runs square through the gaps
 * between the boxes. Reckoned the way the work goes (`main`) and across it (`cross`), so that to the right is the same map
 * lying down.
 */

export const STEP_W = 270
export const GOAL_W = 482

/** Between two rows, with room for this many lines side by side; for each more; between two boxes of a row. */
const ROW = 40
const RAILS = 2
const RAIL = 10
const BESIDE = 36
/** So many steps of a row stand side by side on any canvas: one under the other they would say that one waits for the other. */
export const LEAST_ROW = 3
/** How wide two of them are. */
export const TWO_STEPS = 2 * STEP_W + BESIDE
/** How far in an agent stands under the one that opened it. */
const IN = 28
/** How far a line going back runs outside the boxes: what it says (74 px wide at most, half on each side of it) stands
 *  clear of them. */
const OUT = 42
/** From one agent's box under a step to the next (canvas.css `.step-crew`); how far right of them what one found goes back to
 *  another of them, and to a second one (PlanNodes.tsx `Back`). */
export const CREW = 58
export const BACK = 24
export const BACK_NEXT = 10
/** Where the middle of an agent's box is in its `CREW`; how far in it stands under its step, and each one under another; and
 *  how much lower a line back meets it on the left, clear of the one it hangs on there (canvas.css `.step-agent`). */
const ROW_MIDDLE = 33
const CREW_IN = 28
const UNDER_IN = 26
const LOWER = 12
/** How far over the Orchestrator a line back comes in at its top. */
const OVER = 18

interface Point {
  x: number
  y: number
}
interface Size {
  width: number
  height: number
}
/** A box, reckoned along the work and across it: from its corner. */
interface Box {
  id: string
  main: number
  cross: number
  long: number
  wide: number
  /** How much of `long` is a step's own box, not its agents': there a line going back meets it. */
  own: number
  /** What the cards under it take, along the work and across it: a line leaves from under them. */
  foot: number
  aside: number
  /** What the lines back from one of its agents to another take beside it, across the work or along it. */
  back: number
  past: number
  /** What its frame takes before it, across the work. */
  fore?: number
}
/** Where a line back meets a box, so far along the work; on the left so much lower, and so far in (an agent's box there). */
interface Meets {
  box: Box
  at: number
  lower: number
  inset: number
}
const inMiddle = (box: Box): Meets => ({ box, at: box.own / 2, lower: 0, inset: 0 })
/** A corner of a line: along the work, and across it. */
type Corner = [main: number, cross: number]

/** One that stands in a row of the map: a step, or those opened side by side for one. */
export const inRow = ({ kind }: GraphNode) => kind === 'step' || kind === 'crew'
/** (All its steps may stand in groups of the Canvas, work.ts: when it is done is left.) */
export const isMap = (nodes: GraphNode[]) => nodes.some(node => inRow(node) || node.kind === 'goal')

/** How big the box of a step, or of when it is done, is: as measured (`size`), before that by its words. */
export function mapSize(node: GraphNode): Size {
  if (node.size) return node.size
  if (node.kind === 'goal') {
    const { points, found } = node.data as GoalData
    const [left, done] = (['left', 'done'] as const).map(look => found.filter(one => one.look === look).length)
    const high = (rows: number) => (rows > FEW ? 22 : rows * 40)
    const list = found.length && 22 + high(found.length - left - done) + high(left) + (done && 22)
    return { width: GOAL_W, height: 44 + Math.ceil(points.length / 2) * 38 + list }
  }
  const { name, said, more, gone } = node.data as StepData
  const lines = (text: string, most: number, at = 2) => Math.min(at, Math.ceil(text.length / most))
  const rows = (more ? 1 : 0) + gone.length
  return {
    width: STEP_W,
    height: 24 + lines(name, 32, 4) * 19 + rows * 20 + lines(said, 38) * 18 + crewOf(node),
  }
}

/** How high the boxes of a step's agents hang under its own (canvas.css, `.step-crew`). */
export const crewOf = (node: GraphNode) => (node.kind === 'step' ? (node.data as StepData).team.length * CREW : 0)
/** How wide the lines back beside them are. */
export function backRoom(node: GraphNode): number {
  const to = new Set(node.kind === 'step' ? (node.data as StepData).back.map(one => one.to) : [])
  return to.size && BACK + (to.size - 1) * BACK_NEXT + 6
}

/** What no line's words may cover on a map: its boxes, each with the lines back beside a step's agents. */
export function stoodOn(nodes: GraphNode[], positions: Layout['positions'], sizeOf: (id: string) => Size): Stood[] {
  if (!isMap(nodes)) return []
  return nodes.flatMap(node => {
    const [at, { width, height }] = [positions[node.id], sizeOf(node.id)]
    const wide = width + backRoom(node)
    return at && !node.parent ? [{ x: at.x + wide / 2, y: at.y + height / 2, width: wide, height }] : []
  })
}

/** `all` in rows of at most `most`, as even as they come. */
function broken<T>(all: T[], most: number): T[][] {
  const per = Math.ceil(all.length / Math.ceil(all.length / most))
  return Array.from({ length: Math.ceil(all.length / per) }, (_, i) => all.slice(i * per, (i + 1) * per))
}

/** `columns`: how many steps stand in a row, `LEAST_ROW` at least; 1 also has the message over the Orchestrator
 *  (`bestColumns`). `sizeOf`: how big any box is; one of files has put what it holds into `sizes` and `positions` by then. */
export function planLayout(
  nodes: GraphNode[],
  edges: GraphEdge[],
  direction: Direction,
  columns: number,
  { sizeOf, positions, sizes }: Pick<Layout, 'positions' | 'sizes'> & { sizeOf: (node: GraphNode) => Size },
): Layout {
  const down = direction === 'down'
  const cardsOf = (id: string) =>
    edges.flatMap(edge => {
      const card = edge.shared && edge.source === id && nodes.find(node => node.id === edge.target)
      return card ? [{ edge, card, size: blockSize(card.data as SharedData) }] : []
    })
  const boxOf = (node: GraphNode): Box => {
    const { width, height } = sizeOf(node)
    const under = cardsOf(node.id).reduce((sum, { size }) => sum + CARD_STEP + size.height, 0)
    // (To the right, a line runs to the step's own box, not to the middle of all that hangs under it.)
    const crew = crewOf(node)
    const [long, wide, foot, aside] = down ? [height, width, under, 0] : [width, height - crew, 0, under + crew]
    const [back, past] = down ? [backRoom(node), 0] : [0, backRoom(node)]
    return { id: node.id, main: 0, cross: 0, long, wide, own: down ? height - crew : width, foot, aside, back, past }
  }
  const of = (...kinds: GraphNode['kind'][]) =>
    nodes.filter(node => kinds.includes(node.kind) && !node.parent).map(boxOf)
  const lead = nodes.find(node => node.kind === 'agent')!
  const top = boxOf(lead)
  const rows = [
    [top],
    ...rowsOf(nodes, edges, down ? Math.max(LEAST_ROW, columns) : nodes.length, boxOf),
    of('goal'),
  ].filter(row => row.length)
  rows.forEach(centre)
  const inGap = railsOf(rows, edges)
  // The message, with its files, before the Orchestrator; behind it what no step has.
  const before = of('request', 'attachment', 'files')
  const behind = nodes.filter(node => node !== lead && ['agent', 'discussion'].includes(node.kind)).map(boxOf)
  const head = standBefore(before, top, down && columns === 1)
  standBehind(behind, endOf(top) + BESIDE, edges)
  let main = 0
  rows.forEach((row, i) => {
    for (const box of row) box.main = main
    const long = Math.max(
      ...row.map(box => box.long + box.foot + box.past),
      ...(i ? [] : [...before, ...behind].map(box => box.main + box.long + box.foot)),
    )
    main += long + gapOf(inGap[i])
  })
  const all = [...rows.flat(), ...before, ...behind]
  const around = [[top, ...behind], ...rows.slice(1)]
  const at = new Map(all.map(box => [box.id, box]))
  const within = new Map(nodes.map(node => [node.id, boxesIn(node, at.get(node.id), down)]))
  const each = around.map(row => row.flatMap(box => within.get(box.id) ?? [box]))
  const start = Math.min(...all.map(box => box.cross))
  const point = ([along, across]: Corner): Point =>
    down ? { x: across - start, y: along + head } : { x: along, y: across - start }
  /** Where a line back meets a step's box: at its agent's own row, where that is shown; else in the middle of the box it
   *  leads to, the step's or that of one of those side by side (`end`).
   *  shortcut: one gone on with since is drawn as who goes on, under another id: the step's. */
  const meets = (id: string, agent?: string, end?: string): Meets => {
    const [node, place] = [nodes.find(one => one.id === id)!, at.get(id)!]
    const { team = [] } = node.data as Partial<StepData | CrewData>
    const row = down && node.kind === 'step' ? team.findIndex(one => one.id === agent) : -1
    if (row >= 0) {
      const inset = CREW_IN + Math.min(team[row].under, 3) * UNDER_IN
      return { box: place, at: place.own + row * CREW + ROW_MIDDLE, lower: LOWER, inset }
    }
    const boxes = within.get(id) ?? [place]
    const box = boxes.find(one => `agent:${one.id}` === end) ?? boxes[0]
    const isUnder = down && team.some(one => one.id === box.id && one.under)
    return { ...inMiddle(box), lower: isUnder ? LOWER : 0 }
  }
  const trunks: Layout['trunks'] = {}
  for (const edge of edges) {
    const [from, to] = [at.get(edge.source), at.get(edge.target)]
    if (!from || !to) continue
    const way =
      edge.findings !== undefined
        ? wayBack(
            each,
            meets(edge.source, edge.agents?.from, edge.ends?.[0]),
            meets(edge.target, edge.agents?.to, edge.ends?.[1]),
            before,
          )
        : edge.step
          ? wayOn(rows, inGap, railOf(edges, edge), from, to)
          : from.main < 0
            ? onDown({ ...from, main: -ROW, long: 0 }, to)
            : across(from, to)
    trunks[edge.id] = way.map(point)
  }
  const placed: Layout['positions'] = {
    ...positions,
    ...Object.fromEntries(all.map(box => [box.id, point([box.main, box.cross])])),
  }
  const lines: Layout['lines'] = {}
  for (const box of all) hang(cardsOf(box.id), box, down, { positions: placed, sizes, lines })
  return {
    positions: placed,
    sizes,
    lines,
    ways: {},
    groups: [],
    trunks,
  }
}

/** The boxes of those side by side, each for itself: a line back leads to one of them. */
function boxesIn(node: GraphNode, place: Box | undefined, down: boolean): Box[] | undefined {
  if (node.kind !== 'crew' || !place) return undefined
  const { boxes } = placesOf(node.data as CrewData, down)
  const places = boxes.map(box => (down ? box.x : box.y))
  const [first, last] = [Math.min(...places), Math.max(...places)]
  return boxes.map(({ id, x, y, width, height }) => {
    const [main, cross, long, wide] = down ? [y, x, height, width] : [x, y, width, height]
    // (To the edge of their frame, for the first and the last of them.)
    const back = cross === last ? place.wide - cross - wide : 0
    const fore = cross === first ? cross : 0
    const at = { main: place.main + main, cross: place.cross + cross }
    return { id, ...at, long, wide, own: long, foot: 0, aside: 0, back, past: 0, fore }
  })
}

interface Card {
  edge: GraphEdge
  card: GraphNode
  size: ReturnType<typeof blockSize>
}
/** What an agent made: under its box, as wide as that. */
function hang(
  cards: Card[],
  { id, long, wide }: Box,
  down: boolean,
  { positions, sizes, lines }: Pick<Layout, 'positions' | 'sizes' | 'lines'>,
) {
  const [width, height] = down ? [wide, long] : [long, wide]
  const { x, y: top } = positions[id]
  let foot = top + height
  for (const { edge, card, size } of cards) {
    const y = foot + CARD_STEP
    positions[card.id] = { x, y }
    sizes[card.id] = { width, height: size.height }
    lines[edge.id] = { x1: x + width / 2, y1: foot, x2: x + width / 2, y2: y }
    foot = y + size.height
  }
}

/** The steps' rows, each broken where more would stand side by side than have room, and in the order of what they wait for. */
function rowsOf(nodes: GraphNode[], edges: GraphEdge[], most: number, boxOf: (node: GraphNode) => Box): Box[][] {
  const steps = nodes.filter(inRow)
  const rowOf = (node: GraphNode) => (node.data as StepData | CrewData).row
  const place = new Map<string, number>()
  const rows: Box[][] = []
  for (const row of [...new Set(steps.map(rowOf))].sort((a, b) => a - b)) {
    const under = (node: GraphNode) => {
      const over = edges.filter(e => e.step && e.target === node.id).flatMap(e => place.get(e.source) ?? [])
      return over.length ? over.reduce((sum, at) => sum + at, 0) / over.length : 0
    }
    const here = steps.filter(node => rowOf(node) === row).sort((a, b) => under(a) - under(b))
    // (From the middle, as they are drawn.)
    here.forEach((node, i) => place.set(node.id, i - (here.length - 1) / 2))
    rows.push(...broken(here.map(boxOf), most))
  }
  return rows
}

function centre(row: Box[]) {
  // (The lines back of the last one stick out: a step alone stays under the Orchestrator.)
  let cross = -(
    row.reduce((sum, box) => sum + box.wide + box.aside + box.back + BESIDE, -BESIDE - row.at(-1)!.back) / 2
  )
  for (const box of row) {
    box.cross = cross
    cross = endOf(box) + BESIDE
  }
}

/** One after the other along the work, from the Orchestrator's own place. */
function stack(boxes: Box[], cross: number) {
  let main = 0
  for (const box of boxes) {
    Object.assign(box, { main, cross })
    main += box.long + box.foot + 14
  }
}

/** The message and its files left of the Orchestrator, or `over` it, where one step has room: how high they reach over it. */
function standBefore(before: Box[], top: Box, over: boolean): number {
  const wide = Math.max(0, ...before.map(box => box.wide))
  stack(before, over ? middle(top) - wide / 2 : top.cross - BESIDE - wide)
  if (!over) return 0
  const head = Math.max(0, ...before.map(box => box.main + box.long + ROW))
  for (const box of before) box.main -= head
  return head
}

/** What no step has, right of the Orchestrator: one that another of them opened a little further in than that one. */
function standBehind(behind: Box[], cross: number, edges: GraphEdge[]) {
  stack(behind, cross)
  for (const box of behind) {
    const opener = behind.find(one => edges.some(e => e.spawn && e.source === one.id && e.target === box.id))
    if (opener) box.cross = opener.cross + IN
  }
}

const endOf = (box: Box) => box.cross + box.wide + box.aside + box.back
const middle = (box: Box) => box.cross + box.wide / 2
const rowWith = (rows: Box[][], box: Box) => rows.findIndex(row => row.includes(box))

/** What lines share a rail: those that lead to the same step - or, each the only one to its step, come from the same. */
const railOf = (edges: GraphEdge[], edge: GraphEdge) =>
  edges.some(one => one.step && one.target === edge.target && one !== edge) ? `to ${edge.target}` : `of ${edge.source}`

/** Of each gap - under the row of that number - its rails: two lines of which nothing is shared never run on each other. */
function railsOf(rows: Box[][], edges: GraphEdge[]): string[][] {
  const rails: string[][] = rows.map(() => [])
  const boxes = new Map(rows.flat().map(box => [box.id, box]))
  for (const edge of edges.filter(one => one.step)) {
    const [from, to] = [boxes.get(edge.source), boxes.get(edge.target)]
    if (!from || !to) continue
    const [a, b] = [rowWith(rows, from), rowWith(rows, to) - 1]
    if (a === b && middle(from) === middle(to)) continue
    const name = railOf(edges, edge)
    for (const gap of new Set([a, b])) if (!rails[gap].includes(name)) rails[gap].push(name)
  }
  return rails
}

const gapOf = (rails: string[]) => ROW + Math.max(0, rails.length - RAILS) * RAIL

/** A line from a box to one in a later row: out of its foot, along the gap under it, past the rows between where none of
 *  their boxes stands, along the gap over the other and in at its top. */
function wayOn(rows: Box[][], inGap: string[][], name: string, from: Box, to: Box): Corner[] {
  const [a, b] = [rowWith(rows, from), rowWith(rows, to)]
  const [out, into] = [middle(from), middle(to)]
  const rail = (gap: number) => {
    const at = inGap[gap].indexOf(name) + 1
    const foot = rows[gap + 1][0].main - gapOf(inGap[gap])
    return foot + (gapOf(inGap[gap]) * (at || 1)) / (inGap[gap].length + 1)
  }
  const past = rows.slice(a + 1, b).flat()
  // (Lines that meet turn where they meet: under the first half of a broken row they would seem to lead to its second.)
  const lane = name.startsWith('to ') ? laneBy(past, into, out) : laneBy(past, out, into)
  const corners: Corner[] = [
    [from.main + from.long + from.foot, out],
    [rail(a), out],
    [rail(a), lane],
    [rail(b - 1), lane],
    [rail(b - 1), into],
    [to.main, into],
  ]
  return straightened(corners)
}

/** Where a line goes past these boxes: straight on, or straight down to where it leads, else in the nearest gap. */
function laneBy(past: Box[], out: number, into: number): number {
  const room = 8
  const free = (cross: number) => past.every(box => cross < box.cross - room || cross > endOf(box) + room)
  if (!past.length || free(into)) return into
  if (free(out)) return out
  const beside = past.flatMap(box => [box.cross - BESIDE / 2, endOf(box) + BESIDE / 2]).filter(free)
  const far = (cross: number) => Math.abs(cross - out) + Math.abs(cross - into)
  return beside.reduce((best, one) => (far(one) < far(best) ? one : best))
}

/** A box as it stands seen from the other side: what is left of it is right of it. */
const turned = (box: Box): Box => ({
  ...box,
  cross: -endOf(box),
  wide: box.wide + box.aside + box.back,
  aside: 0,
  back: box.fore ?? 0,
})
const asIs = (box: Box) => box
/** Whether another box of its row stands between it and the outside. */
const isShut = (row: Box[], box: Box) => row.some(other => other.cross >= box.cross + box.wide)

/** Which side a line back runs on: the left where fewer of its two ends have another box in the way there, else the right.
 *  (Your message, left of the Orchestrator, is none: a line comes in over it.) */
function isLeft(rows: Box[][], ends: Meets[]): boolean {
  const shut = (seen: typeof turned) =>
    ends.filter(({ box }) => isShut(rows[rowWith(rows, box)].map(seen), seen(box))).length
  return shut(turned) < shut(asIs)
}

/** Back to an earlier step, round the outside of all that stands between, on the side that is free (`isLeft`): reckoned as if
 *  that were the right. `message`: what stands left of the Orchestrator, in the first row. */
function wayBack(rows: Box[][], from: Meets, to: Meets, message: Box[] = []): Corner[] {
  const left = isLeft(rows, [from, to])
  const seen = left ? turned : asIs
  // (Not where it stands over the Orchestrator.)
  const beside = left ? message.filter(box => box.main + box.long > rows[0][0].main) : []
  const all = rows.map((row, i) => (i ? row : [...row, ...beside]).map(seen))
  const [a, b] = [rowWith(rows, from.box), rowWith(rows, to.box)]
  const lane = Math.max(...all.slice(Math.min(a, b), Math.max(a, b) + 1).flatMap(row => row.map(endOf))) + OUT
  /** Out of a box's side to the lane: over the row it stands in where another stands beside it there. */
  const side = (meets: Meets, row: number): Corner[] => {
    const box = seen(meets.box)
    const [end, at] = [endOf(box), box.main + meets.at + (left ? meets.lower : 0)]
    const edge = end - box.back - (left ? meets.inset : 0)
    if (!isShut(all[row], box))
      return [
        [at, edge],
        [at, lane],
      ]
    // (In at the Orchestrator's top: beside it your message's own line comes in.)
    if (left && !row)
      return [
        [box.main, -middle(meets.box)],
        [box.main - OVER, -middle(meets.box)],
        [box.main - OVER, lane],
      ]
    return [
      [at, edge],
      [at, end + BESIDE / 2],
      [box.main - 8, end + BESIDE / 2],
      [box.main - 8, lane],
    ]
  }
  const corners = straightened([...side(from, a), ...side(to, b).reverse()])
  return left ? corners.map(([main, cross]) => [main, -cross]) : corners
}

/** From the one's foot, cards and all, to the other's top, turning half way. */
function onDown(from: Box, to: Box): Corner[] {
  const foot = from.main + from.long + from.foot
  const half = (foot + to.main) / 2
  return straightened([
    [foot, middle(from)],
    [half, middle(from)],
    [half, middle(to)],
    [to.main, middle(to)],
  ])
}

/** Between two that stand beside each other: out of the one's side, into the other's. */
function across(from: Box, to: Box): Corner[] {
  if (from.main < to.main && from.cross < to.cross && to.cross < endOf(from)) return hangsIn(from, to)
  const [a, b] = from.cross < to.cross ? [from, to] : [to, from]
  const half = (endOf(a) + b.cross) / 2
  const at = (box: Box) => box.main + box.long / 2
  const corners = straightened([
    [at(a), endOf(a)],
    [at(a), half],
    [at(b), half],
    [at(b), b.cross],
  ])
  return a === from ? corners : corners.reverse()
}

/** From an agent of no step to one it opened: out of its foot, down before those between, into the other's side. */
function hangsIn(from: Box, to: Box): Corner[] {
  const [at, side] = [to.main + to.long / 2, from.cross + IN / 2]
  return [
    [from.main + from.long + from.foot, side],
    [at, side],
    [at, to.cross],
  ]
}

/** Without the corners at which it does not turn. */
function straightened(corners: Corner[]): Corner[] {
  const apart = corners.filter(([m, c], i) => !i || m !== corners[i - 1][0] || c !== corners[i - 1][1])
  return apart.filter(([m, c], i) => {
    const [before, after] = [apart[i - 1], apart[i + 1]]
    if (!before || !after) return true
    return !(before[0] === m && m === after[0]) && !(before[1] === c && c === after[1])
  })
}

/** What stands beside each end of a line back, and between the two: its rows, where boxes were dragged. */
function rowsNow(from: Box, to: Box, others: Box[]): Box[][] {
  const over = (one: Box) => others.concat(from, to).filter(other => other !== one && isAbreast(one, other))
  const between = others.filter(
    one =>
      one.main < Math.max(from.main + from.long, to.main + to.long) &&
      one.main + one.long > Math.min(from.main, to.main),
  )
  return [[to, ...over(to)], between, [from, ...over(from)]]
}
const isAbreast = (a: Box, b: Box) => a.main < b.main + b.long && b.main < a.main + a.long

type Dragged = Point & Size & { under: number; crew: number }
/** A line with an end the user dragged elsewhere. `under`: how far a box's cards hang under it; `crew`: how much of it is its
 *  agents'. One back takes its side anew, by where the `others` stand now, clear of your `message`. */
export function draggedLine(
  edge: GraphEdge,
  from: Dragged,
  to: Dragged,
  { down, others, message }: { down: boolean; others: Dragged[]; message: Dragged[] },
): Point[] {
  const box = (one: Dragged): Box =>
    down
      ? {
          id: '',
          main: one.y,
          cross: one.x,
          long: one.height,
          wide: one.width,
          own: one.height - one.crew,
          foot: one.under,
          aside: 0,
          back: 0,
          past: 0,
        }
      : {
          id: '',
          main: one.x,
          cross: one.y,
          long: one.width,
          wide: one.height,
          own: one.width,
          foot: 0,
          aside: one.under,
          back: 0,
          past: 0,
        }
  const [a, b] = [box(from), box(to)]
  // (One over the other: your message, over the Orchestrator.)
  const over = a.cross < endOf(b) && b.cross < endOf(a) && a.main + a.long <= b.main
  const back = () => wayBack(rowsNow(a, b, others.map(box)), inMiddle(a), inMiddle(b), message.map(box))
  const corners = edge.findings !== undefined ? back() : edge.step || over ? onDown(a, b) : across(a, b)
  return corners.map(([main, cross]) => (down ? { x: cross, y: main } : { x: main, y: cross }))
}
