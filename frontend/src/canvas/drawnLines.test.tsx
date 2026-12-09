import { cleanup } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { deriveGraph } from './deriveGraph'
import { foldGraph } from './foldGraph'
import { checksInWays, footOf } from './checksWays'
import { crosses, frameLine, layoutGraph, NODE_H, NODE_W, TEAM_FOOT, wallsOf } from './layout'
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
  twoFrames,
  underCards,
} from './scenes.fixtures'

type Box = { x: number; y: number; width: number; height: number }

// The owner's pictures (9 Dec): lines ran behind cards - a round's line into the cards under it stepped back behind them, the
// candidates' lines into Checks left by their foot -, and in a turn with no recipe the Checks box was joined to nothing.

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
    ['the Orchestrator alone', plain(), {}],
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
    expect(drawn.edges.length, name).toBeGreaterThan(1)
    found.push(...underCards(drawn).map(one => `${name}: ${one}`))
    cleanup()
    vi.restoreAllMocks()
  }
  expect(found).toEqual([])
})

test('Evolve: both candidates go into Checks on one trunk, the one with its right side free out of it', async () => {
  const { edges } = await drawScene(evolved())
  const into = edges.filter(e => e.target === 'checks:r').sort((a, b) => a.source.localeCompare(b.source))
  expect(into.map(e => e.source)).toEqual(['agent:c3', 'agent:c4'])
  const corners = (d: string) => [...d.matchAll(/(-?[\d.]+)[ ,](-?[\d.]+)/g)].map(m => [Number(m[1]), Number(m[2])])
  const [c3, c4] = into.map(e => corners(e.d))
  // (Up or down one trunk, then in on one last leg.)
  expect(c3.slice(-2)).toEqual(c4.slice(-2))
  expect(c3.at(-3)![0]).toBe(c4.at(-3)![0])
  // Coder 4 leaves by its right side: its first leg goes right.
  expect(c4[1][0]).toBeGreaterThan(c4[0][0])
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

test('Checks or a candidate dragged: the lines into Checks follow it, and still go round every card', () => {
  const g = foldGraph(deriveGraph(evolved()), {})
  const { positions, sizes } = layoutGraph(g.nodes, g.edges)
  const at = (id: string) => ({ ...positions[id], ...(sizes[id] ?? { width: NODE_W, height: NODE_H }) })
  const [c3, c4] = [at('agent:c3'), at('agent:c4')]
  // In its frame: Checks dragged lower, below the row's level; Coder 4 dragged down out of its row.
  const box = at('checks:r')
  const frame = at('team:r:web')
  for (const moved of [
    { 'checks:r': { ...box, x: box.x - 20, y: frame.y + frame.height - box.height - 10 } },
    { 'agent:c4': { ...c4, y: c3.y + 50 } },
  ] as Record<string, Box>[]) {
    const rect = (id: string) => moved[id] ?? at(id)
    const ways = checksInWays(g.nodes, g.edges, rect, id => !!positions[id])
    expect(ways.map(w => w.source).sort()).toEqual(['agent:c3', 'agent:c4'])
    const cards = g.nodes.filter(n => !n.parent && n.kind !== 'team' && positions[n.id]).map(n => rect(n.id))
    const inset = cards.map(b => ({ x: b.x + 1, y: b.y + 1, width: b.width - 2, height: b.height - 2 }))
    for (const { points, target } of ways) {
      const t = rect(target)
      const end = points[points.length - 1]
      expect(end.x >= t.x && end.x <= t.x + t.width && end.y >= t.y && end.y <= t.y + t.height).toBe(true)
      for (const [p, q] of points.slice(1).map((q, k) => [points[k], q]))
        expect(crosses({ x1: p.x, y1: p.y, x2: q.x, y2: q.y }, inset)).toBe(false)
    }
  }
})

test('a turn with no recipe: Checks is joined to whose work it checked, and shows no dot that joins nothing', async () => {
  for (const [name, state, from] of [
    ['the Orchestrator alone', plain(), ['agent:r']],
    ['a Docs writer', plain(true), ['agent:dw']],
    ['a fix round', fixRound(), ['agent:c1']],
    ['both changed files', plain(true, true), ['agent:r', 'agent:dw']],
  ] as const) {
    const { edges } = await drawScene(state)
    expect(
      edges.filter(e => e.target === 'checks:r').map(e => e.source),
      name,
    ).toEqual(from)
    // Nothing comes after it in such a turn: no dot on its right.
    const out = document.querySelector('.react-flow__node[data-id="checks:r"] .react-flow__handle-right.source')
    expect(out?.classList.contains('found-handle'), name).toBe(true)
    cleanup()
    vi.restoreAllMocks()
  }
})

/** A line's corners as drawn: [x, y] each. */
const cornersOf = (d: string) => [...d.matchAll(/(-?[\d.]+)[ ,](-?[\d.]+)/g)].map(m => [Number(m[1]), Number(m[2])])

/**
 * The lines into Checks: those that start at a dot where another line comes in - the Orchestrator's arrow, a round's line - or
 * where the Scout's starts (several leaving one dot is how React Flow fans them: 9 Dec), and whether they all come in on one
 * last leg.
 */
function intoChecks({ edges }: Drawn) {
  const into = edges.filter(e => e.target === 'checks:r')
  const ends = edges
    .filter(e => e.target !== 'checks:r')
    .flatMap(e => [cornersOf(e.d).at(-1)!, ...(/edge-straight/.test(e.cls) ? [cornersOf(e.d)[0]] : [])])
  const shared = (p: number[]) => ends.some(q => Math.abs(p[0] - q[0]) < 1 && Math.abs(p[1] - q[1]) < 1)
  // (The same last corner, come to the same way: on one leg in, one line over the other.)
  const legIn = (c: number[][]) => [
    c.at(-1),
    Math.sign(c.at(-1)![0] - c.at(-2)![0]),
    Math.sign(c.at(-1)![1] - c.at(-2)![1]),
  ]
  const last = new Set(into.map(e => JSON.stringify(legIn(cornersOf(e.d)))))
  return {
    lines: into.length,
    atAnother: into.filter(e => shared(cornersOf(e.d)[0])).map(e => e.id),
    lastLegs: last.size,
  }
}

test('the review (9 Dec): no line into Checks leaves by a dot another line of its card uses, and all come in on one last leg', async () => {
  for (const [name, state, lines] of [
    ['Evolve', evolved(), 2],
    ['three candidates', threeCandidates(), 3],
    ['four candidates', candidates(4), 4],
    ['five candidates', candidates(5), 5],
    ['two frames, the first frame’s own line in too', twoFrames(), 3],
    ['four writers in a column', column(), 4],
    ['a helper of the Docs writer', helper(), 1],
    ['the Orchestrator and a Docs writer both changed files', plain(true, true), 2],
    ['a recipe finished, two reviews at once', qualityDone(), 2],
  ] as [string, ReturnType<typeof evolved>, number][]) {
    expect(intoChecks(await drawScene(state)), name).toEqual({ lines, atAnother: [], lastLegs: 1 })
    cleanup()
    vi.restoreAllMocks()
  }
})

test('Checks dragged out of its frame: the candidates are still joined to it, round every card', () => {
  const g = foldGraph(deriveGraph(evolved()), {})
  const { positions, sizes } = layoutGraph(g.nodes, g.edges)
  const at = (id: string) => ({ ...positions[id], ...(sizes[id] ?? { width: NODE_W, height: NODE_H }) })
  const [box, frame] = [at('checks:r'), at('team:r:web')]
  for (const moved of [
    { ...box, x: frame.x + frame.width + 60, y: frame.y + frame.height + 60 },
    { ...box, x: frame.x + 100, y: frame.y + frame.height + 80 },
  ]) {
    const rect = (id: string) => (id === 'checks:r' ? moved : at(id))
    const ways = checksInWays(g.nodes, g.edges, rect, id => !!positions[id])
    expect(ways.map(w => w.source).sort()).toEqual(['agent:c3', 'agent:c4'])
    const cards = g.nodes.filter(n => !n.parent && n.kind !== 'team' && positions[n.id]).map(n => rect(n.id))
    const inset = cards.map(b => ({ x: b.x + 1, y: b.y + 1, width: b.width - 2, height: b.height - 2 }))
    for (const { points } of ways)
      for (const [p, q] of points.slice(1).map((q, k) => [points[k], q]))
        expect(crosses({ x1: p.x, y1: p.y, x2: q.x, y2: q.y }, inset)).toBe(false)
  }
})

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

test('a turn with no recipe: an agent that failed, or whose change was undone, gets no arrow into Checks', async () => {
  const failed = column(2, true)
  const undone = column(2)
  undone.fileChanges[1] = { ...undone.fileChanges[1], status: 'reverted' }
  const nobody = column(1, false)
  nobody.agents[1] = { ...nobody.agents[1], status: 'failed' }
  for (const [name, state, from] of [
    ['the second failed', failed, ['agent:w0']],
    ['the second one’s change reverted', undone, ['agent:w0']],
    // (No change of one that worked: as before, the Orchestrator's own agents that worked - none -, else the Orchestrator.)
    ['the only writer failed', nobody, ['agent:r']],
  ] as [string, ReturnType<typeof evolved>, string[]][]) {
    const { edges } = await drawScene(state)
    expect(
      edges.filter(e => e.target === 'checks:r').map(e => e.source),
      name,
    ).toEqual(from)
    cleanup()
    vi.restoreAllMocks()
  }
})

// The routed lines of a frame on d1aacb58 (the base of this branch), not into Checks: recorded from its `frameLine`.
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

test('the review (9 Dec): the Orchestrator’s own arrow into Checks leaves by its right with its spawn lines, not round over its header', async () => {
  const { nodes, edges } = await drawScene(plain(true, true))
  const top = Math.min(...nodes.map(n => n.y))
  const line = edges.find(e => e.id === 'agent:r>checks:r')!
  expect(Math.min(...cornersOf(line.d).map(([, y]) => y))).toBeGreaterThanOrEqual(top)
  const lead = nodes.find(n => n.id === 'agent:r')!
  expect(cornersOf(line.d)[0]).toEqual([lead.x + lead.width, lead.y + lead.height / 2])
})
