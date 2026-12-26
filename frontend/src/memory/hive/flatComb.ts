import type { CellView, Light } from '../places'
import type { Spots } from './spots'

const COS = Math.sqrt(3)
/** Between two cells, and round the comb. */
const GAP = 4
const PAD = 13
const MOST_R = 104

/** A pointed-top hexagon's corners. */
export const hexagon = (x: number, y: number, r: number) =>
  [0, 1, 2, 3, 4, 5]
    .map(corner => (Math.PI / 180) * (60 * corner - 90))
    .map(angle => `${(x + r * Math.cos(angle)).toFixed(1)},${(y + r * Math.sin(angle)).toFixed(1)}`)
    .join(' ')

export const diamond = (x: number, y: number, r: number) => `${x},${y - r} ${x + r},${y} ${x},${y + r} ${x - r},${y}`

export interface Comb {
  r: number
  per: number
  rows: number
  /** The middle of the cell at `row`, `column`. */
  at: (row: number, column: number) => { x: number; y: number }
}

/** The largest cells, up to a size, that `count` of them fit with into `width` by `height`. */
export function layout(count: number, width: number, height: number): Comb {
  const fits = [1, 2, 3, 4, 5].map(per => {
    const rows = Math.max(1, Math.ceil(count / per))
    const across = ((width - 2 * PAD) / (per + (rows > 1 ? 0.5 : 0)) - GAP) / COS
    const down = (height - 2 * PAD - (rows - 1) * GAP) / (1.5 * rows + 0.5)
    return { per, rows, r: Math.max(8, Math.min(MOST_R, across, down)) }
  })
  const { per, rows, r } = fits.reduce((best, one) => (one.r > best.r + 0.5 ? one : best))
  const step = r * COS + GAP
  const down = r * 1.5 + GAP * 0.87
  const left = (width - (per + (rows > 1 ? 0.5 : 0)) * step) / 2 + step / 2
  const top = (height - ((rows - 1) * down + 2 * r)) / 2 + r
  return {
    r,
    per,
    rows,
    at: (row, column) => ({ x: left + column * step + (row % 2 ? step / 2 : 0), y: top + row * down }),
  }
}

/** Where each cell and each light of the flat comb stands. */
export function flatSpots(cells: CellView[], comb: Comb): Spots {
  const { r, per } = comb
  const spots: Spots = { cells: new Map(), lights: new Map() }
  cells.forEach(({ name, lights }, i) => {
    const { x, y } = comb.at(Math.floor(i / per), i % per)
    spots.cells.set(name, {
      middle: [x, y],
      name: [x, y - r * 0.5],
      count: [x, y + r * 0.7],
      wide: r * 0.86,
      high: r * 0.86,
      size: Math.max(11, Math.min(14, r * 0.16)),
      facing: 1,
    })
    for (const light of lights) spots.lights.set(light.id, { at: lightAt(light, x, y, r), facing: 1 })
  })
  return spots
}
const lightAt = (light: Light, x: number, y: number, r: number): [number, number] => [
  x + light.x * r * 0.95,
  y - light.y * r * 0.95,
]

/** A line from one light to another, bowed a little; it begins and ends at their edge. */
export function threadBetween([ax, ay]: [number, number], [bx, by]: [number, number], edge: number): string {
  const [dx, dy] = [bx - ax, by - ay]
  const long = Math.hypot(dx, dy) || 1
  const [ux, uy] = [dx / long, dy / long]
  const off = Math.min(edge, long / 3)
  const bend = Math.min(44, long * 0.16) * (dx < 0 ? -1 : 1)
  const middle = `${(ax + bx) / 2 + uy * bend} ${(ay + by) / 2 - ux * bend}`
  return `M${ax + ux * off} ${ay + uy * off}Q${middle} ${bx - ux * off} ${by - uy * off}`
}
