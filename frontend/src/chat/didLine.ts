// K-kanit's line under a sub-agent's report (app/checked/ledger.py DID, `did`, `_last_test`), read into its parts.
// shortcut: reads the server's sentence (ledger.DID) by its wording; send the parts as data if that wording is seen to drift

/** The line's wording, on a line of its own. */
const DID = /^What it did.*?, from KOLONİ's record: .*$/gm

/**
 * KOLONİ's record in a message, and the message without it: the LAST line in its wording. KOLONİ appends it after the
 * agent's own words, followed only by its own (app/agent/spawn_mixin.py `_see_through_finished` / `_failed`: report,
 * then `counted`, then what was left out, findings to hand on, the recipe's word); an earlier such line is the agent's
 * text and stays in it. Null where there is none.
 * shortcut: a report whose own last such line imitates the sentence is drawn as the record where KOLONİ appended none
 * (`did` had nothing on record): the page cannot tell them apart; mark the line on the server if that is to be told.
 */
export function recordOf(content: string): { line: string; rest: string } | null {
  const last = [...content.matchAll(DID)].at(-1)
  if (last?.index === undefined) return null
  const rest = content.slice(0, last.index) + content.slice(last.index + last[0].length)
  return { line: last[0], rest: rest.trim() }
}

/** How the last test run ended: passed, failed, or no verdict on record. */
export type TestRun = {
  verdict: 'passed' | 'failed' | 'none'
  /** "exit 1", "no exit code reported", "its exit was masked"; null where a pass says nothing more. */
  how: string | null
  /** The command, unquoted - only where a pass says it ran it. */
  command: string | null
  /** What follows the command in a pass: "exit 0: checked already - no need to run it again". */
  note: string | null
}

export type DidLine = {
  /** "with the 2 agents it opened"; null for the agent alone. */
  under: string | null
  read: number | null
  wrote: { count: number; names: string[]; more: number } | null
  ran: { count: number; failed: number } | null
  test: TestRun | null
  web: number | null
}

const QUOTED = String.raw`"(?:[^"\\]|\\.)*"`
const HEAD = /^What it did(?: \((with the \d+ agents? it opened)\))?, from KOLONİ's record: /u
// Each part in `did`'s order, each at most once; `y`: read where the last one ended.
const READ = /read (\d+) files?/y
const WROTE = new RegExp(String.raw`wrote (\d+)(?: \((${QUOTED}(?:, ${QUOTED})*)(?:, \+(\d+) more)?\))?`, 'y')
const RAN = /ran (\d+) commands?(?: \((\d+) failed\))?/y
const PASSED = new RegExp(
  String.raw`last test run passed(?: \((${QUOTED}), (exit 0: checked already - no need to run it again)\))?`,
  'y',
)
const FAILED = /last test run failed \((exit -?\d+|no exit code reported)\)/y
const NO_VERDICT = /last test run: (?:no verdict \((its exit was masked)\)|(no exit code reported))/y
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

function testRun(text: string, from: number): [TestRun, number] | null {
  const passed = at(PASSED, text, from)
  if (passed) {
    const run: TestRun = {
      verdict: 'passed',
      how: null,
      command: passed[1] ? unquote(passed[1]) : null,
      note: passed[2] ?? null,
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
