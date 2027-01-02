import { Position } from '@xyflow/react'
import { expect, test } from 'vitest'
import type { CanvasThing } from '../api/types'
import { across, arrange, freeIn, groupAt, laidNow, sidesOf } from './drawn'

const note = (id: string, more: Partial<CanvasThing> = {}): CanvasThing => ({ id, text: id, by: 'model', ...more })
const size = () => ({ width: 200, height: 100 })
const at = (things: CanvasThing[]) =>
  Object.fromEntries([...arrange(things, size)].map(([id, { x, y }]) => [id, [x, y]]))

test('things with no place stand side by side, then in the next row', () => {
  const five = ['a', 'b', 'c', 'd', 'e'].map(id => note(id))
  expect(at(five)).toEqual({ a: [0, 0], b: [232, 0], c: [464, 0], d: [696, 0], e: [0, 132] })
})

test('a place given is kept, and the others go round it', () => {
  expect(at([note('a'), note('b', { at: [100, 50] }), note('c', { at: [-400, -300] })])).toEqual({
    a: [332, 0],
    b: [100, 50],
    c: [-400, -300],
  })
})

test('what only the page placed makes way for what grows; what was put stays', () => {
  const over: CanvasThing = { id: 'over', title: 'Done', holds: 'done', by: 'model', at: [0, 0] }
  const box = (n: number) => ({ id: `step:${n}`, in: 'over' }) as CanvasThing
  const [loose, put] = [note('loose', { at: [0, 200] }), note('put', { at: [0, 200], placed_by: 'user' })]
  expect(at([loose, over, box(1)])).toMatchObject({ over: [0, 0], loose: [0, 200] })
  expect(at([loose, over, box(1), box(2)])).toMatchObject({ over: [0, 0], loose: [334, 200] })
  expect(at([put, over, box(1)])).toMatchObject({ over: [0, 0], put: [0, 200] })
})

test('all make way for a box of the work put among them, in their order - what was put too', () => {
  const box = { x: -50, y: 20, ...size() }
  const beside = (...all: CanvasThing[]) =>
    Object.fromEntries([...arrange(all, size, [box])].map(([id, { x, y }]) => [id, [x, y]]))
  const two = (more: Partial<CanvasThing>) => [
    note('a', { at: [0, 0], ...more }),
    note('b', { at: [232, 0], ...more }),
    note('far', { at: [0, 500], ...more }),
  ]
  const wanted = { a: [182, 0], b: [414, 0], far: [0, 500] }
  expect(beside(...two({}))).toEqual(wanted)
  expect(beside(...two({ placed_by: 'user' }))).toEqual(wanted)
  expect(beside(note('a'), note('b'))).toEqual({ a: [182, 0], b: [414, 0] })
})

test('near stands right beside the other, whichever comes first; two near each other still stand', () => {
  expect(at([note('a'), note('b'), note('c', { near: 'a' })])).toMatchObject({ a: [0, 0], b: [232, 0], c: [464, 0] })
  expect(at([note('b', { near: 'a' }), note('a', { at: [500, 500] })])).toMatchObject({ b: [732, 500] })
  const both = at([note('a', { near: 'b' }), note('b', { near: 'a' })])
  expect(both.a).not.toEqual(both.b)
})

test('a group is as big as what it holds, whose places are counted from its corner', () => {
  const things = [
    { id: 'g', title: 'Shipping', by: 'model' } as CanvasThing,
    note('in', { in: 'g' }),
    note('out', { in: 'g', at: [-50, 300] }),
    note('beside'),
    { id: 'arrow', from: 'in', to: 'beside', by: 'model' } as CanvasThing,
  ]
  const places = arrange(things, size)
  expect(places.has('arrow')).toBe(false)
  expect(places.get('in')).toMatchObject({ x: 16, y: 44 })
  expect(places.get('out')).toMatchObject({ x: 16, y: 300 })
  expect(places.get('g')).toEqual({ x: 0, y: 0, width: 240, height: 416 })
  expect(places.get('beside')).toMatchObject({ x: 272, y: 0 })
  things[0].at = [1000, 1000]
  expect(across(things, arrange(things, size), 'in')).toMatchObject({ x: 1016, y: 1044 })
  expect(groupAt(things, places, { x: 10, y: 100, ...size() })).toBe('g')
  expect(groupAt(things, places, { x: 200, y: 100, ...size() })).toBeUndefined()
  // Only what has no place of its own, and is not what moved, is said to stand where it does.
  expect(laidNow(things, places, ['beside'])).toEqual({ in: [16, 44] })
})

test('an arrow leaves and comes in at the sides that face each other', () => {
  const box = (x: number, y: number) => ({ x, y, ...size() })
  expect(sidesOf(box(0, 0), box(400, 300))).toEqual([Position.Right, Position.Left])
  expect(sidesOf(box(400, 0), box(0, 0))).toEqual([Position.Left, Position.Right])
  expect(sidesOf(box(0, 0), box(50, 300))).toEqual([Position.Bottom, Position.Top])
  expect(sidesOf(box(0, 300), box(50, 0))).toEqual([Position.Top, Position.Bottom])
})

test('a new thing goes to the middle of what is seen, else to the nearest free place, else where it covers the least', () => {
  const seen = { x: 0, y: 0, width: 1000, height: 700 }
  const size = { width: 200, height: 120 }
  expect(freeIn(seen, [], size)).toEqual({ x: 400, y: 290 })
  const middle = { x: 400, y: 290, ...size }
  const below = freeIn(seen, [middle], size)
  expect(below).toEqual({ x: 400, y: 443 })
  expect(freeIn(seen, [middle, { ...below, ...size }], size)).toEqual({ x: 400, y: 137 })
  // What is out of sight stands in nobody's way; left of `left` only where the rest is taken.
  expect(freeIn(seen, [{ x: 2000, y: 0, width: 9, height: 9 }], size, 500)).toEqual({ x: 500, y: 290 })
  const right = { x: 480, y: -50, width: 900, height: 900 }
  expect(freeIn(seen, [right], size, 500)).toEqual({ x: 247, y: 290 })
  // All of it taken, but a strip at the right: it covers as little as it can, and is still seen whole.
  const at = freeIn(seen, [{ x: -50, y: -50, width: 900, height: 900 }], size)
  expect(at.x).toBe(800)
  // Closer in than the thing is big: in the middle.
  expect(freeIn({ x: 0, y: 0, width: 100, height: 60 }, [], size)).toEqual({ x: -50, y: -30 })
})
