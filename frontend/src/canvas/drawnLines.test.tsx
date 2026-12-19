import { cleanup } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { deriveGraph } from './deriveGraph'
import { foldGraph } from './foldGraph'
import { footOf, frameLine, layoutGraph, NODE_H, NODE_W, TEAM_FOOT, wallsOf } from './layout'
import {
  candidates,
  column,
  drawScene,
  type Drawn,
  evolved,
  fixRound,
  helper,
  plain,
  quality,
  qualityDone,
  threeCandidates,
  underCards,
} from './scenes.fixtures'

// The owner's pictures (9 Dec): lines ran behind cards - a round's line into the cards under it stepped back behind them.
// (The Checks box they also showed is gone in 0.2.2, with Checked.)

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

test('no line runs behind a card - nor behind its own ends, past where it meets them - as React Flow and edges.tsx draw them', async () => {
  const found: string[] = []
  for (const [name, state, folds] of [
    ['Evolve', evolved(), {}],
    ['Evolve, its round opened', evolved(), { 'round:team:r:web:build:0': true }],
    ['Evolve, its frame folded', evolved(), { 'team:r:web': false }],
    ['a recipe at work', quality(), {}],
    ['a Docs writer', plain(true), {}],
    ['a fix round', fixRound(), {}],
    ['the Orchestrator and a Docs writer both changed files', plain(true, true), {}],
    ['three candidates', threeCandidates(), {}],
    ['three candidates, their round opened', threeCandidates(), { 'round:team:r:web:build:0': true }],
    ['a recipe finished, two reviews at once its last step', qualityDone(), {}],
    ['four writers in a column', column(), {}],
    ['a helper of the Docs writer changed the file', helper(), {}],
  ] as [string, ReturnType<typeof evolved>, Record<string, boolean>][]) {
    const drawn = await drawScene(state, folds)
    expect(drawn.edges.length, name).toBeGreaterThan(0)
    found.push(...underCards(drawn).map(one => `${name}: ${one}`))
    cleanup()
    vi.restoreAllMocks()
  }
  expect(found).toEqual([])
})

test('a line through the strip between a round and the cards under it runs down its middle, not 2 px over a card', async () => {
  const { nodes, edges } = await drawScene(evolved(), { 'round:team:r:web:build:0': true })
  const [round, coder] = ['round:team:r:web:build:0', 'agent:c1'].map(id => nodes.find(n => n.id === id)!)
  const into = edges.find(e => e.id === 'work:team:r:web>agent:c2')!
  const ys = [...into.d.matchAll(/(-?[\d.]+)[ ,](-?[\d.]+)/g)].map(m => Number(m[2]))
  const strip = ys.filter(y => y > round.y + round.height && y < coder.y)
  expect(strip.length).toBeGreaterThan(0)
  for (const y of strip) expect(y).toBe((round.y + round.height + coder.y) / 2)
})

/** A line's corners as drawn: [x, y] each. */
const cornersOf = (d: string) => [...d.matchAll(/(-?[\d.]+)[ ,](-?[\d.]+)/g)].map(m => [Number(m[1]), Number(m[2])])

test('no line runs along or through a finished frame’s foot, where its done line is written', async () => {
  for (const [name, state, folds] of [
    ['Evolve', evolved(), {}],
    ['Evolve, its round opened', evolved(), { 'round:team:r:web:build:0': true }],
    ['a recipe finished', qualityDone(), {}],
  ] as [string, ReturnType<typeof evolved>, Record<string, boolean>][]) {
    const { nodes, edges } = await drawScene(state, folds)
    const frame = nodes.find(n => n.kind === 'team')!
    const foot = frame.y + frame.height - TEAM_FOOT
    // (A point of a line in the foot, or less than half a gap over its rule.)
    const low = edges.filter(e =>
      cornersOf(e.d).some(([x, y]) => x > frame.x && x < frame.x + frame.width && y > foot - 6),
    )
    expect(
      low.map(e => e.id),
      name,
    ).toEqual([])
    cleanup()
    vi.restoreAllMocks()
  }
})

// The routed lines of a frame on d1aacb58 (the base of this branch): recorded from its `frameLine`.
const BASE: [string, string, [number, number][]][] = [
  [
    'Evolve, its round opened',
    'work:team:r:web>agent:c2',
    [
      [540, 38],
      [552, 38],
      [552, 120],
      [812, 120],
      [812, 162],
      [828, 162],
    ],
  ],
  [
    'Evolve, its round opened',
    'work:agent:c1>agent:c4',
    [
      [690, 202],
      [690, 214],
      [938, 214],
      [938, 230],
    ],
  ],
  [
    'Evolve, its round opened',
    'work:agent:c2>agent:c3',
    [
      [800, 246],
      [812, 246],
      [812, 162],
      [828, 162],
    ],
  ],
  [
    'a recipe at work',
    'work:agent:dbg>agent:rv',
    [
      [1628, 218],
      [1698, 218],
    ],
  ],
  [
    'a recipe at work',
    'work:agent:dbg>agent:sr',
    [
      [1628, 218],
      [1686, 218],
      [1686, 262],
      [1930, 262],
      [1930, 218],
      [1946, 218],
    ],
  ],
  [
    'a recipe finished',
    'work:agent:dbg>agent:rv',
    [
      [1628, 218],
      [1698, 218],
    ],
  ],
  [
    'a recipe finished',
    'work:agent:dbg>agent:sr',
    [
      [1628, 218],
      [1686, 218],
      [1686, 168],
      [1930, 168],
      [1930, 218],
      [1946, 218],
    ],
  ],
  [
    'three candidates',
    'work:agent:c1>agent:c5@round:team:r:web:build:0>agent:c5',
    [
      [814, 108],
      [814, 198],
      [800, 198],
    ],
  ],
  [
    'three candidates, their round opened',
    'work:agent:c1>agent:c5',
    [
      [690, 202],
      [690, 218],
      [816, 218],
      [816, 306],
      [800, 306],
    ],
  ],
]

