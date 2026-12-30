import { expect, test } from 'vitest'
import { type Finding, type Stand, becameWords, foundShort, foundState, outcomes, tight } from './foundWords'

const one = (blocking = true, became: Finding['became'] = null): Finding => ({
  what: 'x',
  kind: 'code',
  role: 'Coder',
  blocking,
  became,
  by: became === 'mended' ? 'Coder' : null,
  why: null,
})
const [fault, idea] = [() => one(), () => one(false)]
const mended = (blocking = true) => one(blocking, 'mended')
const left = () => one(true, 'left')
const said = (findings: Finding[], stand?: Stand) => {
  const { look, words } = foundState(findings, stand)
  return `${look}: ${words}`
}

test('each way what was found can stand has one look and its words', () => {
  const [a, b, c, i] = [fault(), fault(), fault(), idea()]
  expect(said([])).toBe('done: No findings')
  expect(said([a, b, c])).toBe('open: 3 findings')
  expect(said([a, i])).toBe('open: 1 finding, 1 suggestion')
  expect(said([mended(), b, c])).toBe('open: 3 findings: 1 mended, 2 open')
  expect(said([left(), b])).toBe('open: 2 findings: 1 left on purpose, 1 open')
  const on = new Set([b])
  expect(said([a, b, c], { on })).toBe('mending: 3 findings')
  expect(said([mended(), b, c], { on })).toBe('mending: 3 findings: 1 mended, 1 being mended, 1 open')
  expect(said([mended(), left(), b], { on })).toBe('mending: 3 findings: 1 mended, 1 left on purpose, 1 being mended')
  expect(said([mended()])).toBe('done: 1 finding, mended')
  expect(said([mended(), mended(), mended()])).toBe('done: 3 findings, all mended')
  expect(said([mended(), mended(), left()])).toBe('left: 3 findings: 2 mended, 1 left on purpose')
  expect(said([left(), left()])).toBe('left: 2 findings, all left on purpose')
  expect(said([mended(), b, c], { over: true })).toBe('open: 3 findings: 1 mended, 2 open')
  // (Whoever was on it: all is over.)
  expect(said([a, b], { over: true, on })).toBe('open: 2 findings, all open')
})

test('what is open and no fault is never red nor amber by itself; nor is what a later look goes on with', () => {
  const i = idea()
  expect(said([i, idea()])).toBe('quiet: 2 suggestions')
  expect(said([mended(), i])).toBe('quiet: 2 findings: 1 mended, 1 open')
  expect(said([i], { over: true })).toBe('quiet: 1 suggestion, open')
  expect(said([mended(), i], { over: true })).toBe('quiet: 2 findings: 1 mended, 1 open')
  expect(said([i], { on: new Set([i]) })).toBe('mending: 1 suggestion')
  expect(said([mended(false), mended(false)])).toBe('done: 2 suggestions, all mended')
  expect(said([fault(), fault()], { aside: 'see its next look', over: true })).toBe('quiet: 2 findings')
})

test('why some were left is told whoever points at the count, and stands at the finding', () => {
  const kept = { ...left(), what: 'no fines', why: 'you decide' }
  expect(foundState([mended(), kept, left()]).whys).toBe('Left on purpose: no fines - you decide\nLeft on purpose: x')
  expect(foundState([mended(), fault()]).whys).toBeUndefined()
  expect([becameWords(kept, {}), becameWords(left(), {})]).toEqual(['left on purpose: you decide', 'left on purpose'])
  expect(said([mended(), fault()], { aside: 'see its next look' })).toBe(
    'quiet: 2 findings: 1 mended, 1 looked at again',
  )
})

test('of one finding the same is said in words', () => {
  const a = fault()
  expect(becameWords(a, {})).toBe('')
  expect(becameWords(a, { on: new Set([a]) })).toBe('being mended')
  expect(becameWords(a, { on: new Set([a]), over: true })).toBe('open')
  expect(becameWords(a, { aside: 'see its next look' })).toBe('see its next look')
  expect(becameWords(mended(), { over: true })).toBe('mended by Coder')
})

test('where there is little room all mended is said in two words, and the rest as ever', () => {
  expect([foundShort([mended(), mended(false)]), foundShort([])]).toEqual(['2 mended', 'No findings'])
  expect(foundShort([mended(), left()])).toBe('2 findings: 1 mended, 1 left')
  const { words } = foundState([mended(), left()])
  expect([tight(words, 40), tight(words, 20)]).toEqual([words, '2 findings: 1 mended, 1 left'])
  expect([outcomes(words), outcomes('2 findings, all mended')]).toEqual(['1 mended, 1 left', '2 findings, all mended'])
  expect(foundShort([mended(), fault()], { over: true })).toBe('2 findings: 1 mended, 1 open')
})
