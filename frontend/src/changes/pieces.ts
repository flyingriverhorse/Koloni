import type { DiffLine } from './parseDiff'

/** Unchanged lines kept beside a change; a longer run of them is folded. */
const AROUND = 3
const LEAST_FOLDED = 4
const HUNK = /^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,(\d+))? @@/

/**
 * A line, by its place in the parsed diff; or unchanged lines not shown - `at` the first one's
 * number before the change, `count` how many, `sent` whether they are in the diff (or only
 * counted between the hunks sent, to be read with the whole file).
 */
export type Piece = number | { at: number; count: number; sent: boolean }
export type Fold = Exclude<Piece, number>
type Row = Fold | [number | null, number | null]

export interface LineRange {
  from: number
  to: number
  removed: boolean
}

export function numberIn(line: DiffLine, range: LineRange, old = false) {
  if (range.removed !== (line.kind === 'del') || (old && !range.removed)) return null
  const no = range.removed ? line.oldNo : line.newNo
  return no !== null && no >= range.from && no <= range.to ? no : null
}

/** The lines shown: an unchanged run kept to AROUND lines beside a change, unless opened. */
export function piecesOf(lines: DiffLine[], opened: ReadonlySet<number>): Piece[] {
  const out: Piece[] = []
  // The next line before the change, by its number: what the next hunk skips is counted from it.
  let next = 1
  for (let i = 0; i < lines.length;) {
    const line = lines[i]
    if (line.kind === 'hunk') {
      const start = Number(HUNK.exec(line.text)?.[1] ?? 0)
      if (start > next) out.push({ at: next, count: start - next, sent: false })
      i++
      continue
    }
    if (line.kind !== 'ctx') {
      if (line.oldNo !== null) next = line.oldNo + 1
      out.push(i++)
      continue
    }
    let end = i
    while (end < lines.length && lines[end].kind === 'ctx') end++
    unchanged(lines, i, end, opened, out)
    next = (lines[end - 1].oldNo ?? 0) + 1
    i = end
  }
  return out
}

/** A run of unchanged lines, from `i` up to `end`, put into `out`: AROUND of them kept beside a change, the rest one fold unless it is opened. */
function unchanged(lines: DiffLine[], i: number, end: number, opened: ReadonlySet<number>, out: Piece[]) {
  // (at a file's or a hunk's start or end, nothing is kept on that side)
  const head = i === 0 || lines[i - 1].kind === 'hunk' ? 0 : AROUND
  const tail = end === lines.length || lines[end].kind === 'hunk' ? 0 : AROUND
  const count = end - i - head - tail
  const at = lines[i + head]?.oldNo ?? 0
  for (let k = i; k < end; k++) {
    if (count < LEAST_FOLDED || opened.has(at) || k !== i + head) out.push(k)
    else {
      out.push({ at, count, sent: true })
      k += count - 1
    }
  }
}

/** Side by side: a removed line across from the one added in its place, an unchanged one on both sides. */
export function rowsOf(lines: DiffLine[], pieces: Piece[]): Row[] {
  const rows: Row[] = []
  const kind = (p: number) => (typeof pieces[p] === 'number' ? lines[pieces[p]].kind : null)
  for (let p = 0; p < pieces.length;) {
    const piece = pieces[p]
    if (typeof piece !== 'number') rows.push(pieces[p++] as Fold)
    else if (lines[piece].kind === 'ctx') rows.push([piece, pieces[p++] as number])
    else {
      const [gone, came]: number[][] = [[], []]
      while (kind(p) === 'del') gone.push(pieces[p++] as number)
      while (kind(p) === 'add') came.push(pieces[p++] as number)
      for (let k = 0; k < Math.max(gone.length, came.length); k++) rows.push([gone[k] ?? null, came[k] ?? null])
    }
  }
  return rows
}

const isChange = (line: DiffLine | undefined) => line?.kind === 'add' || line?.kind === 'del'

