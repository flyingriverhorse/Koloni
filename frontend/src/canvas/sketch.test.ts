import { expect, test } from 'vitest'
import type { CanvasThing } from '../api/types'
import { leftOut, saysOf, sketchOf } from './sketch'

const size = () => ({ width: 200, height: 100 })
const box = (id: string, at: [number, number], more: Partial<CanvasThing> = {}) =>
  ({ id, text: id, by: 'user', at, placed_by: 'user', ...more }) as CanvasThing
const arrow = (id: string, from: string, to: string) => ({ id, from, to, by: 'user' }) as CanvasThing
const ids = (sketch: { boxes: { id: string }[] }) => sketch.boxes.map(one => one.id)

const page = [
  box('frame', [0, 0], { text: undefined, title: 'Page', size: [600, 500], fold: true }),
  box('head', [20, 60], { in: 'frame' }),
  box('note', [900, 0]),
  box('model', [900, 300], { by: 'model' }),
  arrow('a1', 'head', 'note'),
  arrow('a2', 'note', 'model'),
]

test('with nothing picked it is all the user drew, and the arrows between', () => {
  const all = sketchOf(page, null, size, [])
  expect(ids(all)).toEqual(['frame', 'head', 'note'])
  expect(saysOf(all)).toBe('3 boxes, 1 arrow')
  expect(leftOut(all)).toMatch(/^1 box of the Orchestrator’s stays out\. To send those too, pick/)
  // (What is in a group is counted from the whole drawing's corner, a folded one's too.)
  expect(all.boxes[1]).toEqual({ id: 'head', at: [20, 60], size: [200, 100] })
})

test('a group picked goes with what it holds; picked things go whoever drew them', () => {
  expect(ids(sketchOf(page, new Set(['frame']), size, []))).toEqual(['frame', 'head'])
  const two = sketchOf(page, new Set(['note', 'model']), size, [])
  expect([ids(two), two.arrows]).toEqual([['note', 'model'], 1])
  expect(leftOut(two)).toBe(false)
  expect(sketchOf(page, new Set(['gone']), size, [])).toEqual({ boxes: [], arrows: 0, left: 0 })
})

test('a box of the work is no part of a drawing', () => {
  const work = box('agent:1', [0, 0], { text: undefined, in: 'frame' })
  expect(ids(sketchOf([...page, work], new Set(['frame']), size, []))).toEqual(['frame', 'head'])
})
