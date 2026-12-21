import { titleOf } from '../agents/agentStatus'
import type { MemoryRecord, ProjectMemory, SaidInTurn, ToolCall } from '../api/types'
import type { CellFill, CellTone } from '../shell/Cell'

/**
 * How a record's source stands, in the server's own words. "Unchanged" says only that the
 * file lines read as they did when the note was written - never that the note is right.
 */
const SOURCE_SAYS: Record<MemoryRecord['source_state'], string> = {
  unchanged: 'source unchanged since noted',
  changed: 'source changed since noted: check again',
  moved: 'source moved since noted: check again',
  none: 'no source',
  elsewhere: 'not checked here: the file is in another project',
}

export function sourceOf(record: Pick<MemoryRecord, 'source_state'>): string {
  return SOURCE_SAYS[record.source_state]
}

/** Two stored `checked_how` texts (app/memory READ_HERE, CHANGED_HERE: compared in code, so kept) in the page's words;
 *  any other is shown as it is. */
const CHECKED_SAYS: Record<string, string> = {
  'read by the agent in the turn it was noted': 'read by the agent in the answer it was noted in',
  'changed by an agent in the turn it was noted': 'changed by an agent in the answer it was noted in',
}

export const checkedHow = (stored: string) => CHECKED_SAYS[stored] ?? stored

/** The file lines a record rests on, as `file:start-end`; null when no file is behind it. */
export function whereOf(record: Pick<MemoryRecord, 'source'>): string | null {
  const source = record.source
  if (!source) return null
  return source.start === null || source.end === null ? source.path : `${source.path}:${source.start}-${source.end}`
}

/** The place a block that moved was found at, as `file:start-end`; null when it has not moved. */
export function foundAt(record: Pick<MemoryRecord, 'source' | 'found_at'>): string | null {
  return record.source && record.found_at
    ? `${record.source.path}:${record.found_at.start}-${record.found_at.end}`
    : null
}

