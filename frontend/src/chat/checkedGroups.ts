import type { Message } from '../api/types'

type Row = NonNullable<Message['checked']>[number]

/** The folded groups of a Checked section's notes, in the order they are drawn under the rows in sight. */
export const GROUPS = {
  ci: 'CI steps not run',
  chosen: 'How the test commands were chosen',
  unchecked: 'Not checked',
  other: 'Other notes',
} as const
export type GroupId = keyof typeof GROUPS

/** Something drawn in sight: a row as it is, or consecutive green link checks as one line that opens to its files. */
export type Shown = { row: Row } | { links: Row[] }
/** A folded group: its rows in the server's order; `count` what its head says (the CI's "and N more" counted in). */
export type Folded = { id: GroupId; label: string; rows: Row[]; count: number }
export type Counts = { ran: number; failed: number; running: number; notRun: number; waits: number; notes: number }
export type Sorted = { top: Shown[]; groups: (Folded | Shown)[]; counts: Counts }

/** States that ran or run now: always in sight (a failed row of any kind too). */
const RAN = new Set<Row['state']>(['passed', 'failed', 'running', 'timed_out'])
/** Rows that ask the user to act: Run these, Put back, the work in Ready for you. */
const WAITS = new Set(['ci_offer', 'changed_during', 'waiting'])
/**
 * Rows kept in sight whatever their state: a look's findings beside their Review row (a "Blocking: …" holds the work), the
 * carried failing lines' head, the facts of a suite that passed (fewer tests or more skipped than at the last passing run, a
 * test file removed) - and a test run that did not run (`not_run`: whether the tests ran is the first question).
 */
const IN_SIGHT = new Set(['finding', 'unchanged', 'count', 'test_removed', ...WAITS])
const inSight = (row: Row) =>
  RAN.has(row.state) || IN_SIGHT.has(row.kind) || (row.kind === 'tests' && row.state === 'not_run')
/** A note's group by its kind. */
const BY_KIND: Record<string, GroupId> = {
  ci: 'ci',
  found: 'chosen',
  take_in: 'unchecked',
  kinds: 'unchecked',
  chat_off: 'unchecked',
  recipe_off: 'unchecked',
  not_checked: 'unchecked',
}
/**
 * Where a kind is too coarse (a style tool's, a document's, the coverage's, the review's notes say both what ran and what did
 * not): by how the line starts - never by words later in it.
 */
const NOT_CHECKED_START =
  /^(Not checked|Tests not checked|Not tried|No review|Review not run|Spelling: not checked|Coverage: not|Full tests not run|No test command|Code style not checked|Pages not checked|[^\s:]+: not (run|checked|read)\b)/
/** The CI's own "and 12 more CI steps left out": drawn last in its group, its number counted in the group's head. */
const MORE_CI = /^and (\d+) more /
/** A document's green link check ("a.md: 5 links, all found"; `proof_kinds._markdown`). */
const LINKS = /^[^:]+: \d+ links?\b/

function groupOf(row: Row): GroupId | null {
  if (inSight(row)) return null
  if (BY_KIND[row.kind]) return BY_KIND[row.kind]
  return row.state === 'not_run' || NOT_CHECKED_START.test(row.text) ? 'unchecked' : 'other'
}

const isLinks = (row: Row) => row.kind === 'docs' && row.state === 'passed' && LINKS.test(row.text)

/** The rows in sight, consecutive green link checks (two or more) as one line. */
function compact(rows: Row[]): Shown[] {
  const shown: Shown[] = []
  for (const row of rows) {
    const last = shown.at(-1)
    if (isLinks(row) && last && 'links' in last) last.links.push(row)
    else if (isLinks(row) && last && 'row' in last && isLinks(last.row))
      shown[shown.length - 1] = { links: [last.row, row] }
    else shown.push({ row })
  }
  return shown
}

function folded(id: GroupId, rows: Row[]): Folded | Shown {
  if (rows.length === 1) return { row: rows[0] } // (a group of one is no fold: the row as it is)
  const more = id === 'ci' ? rows.filter(row => MORE_CI.test(row.text)) : []
  const listed = [...rows.filter(row => !more.includes(row)), ...more]
  const extra = more.reduce((sum, row) => sum + Number(MORE_CI.exec(row.text)?.[1] ?? 0), 0)
  return { id, label: GROUPS[id], rows: listed, count: listed.length - more.length + extra }
}

function countsOf(rows: Row[], top: Row[]): Counts {
  const ran = rows.filter(row => row.state === 'passed' || row.state === 'failed').length
  const failed = rows.filter(row => row.state === 'failed').length
  const running = rows.filter(row => row.state === 'running').length
  const notRun = top.filter(row => row.state === 'not_run' || row.state === 'timed_out').length
  const waits = rows.filter(row => WAITS.has(row.kind) && row.state === 'note').length
  return { ran, failed, running, notRun, waits, notes: rows.length - ran - running - notRun - waits }
}

/**
 * A Checked section as the chat draws it: in sight, in the server's order, what ran or runs, what failed and what asks the
 * user; under it the notes, each kind of them one folded group. Every row is in one place: nothing is lost.
 */
export function sortChecked(rows: Row[]): Sorted {
  const top = rows.filter(row => groupOf(row) === null)
  const groups = (Object.keys(GROUPS) as GroupId[])
    .map(id => [id, rows.filter(row => groupOf(row) === id)] as const)
    .filter(([, members]) => members.length)
    .map(([id, members]) => folded(id, members))
  return { top: compact(top), groups, counts: countsOf(rows, top) }
}

/** The section's first line, where it is long: "4 ran · 1 failed · 1 running · 1 waits for you · 23 notes". */
export function summaryParts(counts: Counts): { text: string; failed?: boolean }[] {
  const parts: [number, string, boolean?][] = [
    [counts.ran, 'ran'],
    [counts.failed, 'failed', true],
    [counts.running, 'running'],
    [counts.notRun, 'not run'],
    [counts.waits, counts.waits === 1 ? 'waits for you' : 'wait for you'],
    [counts.notes, counts.notes === 1 ? 'note' : 'notes'],
  ]
  return parts.filter(([n]) => n > 0).map(([n, word, failed]) => ({ text: `${n} ${word}`, failed }))
}

/** A section longer than this gets its summary line. */
export const SUMMARY_FROM = 7
