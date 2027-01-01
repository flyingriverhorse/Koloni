import { expect, test } from 'vitest'
import type { Board, ListedConversation } from '../api/types'
import { boardTurn, convState } from '../test-fixtures'
import type { ChatStands } from './chatStands'
import { type OnBoard, type SaidOf, chatsOfNow, dayOf, nowSaid, placesOf } from './chatsNow'

type BoardConversation = Board['conversations'][number]
type Status = NonNullable<BoardConversation['turn']>['status']
const NOW = new Date(2026, 11, 26, 15, 0)
const hoursAgo = (hours: number) => new Date(NOW.getTime() - hours * 3_600_000).toISOString()

interface Made {
  c: ListedConversation
  stands: ChatStands | null
  row?: BoardConversation
}
/** A chat that stands so, its last answer over `hours` ago. */
function made(
  id: string,
  stands: ChatStands | null,
  hours: number,
  { unseen = false, away = false, status = 'completed' as Status } = {},
): Made {
  const c = {
    ...convState().conversation,
    id,
    title: id,
    created_at: hoursAgo(hours),
    updated_at: hoursAgo(hours),
    archived_at: away ? hoursAgo(0) : null,
    kept: false,
    reports: 0,
    backlog_task: null,
    answered: true,
  } as ListedConversation
  if (!stands) return { c, stands }
  const over = stands === 'running' ? null : hoursAgo(hours)
  const turn = { ...boardTurn(`r-${id}`, status, over), started_at: hoursAgo(hours) }
  return {
    c,
    stands,
    row: { conversation_id: id, title: id, agents: [], merges_pending: 0, unseen, turn },
  }
}
const page = (all: Made[]) => ({
  chats: all.map(one => one.c),
  said: new Map(all.map(one => [one.c.id, one.stands && [one.stands, '', '', '']])) as SaidOf,
  on: new Map(all.flatMap(one => (one.row ? [[one.c.id, one.row] as const] : []))) as OnBoard,
})
const ids = (chats: ListedConversation[]) => chats.map(c => c.id)

test('a day is today from local midnight, this week for the six days before it, and older before that', () => {
  const now = new Date(2026, 9, 21, 10, 0)
  expect(dayOf(new Date(2026, 9, 21, 0, 0).getTime(), now)).toBe('Today')
  expect(dayOf(new Date(2026, 9, 20, 23, 59).getTime(), now)).toBe('Last 7 days')
  expect(dayOf(new Date(2026, 9, 15, 0, 0).getTime(), now)).toBe('Last 7 days')
  expect(dayOf(new Date(2026, 9, 14, 23, 59).getTime(), now)).toBe('Older')
})

test('the comb has what matters now, what waits for you first: at work, stuck unseen, done unseen - the newest first in each', () => {
  const { chats, said, on } = page([
    made('done unseen', 'done', 3, { unseen: true }),
    made('done seen', 'done', 1),
    made('stuck today, seen', 'stuck', 2),
    made('stuck long ago, unseen', 'stuck', 60, { unseen: true }),
    made('stuck today, unseen', 'stuck', 3, { unseen: true }),
    made('works, begun first', 'running', 5),
    made('works, begun last', 'running', 1),
    made('stopped, unseen', 'queued', 1, { unseen: true }),
    made('waits', 'yours', 90),
    made('not read', null, 1),
  ])
  expect(ids(chatsOfNow(chats, said, on))).toEqual([
    'waits',
    'works, begun last',
    'works, begun first',
    'stuck today, unseen',
    'stuck long ago, unseen',
    'done unseen',
  ])
})

test('an archived chat is in the comb only while it waits for you or is at work', () => {
  const away = { away: true, unseen: true }
  const all = page([
    made('waits', 'yours', 1, away),
    made('works', 'running', 1, away),
    made('stuck', 'stuck', 1, away),
    made('done', 'done', 1, away),
  ])
  expect(ids(chatsOfNow(all.chats, all.said, all.on))).toEqual(['waits', 'works'])
  expect(ids(placesOf(all.chats, all.said, all.on, 1200).archived)).toEqual(['stuck', 'done'])
})

test('a chat that works on keeps its cell when its last change is a newer one', () => {
  const all = [made('a', 'running', 2), made('b', 'running', 1)]
  const order = () => {
    const { chats, said, on } = page(all)
    return ids(chatsOfNow(chats, said, on))
  }
  expect(order()).toEqual(['b', 'a'])
  all[0].c.updated_at = hoursAgo(0)
  expect(order()).toEqual(['b', 'a'])
})

