import { titleOf } from '../agents/agentStatus'
import type { MemoryRecord, ProjectMemory, SaidInTurn, ToolCall } from '../api/types'
import { kindOf, WHOLE } from './places'

/**
 * How a record's source stands, in the server's own words. "Unchanged" says only that the
 * file lines read as they did when the note was written - never that the note is right.
 */
const SOURCE_SAYS: Record<MemoryRecord['source_state'], string> = {
  unchanged: 'source unchanged since noted',
  changed: 'source changed since noted: check again',
  moved: 'source moved since noted: check again',
  confirmed: 'source changed since noted',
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

/** Your Still true on lines that are not found any more (the server's `STILL_TRUE`), with its day. */
const YOUR_WORD = /^the user said on (\d{4}-\d\d-\d\d) that it is still true$/

export const checkedHow = (stored: string) => {
  const said = YOUR_WORD.exec(stored)
  if (said) return `you said on ${day(`${said[1]}T12:00`)} that it is still true`
  return CHECKED_SAYS[stored] ?? stored
}

/** The rules in the box: the folder's where it is read - but the saved ones where they differ, which Full auto's judge reads. */
export const boxRules = (memory: ProjectMemory) => (memory.rules_differ ? (memory.rules_saved ?? null) : memory.rules)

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

/** When, as one says it: today, yesterday, 5 days ago, 3 weeks ago - and by its date from two months on. */
export function ago(iso: string, now: number): string {
  const midnight = (at: number) => new Date(at).setHours(0, 0, 0, 0)
  const days = Math.round((midnight(now) - midnight(new Date(iso).getTime())) / 86_400_000)
  if (days <= 0) return 'today'
  if (days === 1) return 'yesterday'
  if (days < 14) return `${days} days ago`
  return days < 60 ? `${Math.round(days / 7)} weeks ago` : `on ${day(iso)}`
}

const WHO: Record<MemoryRecord['origin'], (record: MemoryRecord) => string> = {
  user: record => (record.decided_how === 'feedback' ? 'You said this at a card' : 'You wrote this'),
  auto: () => 'KOLONİ’s summariser noted this',
  agent: record => `${record.agent_name ? titleOf(record.agent_name) : 'An agent'} learned this`,
}

/** That you said it is still true, and when. */
function stillTrue(record: MemoryRecord, now: number): string | false {
  if (record.decided_how === 'confirmed' && record.decided_at)
    return `still true, you said ${ago(record.decided_at, now)}`
  return record.source_state === 'confirmed' && checkedHow(record.checked_how ?? '')
}

/** Whose a sentence is, and from when. */
export const learnedBy = (record: MemoryRecord, now: number) =>
  `${WHO[record.origin](record)} ${ago(record.observed_at, now)}`

/** The same in a row of the list, after its place. */
export const rowSaid = (record: MemoryRecord, now: number) =>
  `${record.origin === 'user' ? 'You' : titleOf(record.agent_name || 'an agent')}, ${ago(record.observed_at, now)}`

/** What else is to say of one that is given to agents. */
export const alsoSaid = (record: MemoryRecord, now: number): string[] =>
  [
    record.origin !== 'user' && record.tier === 'fact' && 'kept by you',
    record.unattended && 'with nobody watching',
    stillTrue(record, now),
  ].filter(said => typeof said === 'string')

/** Why agents are not given a sentence; null for one they are. */
export function notGiven(record: MemoryRecord): string | null {
  const kind = kindOf(record)
  if (kind === 'away')
    return 'It rests on an agent’s work that is not in the project yet: agents are given it once it is.'
  if (kind !== 'look') return null
  // (A file with no day of its last change cannot be read at all.)
  const what = record.source_modified ? 'changed since' : 'is not in the project any more'
  return `${record.source?.path ?? 'Its file'} ${what}. Agents are not given this at the start until you look.`
}

/** A place within a sentence. */
export const placeSaid = (name: string) => (name === WHOLE ? 'the whole project' : name)

/** One line of what was tried, without its number, and how its own last word says it ended. */
export function triedLines(detail: string): { text: string; ended: 'bad' | 'ok' | null }[] {
  const lines = detail.split('\n').map(line => line.replace(/^\s*(?:\d+[.)]|[-*•])\s+/, '').trim())
  return lines.filter(Boolean).map(text => ({
    text,
    ended: /\b(failed|did not (help|work))\W*$/i.test(text)
      ? 'bad'
      : /\b(passed|worked|helped)\W*$/i.test(text) && !/\b(not|never|no|none|nothing)\b/i.test(text)
        ? 'ok'
        : null,
  }))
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
  for (const list of [memory.core, memory.journal, memory.past]) {
    const found = list.find(record => record.id === id)
    if (found) return found
  }
  return undefined
}

