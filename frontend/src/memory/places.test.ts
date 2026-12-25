import { expect, test } from 'vitest'
import type { MemoryRecord } from '../api/types'
import { memoryRecord } from '../test-fixtures'
import { flatSpots, layout, threadBetween } from './hive/flatComb'
import { cellsOf, connectedOf, folderOf, kindOf, type Look, OTHER, placesOf, seated, WHOLE } from './places'

const at = (id: string, path: string | null, over: Partial<MemoryRecord> = {}) =>
  memoryRecord(id, { source: path === null ? null : { path, start: 1, end: 1 }, ...over })
const look = (over: Partial<Look> = {}): Look => ({
  open: null,
  near: [],
  place: null,
  hit: () => true,
  now: new Date('2026-10-06T10:00:00Z').getTime(),
  most: 42,
  ...over,
})
const names = (records: MemoryRecord[], past?: MemoryRecord[]) => placesOf(records, past).map(place => place.name)

test('a sentence stands in the folder of its file, whichever way the path is written; without one, in the whole project', () => {
  const folder = (path: string | null) => folderOf(at('a', path))
  expect(folder('api/import/reader.py')).toBe('api/import')
  expect(folder('api\\import\\reader.py')).toBe('api/import')
  expect(folder('./api/import/reader.py')).toBe('api/import')
  expect(folder('settings.txt')).toBe(WHOLE)
  expect(folder(null)).toBe(WHOLE)
})

test('the folders stand by name; one whose last sentence went keeps its cell, dark, and moves no other', () => {
  const [a, b, c] = [at('a', 'web/a.ts'), at('b', 'api/b.py'), at('c', 'docs/c.md')]
  expect(names([a, b, c])).toEqual([WHOLE, 'api', 'docs', 'web'])
  expect(names([a, b], [c])).toEqual([WHOLE, 'api', 'docs', 'web'])
  const dark = cellsOf(placesOf([a, b], [c]), look())[2]
  expect(dark).toMatchObject({ name: 'docs', count: 0, level: 0, bright: 0, lights: [] })
})

test('more than fifteen places: those with the most sentences, and the others together', () => {
  const twenty = Array.from({ length: 20 }, (_, n) => at(`n${n}`, `f${String(n).padStart(2, '0')}/x.ts`))
  const fuller = [at('more', 'f19/y.ts'), ...twenty]
  const places = placesOf(fuller)
  expect(places).toHaveLength(15)
  expect(places[0]).toEqual({ name: WHOLE, records: [] })
  expect(places.at(-1)!.name).toBe(OTHER)
  expect(places.some(place => place.name === 'f19')).toBe(true)
  // no sentence is lost, and none stands twice
  expect(
    places
      .flatMap(place => place.records)
      .map(record => record.id)
      .sort(),
  ).toEqual(fuller.map(record => record.id).sort())
  // fourteen folders still have a cell each
  expect(names(twenty.slice(0, 14))).not.toContain(OTHER)
  expect(names(twenty.slice(0, 15))).toHaveLength(15)
})

test('a light keeps its place whatever is chosen: only one past the most takes one of the last', () => {
  const many = Array.from({ length: 50 }, (_, n) =>
    at(`n${n}`, null, n === 30 ? { source_state: 'changed' } : undefined),
  )
  const seats = seated(many, 42, new Set()).map(record => record.id)
  expect(seats).toHaveLength(42)
  expect(seats[0]).toBe('n30') // (to look at again: always seen)
  expect(seated(many, 42, new Set(['n3', 'n7'])).map(record => record.id)).toEqual(seats)
  const beyond = seated(many, 42, new Set(['n3', 'n48', 'n49'])).map(record => record.id)
  expect(beyond.slice(0, 40)).toEqual(seats.slice(0, 40))
  expect(beyond.slice(40).sort()).toEqual(['n48', 'n49'])
  const spots = (over: Partial<Look>) =>
    new Map(cellsOf(placesOf(many), look(over))[0].lights.map(({ id, x, y }) => [id, [x, y]]))
  const [still, chosen] = [spots({}), spots({ open: 'n5', near: ['n9'] })]
  for (const [id, spot] of still) expect(chosen.get(id)).toEqual(spot)
  // all of them inside their cell
  for (const [x, y] of still.values()) expect(Math.hypot(x, y)).toBeLessThan(0.7)
})

test('a chosen sentence marks its cell and those it goes with; the rest dims, and so does what a search leaves out', () => {
  const [a, b, c] = [at('a', 'api/x.py'), at('b', 'web/x.ts'), at('c', 'web/y.ts')]
  const places = placesOf([a, b, c])
  const [, api, web] = cellsOf(places, look({ open: 'a', near: ['b'], place: 'web' }))
  expect([api.chosen, web.chosen]).toEqual([true, false])
  expect(api.lights[0].mark).toBe('chosen')
  expect(web.lights.map(({ id, mark, dim }) => [id, mark, dim])).toEqual([
    ['b', 'near', false],
    ['c', null, true],
  ])
  const found = cellsOf(places, look({ hit: record => record.id === 'c' }))
  expect(found.map(({ hits, count, dim }) => [hits, count, dim])).toEqual([
    [0, 0, false],
    [0, 1, true],
    [1, 2, false],
  ])
})

test('what a light tells: learned, yours, one to look at again, one that is not in the project yet', () => {
  const stale = at('a', 'x.py', { source_state: 'changed' })
  expect(kindOf(memoryRecord('a'))).toBe('learned')
  expect(kindOf(memoryRecord('a', { origin: 'user' }))).toBe('yours')
  expect(kindOf({ ...stale, origin: 'user' })).toBe('look')
  expect(kindOf({ ...stale, not_in_project: true })).toBe('away')
})

test('connections are those on record, as far as their sentences are here', () => {
  const [a, b] = [
    memoryRecord('a', {
      connected: [
        { id: 'b', why: 'chat' },
        { id: 'gone', why: 'file' },
      ],
    }),
    memoryRecord('b'),
  ]
  expect(connectedOf(a, [a, b])).toEqual([{ record: b, why: 'chat' }])
  expect(connectedOf(null, [a, b])).toEqual([])
})

test('the flat comb fills its place, never past an edge, and a line begins at its light', () => {
  for (const [width, height] of [
    [298, 330],
    [730, 630],
    [1600, 900],
  ])
    for (const count of [1, 2, 7, 15]) {
      const comb = layout(count, width, height)
      const edges = Array.from({ length: count }, (_, i) => comb.at(Math.floor(i / comb.per), i % comb.per))
      for (const { x, y } of edges) {
        expect(x - comb.r * 0.87, `${count} in ${width}`).toBeGreaterThanOrEqual(0)
        expect(x + comb.r * 0.87).toBeLessThanOrEqual(width)
        expect(y - comb.r).toBeGreaterThanOrEqual(0)
        expect(y + comb.r).toBeLessThanOrEqual(height)
      }
      expect(comb.r).toBeGreaterThan(30) // (a finger finds it)
    }
  const cells = cellsOf(placesOf([at('a', 'api/x.py'), at('b', 'web/x.ts')]), look({ open: 'a', near: ['b'] }))
  const { lights } = flatSpots(cells, layout(cells.length, 700, 600))
  const [from, to] = [lights.get('a')!.at, lights.get('b')!.at]
  const [x, y] = /^M(\S+) (\S+)Q/
    .exec(threadBetween(from, to, 8))!
    .slice(1)
    .map(Number)
  expect(Math.hypot(x - from[0], y - from[1])).toBeCloseTo(8)
})
