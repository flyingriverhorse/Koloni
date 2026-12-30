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
  /** The page scrolls under the comb: the box is as high as its cells need (`tallOf`). */
  stacked?: boolean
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

// (No cell at all, nothing learned yet: no spread.)
const spread = (all: number[]) => (all.length ? { low: Math.min(...all), high: Math.max(...all) } : { low: 0, high: 0 })
const spanOf = (all: number[]) => spread(all).high - spread(all).low

/**
 * The cells where the page scrolls under the comb: its rings, or rows its width holds where they are wider, so that the
 * page's own scroll shows them all.
 */
export function stackedOf(count: number, width: number): Point[] {
  const size = sizeOf(count)
  const { across, down } = stepOf(size)
  const room = (width - 24) / READS - size * 1.1
  let places = placesOf(count)
  if (spanOf(places.map(place => place.x)) > room) {
    const most = Math.max(2, Math.floor(room / across) + 1)
    // (Every second row stands half a cell aside: one shorter where that would not fit.)
    const shorter = (most - 0.5) * across > room ? 1 : 0
    places = []
    for (let row = 0; places.length < count; row++)
      for (let at = 0; at < most - (row % 2) * shorter && places.length < count; at++)
        places.push({ x: (at + (row % 2) / 2) * across, y: row * down })
  }
  const { low, high } = spread(places.map(place => place.y))
  return places.map(({ x, y }) => ({ x, y: y - (low + high) / 2 }))
}

/** The height these cells need, so near. */
export const tallOf = (places: Point[], z: number) =>
  (spanOf(places.map(place => place.y)) + sizeOf(places.length) * 1.27) * z + 24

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
  const height = box.stacked ? Infinity : box.height
  return held(
    { x: into(box.width, size * 0.6, place.x, view.x), y: into(height, size * 0.68, place.y, view.y), z: view.z },
    places,
  )
}

/** Every cell in sight, as long as its name still reads; else the chosen one. */
export function fitted(places: Point[], box: Box, chosen: number): View {
  const size = sizeOf(places.length)
  const [xs, ys] = [places.map(place => place.x), places.map(place => place.y)]
  const middle = (all: number[]) => (spread(all).low + spread(all).high) / 2
  const height = box.stacked ? Infinity : box.height
  const all = Math.min(1, (box.width - 24) / (spanOf(xs) + size * 1.1), (height - 24) / (spanOf(ys) + size * 1.27))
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
