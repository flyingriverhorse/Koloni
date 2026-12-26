import { BufferGeometry, Float32BufferAttribute } from 'three'

const { sin, cos, PI, min, max, hypot, exp } = Math

export type Point = [number, number]
/** A cell's corners for its distance from the middle, drawn in by the radius that rounds them. */
export type Outline = (apothem: number, round: number) => Point[]

export const clamp = (x: number, a = 0, b = 1) => min(b, max(a, x))
export const mix = (a: number, b: number, f: number) => a + (b - a) * f

/** One outline of a solid: its corners `core`, rounded by `r`, at height `z`, with its normal's outward and upward
 *  part, how open it is to the sky (`ao`) and how much light from inside the cell reaches it (`warm`). */
interface Ring {
  core: Point[]
  r: number
  z: number
  out: number
  up: number
  ao?: number
  warm?: number
}

/** An outline of so many equal sides, a corner up. */
const even =
  (sides: number): Outline =>
  (apothem, round) =>
    Array.from({ length: sides }, (_, i) => {
      const a = PI / 2 + (i * 2 * PI) / sides
      const size = (apothem - round) / cos(PI / sides)
      return [size * cos(a), size * sin(a)]
    })
export const hexagon = even(6)
export const diamond = even(4)

/** The outline of one row's cells: `corners` as they are at a distance of 0.89. */
export const like =
  (corners: Point[]): Outline =>
  (apothem, round) =>
    corners.map(([x, y]) => [(x * (apothem - round)) / 0.89, (y * (apothem - round)) / 0.89])

/** The angles that round off each corner of a convex outline. */
function arcsOf(core: Point[], step: number): number[][] {
  return core.map((p, i) => {
    const a = core[(i + core.length - 1) % core.length]
    const b = core[(i + 1) % core.length]
    const from = Math.atan2(-(p[0] - a[0]), p[1] - a[1])
    const turn = (Math.atan2(-(b[0] - p[0]), b[1] - p[1]) - from + 4 * PI) % (2 * PI)
    const n = max(2, Math.ceil(turn / step))
    return Array.from({ length: n + 1 }, (_, k) => from + (turn * k) / n)
  })
}

/** A solid from rings, each swept to the next. `loop` joins the last to the first, else both ends are closed. */
function sweep(rings: Ring[], loop = false): BufferGeometry {
  const arcs = arcsOf(rings[0].core, PI / 14)
  const position: number[] = []
  const normal: number[] = []
  const baked: number[] = []
  const index: number[] = []
  const add = (at: number[], n: number[], { ao = 1, warm = 0 }: Ring) => {
    position.push(...at)
    normal.push(...n)
    baked.push(ao, warm)
  }
  for (const ring of rings)
    arcs.forEach((arc, i) => {
      const [x, y] = ring.core[i]
      for (const a of arc)
        add([x + ring.r * cos(a), y + ring.r * sin(a), ring.z], [ring.out * cos(a), ring.out * sin(a), ring.up], ring)
    })
  const n = arcs.flat().length
  for (let k = 0; k < rings.length - (loop ? 0 : 1); k++)
    for (let i = 0; i < n; i++) {
      const next = ((k + 1) % rings.length) * n
      const [a, b, c, d] = [k * n + i, k * n + ((i + 1) % n), next + i, next + ((i + 1) % n)]
      index.push(...(loop ? [a, b, c, b, d, c] : [a, c, b, b, c, d]))
    }
  if (!loop)
    for (const k of [0, rings.length - 1]) {
      const { core, z, up } = rings[k]
      const at = position.length / 3
      const middle = (axis: 0 | 1) => core.reduce((sum, p) => sum + p[axis] / core.length, 0)
      add([middle(0), middle(1), z], [0, 0, up], rings[k])
      for (let i = 0; i < n; i++) {
        const [a, b] = [k * n + i, k * n + ((i + 1) % n)]
        index.push(at, ...(up > 0 ? [a, b] : [b, a]))
      }
    }
  return new BufferGeometry()
    .setAttribute('position', new Float32BufferAttribute(position, 3))
    .setAttribute('normal', new Float32BufferAttribute(normal, 3))
    .setAttribute('baked', new Float32BufferAttribute(baked, 2))
    .setIndex(index)
}

/** A quarter round from flat (up) to upright (out), as [out, up] pairs. */
const quarter = (n: number) =>
  Array.from({ length: n + 1 }, (_, k) => [sin((k / n) * (PI / 2)), cos((k / n) * (PI / 2))])

/** One sentence's light: a small plate with round edges. */
export function bead(outline: Outline): BufferGeometry {
  const [half, bevel, r] = [0.34, 0.2, 0.2]
  const core = outline(0.7, r)
  const top = quarter(4).map(([o, u]) => ({ core, r: r + bevel * o, z: half - bevel + bevel * u, out: o, up: u }))
  return sweep([...top, ...top.map(ring => ({ ...ring, z: -ring.z, up: -ring.up })).reverse()])
}

/** A cell's wall: up the outside, over the round lip, down the inside. */
export function wall(outline: Outline): BufferGeometry {
  const [outer, inner, r, ri, top] = [0.846, 0.672, 0.15, 0.13, 0.5]
  const round = (outer - inner) / 2
  const mid = (outer + inner) / 2
  const rings: Ring[] = []
  const put = (apothem: number, corner: number, ring: Omit<Ring, 'core' | 'r'>) =>
    rings.push({ core: outline(apothem, corner), r: corner, ...ring })
  for (const [o, u] of quarter(5))
    put(outer - 0.06 + 0.06 * o, r, { z: -0.54 - 0.06 * u, out: o, up: -u, ao: 0.5, warm: 0.35 })
  put(outer, r, { z: 0, out: 1, up: 0, ao: 0.8, warm: 0.24 })
  for (let k = 0; k <= 12; k++) {
    const a = (k / 12) * PI
    const z = top - round * 1.15 + round * 1.15 * sin(a)
    put(mid + round * cos(a), mix(r, ri, k / 12), { z, out: cos(a), up: sin(a), warm: 0.12 + (0.3 * k) / 12 })
  }
  for (const [z, ao] of [
    [0.2, 0.8],
    [0, 0.55],
    [-0.2, 0.36],
    [-0.5, 0.25],
  ])
    put(inner, ri, { z, out: -1, up: 0, ao, warm: 1 })
  return sweep(rings, true)
}

/** What fills a cell: honey, drawn up a little where it meets the wall, or a lid of wax (`dome`). */
export function pool(outline: Outline, dome: boolean): BufferGeometry {
  const rings = [0.6, 0.45, 0.3, 0.18, 0.1, 0.05, 0.02, 0].map((d): Ring => {
    const z = dome ? -0.1 * exp(-d * 9) : 0.075 * exp(-d * 16)
    const slope = dome ? 0.9 * exp(-d * 9) : -1.2 * exp(-d * 16)
    const l = hypot(slope, 1)
    const r = max(0.02, 0.13 - d * 0.18)
    const lit = { ao: mix(0.5, 1, clamp(d / 0.3)), warm: mix(1, 0.62, clamp(d / 0.5)) }
    return { core: outline(0.685 - d, r), r, z, out: slope / l, up: 1 / l, ...lit }
  })
  rings[0] = { ...rings[0], out: 0, up: 1 }
  return sweep([...rings, { core: outline(0.685, 0.13), r: 0.13, z: -0.2, out: 0, up: -1, ao: 0.3 }])
}
