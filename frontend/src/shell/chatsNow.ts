import { type KeyboardEvent, useLayoutEffect, useRef, useState } from 'react'
import { WAITS } from '../agents/agentStatus'
import type { Board, ListedConversation } from '../api/types'
import { count } from '../board/columns'
import type { Stands } from '../ready/cells'
import type { ChatSaid, ChatStands } from './chatStands'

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

/** Whether a chat is one of now: it waits for you, is at work, got stuck today or unseen, or was done unseen. */
function isNow(c: ListedConversation, stands: ChatStands | undefined, on: BoardConversation | undefined, now: Date) {
  if (stands === 'yours' || stands === 'running') return true
  if (c.archived_at || !on || (stands !== 'stuck' && stands !== 'done')) return false
  const ended = on.turn?.ended_at
  return on.unseen || (stands === 'stuck' && !!ended && dayOf(Date.parse(ended), now) === 'Today')
}

/** The chats of now, in the comb's order; within one state the answer that began or ended last first - not the last
 *  change, which would have the cells change places while agents work. */
export function chatsOfNow(chats: ListedConversation[], said: SaidOf, on: OnBoard, now = new Date()) {
  const stands = (c: ListedConversation) => said.get(c.id)?.[0]
  const rank = (c: ListedConversation) => ORDER.indexOf(stands(c) as InComb)
  const since = (c: ListedConversation) => {
    const turn = on.get(c.id)?.turn
    return Date.parse(turn?.ended_at ?? turn?.started_at ?? c.created_at)
  }
  return chats
    .filter(c => isNow(c, stands(c), on.get(c.id), now))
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
  say('stuck', 'is stuck', 'are stuck')
  say('done', 'finished while you were away', 'finished while you were away')
  return parts.join(' ') || 'All quiet. Nothing is at work, and nothing waits for you.'
}

const PAD = 14
const MOST_ROWS = 4
/** The cells' radii: the second where two of the first do not fit side by side (a phone). */
const RADII = [75, 60]

export interface CombPlaces {
  /** How many of the chats have a cell: all, or as many as leave room for "N more"; "New chat" always has one. */
  drawn: number
  r: number
  /** Cells side by side, and rows. They fill column by column, so that what needs you most is at the left. */
  per: number
  rows: number
  height: number
  /** The middle of a cell. */
  at: (row: number, column: number) => { x: number; y: number }
}

/** A cell for each of `chats` and one for "New chat", in `width`. */
export function combPlaces(chats: number, width: number): CombPlaces {
  const fits = (r: number) => Math.max(1, Math.floor(width / (r * Math.sqrt(3)) - 0.5))
  const r = RADII.find(one => fits(one) > 1) ?? RADII[RADII.length - 1]
  const per = fits(r)
  const rows = Math.min(MOST_ROWS, Math.ceil((chats + 1) / per))
  const wide = r * Math.sqrt(3)
  const left = (width - (per + 0.5) * wide) / 2
  return {
    drawn: chats < per * rows ? chats : per * rows - 2,
    r,
    per,
    rows,
    height: 2 * PAD + 2 * r + 1.5 * r * (rows - 1),
    at: (row, column) => ({
      x: left + (column + (row % 2 === 0 ? 0.5 : 1)) * wide,
      y: PAD + r + row * r * 1.5,
    }),
  }
}

/** Its last activity: its own last change, or its last turn's end where that is later. */
export function lastAt(c: ListedConversation, on: OnBoard): number {
  const ended = on.get(c.id)?.turn?.ended_at
  return Math.max(Date.parse(c.updated_at), ended ? Date.parse(ended) : 0)
}

/**
 * Where each chat stands on the page, in one place only: in the comb, `width` wide - `now` past `comb.drawn` has no
 * cell -, else in the list, where `hit` lets it: under Archived, or not.
 */
export function placesOf(
  chats: ListedConversation[],
  said: SaidOf,
  on: OnBoard,
  width: number,
  hit: (c: ListedConversation) => boolean = () => true,
  by: 'date' | 'name' = 'date',
) {
  const stands = (c: ListedConversation) => said.get(c.id)?.[0]
  const now = chatsOfNow(chats, said, on)
  const comb = combPlaces(now.length, width)
  const cells = now.slice(0, comb.drawn)
  const inComb = new Set(cells.map(c => c.id))
  const listed = chats
    .filter(c => !inComb.has(c.id) && hit(c))
    .sort((a, b) => (by === 'name' ? a.title.localeCompare(b.title) : lastAt(b, on) - lastAt(a, on)))
    // (One that waits for you and has no cell: first in its group.)
    .sort((a, b) => Number(stands(b) === 'yours') - Number(stands(a) === 'yours'))
  return {
    now,
    comb,
    cells,
    kept: listed.filter(c => !isAway(c, stands(c))),
    archived: listed.filter(c => isAway(c, stands(c))),
  }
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

/** The arrows walk the rows of the list, from one group to the next. */
export function walkRows(event: KeyboardEvent<HTMLElement>) {
  const step = event.key === 'ArrowDown' ? 1 : event.key === 'ArrowUp' ? -1 : 0
  const row = (event.target as HTMLElement).closest('.conv-row')
  if (!step || !row) return
  event.preventDefault()
  const rows = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('.conv-row'))
  rows[rows.indexOf(row as HTMLElement) + step]?.focus()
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
