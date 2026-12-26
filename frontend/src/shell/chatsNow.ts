import { type KeyboardEvent, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { WAITS } from '../agents/agentStatus'
import type { Board, ListedConversation } from '../api/types'
import { count } from '../board/columns'
import type { Stands } from '../ready/cells'
import type { ChatSaid, ChatStands } from './chatStands'
import { type CombPlaces, combPlaces } from './combPlaces'

type BoardConversation = Board['conversations'][number]
export type OnBoard = Map<string, BoardConversation>
export type SaidOf = Map<string, ChatSaid | null>

/** Today, the six days before it, or earlier: by this machine's clock. */
export function dayOf(at: number, now = new Date()): 'Today' | 'Last 7 days' | 'Older' {
  const daysAgo = (days: number) => new Date(now.getFullYear(), now.getMonth(), now.getDate() - days).getTime()
  return at >= daysAgo(0) ? 'Today' : at >= daysAgo(6) ? 'Last 7 days' : 'Older'
}

/** Whether it stands under Archived: not one that waits for you or is at work, which stays in sight (and says so). */
export const isAway = (c: ListedConversation, stands?: ChatStands) =>
  !!c.archived_at && stands !== 'yours' && stands !== 'running'

/** What needs you most first. */
const ORDER = ['yours', 'running', 'stuck', 'done'] as const
export type InComb = (typeof ORDER)[number]

/** Whether a chat is one of now: it waits for you, is at work, or got stuck or done where you have not looked since. */
function isNow(c: ListedConversation, stands: ChatStands | undefined, on: BoardConversation | undefined) {
  if (stands === 'yours' || stands === 'running') return true
  return !c.archived_at && !!on?.unseen && (stands === 'stuck' || stands === 'done')
}

/** The chats of now, in the comb's order; within one state the answer that began or ended last first - not the last
 *  change, which would have the cells change places while agents work. */
export function chatsOfNow(chats: ListedConversation[], said: SaidOf, on: OnBoard) {
  const stands = (c: ListedConversation) => said.get(c.id)?.[0]
  const rank = (c: ListedConversation) => ORDER.indexOf(stands(c) as InComb)
  const since = (c: ListedConversation) => {
    const turn = on.get(c.id)?.turn
    return Date.parse(turn?.ended_at ?? turn?.started_at ?? c.created_at)
  }
  return chats
    .filter(c => isNow(c, stands(c), on.get(c.id)))
    .sort((a, b) => rank(a) - rank(b) || since(b) - since(a) || a.id.localeCompare(b.id))
}

/** The sentence over the comb: how many of now's chats stand how. Before the Board is read, only what is known to wait. */
export function nowSaid(now: ListedConversation[], said: SaidOf, read: boolean): string {
  const parts: string[] = read ? [] : ['How the chats stand is not read yet.']
  let counted = false
  const say = (stands: InComb, one: string, many: string) => {
    const n = now.filter(c => said.get(c.id)?.[0] === stands).length
    if (n > 0) parts.push(`${counted ? n : count(n, 'chat')} ${n === 1 ? one : many}.`)
    counted ||= n > 0
  }
  say('yours', 'waits for you', 'wait for you')
  say('running', 'is at work', 'are at work')
  say('stuck', 'got stuck while you were away', 'got stuck while you were away')
  say('done', 'finished while you were away', 'finished while you were away')
  return parts.join(' ') || 'All quiet. Nothing is at work, and nothing waits for you.'
}

/** Its last activity: its own last change, or its last turn's end where that is later. */
export function lastAt(c: ListedConversation, on: OnBoard): number {
  const ended = on.get(c.id)?.turn?.ended_at
  return Math.max(Date.parse(c.updated_at), ended ? Date.parse(ended) : 0)
}

/** The comb as it stood when the pointer or the keyboard's focus came into it. */
export interface Held {
  ids: string[]
  comb: CombPlaces
  /** How tall its heading was: more words in it would push the cells down. */
  head: number
}

interface PlacesAsked {
  hit?: (c: ListedConversation) => boolean
  by?: 'date' | 'name'
  held?: Held | null
  selecting?: boolean
}

/**
 * Where each chat stands on the page, in one place only: in the comb, `width` wide - `more` of now's chats have no
 * cell -, else in the list, where `hit` lets it: those that wait for you first, then the others, those archived last.
 * `held`: the comb keeps its cells and their places - a chat that left it since, too; one that is gone altogether is
 * undefined. `selecting`: the comb's chats have a row as well, to be ticked.
 */
export function placesOf(
  chats: ListedConversation[],
  said: SaidOf,
  on: OnBoard,
  width: number,
  { hit = () => true, by = 'date', held = null, selecting = false }: PlacesAsked = {},
) {
  const stands = (c: ListedConversation) => said.get(c.id)?.[0]
  const now = chatsOfNow(chats, said, on)
  const comb = held?.comb ?? combPlaces(now.length, width)
  const cells = held ? held.ids.map(id => chats.find(c => c.id === id)) : now.slice(0, comb.drawn)
  const inComb = new Set(cells.map(c => c?.id))
  const listed = chats
    .filter(c => (selecting || !inComb.has(c.id)) && hit(c))
    .sort((a, b) => (by === 'name' ? a.title.localeCompare(b.title) : lastAt(b, on) - lastAt(a, on)))
  const others = listed.filter(c => stands(c) !== 'yours')
  return {
    now,
    comb,
    cells,
    more: now.filter(c => !inComb.has(c.id)),
    waits: listed.filter(c => stands(c) === 'yours'),
    kept: others.filter(c => !isAway(c, stands(c))),
    archived: others.filter(c => isAway(c, stands(c))),
  }
}

/**
 * The comb stands still while the mouse or the keyboard's focus is in it: no cell goes from under a click. Let go as
 * both leave it, and as the window is left or changes its size: `hold` is told of the next move in it.
 */
export function useHeld() {
  const [held, setHeld] = useState<Held | null>(null)
  const inside = useRef({ pointer: false, focus: false })
  useEffect(() => {
    const letGo = () => {
      inside.current = { pointer: false, focus: false }
      setHeld(null)
    }
    window.addEventListener('blur', letGo)
    window.addEventListener('resize', letGo)
    return () => {
      window.removeEventListener('blur', letGo)
      window.removeEventListener('resize', letGo)
    }
  }, [])
  /** The pointer or the focus came into the comb, which stands as `as`, or (null) left it. */
  function hold(what: 'pointer' | 'focus', as: Held | null) {
    inside.current[what] = !!as
    const still = inside.current.pointer || inside.current.focus
    setHeld(was => (still ? (was ?? as) : null))
  }
  return { held, hold }
}

type TaskStatus = NonNullable<ListedConversation['backlog_task']>['status']

/** A To-do list task’s state in a few words (K-backlog-sohbet), and as a cell says it. */
const TASK_WORD: Record<TaskStatus, [word: string, stands: Stands]> = {
  proposed: ['proposed', 'proposed'],
  todo: ['to do', 'queued'],
  doing: ['working', 'running'],
  review: ['done?', 'yours'],
  done: ['done', 'done'],
  blocked: ['stuck', 'stuck'],
}

type Mark = [words: string, tone: string]

/** Where its task stands on the To-do list - unless the chat's own line already says the same ("to do" says more than
 *  an idle chat's line). */
function taskMark(task: ListedConversation['backlog_task'], stands?: ChatStands): Mark | null {
  if (!task) return null
  const [word, its] = task.waiting ? ([WAITS, 'yours'] as const) : TASK_WORD[task.status]
  if (its === stands && its !== 'queued') return null
  // (In the cells' colours: your word honey, stuck red-orange.)
  return [word, task.waiting ? 'tag-accent' : task.status === 'blocked' ? 'tag-warn' : '']
}

/** What else is to know of a chat: its To-do task's state, its kept changes, its reports, archived, Full access. */
export function marksOf(c: ListedConversation, stands?: ChatStands): Mark[] {
  const marks: (Mark | null)[] = [
    taskMark(c.backlog_task, stands),
    // As its turn says in the turn list: over, and its changes still yours to take in or discard.
    c.kept ? ['changes kept', 'turn-row-waits'] : null,
    c.reports > 0 ? [c.reports === 1 ? '1 report waits' : `${c.reports} reports wait`, 'turn-row-waits'] : null,
    c.archived_at ? ['archived', ''] : null,
    // (0.2.1: no judge, no card in it - the composer's mark, here too)
    c.permission_mode === 'full_access' ? ['Full access', 'level-full-access'] : null,
  ]
  return marks.filter(mark => mark !== null)
}

/** Which way an arrow goes along the rows, and what the row it goes to has in common with this one. */
const WALKS = new Map<string, [step: 1 | -1, same: 'left' | 'top']>([
  ['ArrowDown', [1, 'left']],
  ['ArrowUp', [-1, 'left']],
  ['ArrowRight', [1, 'top']],
  ['ArrowLeft', [-1, 'top']],
])

/** The arrows walk the rows of the list, from one group to the next; where two stand side by side, each keeps its column. */
export function walkRows(event: KeyboardEvent<HTMLElement>) {
  const row = (event.target as HTMLElement).closest('.conv-row')
  const walk = WALKS.get(event.key)
  if (!walk || !row) return
  event.preventDefault()
  const [step, same] = walk
  const rows = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('.conv-row'))
  const at = rows.indexOf(row as HTMLElement)
  const ahead = step > 0 ? rows.slice(at + 1) : rows.slice(0, at).reverse()
  const stands = (one: Element) => one.getBoundingClientRect()[same]
  const to = ahead.find(one => stands(one) === stands(row)) ?? (same === 'left' ? ahead[0] : undefined)
  to?.focus()
}

/** How wide an element is, as the window changes. */
export function useWidth(first: number) {
  const box = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(first)
  useLayoutEffect(() => {
    const element = box.current
    if (!element) return
    const read = () => element.clientWidth && setWidth(element.clientWidth)
    read()
    if (typeof ResizeObserver === 'undefined') return
    const watch = new ResizeObserver(read)
    watch.observe(element)
    return () => watch.disconnect()
  }, [])
  return { box, width }
}
