import { expect, test } from 'vitest'
import type { Board } from '../api/types'
import { boardTurn } from '../test-fixtures'
import { chatStands, nowSaid, standingFor } from './chatStands'

type BoardConversation = Board['conversations'][number]
type BoardAgent = BoardConversation['agents'][number]
const onBoard = (over: Partial<BoardConversation> = {}): BoardConversation => ({
  conversation_id: 'c',
  title: 'c',
  agents: [],
  merges_pending: 0,
  unseen: false,
  turn: null,
  ...over,
})
const agent = (name: string, status: BoardAgent['status'], branch?: string): BoardAgent => ({
  id: name,
  name,
  role: name,
  status,
  provider_name: null,
  model_id: null,
  holds: [],
  copy: branch ? { state: 'own', branch } : null,
  waiting_for: null,
  sign: null,
  last_event_at: null,
  in_tool: false,
  changes_to_approve: 0,
  questions: 0,
  own_questions: 0,
})
const ended = (status: 'completed' | 'failed' | 'interrupted' | 'cancelled') =>
  onBoard({ turn: boardTurn('r', status, '2026-11-26T10:00:00Z', { agents: 1, model_id: 'qwen3', tokens: 900 }) })

test('a chat stands as its cell says: at work with who and on which branch; stuck, done or stopped as its last turn ended', () => {
  expect(
    chatStands(onBoard({ agents: [agent('Lead', 'running'), agent('Coder', 'blocked', 'koloni/login')] }), []),
  ).toEqual(['running', 'Orchestrator working, Coder waiting for a file', 'branch koloni/login'])
  expect(chatStands(ended('completed'), [])).toEqual(['done', 'Done', '1 agent · qwen3 · 900 tokens'])
  expect(chatStands(ended('failed'), [])?.slice(0, 2)).toEqual(['stuck', 'Stuck: its last answer failed'])
  expect(chatStands(ended('interrupted'), [])?.slice(0, 2)).toEqual(['stuck', 'Stuck: its last answer was interrupted'])
  // Stopped by you: nothing is wrong, nothing goes on - the empty cell.
  expect(chatStands(ended('cancelled'), [])?.slice(0, 2)).toEqual(['queued', 'Stopped'])
  expect(chatStands(onBoard(), [])).toEqual(['queued', 'No answer yet', ''])
  // Its To-do task blocked: stuck, though its turn ended well.
  expect(chatStands(ended('completed'), [], { id: 't', status: 'blocked', waiting: false })?.slice(0, 2)).toEqual([
    'stuck',
    'Stuck: its To-do task is blocked',
  ])
  // What waits for your word, as the Board says it before the chat is read.
  expect(chatStands(onBoard({ merges_pending: 1 }), [])).toEqual(['yours', 'Waits for your word', ''])
  // Read by Ready for you, which lists nothing of it (the Board read before your answer): it does not wait - it goes on
  // as its turn says, at work while its agents are, or as its turn ended.
  const answered = { ...ended('completed'), merges_pending: 1 }
  expect(chatStands(answered, [], null, true)?.slice(0, 2)).toEqual(['done', 'Done'])
  // ...its line not saying "waits for you" of an agent the Board still has asking.
  expect(chatStands({ ...answered, agents: [agent('Lead', 'waiting_approval')] }, [], null, true)?.slice(0, 2)).toEqual(
    ['running', 'At work'],
  )
  const asksAndWorks = [agent('Lead', 'waiting_approval'), agent('Spawned', 'proposed'), agent('Coder', 'running')]
  expect(chatStands({ ...answered, agents: asksAndWorks }, [], null, true)?.[1]).toBe('Coder working')
  expect(chatStands(onBoard({ merges_pending: 1 }), [], null, true)).toEqual(['queued', 'No answer yet', ''])
  // The Show filter goes by the same: the Board's standing, what waits left out of a chat that was read.
  expect(standingFor(answered, false)).toBe('waits')
  expect(standingFor(answered, true)).toBe('completed')
  expect(standingFor(undefined, true)).toBeNull()
  // No row on the Board yet: nothing is said.
  expect(chatStands(undefined, [])).toBeNull()
})

test('Now’s sentence: at work, what waits for your word, and today’s; before the Board is read only what waits', () => {
  expect(nowSaid(2, 2, 1, 0, true)).toBe('2 chats at work; 2 things wait for your word. Today 1 stuck.')
  expect(nowSaid(0, 1, 0, 3, true)).toBe('Nothing at work; 1 thing waits for your word. Today 3 done.')
  expect(nowSaid(0, 0, 0, 0, true)).toBe('Nothing at work; nothing waits for your word.')
  expect(nowSaid(0, 3, 0, 0, false)).toBe('How the chats stand is not read yet; 3 things wait for your word.')
})

test('a chat whose last turn ended where you have not looked since says so after how it ended (herdr’s "done, not seen")', () => {
  const unseen = (status: 'completed' | 'failed' | 'cancelled') => ({ ...ended(status), unseen: true })
  expect(chatStands(unseen('completed'), [])?.slice(0, 2)).toEqual(['done', 'Done · not seen'])
  expect(chatStands(unseen('failed'), [])?.slice(0, 2)).toEqual(['stuck', 'Stuck: its last answer failed · not seen'])
  expect(chatStands(unseen('cancelled'), [])?.slice(0, 2)).toEqual(['queued', 'Stopped · not seen'])
  expect(nowSaid(1, 0, 0, 0, true, 2)).toBe(
    '1 chat at work; nothing waits for your word. 2 chats ended where you have not looked since.',
  )
})
