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

/**
 * The steps of a plan's text: its one numbered list, 1 to n, not indented, outside a code block. Null where it holds none,
 * or a second one - which of them is the work is not for KOLONİ to guess: such a plan is approved as a whole.
 */
export function planSteps(text: string): PlanStep[] | null {
  const steps: PlanStep[] = []
  let code = false
  for (const line of text.split('\n')) {
    if (/^\s*(```|~~~)/.test(line)) code = !code
    const found = code ? null : NUMBERED.exec(line.trimEnd())
    if (!found) continue
    if (Number(found[2]) !== steps.length + 1) return null
    steps.push(stepOf(line.trimEnd(), (found[1] ?? '') + found[3]))
  }
  return steps.length > 1 ? steps : null
}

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
