import { expect, test } from 'vitest'
import { cellAt, combPlaces } from './combPlaces'

/** The middle of the cell that is the `index`th: they fill column by column. */
const middle = (comb: ReturnType<typeof combPlaces>, index: number) =>
  comb.at(index % comb.rows, Math.floor(index / comb.rows))

test('two cells stand side by side on a phone, in smaller cells; none reaches past the edge', () => {
  for (const width of [220, 250, 278, 340, 1240, 1400, 1401, 1792, 2412]) {
    const comb = combPlaces(30, width)
    expect(comb.per, `${width}`).toBeGreaterThan(1)
    const half = (comb.r * Math.sqrt(3)) / 2
    expect(comb.at(0, 0).x - half).toBeGreaterThanOrEqual(0)
    expect(comb.at(1, comb.per - 1).x + half).toBeLessThanOrEqual(width)
  }
  expect(combPlaces(30, 250).r).toBeLessThan(combPlaces(30, 1240).r)
  // (A wide wall has larger cells.)
  expect([1240, 1400, 1401, 2412].map(width => combPlaces(30, width).r)).toEqual([75, 75, 88, 88])
})

test('570 chats on a phone: three rows of chats at the least, then "N more" and "New chat"', () => {
  const comb = combPlaces(570, 246)
  expect(comb).toMatchObject({ per: 2, rows: 4, drawn: 6, more: true })
  expect(combPlaces(3, 1240)).toMatchObject({ rows: 1, drawn: 3, more: false })
  // (As many as fill it but for "New chat": none is left out for a "1 more".)
  expect(combPlaces(7, 246)).toMatchObject({ drawn: 7, more: false })
  expect(combPlaces(8, 246)).toMatchObject({ drawn: 6, more: true })
})

test('no cell lies over another', () => {
  for (const width of [246, 1240, 1792]) {
    const comb = combPlaces(30, width)
    const all = Array.from({ length: comb.per * comb.rows }, (_, index) => middle(comb, index))
    for (const [i, a] of all.entries())
      for (const b of all.slice(i + 1))
        expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(comb.r * Math.sqrt(3) - 0.01)
  }
})

test('an arrow goes the way it points; past an end it stays, and another key is none of its own', () => {
  const comb = combPlaces(30, 1240)
  const from = comb.rows + 1
  const a = middle(comb, from)
  const goes = (key: string) => middle(comb, cellAt(key, from, 20, comb.rows)!)
  expect(goes('ArrowRight')).toMatchObject({ y: a.y })
  expect(goes('ArrowRight').x).toBeGreaterThan(a.x)
  expect(goes('ArrowLeft')).toMatchObject({ y: a.y })
  expect(goes('ArrowLeft').x).toBeLessThan(a.x)
  expect(goes('ArrowUp').y).toBeLessThan(a.y)
  expect(goes('ArrowDown').y).toBeGreaterThan(a.y)
  expect(cellAt('Home', 7, 20, 4)).toBe(0)
  expect(cellAt('End', 7, 20, 4)).toBe(19)
  expect(cellAt('ArrowLeft', 2, 20, 4)).toBe(2)
  expect(cellAt('ArrowRight', 18, 20, 4)).toBe(18)
  expect(cellAt('Enter', 7, 20, 4)).toBeNull()
})
