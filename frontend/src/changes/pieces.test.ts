import { expect, test } from 'vitest'
import { parseDiff } from './parseDiff'
import { between, marked, placesOf, withMark } from './pieces'

/** Ten lines, 3 replaced, 7 and 8 gone, one more after the last: as git sends it with no lines round it. */
const parts = [
  '@@ -3 +3 @@',
  '-three',
  '+THREE',
  '@@ -7,2 +6,0 @@',
  '-seven',
  '-eight',
  '@@ -10,0 +9 @@',
  '+eleven',
].join('\n')
const now = ['one', 'two', 'THREE', 'four', 'five', 'six', 'nine', 'ten', 'eleven']
const said = (lines: ReturnType<typeof marked>) => lines?.map(one => `${one.kind} ${one.newNo ?? '-'} ${one.text}`)

test('a file as it is now, with what a diff of its parts says is new, and where lines went', () => {
  expect(said(marked(now, parseDiff(parts)))).toEqual([
    'ctx 1 one',
    'ctx 2 two',
    'del - three',
    'add 3 THREE',
    'ctx 4 four',
    'ctx 5 five',
    'ctx 6 six',
    'del - seven',
    'del - eight',
    'ctx 7 nine',
    'ctx 8 ten',
    'add 9 eleven',
  ])
  expect(placesOf(marked(now, parseDiff(parts))!)).toEqual([2, 7, 11])
})

test('lines gone from the start of a file, and all of it gone but one', () => {
  expect(said(marked(['b'], parseDiff('@@ -1 +0,0 @@\n-a')))).toEqual(['del - a', 'ctx 1 b'])
})

test('a file written again since the diff was taken is not marked; line ends of Windows are no difference', () => {
  expect(marked(['one', 'two', 'other'], parseDiff(parts))).toBeNull()
  expect(marked(['one'], parseDiff(parts))).toBeNull()
  expect(said(marked(['a', 'b'], parseDiff('@@ -1 +1,2 @@\n a\r\n+b\r')))).toEqual(['ctx 1 a\r', 'add 2 b\r'])
})

test('what differs of a line, marked in its HTML with no tag crossed and an entity one character', () => {
  expect(between('return a + b', 'return a - b')).toEqual({ from: 9, before: 10, after: 10 })
  expect(between('one', 'two')).toBeNull()
  // (`a a` in `a a a`: the start and the end are not counted twice)
  expect(between('a a', 'a a a')).toEqual({ from: 3, before: 3, after: 5 })
  expect(withMark('<i>if</i> a &lt; b', 1, 6)).toBe('<i>i<mark>f</mark></i><mark> a &lt;</mark> b')
  expect(withMark('ab', 1, 1)).toBe('ab')
})

test('what differs never cuts a character of two parts: an emoji is marked whole', () => {
  // (these two share their first part, then their last)
  expect(between('a 😀 b', 'a 😁 b')).toEqual({ from: 2, before: 4, after: 4 })
  expect(between('a 😀 b', 'a 🨀 b')).toEqual({ from: 2, before: 4, after: 4 })
  expect(withMark('a 😁 b', 2, 4)).toBe('a <mark>😁</mark> b')
})
