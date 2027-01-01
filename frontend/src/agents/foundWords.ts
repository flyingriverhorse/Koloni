import type { Agent } from '../api/types'

export type Finding = NonNullable<Agent['findings']>[number]

/** How what was found stands, as its one mark says it wherever it is: open, and it must change · being mended · done with:
 *  all of it mended, or nothing found · left: settled too, some of it left on purpose · quiet: what is open is no fault, or
 *  stands at a later look. */
export type FoundLook = 'open' | 'mending' | 'done' | 'left' | 'quiet'

/** What is known of a look beside what it found. */
export interface Stand {
  /** The request it was for is over: nothing more is said of it. */
  over?: boolean
  /** Those that KOLONİ knows are being mended (handOns.ts). */
  on?: ReadonlySet<Finding>
  /** What one of which nothing is said reads instead, where that is no lack: a later look has it, or ('') nobody could say. */
  aside?: string
}

/** The most findings of one kind that a box lists line by line; more are one line that opens (FoundList.tsx). */
export const FEW = 4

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

/** The same where there is little room: "3 mended" for "3 findings, all mended", "2 left" for "2 left on purpose". */
export function foundShort(findings: Finding[], stand: Stand = {}): string {
  const mended = findings.filter(isMended).length
  if (mended && mended === findings.length) return `${mended} mended`
  return tight(foundState(findings, stand).words)
}

const ON_PURPOSE = ' on purpose'

/** Such words for a box: over `most` letters without "on purpose", which the pointer still shows. */
export const tight = (words: string, most = 0) => (words.length > most ? words.replace(ON_PURPOSE, '') : words)

/** ...and for the smallest, what became of them alone: "1 mended, 2 left" of "3 findings: 1 mended, 2 left on purpose". */
export const outcomes = (words: string) => tight(words.replace(/^\d+ \w+: /, ''))

/** How these stand, by one rule for all places: the look their mark has, the words beside it - all that became of them - and,
 *  for whoever points there, why some were left. */
export function foundState(findings: Finding[], stand: Stand = {}): { look: FoundLook; words: string; whys?: string } {
  const whys = findings.filter(isLeft).map(one => `Left on purpose: ${one.what}${one.why ? ` - ${one.why}` : ''}`)
  return {
    look: lookOf(findings, stand),
    words: wordsOf(findings, stand),
    ...(whys.length && { whys: whys.join('\n') }),
  }
}

/** Whose word an outcome is. */
export const WHOSE = 'What the Orchestrator says became of it. KOLONİ does not check it.'

export const isLeft = (one: Finding) => one.became === 'left'

function lookOf(findings: Finding[], { over, on, aside }: Stand): FoundLook {
  const open = findings.filter(one => !one.became)
  if (!open.length) return findings.some(isLeft) ? 'left' : 'done'
  if (!over && open.some(one => on?.has(one))) return 'mending'
  return aside !== undefined || !open.some(mustChange) ? 'quiet' : 'open'
}

function wordsOf(findings: Finding[], stand: Stand): string {
  const { over, on, aside } = stand
  const all = findings.length
  // (Nothing said yet: that it is open, or being mended, is its mark's to say - once all is over nothing more comes.)
  if (!all || (!findings.some(one => one.became) && (!over || aside !== undefined))) return foundWords(findings)
  const count = (its: (one: Finding) => boolean, word: string) => ({ n: findings.filter(its).length, word })
  const isOn = (one: Finding) => !one.became && !over && !!on?.has(one)
  const said = [
    count(isMended, 'mended'),
    count(isLeft, `left${ON_PURPOSE}`),
    count(isOn, 'being mended'),
    count(one => !one.became && !isOn(one), aside ? 'looked at again' : 'open'),
  ].filter(({ n }) => n)
  if (said.length === 1) return `${foundWords(findings)}, ${all > 1 ? 'all ' : ''}${said[0].word}`
  // (Counted as one kind, that a box has room for what became of them.)
  const what = plural(all, findings.some(mustChange) ? 'finding' : 'suggestion')
  return `${what}: ${said.map(({ n, word }) => `${n} ${word}`).join(', ')}`
}

/** What became of one of them, in words: the Orchestrator's (mark_findings), else what KOLONİ knows. */
export function becameWords(one: Finding, { over, on, aside }: Stand): string {
  const { became, by, why } = one
  if (became === 'mended') return `mended by ${by}`
  if (became === 'left') return `left${ON_PURPOSE}${why ? `: ${why}` : ''}`
  if (!over && on?.has(one)) return 'being mended'
  return aside ?? (over ? 'open' : '')
}
