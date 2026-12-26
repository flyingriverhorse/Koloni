import { expect, test } from 'vitest'
import type { BacklogTask, Story } from '../api/types'
import { beside, cardsOf, closable, inFilter, isDone, type Filter } from './tree'

const task = (over: Partial<BacklogTask>): BacklogTask => ({
  id: over.title ?? 't',
  title: 't',
  detail: null,
  criteria: null,
  priority: 'normal',
  status: 'todo',
  position: 0,
  conversation_id: null,
  created_by: 'user',
  pending: null,
  assessment: null,
  not_in: false,
  after: [],
  waiting: false,
  kind: 'task',
  created_at: '2026-11-24T10:00:00Z',
  ...over,
})

const story = (over: Partial<Story>): Story => ({
  id: over.title ?? 's',
  goal_id: null,
  title: 's',
  position: 0,
  state: 'todo',
  notes: [],
  created_by: 'user',
  closed_at: null,
  ...over,
})

const NONE = new Set<string>()
/** The cards as they are shown: each by its title, with its tasks'. */
const shown = (tasks: BacklogTask[], stories: Story[], filter: Filter, kept = NONE) =>
  cardsOf(tasks, stories, filter, kept).map(card => [
    card.story?.title ?? 'Without a story',
    card.shown.map(one => one.title),
  ])

const stories = [
  story({ title: 'Şifre sıfırlama', goal_id: 'g', position: 1, state: 'running' }),
  story({ title: 'Login düzelt', goal_id: 'g', position: 0, state: 'done' }),
]
const tasks = [
  task({ title: 'Footer’daki yıl yanlış', kind: 'bug', position: 5 }),
  task({ title: 'E-posta gönderimi', story_id: 'Şifre sıfırlama', status: 'doing', position: 4 }),
  task({ title: 'Test ekle', story_id: 'Login düzelt', status: 'done', position: 2 }),
  task({ title: 'Mobilde buton kayık', story_id: 'Login düzelt', kind: 'bug', status: 'done', position: 3 }),
  task({ title: 'Hatayı bul', story_id: 'Login düzelt', priority: 'high', status: 'done', position: 9 }),
  task({ title: 'An agent’s idea', status: 'proposed', position: 6 }),
]

test('the open stories in their order, the tasks of no story, then the closed stories; proposals in none', () => {
  expect(shown(tasks, stories, 'all')).toEqual([
    ['Şifre sıfırlama', ['E-posta gönderimi']],
    ['Without a story', ['Footer’daki yıl yanlış']],
    ['Login düzelt', ['Hatayı bul', 'Test ekle', 'Mobilde buton kayık']],
  ])
  // A list of no story at all is one card.
  expect(shown([task({ title: 'b' })], [], 'all')).toEqual([['Without a story', ['b']]])
})

test('Open and Done: a closed story is under Done and All; an open one stands under Open with no task shown too', () => {
  expect(shown(tasks, stories, 'open')).toEqual([
    ['Şifre sıfırlama', ['E-posta gönderimi']],
    ['Without a story', ['Footer’daki yıl yanlış']],
  ])
  expect(shown(tasks, stories, 'done')).toEqual([['Login düzelt', ['Hatayı bul', 'Test ekle', 'Mobilde buton kayık']]])
  const all = [task({ title: 'w', story_id: 'All done', status: 'done' })]
  const waiting = [story({ title: 'All done', state: 'done?' }), story({ title: 'Empty', position: 1 })]
  expect(shown(all, waiting, 'open')).toEqual([
    ['All done', []],
    ['Empty', []],
  ])
  // A task open in a closed story is never out of sight.
  const left = [task({ title: 'left', story_id: 'Shut' })]
  expect(shown(left, [story({ title: 'Shut', state: 'done' })], 'open')).toEqual([['Shut', ['left']]])
})

test('an agent’s done is not done till the user says so: it is under Open; one whose state was set just now stays', () => {
  const po = { chat: null, why: null, lead: null, lead_why: null, seen: false, injection: [], added_by: null }
  const said = task({ title: 'said', status: 'done', po: { ...po, done: { by: 'Coder', evidence: 'tests pass' } } })
  expect(isDone(said)).toBe(false)
  expect(inFilter(said, 'open')).toBe(true)
  expect(inFilter(said, 'done')).toBe(false)
  const yours = task({ title: 'yours', status: 'done' })
  expect(shown([yours], [], 'open')).toEqual([])
  expect(shown([yours], [], 'open', new Set(['yours']))).toEqual([['Without a story', ['yours']]])
})

test('a story of the agent with only proposed tasks is not shown', () => {
  const theirs = story({ title: 'Agent’s', created_by: 'agent' })
  const proposed = task({ title: 'idea', story_id: 'Agent’s', status: 'proposed' })
  expect(shown([proposed], [theirs], 'all')).toEqual([])
  // Once one of its tasks is added, it is.
  expect(shown([{ ...proposed, status: 'todo' }], [theirs], 'all')).toEqual([['Agent’s', ['idea']]])
})

test('a task moves past its neighbour of the same priority only; a story closes once every task of it is done', () => {
  const own = [
    task({ title: 'a', priority: 'high', story_id: 's' }),
    task({ title: 'b', story_id: 's', position: 1, status: 'done' }),
    task({ title: 'c', story_id: 's', position: 2, status: 'done' }),
  ]
  const [card] = cardsOf(own, [story({ title: 's', state: 'done?' })], 'all', NONE)
  expect(beside(card, own[1], -1)).toBeUndefined()
  expect(beside(card, own[1], 1)?.title).toBe('c')
  expect(beside(undefined, own[1], 1)).toBeUndefined()
  expect(closable(card)).toBe(false)
  expect(closable({ ...card, all: own.slice(1) })).toBe(true)
  expect(closable({ ...card, all: [] })).toBe(false)
})
