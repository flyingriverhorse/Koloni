import { Euler, Vector3 } from 'three'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { MOST_PLACES } from '../places'
import { CELLS, ROUND, ROWS, SEATS, sideAt, STEP } from './body'
import { wayOver } from './threads'
import { keepInSight, listen, makeLate, makeTurning, runOn, stepTo } from './turning'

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

test.each([
  [1, 0],
  [3, 2.1],
  [12, -2.4],
  [MOST_PLACES, Math.PI],
])('of %i folders, one is in sight once looked at closer, the hive turned by %f before', (many, yaw) => {
  const open = SEATS.slice(0, many).map(seat => CELLS[seat])
  const turning = Object.assign(makeTurning(), { yaw })
  for (const zoom of [1.2, 1.45, 2, 2.6, 3]) {
    turning.toZoom = zoom
    keepInSight(turning, open, 1.15)
  }
  const [yawed, half] = [turning.to?.yaw ?? turning.yaw, 3.6 / 3]
  const seen = open.filter(({ middle }) => {
    const { x, y, z } = middle.clone().applyEuler(new Euler(turning.pitch, yawed, 0))
    return z > 0 && Math.abs(x) < half * 1.15 && Math.abs(y - turning.toY) < half
  })
  expect(seen).not.toEqual([])
})

test('looked at closer where a folder is in sight already, the hive stays as it is turned', () => {
  const turning = Object.assign(makeTurning(), { yaw: 0.1, toZoom: 1.45 })
  keepInSight(turning, [CELLS[SEATS[0]]], 1.15)
  expect(turning.to).toBeNull()
})

test.each([1, -1])('a step to a side (%i) ends before an open cell, however far the next one is', way => {
  const open = [CELLS[SEATS[0]]]
  for (const zoom of [1, 3]) {
    const turning = Object.assign(makeTurning(), { yaw: 0.4, toZoom: zoom })
    for (let press = 0; press < 12; press++) {
      const before = turning.yaw
      turning.yaw = stepTo(turning, open, way)
      expect((before - turning.yaw) * way).toBeGreaterThan(0.5)
      expect(Math.cos(turning.yaw + open[0].turn)).toBeGreaterThan(Math.cos(1 / zoom) - 1e-9)
    }
  }
  // with nothing open it only turns
  expect(stepTo(makeTurning(), [], way)).toBeCloseTo(makeTurning().yaw - way * STEP * 1.5)
})

test('only frames that come late one after another say that the hive is too slow here', () => {
  const late = makeLate()
  expect([...Array(7).fill(300), 16, ...Array(7).fill(300)].some(late)).toBe(false)
  expect(late(300)).toBe(true)
  expect(late(300)).toBe(false)
})

beforeEach(() => vi.stubGlobal('matchMedia', () => ({ matches: false })))
afterEach(() => vi.unstubAllGlobals())

/** The hive under the hand, in a box of 600 by 600. */
function held() {
  const host = document.createElement('div')
  Object.defineProperties(host, { clientHeight: { value: 600 }, setPointerCapture: { value: () => {} } })
  const cell = host.appendChild(document.createElement('button'))
  const pressed = vi.fn()
  cell.addEventListener('click', pressed)
  const turning = Object.assign(makeTurning(), { yaw: 0, pitch: 0 })
  const zoomed = vi.fn()
  const nothing = () => {}
  listen(host, turning, { calm: false, ask: nothing, open: () => [], zoomed, closer: nothing, focused: nothing })
  const point = (type: string, x: number, buttons = 1) =>
    cell.dispatchEvent(new MouseEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: 0, buttons }))
  return { host, cell, turning, pressed, zoomed, point }
}

test('a drag turns the hive and chooses nothing; a press that hardly moves is one', () => {
  const { turning, pressed, point } = held()
  point('pointerdown', 0)
  point('pointermove', 90)
  expect(turning.yaw).toBeGreaterThan(0.3)
  point('pointerup', 90, 0)
  point('click', 90, 0)
  expect(pressed).not.toHaveBeenCalled()
  // let go of, it runs on
  expect(turning).toMatchObject({ held: false })
  expect(runOn(turning)).toBe(true)
  const yaw = turning.yaw
  point('pointerdown', 0)
  point('pointermove', 3)
  point('pointerup', 3, 0)
  point('click', 3, 0)
  expect(pressed).toHaveBeenCalledOnce()
  expect(turning.yaw).toBe(yaw)
})

test('a button let go of outside the hive ends the drag, though nobody told it', () => {
  const { turning, point } = held()
  point('pointerdown', 0)
  point('pointermove', 60, 0)
  point('pointermove', 90, 0)
  expect(turning).toMatchObject({ yaw: 0, held: false })
})

test('the wheel looks closer and further, an arrow key turns', () => {
  const { cell, turning, zoomed } = held()
  const wheel = (deltaY: number) =>
    cell.dispatchEvent(new WheelEvent('wheel', { deltaY, bubbles: true, cancelable: true }))
  expect(wheel(-150)).toBe(false) // (the page does not scroll)
  expect(turning.toZoom).toBeGreaterThan(1.3)
  expect(zoomed).toHaveBeenLastCalledWith(turning.toZoom)
  for (let i = 0; i < 9; i++) wheel(-150)
  expect(turning.toZoom).toBe(3)
  for (let i = 0; i < 9; i++) wheel(150)
  expect(turning.toZoom).toBe(1)
  cell.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowRight', bubbles: true }))
  expect(turning.to!.yaw).toBeLessThan(0)
  turning.to = null
  cell.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }))
  expect(turning.to!.yaw).toBeGreaterThan(0)
})