test('the review (9 Dec): the lanes down a narrow strip move no frame line to another way - each as on the base, within a gap', () => {
  const scenes: Record<string, [ReturnType<typeof evolved>, Record<string, boolean>]> = {
    'Evolve, its round opened': [evolved(), { 'round:team:r:web:build:0': true }],
    'a recipe at work': [quality(), {}],
    'a recipe finished': [qualityDone(), {}],
    'three candidates': [threeCandidates(), {}],
    'three candidates, their round opened': [threeCandidates(), { 'round:team:r:web:build:0': true }],
  }
  // (Which way each leg goes: right, left, down, up.)
  const ways = (points: number[][]) =>
    points
      .slice(1)
      .map((q, k) => (q[0] > points[k][0] ? 'R' : q[0] < points[k][0] ? 'L' : q[1] > points[k][1] ? 'D' : 'U'))
  for (const [scene, id, base] of BASE) {
    const [state, folds] = scenes[scene]
    const g = foldGraph(deriveGraph(state), folds)
    const { positions, sizes } = layoutGraph(g.nodes, g.edges)
    const rect = (one: string) => ({ ...positions[one], ...(sizes[one] ?? { width: NODE_W, height: NODE_H }) })
    const byId = new Map(g.nodes.map(n => [n.id, n]))
    const e = g.edges.find(one => one.id === id)!
    const frame = byId.get(e.target)!.team!
    const cards = g.nodes.filter(n => !n.parent && n.kind !== 'team' && n.team === frame && positions[n.id])
    const door = byId.get(e.source)?.kind === 'team'
    const { points } = frameLine(e, rect, door, [
      ...cards.map(n => rect(n.id)),
      ...wallsOf(rect(frame), footOf(byId.get(frame))),
    ])
    const now = (points ?? []).map(p => [p.x, p.y])
    expect(ways(now), `${scene}: ${id}`).toEqual(ways(base))
    for (const [k, [x, y]] of now.entries())
      expect(Math.abs(x - base[k][0]) + Math.abs(y - base[k][1]), `${scene}: ${id} at ${k}`).toBeLessThanOrEqual(12)
  }
})

/**
 * Two lines that run side by side closer than half a gap for longer than a gap - read as one line (the review, 9 Dec: a round's
 * line down the gap 2 px beside a candidate's line up it) -, but a fork out of one card or a join into one.
 */
function sideBySide({ edges }: Drawn): string[] {
  const legs = (d: string) =>
    cornersOf(d)
      .slice(1)
      .map((q, k, all) => [k ? all[k - 1] : cornersOf(d)[0], q])
      .filter(([p, q]) => p[0] === q[0] || p[1] === q[1])
  const near = (a: number[][], b: number[][]) => {
    const flat = a[0][1] === a[1][1]
    if (flat !== (b[0][1] === b[1][1])) return false
    const [i, j] = flat ? [0, 1] : [1, 0]
    const over =
      Math.min(Math.max(a[0][i], a[1][i]), Math.max(b[0][i], b[1][i])) -
      Math.max(Math.min(a[0][i], a[1][i]), Math.min(b[0][i], b[1][i]))
    return Math.abs(a[0][j] - b[0][j]) < 6 && over > 12
  }
  return edges.flatMap((e, k) =>
    edges
      .slice(k + 1)
      .filter(f => f.source !== e.source && f.target !== e.target)
      .filter(f => legs(e.d).some(a => legs(f.d).some(b => near(a, b))))
      .map(f => `${e.id} beside ${f.id}`),
  )
}

test('the review (9 Dec): three, four and five candidates - no two lines read as one, none along the frame’s foot', async () => {
  for (const n of [3, 4, 5]) {
    const drawn = await drawScene(candidates(n))
    expect(sideBySide(drawn), `${n} candidates`).toEqual([])
    const frame = drawn.nodes.find(one => one.kind === 'team')!
    const foot = frame.y + frame.height - TEAM_FOOT
    const low = drawn.edges.filter(e =>
      cornersOf(e.d).some(([x, y]) => x > frame.x && x < frame.x + frame.width && y > foot - 6),
    )
    expect(
      low.map(e => e.id),
      `${n} candidates`,
    ).toEqual([])
    cleanup()
    vi.restoreAllMocks()
  }
})
