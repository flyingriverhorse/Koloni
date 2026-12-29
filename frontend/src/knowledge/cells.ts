/** Where the cells of the Sources comb stand, and how it is pulled about and zoomed: plain arithmetic, no page. */

export interface Point {
  x: number
  y: number
}
/** How far the comb is pulled from the box's middle, and how near it is. */
export interface View extends Point {
  z: number
}
export interface Box {
  width: number
  height: number
}

/** A cell's height over its width. */
export const TALL = 1.1547
export const CLOSEST = 1.8
export const FURTHEST = 0.35
/** As far as the comb goes out by itself to show every cell: a name still reads. */
const READS = 0.88
const GAP = 7

/** A cell's width: a little smaller as they become many. */
export const sizeOf = (count: number) => (count <= 7 ? 142 : count <= 12 ? 128 : count <= 19 ? 118 : 108)

/** From one cell to the next in its row, and from one row to the next. */
export const stepOf = (size: number) => ({ across: size + GAP, down: (size + GAP) * 0.87 })

const ROUND = [
  [1, 0],
  [0, 1],
  [-1, 1],
  [-1, 0],
  [0, -1],
  [1, -1],
]

/** The middle of each cell: the first in the comb's middle, the others round it, ring by ring - so one more moves none. */
export function placesOf(count: number): Point[] {
  const cells = [[0, 0]]
  for (let ring = 1; cells.length < count; ring++) {
    let [q, r] = [0, -ring]
    for (const [dq, dr] of ROUND)
      for (let at = 0; at < ring; at++) {
        cells.push([q, r])
        q += dq
        r += dr
      }
  }
  const { across, down } = stepOf(sizeOf(count))
  return cells.slice(0, count).map(([q, r]) => ({ x: (q + r / 2) * across, y: r * down }))
}

const WAYS: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0],
  ArrowRight: [1, 0],
  ArrowUp: [0, -1],
  ArrowDown: [0, 1],
}

/** The nearest cell that lies the way an arrow key points; null for another key, or where none lies there. */
export function nextTo(places: Point[], at: number, key: string): number | null {
  const way = WAYS[key]
  let next: number | null = null
  let nearest = Infinity
  if (way)
    places.forEach((place, to) => {
      const [x, y] = [place.x - places[at].x, place.y - places[at].y]
      const far = Math.abs(x) + Math.abs(y)
      if (x * way[0] + y * way[1] < 1 || far >= nearest) return
      next = to
      nearest = far
    })
  return next
}

const between = (low: number, value: number, high: number) => Math.max(low, Math.min(high, value))

/** Never pulled out of sight: a cell always stands near the box's middle. */
export function held(view: View, places: Point[]): View {
  const far = (of: (place: Point) => number) => Math.max(0, ...places.map(place => Math.abs(of(place)))) * view.z + 40
  const [x, y] = [far(place => place.x), far(place => place.y)]
  return { x: between(-x, view.x, x), y: between(-y, view.y, y), z: view.z }
}

/** Nearer or further about a point (from the box's middle): what lies there stays there. */
export function zoomed(view: View, by: number, places: Point[], about: Point = { x: 0, y: 0 }): View {
  const z = between(FURTHEST, view.z * by, CLOSEST)
  const from = (at: number, pulled: number) => at - ((at - pulled) * z) / view.z
  return held({ x: from(about.x, view.x), y: from(about.y, view.y), z }, places)
}

/** One cell wholly in sight, pulled only as far as it needs. */
export function shown(view: View, at: number, places: Point[], box: Box): View {
  const place = places[at]
  if (!place) return view
  const size = sizeOf(places.length)
  const into = (length: number, half: number, where: number, pulled: number) => {
    const room = Math.max(0, length / 2 - half * view.z)
    const now = where * view.z + pulled
    return pulled + between(-room, now, room) - now
  }
  return held(
    { x: into(box.width, size * 0.6, place.x, view.x), y: into(box.height, size * 0.68, place.y, view.y), z: view.z },
    places,
  )
}

/** Every cell in sight, as long as its name still reads; else the chosen one. */
export function fitted(places: Point[], box: Box, chosen: number): View {
  const size = sizeOf(places.length)
  const [xs, ys] = [places.map(place => place.x), places.map(place => place.y)]
  const middle = (all: number[]) => (Math.min(...all) + Math.max(...all)) / 2
  const span = (all: number[]) => Math.max(...all) - Math.min(...all)
  const all = Math.min(1, (box.width - 24) / (span(xs) + size * 1.1), (box.height - 24) / (span(ys) + size * 1.27))
  const z = Math.max(READS, all)
  const view = { x: -middle(xs) * z, y: -middle(ys) * z, z }
  return all < READS ? shown(view, chosen, places, box) : held(view, places)
}

/** A hexagon with soft corners, in a box of 100 by 115.47. */
export const HEXAGON = (() => {
  const corners = [
    [50, 0],
    [100, 28.87],
    [100, 86.6],
    [50, 115.47],
    [0, 86.6],
    [0, 28.87],
  ]
  const toward = (from: number[], to: number[]) =>
    from.map((value, at) => (value + (to[at] - value) * 0.16).toFixed(2)).join(' ')
  const drawn = corners.map((corner, at) => {
    const [before, after] = [corners[(at + 5) % 6], corners[(at + 1) % 6]]
    return `${at ? 'L' : 'M'}${toward(corner, before)}Q${corner.join(' ')} ${toward(corner, after)}`
  })
  return `${drawn.join('')}Z`
})()
