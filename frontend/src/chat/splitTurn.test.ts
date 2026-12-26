import { expect, test } from 'vitest'
import { assistantMessage, toolCall, userMessage } from '../test-fixtures'
import { callsByMessage } from './toolRuns'
import { answersOf, type Group, splitTurn } from './splitTurn'

const group = (id: string, ...pieces: [string, boolean][]): Group => ({
  message: assistantMessage(id, 'r', id),
  pieces: pieces.map(([key, folds]) => ({
    key,
    node: key,
    folds,
    calls: [toolCall(key, 'r', 'read_file', key === 'x' ? 'failed' : 'succeeded')],
  })),
})

test('splitTurn: what folds, what stays out in its order, the answer and after', () => {
  const groups = [
    group('m1', ['w1', true], ['x', true]),
    group('m2', ['spawn', false], ['w2', true]),
    group('a', ['answer', true]),
    group('k', ['line', true]),
  ]
  const split = splitTurn(groups, 'a')
  expect(split).toMatchObject({
    count: 3,
    kept: [{ message: { id: 'm2' }, pieces: [{ key: 'spawn' }] }],
    rest: [{ message: { id: 'a' } }, { message: { id: 'k' } }],
  })
  // (A group split in two keeps its message on both sides.)
  expect(split.fold?.map(one => [one.message.id, one.pieces.map(piece => piece.key)])).toEqual([
    ['m1', ['w1', 'x']],
    ['m2', ['w2']],
  ])
  expect(split.calls.map(call => call.id)).toEqual(['w1', 'x', 'w2'])
})

test('answersOf: an answer begins where its work ended - a step that only keeps a sentence is of it', () => {
  const said = (...steps: [string, string, string?][]) => {
    const messages = steps.map(([id, words]) =>
      words === 'USER' ? userMessage('r', id) : assistantMessage(id, 'r', words),
    )
    const calls = steps.flatMap(([id, , tool]) =>
      tool ? [toolCall(`c-${id}`, 'r', tool, 'succeeded', '{}', { message_id: id })] : [],
    )
    return (answersOf(messages, callsByMessage(calls)).get('r') ?? []).map(m => m.id)
  }
  const [read, end] = [
    ['m1', 'I read it.', 'read_file'],
    ['m9', 'Noted.'],
  ] as [string, string, string?][]
  expect(said(read, ['m2', 'It greets twice.', 'remember'], end)).toEqual(['m2', 'm9'])
  expect(said(read, ['m2', 'It greets twice.', 'remember'], ['m3', '', 'note_decision'], end)).toEqual(['m2', 'm9'])
  expect(said(read, end)).toEqual(['m9'])
  // Work after it: not of the answer. Nor what stood before the user's own word, or a word with no call.
  expect(said(['m2', 'Let me note that.', 'remember'], read, end)).toEqual(['m9'])
  expect(said(['m2', 'It greets twice.', 'remember'], ['u', 'USER'], end)).toEqual(['m9'])
  expect(said(['m2', 'It greets twice.'], end)).toEqual(['m9'])
  // A lead-in is not the answer: only a part longer than the last words is (it folds as it did).
  expect(said(['m2', 'Let me save it.', 'remember'], ['m3', 'It greets twice, in two files.'])).toEqual(['m3'])
  // Written again whole after the call: said once.
  expect(said(['m2', 'It greets.', 'remember'], ['m3', 'It greets. Noted.'])).toEqual(['m3'])
})

test('splitTurn: under two steps, or with no answer among the groups, nothing folds', () => {
  const groups = [group('m1', ['w1', true], ['spawn', false]), group('a', ['answer', true])]
  expect(splitTurn(groups, 'a')).toMatchObject({ fold: null, kept: [], rest: groups, count: 1 })
  expect(splitTurn(groups, 'gone')).toMatchObject({ fold: null, rest: groups })
})
