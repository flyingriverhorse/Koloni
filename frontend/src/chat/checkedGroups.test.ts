import { expect, test } from 'vitest'
import type { Message } from '../api/types'
import { type Folded, type Shown, type Sorted, sortChecked, summaryParts } from './checkedGroups'

type Row = NonNullable<Message['checked']>[number]
const row = (kind: string, state: Row['state'], text: string, more: Partial<Row> = {}): Row => ({
  kind,
  state,
  text,
  command: null,
  started_at: null,
  ...more,
})

const CI_STEPS = [
  'CI step Install: not run: it installs',
  'e2e not run: Browser tests',
  'CI step Lint site: not run: its working directory is not a folder of the project',
  'CI step Build: not run: it installs',
  'e2e not run: Visual tests',
  'CI step Types: not run: its working directory is not a folder of the project',
  'CI step Docs: not run: it installs',
  'CI step Pack: not run: it installs',
  'CI step Release: not run: it installs',
]

/** The user's section of 30 rows, rebuilt with made-up commands and paths, in the order the server made them. */
const THIRTY: Row[] = [
  ...CI_STEPS.map(text => row('ci', 'note', text)),
  row('ci', 'note', 'and 12 more CI steps left out'),
  row('found', 'note', 'Not taken as a test command: "make check" - one test command a folder'),
  row('found', 'note', 'Test command named by the Orchestrator: python -m pytest -q'),
  row('found', 'note', 'Test command named by the Orchestrator: npm --prefix site test (site)'),
  row('found', 'note', 'Test command named by the Orchestrator: go test ./... (tools)'),
  row('found', 'note', 'Test command named by the Orchestrator: cargo test (engine)'),
  row('found', 'note', 'Test command changed by the Orchestrator: pytest → python -m pytest -q'),
  row(
    'ci_offer',
    'note',
    'CI commands found: ruff check src - not run until you approve them once (Run these); a change to a workflow asks again',
    { offer: 'o'.repeat(64) },
  ),
  row('tests', 'passed', 'Tests passed: python -m pytest -q - 4625 passed, 18 skipped in 181.08s', {
    command: 'python -m pytest -q',
  }),
  row('tests', 'passed', 'Tests passed: npm --prefix site test - 120 passed', { command: 'npm --prefix site test' }),
  row('tests', 'running', 'Full tests running: npm test', { command: 'npm test', started_at: '2026-12-01T10:00:00Z' }),
  row('coverage', 'note', 'Coverage: not measured (no report)'),
  row('docs', 'passed', 'notes/alpha.md: 5 links, all found'),
  row('docs', 'passed', 'notes/beta.md: 2 links, all found'),
  row('docs', 'note', 'notes/gamma.md: link to ../old/plan.md not found - so before this turn'),
  row('docs', 'note', 'notes/gamma.md: link to ../old/notes.md not found - so before this turn'),
  row('docs', 'note', 'Spelling: not checked'),
  row('style', 'note', 'ruff: not run - another of KOLONİ’s test runs held the machine past the wait'),
  row('review', 'note', 'No review: a small change (60 lines, 3 files)'),
  row('test', 'note', 'New tests: tests/test_widget.py'),
  row('take_in', 'note', 'Take in’s check of Coder’s work: site: no test command of its part - not run'),
]

const rowsOf = (one: Shown | Folded): Row[] => ('row' in one ? [one.row] : 'links' in one ? one.links : one.rows)
const drawn = (sorted: Sorted) => [...sorted.top, ...sorted.groups].flatMap(rowsOf)
const texts = (shown: (Shown | Folded)[]) =>
  shown.map(one =>
    'row' in one ? one.row.text : 'links' in one ? `links ×${one.links.length}` : `${one.label} · ${one.count}`,
  )

test('the user’s 30 rows: what ran, runs and asks in sight, the notes in four folded groups', () => {
  expect(THIRTY).toHaveLength(30)
  const sorted = sortChecked(THIRTY)
  expect(texts(sorted.top)).toEqual([
    THIRTY[16].text, // (CI commands found … Run these: it asks you)
    THIRTY[17].text,
    THIRTY[18].text,
    THIRTY[19].text,
    'links ×2',
  ])
  expect(texts(sorted.groups)).toEqual([
    'CI steps not run · 21', // (9 said, and the server's "and 12 more")
    'How the test commands were chosen · 6',
    'Not checked · 5',
    'Other notes · 3',
  ])
  const [ci, , unchecked, other] = sorted.groups as Folded[]
  expect(ci.rows.at(-1)?.text).toBe('and 12 more CI steps left out')
  expect(unchecked.rows.map(one => one.kind)).toEqual(['coverage', 'docs', 'style', 'review', 'take_in'])
  expect(other.rows.map(one => one.text)).toEqual([THIRTY[23].text, THIRTY[24].text, THIRTY[28].text])
  expect(sorted.counts).toEqual({ ran: 4, failed: 0, running: 1, notRun: 0, waits: 1, notes: 24 })
  expect(summaryParts(sorted.counts).map(part => part.text)).toEqual([
    '4 ran',
    '1 running',
    '1 waits for you',
    '24 notes',
  ])
})

