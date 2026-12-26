import { expect, test } from 'vitest'
import { heightOf, type Honey, honeyOf, next, pushed, shapeOf, still } from './honey'

test('the honey stands between the jar’s floor and its shoulder by what is left, and never under the floor', () => {
  for (const jar of [shapeOf(true), shapeOf(false)]) {
    expect([heightOf(jar, 0), heightOf(jar, 100)]).toEqual([jar.low, jar.high])
    expect(heightOf(jar, 42)).toBeCloseTo(jar.low - (jar.low - jar.high) * 0.42)
    // nearly empty and leaning its most: every point of its top is on or over the floor
    const top = honeyOf(jar, { ...still(1), lean: 0.2 })[4]
    const downs = [...top.matchAll(/[\d.]+ ([\d.]+)/g)].map(point => Number(point[1]))
    expect(downs).toHaveLength(6)
    expect(Math.max(...downs)).toBeLessThanOrEqual(Number(jar.low.toFixed(1)))
  }
})

const JAR = shapeOf(true)
/** The honey at every step of so many a second, until it is still. */
function runs(from: Honey, to: number, rate: number) {
  const all: Honey[] = []
  for (let is: Honey | null = from; is && all.length < 20 * rate; is = next(JAR, is, to, 1 / rate)) all.push(is)
  return all
}

test('it runs in to its level from below and from above, never past it, and comes to rest: the drawing stops', () => {
  for (const [from, to] of [
    [0, 63],
    [90, 20],
  ]) {
    const levels = runs(still(from), to, 60).map(is => is.now)
    expect(levels.length).toBeLessThan(12 * 60)
    expect(Math.abs(levels.at(-1)! - to)).toBeLessThan(0.2)
    const way = Math.sign(to - from)
    for (const [at, level] of levels.entries()) {
      expect((to - level) * way).toBeGreaterThanOrEqual(0)
      if (at) expect((level - levels[at - 1]) * way).toBeGreaterThan(0)
    }
  }
  expect(next(JAR, still(63), 63, 1 / 60)).toBeNull()
})

test('pushed, it leans once and flows back: it never swings to the other side, and its film sinks after it', () => {
  const all = runs(pushed(still(63), 1000), 63, 60)
  const leans = all.map(is => is.lean)
  const peak = leans.indexOf(Math.max(...leans))
  expect(leans[peak]).toBeGreaterThan(0.05)
  expect(leans[peak]).toBeLessThanOrEqual(0.2)
  expect(all.length).toBeLessThan(12 * 60)
  for (const [at, lean] of leans.entries()) {
    expect(lean).toBeGreaterThanOrEqual(0)
    if (at) expect((lean - leans[at - 1]) * (at <= peak ? 1 : -1)).toBeGreaterThan(0)
  }
  // Its left side rose: the film stays on the glass over it as it sinks, and is never under it.
  const over = all.slice(1).map(is => heightOf(JAR, is.now) - is.lean * (JAR.s - 5) - is.film![0])
  expect(Math.min(...over)).toBeGreaterThan(-1e-9)
  expect(Math.max(...over)).toBeGreaterThan(1)
})

test('a screen of 60 Hz and one of 144 show the same honey at the same moment', () => {
  const from = { ...pushed(still(20), 60), lean: -0.05 }
  const [slow, fast] = [60, 144].map(rate => runs(from, 63, rate))
  for (const second of [0.5, 1, 2, 3]) {
    const [a, b] = [slow[second * 60], fast[second * 144]]
    expect(a.now).toBeCloseTo(b.now, 6)
    expect(a.lean).toBeCloseTo(b.lean, 6)
    // (Its film to a tenth of a pixel.)
    for (const side of [0, 1]) expect(Math.abs(a.film![side] - b.film![side])).toBeLessThan(0.1)
  }
})

test('full to the shoulder, it leans within the glass', () => {
  const top = honeyOf(JAR, { ...still(100), lean: 0.2 })[4]
  const downs = [...top.matchAll(/[\d.]+ ([\d.]+)/g)].map(point => Number(point[1]))
  // (Its back edge stands `d` higher, as when it is level.)
  expect(Math.min(...downs)).toBeGreaterThanOrEqual(JAR.high - JAR.d)
})
