import { Vector3 } from 'three'
import { expect, test } from 'vitest'
import { MOST_PLACES } from '../places'
import { CELLS, ROUND, ROWS, SEATS, sideAt } from './body'
import { wayOver } from './threads'

test('every folder has a cell of its own, the first at the front', () => {
  expect(CELLS).toHaveLength(ROWS.length * ROUND)
  expect(new Set(SEATS).size).toBe(CELLS.length)
  expect(CELLS.length).toBeGreaterThan(MOST_PLACES)
  const seats = SEATS.slice(0, MOST_PLACES).map(seat => CELLS[seat])
  expect(seats[0].out.z).toBeGreaterThan(0.9)
  // most of them seen before one turns it, and large enough to read a name in
  expect(seats.filter(cell => cell.out.z > 0.3).length).toBeGreaterThanOrEqual(10)
  for (const cell of seats) expect(cell.size).toBeGreaterThan(0.6)
})

test('two cells never lie over each other', () => {
  for (const [i, a] of CELLS.entries())
    for (const b of CELLS.slice(i + 1)) expect(a.middle.distanceTo(b.middle)).toBeGreaterThan(0.8 * (a.size + b.size))
})

test('a line begins and ends at its lights, and goes over the hive, never through it', () => {
  const lifted = (at: number) => CELLS[at].middle.clone().addScaledVector(CELLS[at].out, 0.3)
  for (const [from, to] of [
    [SEATS[0], SEATS[1]],
    [SEATS[0], SEATS[14]],
    [SEATS[2], SEATS[60]],
  ].map(ends => ends.map(lifted))) {
    const way = wayOver(from, to)
    expect(way[0].distanceTo(from)).toBeLessThan(1e-6)
    expect(way.at(-1)!.distanceTo(to)).toBeLessThan(1e-6)
    for (const { x, y, z } of way.slice(1, -1))
      expect(new Vector3(x, 0, z).distanceTo(new Vector3())).toBeGreaterThanOrEqual(sideAt('y', y).r)
  }
})
