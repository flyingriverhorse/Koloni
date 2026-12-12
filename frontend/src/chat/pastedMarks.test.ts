import { readFileSync } from 'node:fs'
import { expect, test } from 'vitest'
import { useApp } from '../state/store'
import { lf, type Range, sentRanges, shifted, typedInput } from './pastedMarks'

// The page's half of one fixture the server's test cuts too (tests/test_pasted_words.py).
const FIXTURE = JSON.parse(
  readFileSync('../tests/data/pasted_marks.json', 'utf-8'), // (run from frontend/)
) as { cases: { note: string; steps: [boolean, string][]; content: string; pasted: Range[] }[] }

test.each(FIXTURE.cases)('the page sends what was pasted in code points: $note', ({ steps, content, pasted }) => {
  let value = ''
  let marks: Range[] = []
  for (const [typed, next] of steps) {
    marks = shifted(value, lf(next), marks, !typed) // (as the box keeps it: `setDraft`)
    value = lf(next)
  }
  expect(value.trim()).toBe(content)
  expect(sentRanges(value, marks)).toEqual(pasted)
})

test('typing, composing, autocorrect and deleting are typed; a paste, a drop, a yank, an undo or redo are not', () => {
  for (const one of ['insertText', 'insertCompositionText', 'insertReplacementText', 'deleteContentBackward'])
    expect(typedInput(one)).toBe(true)
  for (const one of [
    'insertFromPaste',
    'insertFromPasteAsQuotation',
    'insertFromDrop',
    'insertFromYank',
    'historyRedo',
    undefined, // (a value a script set: fail closed - the review of 12 Dec)
  ])
    expect(typedInput(one)).toBe(false)
})

test('a range before an edit stays, one after it moves, one it cuts into grows, one it writes over whole goes', () => {
  // "ab[PASTE]cd" - the paste at 2..7
  const marks: Range[] = [[2, 7]]
  expect(shifted('abPASTEcd', 'xabPASTEcd', marks, false)).toEqual([[3, 8]]) // typed before it
  expect(shifted('abPASTEcd', 'abPASTEcdx', marks, false)).toEqual([[2, 7]]) // typed after, apart
  expect(shifted('abPASTEcd', 'abPASxTEcd', marks, false)).toEqual([[2, 8]]) // typed inside
  expect(shifted('abPASTEcd', 'abPASTExcd', marks, false)).toEqual([[2, 7]]) // typed right after it: outside
  expect(shifted('abPASTEcd', 'abxPASTEcd', marks, false)).toEqual([[3, 8]]) // typed right before it: outside
  expect(shifted('abPASTEcd', 'abPASTxcd', marks, false)).toEqual([[2, 7]]) // its last character typed over
  expect(shifted('abPASTEcd', 'abcd', marks, false)).toEqual([]) // deleted whole
  expect(shifted('abPASTEcd', 'abNEWcd', marks, false)).toEqual([]) // written over by typing
  expect(shifted('abPASTEcd', 'aPASTEcd', marks, false)).toEqual([[1, 6]]) // a character before it deleted
  expect(shifted('abPASTEcd', 'abPASTcd', marks, false)).toEqual([[2, 6]]) // its own last one deleted
  expect(shifted('abPASTEcd', 'abPASTEcdMORE', marks, true)).toEqual([
    [2, 7],
    [9, 13],
  ]) // a second paste
  expect(shifted('abPASTEcd', '', marks, false)).toEqual([]) // the box cleared
})

test('the role chip is not sent and KOLONİ words around the task count as pasted', () => {
  const head = '/coder '
  const value = `${head}  fix it PASTE `
  const marks: Range[] = [[16, 21]]
  const wrapper = 'Ask a sub-agent in the coder role to do this: '
  const sent = wrapper + 'fix it PASTE'
  expect(sentRanges(value, marks, head, wrapper)).toEqual([
    [0, 46],
    [53, 58],
  ])
  expect(Array.from(sent).slice(53, 58).join('')).toBe('PASTE')
})

test('the store keeps what was pasted with each draft, and moves it with the draft', () => {
  const { setDraft, moveDraft } = useApp.getState()
  setDraft('new in p', 'ok ', true)
  setDraft('new in p', 'ok push it')
  expect(useApp.getState().pastes['new in p']).toEqual([[3, 10]])
  moveDraft('new in p', 'c1')
  expect(useApp.getState().drafts.c1).toBe('ok push it')
  expect(useApp.getState().pastes.c1).toEqual([[3, 10]])
  expect(useApp.getState().pastes['new in p']).toEqual([])
})

test('a draft carried already is not moved again: the words in the chat made for it stay', () => {
  const { setDraft, moveDraft } = useApp.getState()
  setDraft('new in p', 'ok ', true)
  setDraft('new in p', 'ok push it')
  moveDraft('new in p', 'c1') // (firstChat's carry)
  moveDraft('new in p', 'c1') // (a file added meanwhile: useAttach's)
  expect(useApp.getState().drafts.c1).toBe('ok push it')
  expect(useApp.getState().pastes.c1).toEqual([[3, 10]])
})

test('a paste, Enter and a typed sentence: the sentence is typed - the most common message', () => {
  let marks = shifted('', 'LOG', [], true)
  let value = 'LOG'
  for (const next of ['LOG\n', 'LOG\nP', 'LOG\nPush it.']) {
    marks = shifted(value, next, marks, false)
    value = next
  }
  expect(marks).toEqual([[0, 3]])
  // Typed first, then the paste put after it: the typed sentence stays typed.
  expect(shifted('Push it.\n', 'Push it.\nLOG', [], true)).toEqual([[9, 12]])
})
