import { expect, test } from 'vitest'
import { type Finding, type Stand, becameWords, foundShort, foundState } from './foundWords'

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
  expect(said([mended(), b, c])).toBe('open: 1 of 3 mended')
  expect(said([left(), b])).toBe('open: 1 of 2 left')
  const on = new Set([b])
  expect(said([a, b, c], { on })).toBe('mending: 3 findings')
  expect(said([mended(), b, c], { on })).toBe('mending: 1 of 3 mended')
  expect(said([mended(), left(), b], { on })).toBe('mending: 1 of 3 mended, 1 left')
  expect(said([mended()])).toBe('done: 1 finding, mended')
  expect(said([mended(), mended(), mended()])).toBe('done: 3 findings, all mended')
  expect(said([mended(), mended(), left()])).toBe('done: 2 mended, 1 left')
  expect(said([left(), left()])).toBe('done: 2 findings, all left')
  expect(said([mended(), b, c], { over: true })).toBe('unsaid: 1 mended, 2 not answered')
  // (Whoever was on it: all is over.)
  expect(said([a, b], { over: true, on })).toBe('unsaid: 2 not answered')
})

test('what is open and no fault is never red nor amber by itself; nor is what a later look goes on with', () => {
  const i = idea()
  expect(said([i, idea()])).toBe('quiet: 2 suggestions')
  expect(said([mended(), i])).toBe('quiet: 1 of 2 mended')
  expect(said([i], { over: true })).toBe('quiet: 1 suggestion, not answered')
  expect(said([mended(), i], { over: true })).toBe('quiet: 1 mended, 1 not answered')
  expect(said([i], { on: new Set([i]) })).toBe('mending: 1 suggestion')
  expect(said([mended(false), mended(false)])).toBe('done: 2 suggestions, all mended')
  expect(said([fault(), fault()], { aside: 'see its next look', over: true })).toBe('quiet: 2 findings')
})

test('of one finding the same is said in words', () => {
  const a = fault()
  expect(becameWords(a, {})).toBe('')
  expect(becameWords(a, { on: new Set([a]) })).toBe('being mended')
  expect(becameWords(a, { on: new Set([a]), over: true })).toBe('not answered')
  expect(becameWords(a, { aside: 'see its next look' })).toBe('see its next look')
  expect(becameWords(mended(), { over: true })).toBe('mended by Coder')
})

test('where there is little room all mended is said in two words, and the rest as ever', () => {
  expect([foundShort([mended(), mended(false)]), foundShort([])]).toEqual(['2 mended', 'No findings'])
  expect(foundShort([mended(), left()])).toBe('1 mended, 1 left')
  expect(foundShort([mended(), fault()], { over: true })).toBe('1 mended, 1 not answered')
})
