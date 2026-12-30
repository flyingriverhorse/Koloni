import { expect, test } from 'vitest'
import {
  CLOSEST,
  FURTHEST,
  TALL,
  fitted,
  held,
  nextTo,
  placesOf,
  shown,
  sizeOf,
  stackedOf,
  stepOf,
  tallOf,
  zoomed,
} from './cells'

const BOX = { width: 600, height: 420 }
/** Whether a cell is wholly in the box. */
const inSight = (view: { x: number; y: number; z: number }, place: { x: number; y: number }, size: number, box = BOX) =>
  Math.abs(place.x * view.z + view.x) + (size * view.z) / 2 <= box.width / 2 &&
  Math.abs(place.y * view.z + view.y) + (size * TALL * view.z) / 2 <= box.height / 2

test('with no cell at all the comb stands still in its middle, as high as nothing needs', () => {
  expect(placesOf(0)).toEqual([])
  for (const stacked of [false, true])
    expect(Object.values(fitted([], { ...BOX, stacked }, -1)).map(Math.abs)).toEqual([0, 0, 1])
  expect(stackedOf(0, 366)).toEqual([])
  expect(tallOf([], 1)).toBeLessThan(360)
})

test('the first cell stands in the middle, no two in one place, and one more moves none', () => {
  for (const count of [1, 2, 7, 8, 40]) {
    const places = placesOf(count)
    expect(places).toHaveLength(count)
    expect(places[0].x === 0 && places[0].y === 0).toBe(true)
    // (Two neighbours stand a cell and its gap apart; none is nearer.)
    for (const [at, a] of places.entries())
      for (const b of places.slice(at + 1)) expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(sizeOf(count) + 5)
  }
  // Where the size stays the same, so does every place; where it changes, each keeps its own among the others.
  expect(placesOf(6)).toEqual(placesOf(7).slice(0, 6))
  const [few, more] = [placesOf(7), placesOf(8)]
  const by = stepOf(sizeOf(8)).across / stepOf(sizeOf(7)).across
  for (const [at, place] of few.entries()) {
    expect(more[at].x).toBeCloseTo(place.x * by)
    expect(more[at].y).toBeCloseTo(place.y * by)
  }
})

test('cells get a little smaller as they become many, and no smaller than a name needs', () => {
  expect([1, 7, 8, 12, 13, 19, 20, 200].map(sizeOf)).toEqual([142, 142, 128, 128, 118, 118, 108, 108])
})

test('at first every cell is in sight; where they do not fit with their names still read, the chosen one is', () => {
  const [few, many] = [placesOf(5), placesOf(40)]
  const all = fitted(few, BOX, 0)
  expect(few.every(place => inSight(all, place, sizeOf(5)))).toBe(true)
  for (const chosen of [0, 20, 39]) {
    const view = fitted(many, BOX, chosen)
    expect(view.z).toBe(0.88)
    expect(inSight(view, many[chosen], sizeOf(40))).toBe(true)
  }
})

test('where the page scrolls every cell is within the width and the height its comb asks for, near or far', () => {
  for (const [count, width] of [
    [1, 342],
    [5, 342],
    [7, 342],
    [40, 342],
    [40, 700],
    [200, 342],
  ]) {
    const places = stackedOf(count, width)
    expect(places).toHaveLength(count)
    const view = fitted(places, { width, height: 360, stacked: true }, 0)
    for (const z of [view.z, FURTHEST, CLOSEST]) {
      const box = { width: z === view.z ? width : Infinity, height: tallOf(places, z) }
      expect(places.filter(place => !inSight({ x: view.x, y: 0, z }, place, sizeOf(count), box))).toEqual([])
    }
    expect(view.z).toBeGreaterThanOrEqual(0.88)
    // (Two neighbours stand a cell and its gap apart; none is nearer.)
    for (const [at, a] of places.entries())
      for (const b of places.slice(at + 1)) expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(sizeOf(count) + 5)
    // The arrow keys reach them all.
    const reached = new Set([0])
    for (const at of reached)
      for (const key of ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown']) {
        const to = nextTo(places, at, key)
        if (to !== null) reached.add(to)
      }
    expect(reached.size).toBe(count)
  }
  // Where its rings fit the width they stand, about their own middle.
  const [ring, wide] = [placesOf(12), stackedOf(12, 900)]
  expect(wide.map(place => place.x)).toEqual(ring.map(place => place.x))
})

test('the comb is never pulled out of sight, and a cell far out comes back wholly', () => {
  const places = placesOf(40)
  const far = held({ x: 1e6, y: -1e6, z: 1 }, places)
  expect(places.some(place => inSight(far, place, sizeOf(40)))).toBe(true)
  for (const at of [0, 25, 39]) expect(inSight(shown(far, at, places, BOX), places[at], sizeOf(40))).toBe(true)
  // One in sight already stays where it is.
  const near = shown(far, 3, places, BOX)
  const again = shown(near, 3, places, BOX)
  expect(again.x).toBeCloseTo(near.x)
  expect(again.y).toBeCloseTo(near.y)
})

test('zooming keeps what lies under the pointer, between its two limits', () => {
  const places = placesOf(15)
  const about = { x: 80, y: -50 }
  const before = { x: 20, y: 10, z: 1 }
  const after = zoomed(before, 1.25, places, about)
  expect(after.z).toBe(1.25)
  expect((about.x - after.x) / after.z).toBeCloseTo((about.x - before.x) / before.z)
  expect((about.y - after.y) / after.z).toBeCloseTo((about.y - before.y) / before.z)
  expect(zoomed(before, 100, places).z).toBe(CLOSEST)
  expect(zoomed(before, 0.001, places).z).toBe(FURTHEST)
})

test('the arrow keys go to the nearest cell that lies that way, and reach every cell of any comb', () => {
  const places = placesOf(7)
  const by = (at: number, key: string) => {
    const to = nextTo(places, at, key)
    return to === null
      ? null
      : [Math.sign(Math.round(places[to].x - places[at].x)), Math.sign(Math.round(places[to].y - places[at].y))]
  }
  expect(by(0, 'ArrowRight')).toEqual([1, 0])
  expect(by(0, 'ArrowLeft')).toEqual([-1, 0])
  expect(by(0, 'ArrowUp')![1]).toBe(-1)
  expect(by(0, 'ArrowDown')![1]).toBe(1)
  expect(by(0, 'Home')).toBeNull()
  expect(nextTo(placesOf(1), 0, 'ArrowUp')).toBeNull()
  for (let count = 1; count <= 40; count++) {
    const all = placesOf(count)
    const seen = new Set([0])
    for (const at of seen)
      for (const key of ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown']) {
        const to = nextTo(all, at, key)
        if (to !== null) seen.add(to)
      }
    expect(seen.size, `${count} cells`).toBe(count)
  }
})
