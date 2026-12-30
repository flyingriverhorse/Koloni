import type { Run } from '../api/types'
import { TERMINAL } from '../state/applyEvent'

/** A plan with answers after its own: it goes on waiting under the one being written where that brings no other. */
export const isMeanwhile = (runs: Run[], plan: Run) => {
  const after = runs.slice(runs.findIndex(run => run.id === plan.id) + 1)
  return after.length > 0 && after.every(run => !TERMINAL.has(run.status))
}

/** Whether a plan made after this one took its place: nothing is left to decide on it. */
export const isReplaced = (runs: Run[], plan: Run) =>
  runs.slice(runs.findIndex(run => run.id === plan.id) + 1).some(run => run.plan)

/** The answer whose plan waits for your yes: the newest plan, and only while no later answer has left it behind. */
export function waitingPlan(runs: Run[]): Run | undefined {
  const run = runs.findLast(one => one.plan)
  return run?.plan?.status === 'proposed' && (runs.at(-1) === run || isMeanwhile(runs, run)) ? run : undefined
}

export const meanwhilePlan = (what: string) =>
  `The ${what} waits. You can approve it once the answer being written now is over, unless that brings a new one.`

export const stalePlan = (what: string) => `A later message has started since this ${what}: reject it, or ask again.`

/** Who wrote a plan (slice 49), as the card, the canvas and the inspector say it. */
export function plannedBy(plan: NonNullable<Run['plan']>): string {
  return `Planned by ${plan.model_id ?? 'a model not on record'} · ${plan.strongest ? 'the Strongest tier’s model' : 'this conversation’s model'}`
}

/** A step of a plan as its card lists it: its first words, what the same line says after them, both as one (the server's
 *  `approved_steps`), and the line as written. */
export interface PlanStep {
  line: string
  title: string
  detail: string
  words: string
}

/** The line a plan's text is parted at, the same in every language (`DETAILS`, app/toolbox/tools_at_work.py). */
const DETAILS = '## Details'

/** How the message an approved plan's work starts with begins (`approved_work`, app/agent/words.py), with where KOLONİ
 *  wrote it and how the work goes by it. */
const APPROVED =
  /^Go ahead: carry out the approved plan below\.\n\n(?:KOLONİ wrote it to .*\n\n)?The approved (plan|design):\n/

/** How the lines over what the user left out and what they added end (`chosenPlan`). */
const LEFT_OUT = 'the user left them out:'
const ADDED = 'The user added, in their own words:'

/** A plan's text parted: what the user reads and decides on, and what stands under its `## Details` line for the one who
 *  does the work. Null `details`, the text whole: no such line (one in other words is none), or nothing before or after it. */
export function planParts(text: string): { plain: string; details: string | null } {
  const lines = text.split('\n')
  const code = inCode(lines)
  const at = lines.findIndex((line, nth) => !code[nth] && line.trimEnd() === DETAILS)
  const plain = lines.slice(0, at).join('\n').trim()
  const details = lines
    .slice(at + 1)
    .join('\n')
    .trim()
  return at > 0 && plain && details ? { plain, details } : { plain: text, details: null }
}

/** (A backtick after the backticks: code inside a line, not a block's fence.) */
const FENCE = /^\s*(`{3,}(?=[^`]*$)|~{3,})(.*)$/

/** Which lines are of a code block, its fences too: it is over at a fence as long or longer, with nothing after it. */
function inCode(lines: string[]): boolean[] {
  let open = ''
  return lines.map(line => {
    const [, fence = '', after = ''] = FENCE.exec(line) ?? []
    const was = open
    if (!open) open = fence
    else if (fence.startsWith(open) && !after.trim()) open = ''
    return Boolean(was || open)
  })
}

/** "1. Read it", "2) Read it", "Step 3: Read it", "**4. Read it** — why": the number, and the words after it. No heading. */
const NUMBERED = /^(\*\*)?(?:step +)?(\d{1,2})[.):] +(\S.*)$/i

/** "## Step 2: Delete the old table", "### Step 2 — Delete it": a heading that is a step, its number and its words. */
const STEP_HEADING = /^#{1,6} +(\*\*)?step +(\d{1,2})(?:[.):]| +[—–-]) +(\S.*)$/i

