/** A line chart's measures: what its axes say, where its points stand, and where a line has a gap. */

type Row = (number | string | null)[]

/** Small, as a step's box is; in a box made larger the plot alone has more room. */
export const W = 292
export const H = 160
const WORD = 12 // characters of a word under the axis

/** A number as it is read: as the file has it, to six digits or its hundredths. */
export const said = (n: number) =>
  n !== 0 && Math.abs(n) < 1e-4
    ? n.toExponential(2)
    : n.toLocaleString('en-US', Math.abs(n) < 1e5 ? { maximumSignificantDigits: 6 } : { maximumFractionDigits: 2 })
const SHORT = new Intl.NumberFormat('en-US', { notation: 'compact', maximumSignificantDigits: 4 })
const onAxis = (n: number) => (Math.abs(n) < 1e5 ? said(n) : SHORT.format(n))

/** Round steps of 1, 2 or 5 through `low` to `high`; `around`: from the one under to the one over. */
export function steps(low: number, high: number, most: number, around: boolean, whole = false): number[] {
  const pad = low === high ? Math.abs(low) / 2 || 1 : 0
  const [from, to] = [low - pad, high + pad]
  const rough = (to - from) / most
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = Math.max([1, 2, 5, 10].find(n => n * power >= rough)! * power, whole ? 1 : 0)
  const first = around ? Math.floor(from / step) : Math.ceil(from / step)
  const last = around ? Math.ceil(to / step) : Math.floor(to / step)
  return Array.from({ length: last - first + 1 || 0 }, (_, i) => Number(((first + i) * step).toPrecision(12)))
}

const cut = (word: string) => (word.length > WORD ? `${word.slice(0, WORD - 1)}…` : word)
const isNumber = (one: unknown): one is number => typeof one === 'number'

/** The numbers the upright axis takes in. Where the first tenth stands far from all that follows, as a training's first
 *  errors do, the rest alone: else the line lies flat, and `off` says how far the first ones go. */
function upright(rows: Row[]): { range: [number, number]; off: { most: number; above: boolean } | null } {
  const numbers = (some: Row[]) => some.flatMap(row => row.slice(1)).filter(isNumber)
  const first = Math.ceil(rows.length / 10)
  const [all, rest] = [between(numbers(rows)), between(numbers(rows.slice(first)))]
  const wide = rest[1] - rest[0]
  if (rows.length < 10 || wide === 0 || all[1] - all[0] < 4 * wide) return { range: all, off: null }
  const above = all[1] - rest[1] > rest[0] - all[0]
  return { range: rest, off: { most: above ? all[1] : all[0], above } }
}

/** The axes, and each series' points by its row: null where the file has no number. */
export function laidOut(rows: Row[], series: number, width = W, height = H) {
  const plot = { left: 42, right: width - 10, top: 8, bottom: height - 22 }
  const along = rows.map(row => row[0])
  // (Words along it, such as days, stand evenly in the file's order.)
  const byNumber = along.every(x => x === null || isNumber(x))
  const at = along.map((x, i) => (byNumber ? (x as number | null) : i))
  const known = at.filter(isNumber)
  const [low, high] = [Math.min(...known), Math.max(...known)]
  const { range, off } = upright(rows)
  const ys = steps(...range, 4, true)
  const [bottom, top] = [ys[0], ys[ys.length - 1]]
  const px = (x: number) =>
    high === low ? (plot.left + plot.right) / 2 : plot.left + ((x - low) / (high - low)) * (plot.right - plot.left)
  const py = (y: number) => plot.bottom - ((y - bottom) / (top - bottom)) * (plot.bottom - plot.top)
  const marks = byNumber
    ? (low === high ? [low] : steps(low, high, 4, false, known.every(Number.isInteger))).map(x => ({
        at: px(x),
        // (A year is no amount: no comma in it.)
        text: Math.abs(x) < 1e5 ? said(x).replaceAll(',', '') : SHORT.format(x),
      }))
    : [0, (rows.length - 1) >> 1, rows.length - 1]
        .filter((i, n, all) => all.indexOf(i) === n)
        .map(i => ({ at: px(i), text: cut(String(along[i] ?? '')) }))
  return {
    plot,
    off: off && {
      text: off.above ? `↑ first ones up to ${onAxis(off.most)}` : `↓ first ones down to ${onAxis(off.most)}`,
      at: off.above ? plot.top + 10 : plot.bottom - 6,
    },
    x: at.map(x => (x === null ? null : px(x))),
    xMarks: marks,
    yMarks: ys.map(y => ({ at: py(y), text: onAxis(y) })),
    points: Array.from({ length: series }, (_, n) =>
      rows.map((row, i) => {
        const [x, y] = [at[i], row[n + 1]]
        return x !== null && isNumber(y) ? { x: px(x), y: py(y) } : null
      }),
    ),
  }
}

const between = (all: number[]): [number, number] => (all.length ? [Math.min(...all), Math.max(...all)] : [0, 1])

type Spot = { x: number; y: number }

/** A series as a path, begun anew after each gap, and the points that stand between two gaps: no line shows those. */
export function drawnLine(points: (Spot | null)[]): { path: string; alone: Spot[] } {
  const isAlone = (i: number) => !points[i - 1] && !points[i + 1]
  const to = (point: Spot | null, i: number) =>
    point && !isAlone(i) ? `${points[i - 1] ? 'L' : 'M'}${point.x.toFixed(1)} ${point.y.toFixed(1)}` : ''
  return {
    path: points.map(to).join(''),
    alone: points.filter((point): point is Spot => !!point).filter(p => isAlone(points.indexOf(p))),
  }
}
