// K-kanit's line under a sub-agent's report (app/checked/ledger.py DID, `did`; did_grades.py `last_test`), read into its parts.
// shortcut: reads the server's sentence (ledger.DID) by its wording; send the parts as data if that wording is seen to drift

/**
 * KOLONİ's record in a message, and the message without it. The record is the message's own field, set by KOLONİ
 * alone (`record`: app/agent/spawn_mixin.py `_see_through_*`, at_work_mixin `_comes_later`) - never read from the
 * text: null where it has none, whatever the text says. KOLONİ appended that line to the text after the agent's own
 * words, followed only by its own: the LAST line equal to it is left out of the rest; any other line in its wording
 * is the agent's text and stays in it.
 */
export function recordOf(content: string, record: string | null | undefined): { line: string; rest: string } | null {
  if (!record) return null
  const lines = content.split('\n')
  const at = lines.lastIndexOf(record)
  if (at >= 0) lines.splice(at, 1)
  return { line: record, rest: lines.join('\n').trim() }
}

/**
 * How the last test run ended: passed - the whole suite, in a run KOLONİ read (did_grades.py PASSED: its command and "no
 * need to run it again"); on the tests it picked (`-k`, a name, a file: PICKED); or plain, a test command passed that
 * KOLONİ could not read as either ("last test run passed", nothing more) -, failed, or no verdict on record.
 */
export type TestRun = {
  verdict: 'passed' | 'picked' | 'plain' | 'failed' | 'none'
  /** "exit 1", "no exit code reported", "timed out", "its exit was masked", "it timed out"; null where a pass says nothing more. */
  how: string | null
  /** The command, unquoted - only where a pass says it ran it. */
  command: string | null
  /** A pass's grade, said with its command: "exit 0: checked already - no need to run it again", or PICKED. */
  note: string | null
}

export type DidLine = {
  /** "with the 2 agents it opened"; null for the agent alone. */
  under: string | null
  read: number | null
  /** `kept`: where not all it wrote stand - a candidate not picked, a copy turned down: 0 of them or more. */
  wrote: { count: number; names: string[]; more: number; kept?: number } | null
  ran: { count: number; failed: number } | null
  test: TestRun | null
  web: number | null
}

const QUOTED = String.raw`"(?:[^"\\]|\\.)*"`
const HEAD = /^What it did(?: \((with the \d+ agents? it opened)\))?, from KOLONİ's record: /u
// Each part in `did`'s order, each at most once; `y`: read where the last one ended.
const READ = /read (\d+) files?/y
const WROTE = new RegExp(
  String.raw`wrote (\d+)(?: \((${QUOTED}(?:, ${QUOTED})*)(?:, \+(\d+) more)?\))?(?:, (none|\d+) kept)?`,
  'y',
)
const RAN = /ran (\d+) commands?(?: \((\d+) failed\))?/y
const PICKED = 'on the tests it picked'
// Its grade before its command ("exit 0" or PICKED), then the whole suite's "(checked already - …)".
const PASSED = new RegExp(
  String.raw`last test run passed(?:, (exit 0|${PICKED}): (${QUOTED})(?: \((checked already - no need to run it again)\))?)?`,
  'y',
)
const FAILED = /last test run failed \((exit -?\d+|no exit code reported|timed out)\)/y
const NO_VERDICT = /last test run: (?:no verdict \((its exit was masked|it timed out)\)|(no exit code reported))/y
const WEB = /(\d+) web/y

/** A JSON string's text; throws where it is none. */
function unquote(quoted: string): string {
  const text: unknown = JSON.parse(quoted)
  if (typeof text !== 'string') throw new Error('not a string')
  return text
}

/** `re` matched at `at` of `text`, or null. */
function at(re: RegExp, text: string, from: number): RegExpExecArray | null {
  re.lastIndex = from
  return re.exec(text)
}

/** A pass's grade by what follows its command: none - plain; PICKED; else the whole suite. */
const gradeOf = (note: string | undefined): TestRun['verdict'] =>
  note === undefined ? 'plain' : note === PICKED ? 'picked' : 'passed'

function testRun(text: string, from: number): [TestRun, number] | null {
  const passed = at(PASSED, text, from)
  if (passed) {
    const run: TestRun = {
      verdict: gradeOf(passed[1]),
      how: null,
      command: passed[2] ? unquote(passed[2]) : null,
      note: passed[3] ? `${passed[1]}: ${passed[3]}` : (passed[1] ?? null),
    }
    return [run, PASSED.lastIndex]
  }
  const failed = at(FAILED, text, from)
  if (failed) return [{ verdict: 'failed', how: failed[1], command: null, note: null }, FAILED.lastIndex]
  const none = at(NO_VERDICT, text, from)
  if (none) return [{ verdict: 'none', how: none[1] ?? none[2], command: null, note: null }, NO_VERDICT.lastIndex]
  return null
}

/** Its names, unquoted, from "\"a\", \"b\"" (a name may hold a comma: each is read as JSON, not split). */
function names(list: string | undefined): string[] {
  return list ? [...list.matchAll(new RegExp(QUOTED, 'g'))].map(one => unquote(one[0])) : []
}

type Reader = (text: string, from: number, line: DidLine) => number | null

/** Each part's reader, in `did`'s order: where it ended, or null where the text there is not that part. */
const READERS: Reader[] = [
  (text, from, line) => {
    const m = at(READ, text, from)
    if (!m) return null
    line.read = Number(m[1])
    return READ.lastIndex
  },
  (text, from, line) => {
    const m = at(WROTE, text, from)
    if (!m) return null
    line.wrote = { count: Number(m[1]), names: names(m[2]), more: Number(m[3] ?? 0) }
    if (m[4]) line.wrote.kept = m[4] === 'none' ? 0 : Number(m[4])
    return WROTE.lastIndex
  },
  (text, from, line) => {
    const m = at(RAN, text, from)
    if (!m) return null
    line.ran = { count: Number(m[1]), failed: Number(m[2] ?? 0) }
    return RAN.lastIndex
  },
  (text, from, line) => {
    const found = testRun(text, from)
    if (!found) return null
    line.test = found[0]
    return found[1]
  },
  (text, from, line) => {
    const m = at(WEB, text, from)
    if (!m) return null
    line.web = Number(m[1])
    return WEB.lastIndex
  },
]

/** The parts after the line's head, read whole: false where anything is left over or out of order. */
function readParts(text: string, line: DidLine): boolean {
  let from = 0
  let any = false
  for (const reader of READERS) {
    const sep = any ? 2 : 0
    if (any && text.slice(from, from + 2) !== ', ') break
    const end = reader(text, from + sep, line)
    if (end === null) continue
    from = end
    any = true
  }
  return any && from === text.length
}

/** KOLONİ's record line read into its parts; null where it is not, whole, a wording `did` writes. */
export function parseDid(said: string): DidLine | null {
  const head = HEAD.exec(said)
  if (!head || !said.endsWith('.')) return null
  const line: DidLine = { under: head[1] ?? null, read: null, wrote: null, ran: null, test: null, web: null }
  try {
    return readParts(said.slice(head[0].length, -1), line) ? line : null
  } catch {
    return null // (a quoted name that does not read as JSON)
  }
}
