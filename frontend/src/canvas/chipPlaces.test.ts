import { describe, expect, test } from 'vitest'
import { Position } from '@xyflow/react'
import { type ChipLine, ChipBoard, chipPlaces, outerSpot, type Pt, pointsOf } from './chipPlaces'
import { lanePath } from './edges'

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

  test('a path as edges.tsx writes it: points on the line drawn - a curve read along it, never its controls', () => {
    const points = pointsOf('M1774,767L1797,767Q 1802,767 1802,772L1802 956')
    expect(points[0]).toEqual({ x: 1774, y: 767 })
    expect(points.at(-1)).toEqual({ x: 1802, y: 956 })
    expect(points).not.toContainEqual({ x: 1802, y: 767 }) // (the corner's control point)
    // A frame's arc (`arcPath`, a C curve out and back): every point within the curve's hull, none on its far controls.
    const arc = pointsOf('M 100 200 C 140 200, 140 120, 100 120 L 40 120')
    expect(Math.max(...arc.map(p => p.x))).toBeLessThan(140)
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

// The same scene, drawn as edges.tsx draws it now (the owner's, 10 Dec): the Orchestrator's two lines into the cards' left
// sides; the talk between the two, one under the other, a bracket round their right side.
type Rect = { x: number; y: number; width: number; height: number }
const CARDS: Rect[] = [
  { x: 1389, y: 698, width: 385, height: 140 }, // Orchestrator
  { x: 1896, y: 698, width: 385, height: 140 }, // Coder
  { x: 1896, y: 887, width: 385, height: 140 }, // Reviewer
]
const { Right, Left } = Position
const drawn = [
  { id: 'agent:o>agent:c', ends: [1774, 767, Right, 1896, 767, Left] },
  { id: 'agent:o>agent:r', ends: [1774, 767, Right, 1896, 956, Left] },
  { id: 'talk:agent:c>agent:r', ends: [2281, 767, Right, 2281, 956, Right] },
] as const
const lineOf = ({
  id,
  ends: [sourceX, sourceY, sourcePosition, targetX, targetY, targetPosition],
}: (typeof drawn)[number]) => {
  const [path, x, y] = lanePath({ sourceX, sourceY, sourcePosition, targetX, targetY, targetPosition }, { messages: 2 })
  const points = pointsOf(path)
  return { id, points, at: outerSpot(points) ?? { x, y }, width: id.startsWith('talk') ? 56 : 44, height: 24 }
}
/** How long two straight legs run on each other (along one x, or one y). */
function onEach(a: [Pt, Pt], b: [Pt, Pt]): number {
  const flat = (one: [Pt, Pt], k: 'x' | 'y') => Math.abs(one[0][k] - one[1][k]) < 0.5
  for (const [k, o] of [
    ['x', 'y'],
    ['y', 'x'],
  ] as const)
    if (flat(a, k) && flat(b, k) && Math.abs(a[0][k] - b[0][k]) < 2) {
      const [lo, hi] = [
        Math.max(Math.min(a[0][o], a[1][o]), Math.min(b[0][o], b[1][o])),
        Math.min(Math.max(a[0][o], a[1][o]), Math.max(b[0][o], b[1][o])),
      ]
      return Math.max(0, hi - lo)
    }
  return 0
}
const legs = (points: Pt[]) => points.slice(1).map((p, at) => [points[at], p] as [Pt, Pt])

test('two one under the other that talked: a bracket on their right, on no line of their opener, its count clear of every card and count', () => {
  const lines = drawn.map(lineOf)
  const talk = lines.find(one => one.id.startsWith('talk'))!
  for (const opener of lines.filter(one => one !== talk))
    for (const a of legs(talk.points)) for (const b of legs(opener.points)) expect(onEach(a, b), opener.id).toBe(0)
  // The bracket: right of both cards, as far out as a frame's arc goes.
  expect(Math.min(...talk.points.map(p => p.x))).toBeGreaterThanOrEqual(2281)
  // Its count in the middle of that leg, a few px clear of both cards.
  expect(Math.abs(talk.at.x - 2321)).toBeLessThan(1)
  expect(Math.abs(talk.at.y - 861.5)).toBeLessThan(2)
  const places = chipPlaces(lines)
  const boxes = lines.map(one => ({ ...places[one.id], width: one.width, height: one.height }))
  const inside = (b: (typeof boxes)[number], c: Rect) =>
    b.x + b.width / 2 > c.x &&
    b.x - b.width / 2 < c.x + c.width &&
    b.y + b.height / 2 > c.y &&
    b.y - b.height / 2 < c.y + c.height
  for (const [i, b] of boxes.entries()) {
    // (The talk's count: clear of every card. The Orchestrator's sit where React Flow puts them, by its bend.)
    if (lines[i] === talk) expect(CARDS.filter(c => inside(b, c))).toEqual([])
    for (const other of boxes.slice(i + 1))
      expect(inside(b, { ...other, x: other.x - other.width / 2, y: other.y - other.height / 2 })).toBe(false)
  }
})
