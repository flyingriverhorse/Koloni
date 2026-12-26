import { expect, test } from 'vitest'
import { heightOf, honeyOf, next, shapeOf, type Slosh } from './honey'

test('the honey stands between the jar’s floor and its shoulder by what is left, and never under the floor', () => {
  for (const jar of [shapeOf(true), shapeOf(false)]) {
    expect([heightOf(jar, 0), heightOf(jar, 100)]).toEqual([jar.low, jar.high])
    expect(heightOf(jar, 42)).toBeCloseTo(jar.low - (jar.low - jar.high) * 0.42)
    // nearly empty and leaning its most: every point of its top is on or over the floor
    const top = honeyOf(jar, 1, 0.16).at(-1)!
    const downs = [...top.matchAll(/[\d.]+ ([\d.]+)/g)].map(point => Number(point[1]))
    expect(downs).toHaveLength(6)
    expect(Math.max(...downs)).toBeLessThanOrEqual(Number(jar.low.toFixed(1)))
  }
})

test('it runs to its level, swings out and comes to rest: the drawing stops', () => {
  let is: Slosh | null = { now: 0, lean: 0.1, speed: 0.02 }
  let last = is
  let steps = 0
  while (is && steps < 2000) {
    last = is
    expect(Math.abs(is.lean)).toBeLessThanOrEqual(0.16)
    is = next(is, 63)
    steps++
  }
  expect(steps).toBeLessThan(2000)
  expect(last.now).toBe(63)
  expect(next({ now: 63, lean: 0, speed: 0 }, 63)).toBeNull()
})