/** What kind of thing a sentence tells, where its writer said it. */
export const KIND_SAYS: Record<NonNullable<MemoryRecord['kind']>, string> = {
  tried: 'what was tried',
  works: 'how this project works',
}

type Proof = NonNullable<MemoryRecord['proof']>
/** The files changed in the answer a sentence was learned in; '' for none. */
export const proofFiles = (proof: Proof) =>
  proof.files.join(', ') + (proof.more_files ? ` and ${proof.more_files} more` : '')

/** The last test run before a sentence was learned, and how it ended; null for none. */
export function proofTest(proof: Proof): string | null {
  if (!proof.test) return null
  if (proof.exit_code === null) return `${proof.test}, how it ended is not known`
  return `${proof.test}, ${proof.exit_code === 0 ? 'passed' : `failed (exit code ${proof.exit_code})`}`
}

/** KOLONİ's own record of the answer a sentence was learned in; the model wrote none of it. */
export function proofSaid(proof: Proof): string {
  const files = proofFiles(proof)
  return [
    proof.test && `last test run before it: ${proof.test} (exit code ${proof.exit_code ?? 'not known'})`,
    files && `changed in that answer: ${files}`,
  ]
    .filter(Boolean)
    .join(' · ')
}

/** Whether a record has every word of what was typed: in its text, what stands behind it, its subject, kind, file or writer. */
export function matches(record: MemoryRecord, query: string): boolean {
  return hasWords(
    [
      record.text,
      record.about,
      record.detail,
      record.kind && KIND_SAYS[record.kind],
      record.source?.path,
      record.agent_name && titleOf(record.agent_name),
    ].join(' '),
    query,
  )
}

/** As the server compares words (`memory._folded`): İ, I and ı are all read as i. */
const folded = (text: string) => text.toLowerCase().replaceAll('\u0307', '').replaceAll('ı', 'i')

/** Whether a text has every word of what was typed. */
export function hasWords(text: string, query: string): boolean {
  const hay = folded(text)
  return folded(query)
    .split(/\s+/)
    .filter(Boolean)
    .every(word => hay.includes(word))
}

/** A record's row on the page, for a search hit to go to. */
export const rowId = (id: string) => `mem-${id}`

/** A sentence's own button in its row, for the focus to go to. */
export const sayId = (id: string) => `say-${id}`

/** The page's parts, in the tabs' order: what the project learned, your rules, its sources. */
export const PARTS = [
  ['learned', 'Learned'],
  ['rules', 'Your rules'],
  ['sources', 'Sources'],
] as const
export type Part = (typeof PARTS)[number][0]

/** A part's tab, by its id; its panel's is the same with `-panel`. */
export const partId = (part: Part) => `memory-part-${part}`

/** The lines of your preferences or rules that say something. */
export const linesOf = (text: string | null | undefined) => (text ?? '').split('\n').filter(line => line.trim())

/** A decision's line in History, for a search hit to go to. */
export const decisionId = (decision: ProjectMemory['decisions'][number]) =>
  `decision-${decision.kind}-${decision.memory_id ?? ''}`

/** How a record that is no longer in effect left, as far as on record. */
export function leftHow(record: MemoryRecord): string {
  const when = record.decided_at ? ` · ${day(record.decided_at)}` : ''
  if (record.decided_how === 'waited') return `was still waiting for your word${when}`
  // (A finding or a note you never let in: nothing was removed.)
  if (record.decided_how === 'rejected')
    return `turned down by ${record.decided_by === 'user' ? 'you' : 'an agent'}${when}`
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
  written: 'Written',
  feedback: 'Said at a card',
  approved: 'Approved',
  corrected: 'Corrected',
  confirmed: 'Said to be still true',
  restored: 'Restored',
  rejected: 'Turned down',
  removed: 'Removed',
  added: 'Added from a suggestion',
  rules: 'This project’s rules changed',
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

/** Why another sentence is connected to `record` (the server's `learned.connected`). */
export const connectedBy = (record: Pick<MemoryRecord, 'source'>, why: MemoryRecord['connected'][number]['why']) =>
  ({
    file: `both about ${record.source?.path}`,
    test: 'checked with the same command',
    chat: 'learned in the same chat',
  })[why]

/** What stands behind a sentence, by name: under one you corrected it is still the agent's. */
export const triedSays = (record: Pick<MemoryRecord, 'kind' | 'origin'>) =>
  (record.kind === 'works' ? 'More' : 'What was tried') + (record.origin === 'user' ? ', in the agent’s words' : '')

/** A sentence in a word or two: its subject, or how it begins. */
export const nameOf = (record: Pick<MemoryRecord, 'about' | 'text'>) =>
  record.about ?? (record.text.length > 50 ? `${record.text.slice(0, 50).trimEnd()}…` : record.text)
