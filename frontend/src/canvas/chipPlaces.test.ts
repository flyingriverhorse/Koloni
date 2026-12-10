import { describe, expect, test } from 'vitest'
import { type ChipLine, ChipBoard, chipPlaces, cornersOf, outerSpot, type Pt } from './chipPlaces'

/** How far a point is from a line through its corners. */
function off(points: Pt[], p: Pt): number {
  let best = Infinity
  for (let at = 0; at < points.length - 1; at++) {
    const [a, b] = [points[at], points[at + 1]]
    const long = Math.hypot(b.x - a.x, b.y - a.y) || 1
    const t = Math.max(0, Math.min(1, ((p.x - a.x) * (b.x - a.x) + (p.y - a.y) * (b.y - a.y)) / long ** 2))
    best = Math.min(best, Math.hypot(a.x + (b.x - a.x) * t - p.x, a.y + (b.y - a.y) * t - p.y))
  }
  return best
}

const box = (p: Pt, line: ChipLine) => ({ x: p.x, y: p.y, w: line.width, h: line.height })
const meet = (a: ReturnType<typeof box>, b: ReturnType<typeof box>) =>
  Math.abs(a.x - b.x) < (a.w + b.w) / 2 && Math.abs(a.y - b.y) < (a.h + b.h) / 2

// The owner's screenshot of 10 Dec: the Orchestrator (left) opened a Coder and a Reviewer one under the other; the talk
// between those two goes out of the Reviewer's right, up, across the gap and into the Coder's left.
const TO_CODER: Pt[] = [
  { x: 1774, y: 767 },
  { x: 1896, y: 767 },
]
const TO_REVIEWER: Pt[] = [
  { x: 1774, y: 767 },
  { x: 1855, y: 767 },
  { x: 1855, y: 956 },
  { x: 1896, y: 956 },
]
const TALK: Pt[] = [
  { x: 2281, y: 956 },
  { x: 2322, y: 956 },
  { x: 2322, y: 861 },
  { x: 1855, y: 861 },
  { x: 1855, y: 767 },
  { x: 1896, y: 767 },
]
const line = (id: string, points: Pt[], at: Pt, width = 44): ChipLine => ({ id, points, at, width, height: 24 })

describe('where the 💬 counts sit', () => {
  test('the talk that goes round: on its right leg, not in the gap; a line that does not, none', () => {
    expect(outerSpot(TALK)).toEqual({ x: 2322, y: 908.5 })
    expect(outerSpot(TO_REVIEWER)).toBeNull()
    expect(outerSpot(TO_CODER)).toBeNull()
  })

  test('the screenshot’s three: no two over each other, each on its own line - in any order, the same places', () => {
    const lines = [
      line('agent:o>agent:c', TO_CODER, { x: 1835, y: 767 }),
      line('agent:o>agent:r', TO_REVIEWER, { x: 1855, y: 861 }),
      // (Where it sat before: at its path's middle, in the gap - on the Orchestrator's line to the Reviewer.)
      line('talk:agent:r>agent:c', TALK, { x: 1855, y: 861 }, 56),
    ]
    const places = chipPlaces(lines)
    for (const one of lines) expect(off(one.points, places[one.id]), one.id).toBeLessThan(0.5)
    const boxes = lines.map(one => box(places[one.id], one))
    for (const [i, a] of boxes.entries()) for (const b of boxes.slice(i + 1)) expect(meet(a, b)).toBe(false)
    expect(chipPlaces([...lines].reverse())).toEqual(places)
    // (With the talk on its outer leg, nothing needs to move.)
    const outer = lines.map(one => (one.id.startsWith('talk') ? { ...one, at: outerSpot(TALK)! } : one))
    expect(chipPlaces(outer)).toEqual(Object.fromEntries(outer.map(one => [one.id, one.at])))
  })

  test('a path as edges.tsx writes it: its corners', () => {
    expect(cornersOf('M1774,767L1797,767Q 1802,767 1802,772L1802 956')).toEqual([
      { x: 1774, y: 767 },
      { x: 1797, y: 767 },
      { x: 1802, y: 767 },
      { x: 1802, y: 772 },
      { x: 1802, y: 956 },
    ])
  })

  test('the board: a line put on is placed with the rest, and told; taken off, gone', () => {
    const board = new ChipBoard()
    let told = 0
    board.subscribe(() => told++)
    board.put(line('a', TO_REVIEWER, { x: 1855, y: 861 }))
    board.put(line('b', TALK, { x: 1855, y: 861 }))
    expect(board.at('a')).toEqual({ x: 1855, y: 861 })
    expect(board.at('b')).not.toEqual({ x: 1855, y: 861 })
    const was = told
    board.put(line('b', TALK, { x: 1855, y: 861 })) // (the same again: nothing)
    expect(told).toBe(was)
    board.drop('b')
    expect(board.at('b')).toBeUndefined()
  })
})
