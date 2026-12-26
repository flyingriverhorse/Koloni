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

/** The honey at `percent`, its top leaning by `lean` as it sloshes: its left, right and front faces, the light in all three,
 *  then its top. */
export function honeyOf(jar: JarShape, percent: number, lean: number): string[] {
  const { cx, low } = jar
  const s = jar.s - 5
  const d = 0.1386 * s
  const y = heightOf(jar, percent)
  const at = (x: number, down: number): [number, number] => [cx + x, Math.min(low, y + down + lean * x)]
  const [left, frontLeft, frontRight, right] = [at(-s, 0), at(-s / 2, d), at(s / 2, d), at(s, 0)]
  const floorLeft: [number, number] = [cx - s / 2, low + d]
  const floorRight: [number, number] = [cx + s / 2, low + d]
  return [
    line([left, frontLeft, floorLeft, [cx - s, low]]),
    line([frontRight, right, [cx + s, low], floorRight]),
    line([frontLeft, frontRight, floorRight, floorLeft]),
    line([left, frontLeft, frontRight, right, [cx + s, low], floorRight, floorLeft, [cx - s, low]]),
    line([left, frontLeft, frontRight, right, at(s / 2, -d), at(-s / 2, -d)]),
  ]
}

/** The honey as it is now, on its way to `to`. */
export interface Slosh {
  now: number
  lean: number
  speed: number
}

/** The next drawing of it: nearer its level, its lean swinging out. Null once it is still. */
export function next({ now, lean, speed }: Slosh, to: number): Slosh | null {
  const gap = to - now
  const faster = (speed - lean * 0.035) * 0.93
  const leaning = Math.max(-0.16, Math.min(0.16, lean + faster))
  if (Math.abs(gap) < 0.1 && Math.abs(leaning) < 0.0008 && Math.abs(faster) < 0.0008) return null
  return { now: Math.abs(gap) < 0.1 ? to : now + gap * 0.055, lean: leaning, speed: faster }
}
