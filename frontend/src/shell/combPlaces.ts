/** Where the cells of the Chats page's comb stand. */
export interface CombPlaces {
  /** How many of the chats have a cell: all, or as many as leave room for "N more"; "New chat" always has one. */
  drawn: number
  /** Whether a cell says how many more there are. */
  more: boolean
  r: number
  /** Cells side by side, and rows. They fill column by column, so that what needs you most is at the left. */
  per: number
  rows: number
  height: number
  /** The middle of a cell. */
  at: (row: number, column: number) => { x: number; y: number }
}

const PAD = 14
const MOST_ROWS = 4
/** A cell's radius: as large as lets two stand side by side (a phone), within these; larger on a wall over WIDE. */
const SMALLEST = 50
const LARGEST = 75
const WIDE = 1400
const LARGEST_WIDE = 88
const COS = Math.sqrt(3)

/** A cell for each of `chats` and one for "New chat", in `width`. */
export function combPlaces(chats: number, width: number): CombPlaces {
  const r = Math.min(width > WIDE ? LARGEST_WIDE : LARGEST, Math.max(SMALLEST, Math.floor(width / (2.5 * COS))))
  const wide = r * COS
  // (Every second row stands half a cell further.)
  const per = Math.max(1, Math.floor(width / wide - 0.5))
  const rows = Math.min(MOST_ROWS, Math.ceil((chats + 1) / per))
  const more = chats >= per * rows
  const left = (width - (per + 0.5) * wide) / 2
  return {
    drawn: more ? per * rows - 2 : chats,
    more,
    r,
    per,
    rows,
    height: 2 * PAD + 2 * r + 1.5 * r * (rows - 1),
    at: (row, column) => ({
      x: left + (column + (row % 2 === 0 ? 0.5 : 1)) * wide,
      y: PAD + r + row * r * 1.5,
    }),
  }
}

/** A pointed-top hexagon's corners. */
export const hexagon = (x: number, y: number, r: number) =>
  [0, 1, 2, 3, 4, 5]
    .map(corner => (Math.PI / 180) * (60 * corner - 90))
    .map(angle => `${(x + r * Math.cos(angle)).toFixed(1)},${(y + r * Math.sin(angle)).toFixed(1)}`)
    .join(' ')

/** Where a key goes from cell `at` of `count`, `rows` to a column: past an end it stays; null for another key. */
export function cellAt(key: string, at: number, count: number, rows: number): number | null {
  const to = new Map([
    ['ArrowUp', at - 1],
    ['ArrowDown', at + 1],
    ['ArrowLeft', at - rows],
    ['ArrowRight', at + rows],
    ['Home', 0],
    ['End', count - 1],
  ]).get(key)
  if (to === undefined) return null
  return to < 0 || to >= count ? at : to
}
