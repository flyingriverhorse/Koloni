import { Matrix4, Vector3 } from 'three'
import { clamp, mix, type Point } from './shapes'

const { sin, cos, PI, max, hypot, sqrt } = Math

/** Cells in a row round the hive, and the angle from one to the next. */
export const ROUND = 10
export const STEP = (2 * PI) / ROUND
const RISE = (STEP * sqrt(3)) / 2

/** A place on the hive's side: its height, its distance from the middle, and how far up it is in the body's own width
 *  (`u`): measured so, the rows lie closer where the hive is narrower, and every cell stays a true hexagon. */
interface Side {
  u: number
  r: number
  y: number
}

/** The hive's side from its top to its bottom, widest low down. */
const SIDE = ((): Side[] => {
  const side: Side[] = []
  for (let i = 0; i <= 900; i++) {
    const f = 0.1 + (i / 900) * (PI - 0.2)
    const r = 2.42 * sin(f) ** 0.86 * (1 - 0.25 * cos(f) - 0.05 * cos(2 * f))
    const y = 3.02 * cos(f) + 0.1
    const was = side.at(-1)
    side.push({ r, y, u: was ? was.u - hypot(r - was.r, y - was.y) / ((r + was.r) / 2) : 0 })
  }
  const wide = side.reduce((a, b) => (b.r > a.r ? b : a)).u
  return side.map(p => ({ ...p, u: p.u - wide + RISE * 0.45 }))
})()

/** The side at a height `y`, or at `u`. */
export function sideAt(key: 'u' | 'y', x: number): Side {
  let [a, b] = [0, SIDE.length - 1]
  while (b - a > 1) {
    const middle = (a + b) >> 1
    if (SIDE[middle][key] > x) a = middle
    else b = middle
  }
  const [p, q] = [SIDE[a], SIDE[b]]
  const f = clamp((x - p[key]) / (q[key] - p[key] || 1))
  return { u: mix(p.u, q.u, f), r: mix(p.r, q.r, f), y: mix(p.y, q.y, f) }
}

function point(turn: number, u: number): Vector3 {
  const { r, y } = sideAt('u', u)
  return new Vector3(r * sin(turn), y, r * cos(turn))
}
const upwards = (u: number) =>
  point(0, u + 0.01)
    .sub(point(0, u - 0.01))
    .normalize()
const outwards = (u: number) => new Vector3(1, 0, 0).cross(upwards(u))

/** One row of cells, as its cell at the front: its middle, its way up and out, its size, how much wider it gets
 *  outwards (across, upwards), and its corners. */
export interface Row {
  odd: boolean
  middle: Vector3
  up: Vector3
  out: Vector3
  size: number
  wide: Point
  corners: Point[]
}

function rowAt(k: number): Row | null {
  const u = k * RISE
  const edge = STEP / 1.7
  if (u + edge > SIDE[0].u || u - edge < SIDE.at(-1)!.u || sideAt('u', u).r < 0.62) return null
  const [middle, up, out] = [point(0, u), upwards(u), outwards(u)]
  const long = STEP / sqrt(3)
  const corners = [
    [0, long],
    [-STEP / 2, long / 2],
    [-STEP / 2, -long / 2],
    [0, -long],
    [STEP / 2, -long / 2],
    [STEP / 2, long / 2],
  ].map(([a, b]): Point => {
    const p = point(a, u + b).sub(middle)
    return [p.x, p.dot(up)]
  })
  const size = (corners[5][0] - corners[1][0] + corners[4][0] - corners[2][0]) / 4 / 0.89
  const bend = outwards(u + 0.12)
    .sub(outwards(u - 0.12))
    .dot(up)
  const wide: Point = [
    (size * out.z) / middle.z,
    size * max(0, bend / point(0, u + 0.12).distanceTo(point(0, u - 0.12))),
  ]
  return {
    odd: k % 2 !== 0,
    middle,
    up,
    out,
    size,
    wide,
    corners: corners.map(([x, y]): Point => [x / size, y / size]),
  }
}

/** The rows, from the top. */
export const ROWS: Row[] = Array.from({ length: 15 }, (_, i) => rowAt(7 - i)).filter(row => row !== null)

/** One cell: its row and its place in it, how far round it stands, its own space in the hive, its middle, its way out. */
export interface Cell {
  row: number
  at: number
  turn: number
  size: number
  wide: Point
  space: Matrix4
  out: Vector3
  middle: Vector3
}

export const CELLS: Cell[] = ROWS.flatMap(({ odd, middle, up, out, size, wide }, row) =>
  Array.from({ length: ROUND }, (_, at) => {
    const turn = (at + (odd ? 0.5 : 0)) * STEP
    const spin = new Matrix4().makeRotationY(turn)
    const space = new Matrix4()
      .makeBasis(new Vector3(1, 0, 0), up, out)
      .setPosition(middle)
      .premultiply(spin)
    const turned = { out: out.clone().transformDirection(spin), middle: middle.clone().applyMatrix4(spin) }
    return { row, at, turn, size, wide, space, ...turned }
  }),
)

/** Which cell the first folder takes, the second, …: those nearest the front, so that most is seen before one turns it. */
export const SEATS: number[] = CELLS.map((cell, i) => ({
  i,
  front: cell.out.z * 1.1 + cell.size * 4 + (sin(cell.turn) > 0 ? 0.001 : 0),
}))
  .sort((a, b) => b.front - a.front)
  .map(({ i }) => i)