test('nothing lost: every row is drawn once, and the counts add up to the rows', () => {
  const sorted = sortChecked(THIRTY)
  expect(new Set(drawn(sorted))).toEqual(new Set(THIRTY))
  expect(drawn(sorted)).toHaveLength(THIRTY.length)
  const { ran, running, notRun, waits, notes } = sorted.counts
  expect(ran + running + notRun + waits + notes).toBe(THIRTY.length)
})

test('a group of one row is no fold: the row is drawn as it is', () => {
  const sorted = sortChecked([
    row('tests', 'passed', 'Tests passed: pytest -q - 2 passed'),
    row('review', 'note', 'No review: a small change (1 lines, 1 files)'),
    row('found', 'note', 'Test command named by the Orchestrator: pytest -q'),
  ])
  expect(sorted.groups).toEqual([
    { row: expect.objectContaining({ kind: 'found' }) },
    { row: expect.objectContaining({ kind: 'review' }) },
  ])
})

test('KOLONİ’s pick made with no card stays in sight, never under Other notes', () => {
  const picked = row('candidates', 'note', 'Build it: KOLONİ’s pick: Coder 2, because its change is the smaller')
  const sorted = sortChecked([picked, row('mystery', 'note', 'a'), row('mystery', 'note', 'b')])
  expect(sorted.top).toEqual([{ row: picked }])
})

test('a failed row of any kind is never folded, and a test run’s row stays in sight whatever its state', () => {
  const rows = [
    row('ci', 'failed', 'CI file not read: ci.yml does not parse'),
    row('docs', 'failed', 'notes/a.md: link to b.md not found'),
    row('docs', 'note', 'notes/a.md: link to c.md not found - so before this turn'),
    row('review', 'failed', 'Still on hold after 2 fix rounds: you decide (Fix it)'),
    row('finding', 'note', 'Blocking: the total divides by zero'),
    row('tests', 'not_run', 'Tests not run: you turned down make check on its card'),
    row('tests', 'timed_out', 'Tests timed out after 10 min: make check'),
    row('changed_during', 'note', 'Changed while KOLONİ’s run of make check went on: a.py'),
    row('style', 'note', 'eslint: not checked - set up in this project, not installed here'),
  ]
  const sorted = sortChecked(rows)
  expect(texts(sorted.top)).toEqual(rows.filter((_, at) => at !== 2 && at !== 8).map(one => one.text))
  expect(texts(sorted.groups)).toEqual([rows[8].text, rows[2].text]) // (each a group of one: as it is)
  expect(sorted.counts).toMatchObject({ ran: 3, failed: 3, notRun: 2, waits: 1, notes: 3 })
  expect(summaryParts(sorted.counts).find(part => part.failed)?.text).toBe('3 failed')
})

test('a kind the page does not know is an "Other notes" row; a not_run note is "Not checked"', () => {
  const sorted = sortChecked([
    row('brand_new', 'note', 'Something new the server says'),
    row('brand_new', 'note', 'And another'),
    row('stronger', 'not_run', 'Strongest skipped: over its limit'),
    row('kinds', 'not_run', 'Not checked: documents - the turn ended before KOLONİ’s check'),
    // (a test run's note - not its result - folds by its start)
    row('tests', 'note', 'Full tests not run: the related tests fail'),
    row('tests', 'note', 'Sent back to fix: 1 of 2 rounds'),
  ])
  expect(sorted.top).toEqual([])
  expect(texts(sorted.groups)).toEqual(['Not checked · 3', 'Other notes · 3'])
})

test('green link checks fold into one line only where consecutive in sight; a failed one stays its own line', () => {
  const a = row('docs', 'passed', 'a.md: 3 links, all found')
  const b = row('docs', 'passed', 'b.md: 1 link, all found')
  const c = row('docs', 'failed', 'c.md: link to d.md not found')
  const e = row('docs', 'passed', 'e.md: 4 links, all found')
  expect(texts(sortChecked([a, b, c, e]).top)).toEqual(['links ×2', c.text, e.text])
  expect(texts(sortChecked([a]).top)).toEqual([a.text])
  // (a note between them is folded away: in sight they are consecutive)
  expect(texts(sortChecked([a, row('docs', 'note', 'a.md: 2 top-level (#) headings, not one'), e]).top)).toEqual([
    'links ×2',
  ])
})