/** A heading with a number that is no step: "## 2. Files" (its number alone), "## Phase 2: Clean up" (after a word). */
const PART = /^#{1,6} +(?:\*\*)?(\p{L}+ +)?\d{1,2}(?!\d)/u

const BOLD = /(^|[\s("'“‘[])\*\*(?=\S)(.*?\S)\*\*(?=[\s.,:;!?)\]"'”’]|$)/g

/** Words with bold and code marks taken off, as a checkbox's label is plain text: never a mark that is part of a name
 *  (`src/**`, `__init__.py`), nor anything inside code. */
function plain(text: string): string {
  const code: string[] = []
  return text
    .replace(/`([^`]+)`/g, (_, said: string) => `\uE000${code.push(said) - 1}\uE000`)
    .replace(BOLD, '$1$2')
    .replace(/\uE000(\d+)\uE000/g, (_, at: string) => code[Number(at)])
    .trim()
}

/** A bold part the line starts with, set off from the rest: "**Read it**", "**Read it:** why", "**Read it** — why". */
const LEAD = /^\*\*((?:(?!\*\*).)+?)(?::\*\*|\*\*:|\*\*\s+[—–-](?=\s)|\*\*$)\s*(.*)$/

/** The step's first words - its bold `LEAD`, or what stands before " — " - and the rest of its line; else the whole line. */
function stepOf(line: string, words: string): PlanStep {
  const [, title, detail] = LEAD.exec(words) ?? /^(.+?)\s+[—–]\s+(.*)$/.exec(words) ?? []
  return { line, title: plain(title ?? words), detail: plain(detail ?? ''), words: plain(words) }
}

/** The text's lines outside its code blocks. */
function written(text: string): string[] {
  const lines = text.split('\n')
  const code = inCode(lines)
  return lines.filter((_line, nth) => !code[nth]).map(line => line.trimEnd())
}

/** Whether `line` heads a numbered part that no box stands for: "## Phase 2" anywhere, "## 2. Files" after a step. */
function unboxed(line: string, after: boolean): boolean {
  const part = PART.exec(line)
  return part !== null && (part[1] !== undefined || after)
}

/**
 * The steps of a plan's text: its one numbered list, 1 to n, not indented, outside a code block - or its headings
 * "Step 1: …". Null where it holds none, both, a second list, or a numbered part that would get no box: such a plan is
 * approved as a whole. Only "## 1. Goal" headings before the list are let be (`planCovered`).
 */
export function planSteps(text: string): PlanStep[] | null {
  const steps: PlanStep[] = []
  let headings = false
  for (const line of written(text)) {
    const heading = STEP_HEADING.exec(line)
    const found = heading ?? NUMBERED.exec(line)
    if (!found) {
      if (unboxed(line, steps.length > 0)) return null
      continue
    }
    if (!steps.length) headings = heading !== null
    if (headings !== (heading !== null) || Number(found[2]) !== steps.length + 1) return null
    steps.push(stepOf(line, (found[1] ?? '') + found[3]))
  }
  return steps.length > 1 ? steps : null
}

/** Whether a plan's boxes (`planSteps`) are all its text is about: not with a heading that is no step - it may say more to
 *  do -, nor with details: what stands before them is short, and written to be read. */
export const planCovered = (text: string, steps: PlanStep[] | null): boolean =>
  steps !== null &&
  planParts(text).details === null &&
  !written(text).some(line => /^#{1,6} /.test(line) && !steps.some(step => step.line === line))

/** A plan's text without its numbered steps, for where its card lists them as boxes; whole where more than the steps' own
 *  lines stands in the list, or its steps are headings. */
export function unlisted(text: string): string {
  const { plain, details } = planParts(text)
  const steps = planSteps(plain)
  if (!steps || steps[0].line.startsWith('#')) return text
  const lines = plain.split('\n').map(line => line.trimEnd())
  const [first, last] = [steps[0], steps[steps.length - 1]].map(step => lines.indexOf(step.line))
  const list = lines.slice(first, last + 1).filter(Boolean)
  const after = lines.slice(last + 1)
  if (list.length !== steps.length || after[0] || /^\s/.test(after.find(Boolean) ?? '')) return text
  const rest = [...lines.slice(0, first), ...after].join('\n').trim()
  return details ? `${rest}\n\n${DETAILS}\n\n${details}` : rest
}

/** About as many lines as a card shows of what a plan says beside its steps with nothing folded. */
const SHORT = 6
/** Whether that is short, as its card shows it. shortcut: reckoned at 70 letters a line, not measured: a phone's lines
 *  hold fewer, and wide letters (Chinese) take two; measure the drawn text if that bites. */
export const isShort = (text: string): boolean =>
  planParts(text)
    .plain.split('\n')
    .reduce((sum, line) => sum + Math.ceil(line.trim().length / 70), 0) <= SHORT

/** Where a paragraph ends: at an empty line, or before a list's line or a heading. */
const PARAGRAPH = /\n\s*\n|\n(?=\s*(?:[-*+]|\d{1,9}[.)])\s|#{1,6} )/

/** What a question mark says nothing in: code inside a line, a link's address, a bare one (its last mark is the sentence's). */
const ADDRESS =
  /(`+)(?!`)[^]*?(?<!`)\1(?!`)|\]\((?:[^()]|\([^()]*\))*\)|^\[[^\]]+\]: .*$|<\w+:[^>\s]*>|(?:https?:\/\/|www\.)[^\s？؟]*[^\s？؟?.,:;!'"*_~)]/gm

/**
 * The paragraphs and list lines of a plan's text with a question mark in them, outside code and links' addresses, as
 * written: a card shows them open where it folds the rest, as the user may answer before they approve. The lines of
 * `steps`, which are its boxes, are left out.
 * shortcut: code set off by four spaces, with no fence, is read as words: a question mark in it stands open too.
 */
export function askedIn(text: string, steps: PlanStep[] = []): string[] {
  let code = false
  const words = text.split('\n').map(line => {
    const fence = FENCE.test(line)
    if (fence) code = !code
    return fence || code || steps.some(step => step.line === line.trimEnd()) ? '' : line.trim()
  })
  return words
    .join('\n')
    .split(PARAGRAPH)
    .filter(said => /[?？؟]/.test(said.replace(ADDRESS, '')))
    .map(said => said.trim())
}

// Approval names the omitted steps explicitly. A reader only needs the steps still chosen.
export function readingPlan(text: string, gone: string[], more: string[]) {
  if (!gone.length) return more.length ? chosenPlan(text, [], more) : text
  const { plain, details } = planParts(text)
  const lines = plain.split('\n')
  const code = inCode(lines)
  let omit = false
  const kept = lines
    .filter((line, i) => {
      if (!code[i] && (NUMBERED.test(line) || /^#{1,6} /.test(line))) omit = gone.includes(line.trimEnd())
      return !omit
    })
    .join('\n')
  return chosenPlan(kept, [], more) + (details ? `\n\n${DETAILS}\n\n${details}` : '')
}

/** The plan as the user leaves it: as it stands, then the steps they took out and what they typed themselves - before its
 *  details, which stay as they were written: they are told of too where a step is out. */
export function chosenPlan(text: string, out: string[], added: string[]): string {
  const list = (head: string, lines: string[]) => (lines.length ? `\n\n${head}\n${lines.join('\n')}` : '')
  const { plain, details } = planParts(text)
  return (
    plain +
    list(
      details
        ? `Do not do these steps, nor what the details say of them - ${LEFT_OUT}`
        : `Do not do these steps - ${LEFT_OUT}`,
      out.map(line => `- ${line}`),
    ) +
    list(
      ADDED,
      added.map(line => `- ${line}`),
    ) +
    (details ? `\n\n${DETAILS}\n\n${details}` : '')
  )
}

/** The message an approved plan's work starts with, as the chat says it: what the user did, and the plan as it was
 *  approved. Null: any other message. */
export function approvedPlan(message: string): { what: string; said: string; plan: string } | null {
  const [head, what] = APPROVED.exec(message) ?? []
  if (!head) return null
  const plan = message.slice(head.length)
  const { plain } = planParts(plan)
  const under = (head: string) => plain.split(`${head}\n`)[1]?.split('\n\n')[0].split('\n').length ?? 0
  const out = under(LEFT_OUT)
  const all = (planSteps(plain)?.length ?? 0) + under(ADDED) // (as its button counted them)
  const said = `Approved the ${what}`
  return { what, said: out ? `${said}: ${all - out} of ${all} steps` : said, plan }
}

/** A message's words where only the first of them are shown (the canvas's You box, Recent, a change's heading). */
export const shortWords = (message: string) => approvedPlan(message)?.said ?? message