/** The first line of each place that changed, by its place in the diff. */
export const placesOf = (lines: DiffLine[]): number[] =>
  lines.flatMap((line, i) => (isChange(line) && !isChange(lines[i - 1]) ? [i] : []))

/** The lines a run of removed ones from `i` holds, and whether others came in their place. */
export function goneAt(lines: DiffLine[], i: number): { count: number; replaced: boolean } {
  let end = i
  while (lines[end]?.kind === 'del') end++
  return { count: end - i, replaced: lines[end]?.kind === 'add' }
}

/**
 * A file as it is now, line by line, with what a diff says is new in it and where lines went: all of it, though the diff
 * has its changed parts alone. Null where the two are not of one text (the file was written since).
 */
export function marked(text: string[], changed: DiffLine[]): DiffLine[] | null {
  const out: DiffLine[] = []
  let at = 1
  const upTo = (end: number) => {
    for (; at < end && at <= text.length; at++) out.push({ kind: 'ctx', oldNo: null, newNo: at, text: text[at - 1] })
  }
  for (const line of changed) {
    if (line.kind === 'hunk') {
      const [, , start, count] = HUNK.exec(line.text) ?? []
      // (nothing left of the part: the number is of the line before it)
      upTo(Number(start) + Number(count === '0'))
    } else if (line.kind === 'del') out.push(line)
    else if (line.newNo !== at || line.text !== text[at - 1]) return null
    else {
      out.push(line)
      at++
    }
  }
  upTo(text.length + 1)
  return out
}

/** Lines kept on each side of a place to read in passing, and the most of a file shown so. */
const GLANCED_AROUND = 2
const MOST_GLANCED = 60

/** Each place that changed with a few lines round it - null between two places apart -, and how many such lines are left out. */
export function glanceAt(lines: DiffLine[]): { shown: (DiffLine | null)[]; left: number } {
  const near = new Set<number>()
  lines.forEach((line, i) => {
    if (isChange(line)) for (let k = i - GLANCED_AROUND; k <= i + GLANCED_AROUND; k++) near.add(k)
  })
  const kept = lines.flatMap((line, i) => (near.has(i) && line.kind !== 'hunk' ? [i] : []))
  const shown = kept
    .slice(0, MOST_GLANCED)
    .flatMap((i, n) => (n > 0 && kept[n - 1] !== i - 1 ? [null, lines[i]] : [lines[i]]))
  return { shown, left: Math.max(0, kept.length - MOST_GLANCED) }
}

/** What differs between a line and the one that came in its place: from where, up to where in each; null where they share nothing. */
export function between(before: string, after: string): { from: number; before: number; after: number } | null {
  let from = 0
  const least = Math.min(before.length, after.length)
  while (from < least && before[from] === after[from]) from++
  let end = 0
  while (end < least - from && before.at(-1 - end) === after.at(-1 - end)) end++
  // (never between the two parts of one character: an emoji)
  if (/[\uD800-\uDBFF]/.test(before.charAt(from - 1))) from--
  if (/[\uDC00-\uDFFF]/.test(before.charAt(before.length - end))) end--
  if (!`${before.slice(0, from)}${before.slice(before.length - end)}`.trim()) return null
  return { from, before: before.length - end, after: after.length - end }
}

/** `html` (a line's text escaped, highlight.js's spans in it or not) with its characters `from`-`to` marked, no tag crossed. */
export function withMark(html: string, from: number, to: number): string {
  if (from >= to) return html
  let out = ''
  let at = 0
  let on = false
  for (const [one] of html.matchAll(/<[^>]*>|&[^;\s]+;|[^<&]|[<&]/g)) {
    const tag = one.length > 1 && one.startsWith('<')
    const inside = !tag && at >= from && at < to
    if (inside !== on) {
      out += inside ? '<mark>' : '</mark>'
      on = inside
    }
    out += one
    if (!tag) at++
  }
  return on ? `${out}</mark>` : out
}
