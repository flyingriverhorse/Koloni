import { type Waiting, waitingOf } from '../chat/waiting'
import type { ConvState } from '../state/applyEvent'

/** One thing that waits for you: its chat, its card's record; `at`: since when, '' where no record says. */
export interface ReadyItem {
  key: string
  at: string
  state: ConvState
  row: Waiting
}

/** Since when a chat's card waits: its record's own time, else its turn's. */
function atOf(state: ConvState, row: Waiting): string {
  const item = row.item
  if ('created_at' in item && typeof item.created_at === 'string') return item.created_at
  // (A secret is asked for by a call of a tool: it waits since that began.)
  if (row.what === 'secret' && row.item.started_at) return row.item.started_at
  const runId = 'run_id' in item ? item.run_id : null
  return state.runs.find(run => run.id === runId)?.created_at ?? ''
}

/** Every row of these chats' `waitingOf`, current or not. */
const itemsOf = (chats: ConvState[]): ReadyItem[] =>
  chats.flatMap(state => waitingOf(state).map(row => ({ key: row.key, at: atOf(state, row), state, row })))

/** Their work to take in: its card is under Finished, whether it waits for the user yet or not. */
export const mergeItems = (chats: ConvState[]) => itemsOf(chats).filter(item => item.row.what === 'merge')

/** What stops the user, oldest first: the cards of these chats that can be answered now (`waitingOf`). */
export const readyItems = (chats: ConvState[]): ReadyItem[] =>
  itemsOf(chats)
    .filter(item => item.row.current)
    // (Those with no time last, in the order they came.)
    .sort((a, b) => (!a.at || !b.at ? Number(!a.at) - Number(!b.at) : a.at.localeCompare(b.at)))

/** What a card asks, in a word or two, by what it is of. */
const CARD_WORD: Record<Waiting['what'], string> = {
  question: 'Question',
  change: 'File change',
  secret: 'Secret',
  plan: 'Plan',
  merge: 'Take in',
}

export const kindWord = ({ row }: ReadyItem) => (row.kind === 'ready' ? 'Ready to take in' : CARD_WORD[row.what])

/** Whether a chat of this project is shown under `scope` (`scopeOf`): null is every project; a plain chat is in none. */
export const inScope = (projectId: string | null, scope: string | null): boolean =>
  scope === null || projectId === scope

/** The element of what waits, by its key: its card, or its work's row under Finished. */
export const readyId = (key: string) => `ready-${key}`
export const WORK_HEAD = 'work-head'
export const DECIDED = 'work-decided'

/** Open the Work page's Agents' work from anywhere, at an element of it: App hears it. */
export const OPEN_WORK = 'koloni:open-work'
export const openWork = (at = WORK_HEAD) => window.dispatchEvent(new CustomEvent<string>(OPEN_WORK, { detail: at }))
