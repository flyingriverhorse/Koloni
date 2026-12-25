import type { Run } from '../api/types'

/** Who wrote a plan (slice 49), as the card, the canvas and the inspector say it. */
export function plannedBy(plan: NonNullable<Run['plan']>): string {
  return `Planned by ${plan.model_id ?? 'a model not on record'} · ${plan.strongest ? 'the Strongest tier’s model' : 'this conversation’s model'}`
}

/** A step of a plan as its card lists it: its first words, and what the same line says after them. */
export interface PlanStep {
  title: string
  detail: string
}

/** "1. Read it", "2) Read it", "### Step 3: Read it", "**4. Read it** — why": the number, and the words after it. */
const NUMBERED = /^(?:#{1,6} +)?(\*\*)?(?:step +)?(\d{1,2})[.):] +(\S.*)$/i

/** Words with their Markdown marks taken off: a checkbox's label is plain text. */
const plain = (text: string) => text.replace(/\*\*|__|`/g, '').trim()

/** The step's first words - a bold part it starts with, or what stands before " — " - and the rest of its line. */
function stepOf(bold: string | undefined, words: string): PlanStep {
  const [, title, detail] =
    /^\*\*(.+?)\*\*:?\s*(?:[—–:-]\s+)?(.*)$/.exec((bold ?? '') + words) ?? /^(.+?)\s+[—–]\s+(.*)$/.exec(words) ?? []
  return { title: plain(title ?? words), detail: plain(detail ?? '') }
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
    steps.push(stepOf(found[1], found[3]))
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