const KINDS = [
  (id: string) => made(id, 'yours', 1),
  (id: string) => made(id, 'running', 1),
  (id: string) => made(id, 'stuck', 1, { unseen: true }),
  (id: string) => made(id, 'stuck', 1),
  (id: string) => made(id, 'done', 1, { unseen: true }),
  (id: string) => made(id, 'done', 40),
  (id: string) => made(id, 'queued', 40),
  (id: string) => made(id, null, 40),
  (id: string) => made(id, 'done', 40, { away: true }),
  (id: string) => made(id, 'yours', 40, { away: true }),
]
for (const many of [0, 1, 2, 12, 300])
  for (const width of [120, 260, 700, 1240, 1900])
    test(`${many} chats, ${width} px: each stands in one place only - in the comb, or in the list`, () => {
      const { chats, said, on } = page(Array.from({ length: many }, (_, at) => KINDS[at % KINDS.length](`c${at}`)))
      const { cells: drawn, more: left, comb, waits, kept, archived } = placesOf(chats, said, on, width)
      const cells = drawn as ListedConversation[]
      expect(ids([...cells, ...waits, ...kept, ...archived]).sort()).toEqual(ids(chats).sort())
      // Its cells, "N more" where some have none, and "New chat" have places; four rows at most.
      const more = left.length > 0 ? 1 : 0
      expect(comb.more).toBe(left.length > 0)
      expect(cells.length + more + 1).toBeLessThanOrEqual(comb.per * comb.rows)
      expect(comb.rows).toBeLessThanOrEqual(4)
      // A filter takes from the list what does not match - it moves nothing between the two.
      const only = placesOf(chats, said, on, width, { hit: c => said.get(c.id)?.[0] === 'yours' })
      expect(only.cells).toEqual(cells)
      expect(only.waits).toEqual(waits)
      expect([...only.kept, ...only.archived]).toEqual([])
    })

test('two answers of one moment keep their order, and the last activity is an answer’s end where that is the later', () => {
  const order = (all: Made[]) => {
    const { chats, said, on } = page(all)
    return ids(chatsOfNow(chats, said, on))
  }
  const [a, b] = [made('a', 'done', 1, { unseen: true }), made('b', 'done', 1, { unseen: true })]
  expect(order([a, b])).toEqual(order([b, a]))
  const answered = made('answered', 'done', 1)
  answered.c.updated_at = hoursAgo(9)
  const changed = made('changed', 'done', 5)
  const { chats, said, on } = page([changed, answered])
  expect(ids(placesOf(chats, said, on, 1200).kept)).toEqual(['answered', 'changed'])
})

test('held, the comb keeps its cells and places whatever becomes of its chats; what is new is in the list until it is let go', () => {
  const before = page([
    made('a', 'running', 1),
    made('b', 'done', 1, { unseen: true }),
    made('c', 'done', 2, { unseen: true }),
  ])
  const first = placesOf(before.chats, before.said, before.on, 1200)
  const held = { ids: ids(first.cells as ListedConversation[]), comb: first.comb, head: 40 }
  // a is over and seen, b waits, c is gone, and d waits: a chat made since.
  const after = page([made('a', 'done', 0), made('b', 'yours', 1), made('d', 'yours', 0)])
  const still = placesOf(after.chats, after.said, after.on, 1200, { held })
  expect(still.cells.map(c => c?.id)).toEqual(['a', 'b', undefined])
  expect(still.comb).toBe(first.comb)
  expect(ids(still.waits)).toEqual(['d'])
  expect(ids(still.more)).toEqual(['d'])
  expect(still.kept).toEqual([])
  const loose = placesOf(after.chats, after.said, after.on, 1200)
  expect(loose.cells.map(c => c?.id)).toEqual(['d', 'b'])
  expect(ids(loose.kept)).toEqual(['a'])
})

test('one sentence counts the comb; not read, it does not say that all is quiet', () => {
  const say = (all: Made[], read = true) => {
    const { chats, said, on } = page(all)
    return nowSaid(chatsOfNow(chats, said, on), said, read)
  }
  const two = [made('a', 'yours', 1), made('b', 'yours', 1)]
  expect(
    say([
      ...two,
      made('c', 'running', 1),
      made('d', 'running', 1),
      made('e', 'stuck', 1, { unseen: true }),
      made('f', 'done', 1, { unseen: true }),
    ]),
  ).toBe('2 chats wait for you. 2 are at work. 1 got stuck while you were away. 1 finished while you were away.')
  expect(say([made('e', 'stuck', 1, { unseen: true })])).toBe('1 chat got stuck while you were away.')
  expect(say([made('c', 'running', 1)])).toBe('1 chat is at work.')
  expect(say([made('g', 'done', 1)])).toBe('All quiet. Nothing is at work, and nothing waits for you.')
  expect(say([made('g', null, 1)], false)).toBe('How the chats stand is not read yet.')
  expect(say(two, false)).toBe('How the chats stand is not read yet. 2 chats wait for you.')
})
