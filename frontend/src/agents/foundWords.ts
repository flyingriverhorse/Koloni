import type { Agent } from '../api/types'

export type Finding = NonNullable<Agent['findings']>[number]

/** How what was found stands, as its one mark says it wherever it is: open, and it must change · being mended · done with:
 *  all of it said to be mended or left, or nothing found · unsaid: all is over, and of some nothing was said · quiet: what is
 *  open is no fault, or stands at a later look. */
export type FoundLook = 'open' | 'mending' | 'done' | 'unsaid' | 'quiet'

/** What is known of a look beside what it found. */
export interface Stand {
  /** The request it was for is over: nothing more is said of it. */
  over?: boolean
  /** Those that KOLONİ knows are being mended (handOns.ts). */
  on?: ReadonlySet<Finding>
  /** What one of which nothing is said reads instead, where that is no lack: a later look has it, or it is an old chat's. */
  aside?: string
}

export const isMended = (one: Finding) => one.became === 'mended'
export const mustChange = (one: Finding) => one.blocking !== false

export const plural = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`

/** How much was found: "3 findings, 1 suggestion". */
export function foundWords(findings: Finding[]): string {
  const faults = findings.filter(mustChange).length
  const ideas = findings.length - faults
  if (!findings.length) return 'No findings'
  return [faults && plural(faults, 'finding'), ideas && plural(ideas, 'suggestion')].filter(Boolean).join(', ')
}

/** The same where there is little room: "3 mended" for "3 findings, all mended". */
export function foundShort(findings: Finding[], stand: Stand = {}): string {
  const mended = findings.filter(isMended).length
  if (mended && mended === findings.length) return `${mended} mended`
  return foundState(findings, stand).words
}

/** How these stand, by one rule for all places: the look their mark has, and the words beside it. */
export function foundState(findings: Finding[], stand: Stand = {}): { look: FoundLook; words: string } {
  const look = lookOf(
    findings.filter(one => !one.became),
    stand,
  )
  return { look, words: wordsOf(findings, look, !!stand.over && stand.aside === undefined) }
}

function lookOf(open: Finding[], { over, on, aside }: Stand): FoundLook {
  if (!open.length) return 'done'
  if (!over && open.some(one => on?.has(one))) return 'mending'
  if (aside !== undefined || !open.some(mustChange)) return 'quiet'
  return over ? 'unsaid' : 'open'
}

function doneWords(findings: Finding[], mended: number, left: number): string {
  if (mended && left) return `${mended} mended, ${left} left`
  const what = foundWords(findings)
  return findings.length ? `${what}, ${findings.length > 1 ? 'all ' : ''}${mended ? 'mended' : 'left'}` : what
}

function wordsOf(findings: Finding[], look: FoundLook, over: boolean): string {
  const mended = findings.filter(isMended).length
  const left = findings.filter(one => one.became === 'left').length
  const [all, open] = [findings.length, findings.length - mended - left]
  if (look === 'done') return doneWords(findings, mended, left)
  const said = [mended && `${mended} mended`, left && `${left} left`].filter(Boolean)
  if (over && look === 'quiet' && !said.length) return `${foundWords(findings)}, not answered`
  if (over) return [...said, `${open} not answered`].join(', ')
  // (Nothing said yet is not "none mended": the mark says whether somebody is on it.)
  if (!said.length) return foundWords(findings)
  return mended ? [`${mended} of ${all} mended`, ...said.slice(1)].join(', ') : `${left} of ${all} left`
}

/** What became of one of them, in words: the Orchestrator's (mark_findings), else what KOLONİ knows. */
export function becameWords(one: Finding, { over, on, aside }: Stand): string {
  const { became, by, why } = one
  if (became === 'mended') return `mended by ${by}`
  if (became === 'left') return why ? `left: ${why}` : 'left'
  if (!over && on?.has(one)) return 'being mended'
  return aside ?? (over ? 'not answered' : '')
}