/** A moment as a date and a time of day. */
export function moment(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

/**
 * Under something a search found, as `earlier.told` says it: who said it (a backlog task, as you
 * closed it), in which chat if any, when (or that the day is not on record), and that it was a
 * trigger's turn. Never an empty part between the dots (B-329).
 */
export function saidWhere(said: SaidInTurn): string {
  const who = said.kind === 'task' ? 'a To-do task closed by you' : titleOf(said.who)
  const when = said.at ? moment(said.at) : 'a day not on record'
  return [who, said.conversation_title, when, said.trigger ? 'in an answer a trigger started' : '']
    .filter(Boolean)
    .join(' · ')
}

export function day(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' })
}

/** The model that made a note by itself (until 0.2.0; KOLONİ for its own), as it was asked for: provider · model. */
export function summariser(record: Pick<MemoryRecord, 'noted_by'>): string {
  const by = record.noted_by
  return [by?.provider_name, by?.model_id].filter(Boolean).join(' · ') || 'not on record'
}

/** Whose words these are, and from when. */
export function whoWhen(record: MemoryRecord): string {
  const who =
    record.origin === 'user'
      ? record.decided_how === 'feedback'
        ? 'said by you at a card, asking for changes'
        : 'written by you'
      : record.origin === 'auto'
        ? `noted by KOLONİ’s summariser (${summariser(record)}) from what was said on a message`
        : `noted by ${titleOf(record.agent_name || 'an agent')}`
  return `${who} · ${day(record.observed_at)}`
}

/** 1240 -> "1 240": thousands apart, whatever the browser's own way of writing numbers. */
export function spaced(n: number): string {
  return String(n).replace(/\B(?=(\d{3})+$)/g, ' ')
}

export function meter(chars: number, limit: number): string {
  return `${spaced(chars)} / ${spaced(limit)} characters`
}

/** A record of the project's memory by its id, wherever it stands now; undefined when it is not there. */
export function findRecord(memory: ProjectMemory, id: string): MemoryRecord | undefined {
  for (const list of [memory.core, memory.proposals, memory.journal, memory.past]) {
    const found = list.find(record => record.id === id)
    if (found) return found
  }
  return undefined
}

/** A subject as compared: case and spacing aside; '' for none. */
export const subject = (about: string | null) => (about ?? '').trim().replace(/\s+/g, ' ').toLowerCase()

/**
 * The fact of the core a waiting note would take the place of if approved: the one it was
 * written against, or the one the core has on the same subject now.
 */
export function wouldReplace(memory: ProjectMemory, note: MemoryRecord): MemoryRecord | undefined {
  return (
    memory.core.find(fact => fact.id === note.supersedes_id) ??
    (subject(note.about) ? memory.core.find(fact => subject(fact.about) === subject(note.about)) : undefined)
  )
}

/** Whether a record has every word of what was typed, in its text, subject, file or writer. */
export function matches(record: MemoryRecord, query: string): boolean {
  return hasWords(
    [record.text, record.about, record.source?.path, record.agent_name && titleOf(record.agent_name)].join(' '),
    query,
  )
}

/** Whether a text has every word of what was typed. */
export function hasWords(text: string, query: string): boolean {
  const hay = text.toLowerCase()
  return query
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
    .every(word => hay.includes(word))
}

/** One of the page's two parts (0.1.10): its tab's id, and its panel's with `-panel`. */
export const partId = (sources: boolean) => `memory-part-${sources ? 'sources' : 'knows'}`

/** The page's areas (0.1.10: side by side, History folded), by how a record reaches an agent: where a search hit is. */
export const AREAS = [
  ['told', 'Your words'],
  ['facts', 'Facts'],
  ['notes', 'Notes'],
  ['history', 'History'],
] as const
export type Area = (typeof AREAS)[number][0]

/**
 * How a fact of the core stands for agents: given, given to none until you look, or only found by looking - and one no
 * work can name whose source changed, which looking again does not make given (`staleAsked`).
 */
export type FactStands = 'given' | 'stale' | 'asked' | 'staleAsked'

/** Each one's cell (`shell/Cell.tsx`) and words: green says it is given, never that it is right. */
export const FACT_CELL: Record<FactStands, { tone: CellTone; fill: CellFill; word: string }> = {
  given: { tone: 'ok', fill: 'full', word: 'given when the work names its subject' },
  stale: { tone: 'warn', fill: 'full', word: 'given to no agent until you look again' },
  asked: { tone: 'plain', fill: 'none', word: 'only found by looking it up' },
  staleAsked: { tone: 'warn', fill: 'full', word: 'its source changed: look again - only found by looking it up' },
}

/** The legend: one entry for each colour (`staleAsked` says its own words on its row). */
export const FACT_LEGEND = [FACT_CELL.given, FACT_CELL.stale, FACT_CELL.asked]

export function factStands(record: Pick<MemoryRecord, 'source_state' | 'given_unasked'>): FactStands {
  const stale = record.source_state === 'changed' || record.source_state === 'moved'
  if (record.given_unasked) return stale ? 'stale' : 'given'
  return stale ? 'staleAsked' : 'asked'
}

/** The lines of your preferences or rules that say something. */
export const linesOf = (text: string | null | undefined) => (text ?? '').split('\n').filter(line => line.trim())

/** A record's row on the page, for a search hit to go to. */
export const rowId = (id: string) => `mem-${id}`
/** A note that waits, on the waiting line (the journal has the same note: another id). */
export const waitId = (id: string) => `wait-${id}`

/** A decision's line in History, for a search hit to go to. */
export const decisionId = (decision: ProjectMemory['decisions'][number]) =>
  `decision-${decision.kind}-${decision.memory_id ?? ''}`

/** Who wrote a note, in a word: the Notes tab's filter. */
export const writerOf = (record: MemoryRecord) =>
  record.origin === 'auto' ? 'fast model' : record.origin === 'user' ? 'you' : titleOf(record.agent_name || 'an agent')

export interface Topic {
  /** The subject as first written; null for the records without one. */
  about: string | null
  records: MemoryRecord[]
  /** When the newest of them was noted. */
  last: string
}

/**
 * Records by their subject (case and spacing aside), the group noted most recently first and
 * the records without a subject last. No summary per group: the heading is somebody's own word.
 */
export function byTopic(records: MemoryRecord[]): Topic[] {
  const topics = new Map<string, Topic>()
  for (const record of records) {
    const key = subject(record.about)
    const topic = topics.get(key) ?? { about: key ? record.about : null, records: [], last: record.observed_at }
    topic.records.push(record)
    if (record.observed_at > topic.last) topic.last = record.observed_at
    topics.set(key, topic)
  }
  return [...topics.values()].sort((a, b) =>
    a.about === null ? 1 : b.about === null ? -1 : b.last.localeCompare(a.last),
  )
}

/** How a record that is no longer in effect left, as far as on record. */
export function leftHow(record: MemoryRecord): string {
  const when = record.decided_at ? ` · ${day(record.decided_at)}` : ''
  if (record.status === 'rejected') return `removed by ${record.decided_by === 'user' ? 'you' : 'an agent'}${when}`
  if (record.decided_by === 'agent') return `replaced by an agent’s newer note${when}`
  if (record.decided_by === 'auto') return `replaced by a newer note of KOLONİ’s summariser${when}`
  return `replaced${record.decided_by === 'user' ? ' by you' : ''}${when}`
}

/**
 * What a decision was, in words. Nobody is named: the request said it came from the app's
 * own page, which is all that is on record and which any program on this machine can say -
 * the list is there so that one that was not yours shows.
 */
const DECIDED: Record<ProjectMemory['decisions'][number]['kind'], string> = {
  written: 'Written into the core',
  feedback: 'Said at a card, into the core',
  approved: 'Approved into the core',
  corrected: 'Corrected',
  confirmed: 'Lines confirmed as the same',
  restored: 'Restored',
  rejected: 'Rejected',
  removed: 'Removed',
  added: 'Added from a suggestion',
  rules: 'Standing rules changed',
}

export function decisionOf(decision: ProjectMemory['decisions'][number]): string {
  return DECIDED[decision.kind]
}

/** What a fact rests on, as far as it can be said of something handed over earlier. */
export function restsOn(record: MemoryRecord): string {
  const where = whereOf(record)
  if (where) return where
  if (record.origin !== 'user') return 'no source'
  return record.decided_how === 'feedback'
    ? 'said by you at a card, no file behind it'
    : 'written by you, no file behind it'
}

/** What a `recall` call asked for. */
export function queryOf(call: ToolCall): string {
  try {
    const args: unknown = JSON.parse(call.arguments || '{}')
    const query = (args as { query?: unknown } | null)?.query
    return typeof query === 'string' ? query : ''
  } catch {
    return ''
  }
}

/** Where a line of your words is kept: this project's rules, or your preferences for every project. */
export type Scope = 'project' | 'all'

/**
 * Whether your click may put a suggestion's line into this project's rules (`preference_words.by_click`): your own
 * sentence, as KOLONİ found the Orchestrator's quote in your words, or a line the Orchestrator worded for this project
 * (`checked_how` says so: `preference_words.WORDED`), shown whole on its card - never the summariser's, nor a line it
 * worded for every project.
 */
export const byClick = (record: MemoryRecord) =>
  record.origin === 'agent' &&
  ((!!record.noted_by?.sentence && record.noted_by.sentence === record.text) ||
    (!!record.checked_how && record.noted_by?.scope === 'project'))

/** The mark of a task, a note or a notebook line kept though its words read like orders (`app.judge.injection`): the
 *  rules, never the text (k-sozler: kept and marked, never refused). */
export const ordersSaid = (rules: string[]) =>
  `Its words look like they try to give the agent orders (rules: ${rules.map(rule => rule.replaceAll('_', ' ')).join(', ')})`

/** Where a line was not a sentence you typed alone - words shown, a piece of a sentence, words pasted
 *  (`preference_words.not_own`) - said wherever one click keeps or confirms it. */
export const heardFrom = (fact: string | null | undefined) => (fact ? `heard from ${fact}` : null)
