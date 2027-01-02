import { expect, test } from 'vitest'
import type { Board } from '../api/types'
import type { ReadyItem } from '../ready/ready'
import { boardTurn } from '../test-fixtures'
import { chatStands, standingFor } from './chatStands'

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
  questions: 0,
  own_questions: 0,
  secrets: 0,
})
const ended = (status: 'completed' | 'failed' | 'interrupted' | 'cancelled') =>
  onBoard({ turn: boardTurn('r', status, '2026-11-26T10:00:00Z', { agents: 1, model_id: 'qwen3', tokens: 900 }) })

test('a chat stands as its cell says: at work with who and on which branch; stuck, done or stopped as its last turn ended', () => {
  expect(
    chatStands(onBoard({ agents: [agent('Lead', 'running'), agent('Coder', 'blocked', 'koloni/login')] }), []),
  ).toEqual(['running', 'Orchestrator working, Coder waiting for a file', 'branch koloni/login', 'Orchestrator, Coder'])
  expect(chatStands(ended('completed'), [])).toEqual(['done', 'Done', '1 agent · qwen3 · 900 tokens', 'Done'])
  expect(chatStands(ended('failed'), [])?.slice(0, 2)).toEqual(['stuck', 'Stuck: its last answer failed'])
  expect(chatStands(ended('interrupted'), [])?.slice(0, 2)).toEqual(['stuck', 'Stuck: its last answer was interrupted'])
  // Stopped by you: nothing is wrong, nothing goes on - the empty cell.
  expect(chatStands(ended('cancelled'), [])?.slice(0, 2)).toEqual(['queued', 'Stopped'])
  expect(chatStands(onBoard(), [])).toEqual(['queued', 'No answer yet', '', 'No answer yet'])
  // Its To-do task blocked: stuck, though its turn ended well.
  expect(chatStands(ended('completed'), [], { id: 't', status: 'blocked', waiting: false })?.slice(0, 2)).toEqual([
    'stuck',
    'Stuck: its To-do task is blocked',
  ])
  // What waits for your word, as the Board says it before the chat is read.
  expect(chatStands(onBoard({ merges_pending: 1 }), [])).toEqual(['yours', 'Waits for your word', '', 'Waits for you'])
  // Its cards read, and none waits in it (the Board read before your answer): it does not wait - it goes on
  // as its turn says, at work while its agents are, or as its turn ended.
  const answered = { ...ended('completed'), merges_pending: 1 }
  expect(chatStands(answered, [], null, true)?.slice(0, 2)).toEqual(['done', 'Done'])
  // ...its line not saying "waits for you" of an agent the Board still has asking.
  expect(chatStands({ ...answered, agents: [agent('Lead', 'waiting_approval')] }, [], null, true)?.slice(0, 2)).toEqual(
    ['running', 'At work'],
  )
  const asksAndWorks = [agent('Lead', 'waiting_approval'), agent('Spawned', 'proposed'), agent('Coder', 'running')]
  expect(chatStands({ ...answered, agents: asksAndWorks }, [], null, true)?.[1]).toBe('Coder working')
  expect(chatStands(onBoard({ merges_pending: 1 }), [], null, true)).toEqual([
    'queued',
    'No answer yet',
    '',
    'No answer yet',
  ])
  // The filter under the comb goes by the same: the Board's standing, what waits left out of a chat that was read.
  expect(standingFor(answered, false)).toBe('waits')
  expect(standingFor(answered, true)).toBe('completed')
  expect(standingFor(undefined, true)).toBeNull()
  // No row on the Board yet: nothing is said.
  expect(chatStands(undefined, [])).toBeNull()
})

test('a question in a message and work at its plan’s limit are said though no card is', () => {
  const asked = { message_id: 'toldq1', words: 'Formal letters?' }
  const works = onBoard({ agents: [agent('Lead', 'running')], asked })
  // (Its cards read or not: Work lists none of it.)
  for (const read of [true, false])
    expect(chatStands(works, [], null, read)).toEqual([
      'yours',
      'Orchestrator asks you',
      '“Formal letters?”',
      'Orchestrator asks you',
    ])
  const at = new Date()
  at.setHours(11, 4)
  const goesOn = chatStands({ ...ended('failed'), at_limit: { plan: 'Claude Code', at: at.toISOString() } }, [])
  expect(goesOn?.[0]).toBe('queued') // (not yours to answer)
  expect(goesOn?.[1]).toMatch(/^Goes on at 11.04/)
  expect(goesOn?.[2]).toBe('Claude Code’s limit is reached')
  const stands = { ...ended('failed'), at_limit: { plan: 'Claude Code', at: null } }
  expect(chatStands(stands, [], null, true)?.slice(0, 3)).toEqual([
    'yours',
    'Waits for you to go on',
    'Claude Code’s limit is reached',
  ])
})

test('a cell has room for a few words: how its answer ended, what waits, who is at work', () => {
  const word = (...args: Parameters<typeof chatStands>) => chatStands(...args)?.[3]
  expect(word(ended('failed'), [])).toBe('Last answer failed')
  expect(word(ended('interrupted'), [])).toBe('Last answer interrupted')
  expect(word(ended('completed'), [], { id: 't', status: 'blocked', waiting: false })).toBe('To-do task blocked')
  expect(word({ ...ended('completed'), unseen: true }, [])).toBe('Done, not seen')
  // What waits, by its cards; an agent's work to take in is finished work, whatever the Work page calls it.
  const waits = (what: string, kind: string) => ({ row: { what, kind } }) as unknown as ReadyItem
  expect(word(onBoard(), [waits('question', 'question')])).toBe('Question')
  expect(word(onBoard(), [waits('merge', 'ready'), waits('merge', 'decision')])).toBe('Finished work')
  expect(word(onBoard(), [waits('question', 'question'), waits('merge', 'ready')])).toBe('Question, Finished work')
  // At work with no agent to name yet.
  expect(word(onBoard({ turn: boardTurn('r', 'queued', null) }), [])).toBe('At work')
})

test('a chat whose last turn ended where you have not looked since says so after how it ended (herdr’s "done, not seen")', () => {
  const unseen = (status: 'completed' | 'failed' | 'cancelled') => ({ ...ended(status), unseen: true })
  expect(chatStands(unseen('completed'), [])?.slice(0, 2)).toEqual(['done', 'Done · not seen'])
  expect(chatStands(unseen('failed'), [])?.slice(0, 2)).toEqual(['stuck', 'Stuck: its last answer failed · not seen'])
  expect(chatStands(unseen('cancelled'), [])?.slice(0, 2)).toEqual(['queued', 'Stopped · not seen'])
})
