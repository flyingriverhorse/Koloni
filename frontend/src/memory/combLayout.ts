import type { MemoryRecord } from '../api/types'

/** The most cells the comb draws: it stays a look over the newest, and the list under it holds the rest. */
export const MOST_CELLS = 100
/** Under this width the cells are small and carry no words. */
const NARROW = 640
/** Between two cells, side by side. */
const GAP = 5
const PAD = 12
const COS = Math.sqrt(3)
/** The radii tried, the largest first, and how tall the comb may be. */
const WIDE_FIT: [number[], number] = [[58, 44, 34, 27, 22, 18], 335]
const NARROW_FIT: [number[], number] = [[21, 17, 14], 240]

export interface CombLayout {
  /** How many of the newest are drawn: at phone width fewer than the most, so that the list stays near. */
  drawn: number
  /** A cell's radius, and how many stand in a row. */
  r: number
  per: number
  width: number
  height: number
  /** The middle of the cell at `row`, `column`. */
  at: (row: number, column: number) => { x: number; y: number }
  rows: number
}

/** `count` cells in `width`, of one radius. */
function laid(count: number, width: number, r: number): CombLayout {
  const step = r * COS + GAP
  const down = r * 1.5 + GAP * 0.9
  const per = Math.max(3, Math.floor((width - 2 * PAD - step / 2) / step))
  const rows = Math.max(2, Math.ceil(count / per))
  const left = (width - (per * step + step / 2)) / 2 + step / 2
  const at = (row: number, column: number) => ({
    x: left + column * step + (Math.abs(row % 2) === 1 ? step / 2 : 0),
    y: PAD + r + row * down,
  })
  return { drawn: count, r, per, rows, width, height: Math.round(rows * down + r * 0.5 + 2 * PAD), at }
}

/** The largest cells that leave the list in sight: the comb is never taller than about a third of a window. */
export function layout(count: number, width: number): CombLayout {
  const [sizes, tallest] = width < NARROW ? NARROW_FIT : WIDE_FIT
  const most = Math.min(count, MOST_CELLS)
  for (const r of sizes) {
    const comb = laid(most, width, r)
    if (comb.height <= tallest) return comb
  }
  // (The smallest still too many: as many rows as fit, the newest first.)
  let comb = laid(most, width, sizes[sizes.length - 1])
  while (comb.height > tallest) comb = laid((comb.rows - 1) * comb.per, width, comb.r)
  return comb
}

/** A pointed-top hexagon's corners. */
export const hexagon = (x: number, y: number, r: number) =>
  [0, 1, 2, 3, 4, 5]
    .map(corner => (Math.PI / 180) * (60 * corner - 90))
    .map(angle => `${(x + r * Math.cos(angle)).toFixed(1)},${(y + r * Math.sin(angle)).toFixed(1)}`)
    .join(' ')

const cut = (word: string, most: number) => (word.length > most ? `${word.slice(0, most - 1)}…` : word)

/** A subject as the lines that fit in a cell of radius `r`: three at most, none in a small cell. */
export function labelLines(about: string | null, r: number): string[] {
  if (!about || r < 40) return []
  const most = r > 50 ? 12 : 9
  const lines: string[] = []
  for (const word of about.trim().split(/\s+/)) {
    const last = lines.at(-1)
    if (last !== undefined && `${last} ${word}`.length <= most) lines[lines.length - 1] = `${last} ${word}`
    else lines.push(cut(word, most))
  }
  return lines.length > 3 ? [...lines.slice(0, 2), cut(`${lines[2]}…`, most)] : lines
}

const DAY = 86_400_000
export const daysOld = (iso: string, now: number) => Math.max(0, (now - new Date(iso).getTime()) / DAY)

/** Honey darkens with age, over a month. */
export const honey = (days: number) =>
  `color-mix(in srgb, var(--honey-old) ${Math.round(Math.min(1, days / 30) * 100)}%, var(--honey-new))`

/** What a cell tells of its sentence: filled; written by you; not given until you look; or not in the project yet. */
export type CellKind = 'learned' | 'yours' | 'look' | 'away'

export function kindOf(record: Pick<MemoryRecord, 'source_state' | 'not_in_project' | 'origin'>): CellKind {
  if (record.not_in_project) return 'away'
  if (record.source_state === 'changed' || record.source_state === 'moved') return 'look'
  return record.origin === 'user' ? 'yours' : 'learned'
}

/** Where an arrow key goes from cell `at` of `count`; null for another key. */
export function cellAt(key: string, at: number, count: number, per: number): number | null {
  const to = (
    {
      ArrowLeft: at - 1,
      ArrowRight: at + 1,
      ArrowUp: at - per,
      ArrowDown: at + per,
      Home: 0,
      End: count - 1,
    } as Record<string, number>
  )[key]
  if (to === undefined) return null
  return to < 0 || to >= count ? at : to
}
