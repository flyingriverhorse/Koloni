/** The shape of a jar on the shelf (a hexagon seen from its front, a little from above) and of the honey in it. */
export interface JarShape {
  /** Half its width at the glass, where its shoulder ends, and its whole width and height as drawn. */
  s: number
  cx: number
  width: number
  height: number
  /** Its mouth, its shoulder and its floor; `d`: how far the front face stands lower than the sides. */
  top: number
  shoulder: number
  floor: number
  d: number
  /** Where honey stands: at nothing left, and full. */
  low: number
  high: number
}

/** The large jar with a lid is a plan's main limit; the small open one beside it another of its limits. */
export function shapeOf(large: boolean): JarShape {
  const [s, h, top] = large ? [47, 118, 27] : [31, 66, 9]
  const shoulder = top + (large ? 17 : 11)
  const floor = shoulder + h
  const d = 0.1386 * s
  const cx = s + 8
  return { s, cx, width: 2 * cx, height: floor + d + 6, top, shoulder, floor, d, low: floor - 4, high: shoulder + 3 }
}

/** How high honey of so many percent stands in it. */
export const heightOf = ({ low, high }: JarShape, percent: number) => low - ((low - high) * percent) / 100

const line = (points: [number, number][]) => `M${points.map(p => p.map(n => n.toFixed(1)).join(' ')).join('L')}Z`

/** The honey as it is now, on its way to its level. */
export interface Honey {
  /** How full the jar is, in percent. */
  now: number
  /** How far its top leans, and how far it is pushed to lean. */
  lean: number
  push: number
  /** Down to where the thin film it left on the glass reaches, at the left side and at the right; null: it left none. */
  film: [number, number] | null
}

export const still = (now: number): Honey => ({ now, lean: 0, push: 0, film: null })

/** How far down the honey's top is at `x` from the jar's middle: it leans within the glass. */
const topAt = (jar: JarShape, { now, lean }: Honey, x: number) =>
  Math.min(jar.low, Math.max(jar.high, heightOf(jar, now) + lean * x))
/** Half the honey's own width: a little inside the glass. */
const inside = (jar: JarShape) => jar.s - 5
const sidesOf = (jar: JarShape, is: Honey) => [-1, 1].map(side => topAt(jar, is, side * inside(jar)))

/** The honey as it is: its left, right and front faces, the light in all three, its top, then its film on the glass. */
export function honeyOf(jar: JarShape, is: Honey): string[] {
  const { cx, low } = jar
  const s = inside(jar)
  const d = 0.1386 * s
  const at = (x: number, down: number): [number, number] => [cx + x, Math.min(low, topAt(jar, is, x) + down)]
  const [left, frontLeft, frontRight, right] = [at(-s, 0), at(-s / 2, d), at(s / 2, d), at(s, 0)]
  const floorLeft: [number, number] = [cx - s / 2, low + d]
  const floorRight: [number, number] = [cx + s / 2, low + d]
  const [from, to] = is.film ?? sidesOf(jar, is)
  const film = (part: number, down: number): [number, number] => [
    cx + s * (2 * part - 1),
    Math.min(low, from + (to - from) * part + down),
  ]
  return [
    line([left, frontLeft, floorLeft, [cx - s, low]]),
    line([frontRight, right, [cx + s, low], floorRight]),
    line([frontLeft, frontRight, floorRight, floorLeft]),
    line([left, frontLeft, frontRight, right, [cx + s, low], floorRight, floorLeft, [cx - s, low]]),
    line([left, frontLeft, frontRight, right, at(s / 2, -d), at(-s / 2, -d)]),
    line([film(0, 0), film(0.25, d), film(0.75, d), film(1, 0), right, frontRight, frontLeft, left]),
  ]
}

/** Honey is thick. In seconds: how long it takes to fill, to give way to a push, to flow back, and its film to sink. */
const FILL = 0.9
const GIVE = 0.4
const BACK = 0.95
const CLING = 1.3
const MOST_LEAN = 0.2

/** The pointer went over it, so many pixels to the right: it is pushed to lean. */
export const pushed = (is: Honey, by: number): Honey => ({
  ...is,
  push: Math.max(-MOST_LEAN, Math.min(MOST_LEAN, is.push + by * 0.0022)),
})

/** It `seconds` later: nearer its level and flowing back, never past either (no spring). Null once it is still. */
export function next(jar: JarShape, { now, lean, push, film }: Honey, to: number, seconds: number): Honey | null {
  const left = (time: number) => Math.exp(-seconds / time)
  // (How the lean follows a push that fades, solved for any step: a fast screen and a slow one show the same.)
  const follows = (push * BACK) / (BACK - GIVE)
  const is: Honey = {
    now: to + (now - to) * left(FILL),
    lean: follows * left(BACK) + (lean - follows) * left(GIVE),
    push: push * left(BACK),
    film: null,
  }
  const sides = sidesOf(jar, is)
  const [a, z] = sides.map((side, at) => Math.min(side, side + ((film?.[at] ?? side) - side) * left(CLING)))
  const wet = Math.max(sides[0] - a, sides[1] - z)
  const moves = Math.abs(is.now - to) > 0.1 || Math.abs(is.lean) > 0.001 || Math.abs(is.push) > 0.001 || wet > 0.4
  return moves ? { ...is, film: [a, z] } : null
}
