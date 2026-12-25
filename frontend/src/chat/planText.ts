import type { Run } from '../api/types'

/** Who wrote a plan (slice 49), as the card, the canvas and the inspector say it. */
export function plannedBy(plan: NonNullable<Run['plan']>): string {
  return `Planned by ${plan.model_id ?? 'a model not on record'} · ${plan.strongest ? 'the Strongest tier’s model' : 'this conversation’s model'}`
}

/** A step of a plan as its card lists it: its first words, what the same line says after them, and the line as written. */
export interface PlanStep {
  line: string
  title: string
  detail: string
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
  return { line, title: plain(title ?? words), detail: plain(detail ?? '') }
}

/** The text's lines outside its code blocks. */
function written(text: string): string[] {
  let code = false
  return text
    .split('\n')
    .filter(line => {
      const fence = /^\s*(```|~~~)/.test(line)
      if (fence) code = !code
      return !code && !fence
    })
    .map(line => line.trimEnd())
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

/** Whether a plan's boxes (`planSteps`) are all its text is about: not with a heading that is no step - it may say more to do. */
export const planCovered = (text: string, steps: PlanStep[] | null): boolean =>
  steps !== null && !written(text).some(line => /^#{1,6} /.test(line) && !steps.some(step => step.line === line))

/** The plan as the user leaves it: whole as it stands, then the steps they took out and what they typed themselves. */
export function chosenPlan(text: string, out: string[], added: string[]): string {
  const list = (head: string, lines: string[]) => (lines.length ? `\n\n${head}\n${lines.join('\n')}` : '')
  return (
    text +
    list(
      'Do not do these steps - the user left them out:',
      out.map(line => `- ${line}`),
    ) +
    list(
      'The user added, in their own words:',
      added.map(line => `- ${line}`),
    )
  )
}
