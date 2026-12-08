import type { Attached } from './recipeGraph'

/**
 * Candidates or Evolve drawn as a comb left of its step: one cell a candidate, one row a round, and a plate with its words, part
 * of its outline; a short stem ends on the knob at the step's left edge. Pure: sizes and points in the comb's own box (top-left
 * 0,0), so the board lays it out as a part and the tests measure it.
 */

export const PLATE_W = 156
export const PLATE_H = 46
export const PLATE_GAP = 4
export const STEM = 16
export const CELL_GAP = 2
const SQRT3 = Math.sqrt(3)
/** How far the plate's side points reach in from its corners. */
const PLATE_POINT = 9

/** The cell's radius by rounds: 11 for one, 9 up to 4, 6.8 above - every row is drawn, the cells smaller. */
export const cellRadius = (rounds: number) => (rounds === 1 ? 11 : rounds <= 4 ? 9 : 6.8)

/** Pointy-top cells: a row's step across, a row's step down (odd rows offset by half a cell), and their whole size. */
function cellsOf(most: number, rounds: number) {
  const r = cellRadius(rounds)
  const across = SQRT3 * r + CELL_GAP
  const down = 1.5 * r + CELL_GAP * 0.87
  return {
    r,
    across,
    down,
    w: most * across - CELL_GAP + (rounds > 1 ? across / 2 : 0),
    h: 2 * r + (rounds - 1) * down,
  }
}

/** The comb's box: the plate, its gap, the cells and the stem across; the cells or the plate down. Whole pixels, rounded up. */
export function combSize(most: number, rounds: number): { w: number; h: number } {
  const cells = cellsOf(most, rounds)
  return { w: Math.ceil(PLATE_W + PLATE_GAP + cells.w + STEM), h: Math.ceil(Math.max(cells.h, PLATE_H)) }
}

/** A pointy-top hexagon's six points. */
export const hexPoints = (cx: number, cy: number, r: number) =>
  Array.from({ length: 6 }, (_, k) => {
    const a = ((60 * k - 90) * Math.PI) / 180
    return `${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`
  }).join(' ')

export interface CombShape {
  cells: { cx: number; cy: number; r: number }[]
  /** The plate's six points: an elongated hexagon whose right point meets the cells. */
  plate: string
  /** Where the plate's three lines end (right-aligned) and stand. */
  words: { x: number; y: [number, number, number] }
  stem: { x1: number; x2: number; y: number }
}

/** Every cell's centre and radius (row by row, the first round on top), the plate, its words' places and the stem. */
export function combShape(most: number, rounds: number): CombShape {
  const cells = cellsOf(most, rounds)
  const { w, h } = combSize(most, rounds)
  const mid = h / 2
  const left = PLATE_W + PLATE_GAP
  const top = mid - cells.h / 2
  const list = Array.from({ length: rounds * most }, (_, at) => {
    const [row, col] = [Math.floor(at / most), at % most]
    return {
      cx: left + (SQRT3 * cells.r) / 2 + col * cells.across + (row % 2 ? cells.across / 2 : 0),
      cy: top + cells.r + row * cells.down,
      r: cells.r,
    }
  })
  const [y0, y1] = [mid - PLATE_H / 2, mid + PLATE_H / 2]
  const plate = [
    [0, mid],
    [PLATE_POINT, y0],
    [PLATE_W - PLATE_POINT, y0],
    [PLATE_W, mid],
    [PLATE_W - PLATE_POINT, y1],
    [PLATE_POINT, y1],
  ]
    .map(([x, y]) => `${x},${y}`)
    .join(' ')
  return {
    cells: list,
    plate,
    words: { x: PLATE_W - 12, y: [y0 + 15, y0 + 28, y0 + 40] },
    stem: { x1: left + cells.w + 1, x2: w, y: mid },
  }
}

/** Its words, as the list, the step's panel and the board say them: ["Candidates", "3"], ["Evolve", "3 candidates a round",
 * "up to 4 rounds", "target 80"] (a Candidates' stored target is not said: it is not shown). */
export function attachedWords(a: Pick<Attached, 'kind' | 'most' | 'rounds' | 'target'>): string[] {
  if (a.kind === 'candidates') return ['Candidates', `${a.most}`]
  const target = a.target != null ? [`target ${a.target}`] : []
  return ['Evolve', `${a.most} candidates a round`, `up to ${a.rounds} rounds`, ...target]
}

/** The plate's three lines: ["Candidates", "3 candidates", "best one goes on"] / ["Evolve", "3 candidates a round", "up to 4
 * rounds · target 80"]; a step with no role for it says so on the third. */
export function plateWords(
  a: Pick<Attached, 'kind' | 'most' | 'rounds' | 'target'>,
  warn = false,
): [string, string, string] {
  if (a.kind === 'candidates')
    return ['Candidates', `${a.most} candidates`, warn ? 'no role for it' : 'best one goes on']
  const [head, each, ...rest] = attachedWords(a)
  return [head, each, warn ? 'no role for it' : rest.join(' · ')]
}
