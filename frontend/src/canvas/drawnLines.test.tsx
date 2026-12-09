import { cleanup } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { deriveGraph } from './deriveGraph'
import { foldGraph } from './foldGraph'
import { checksInWays, crosses, layoutGraph, NODE_H, NODE_W } from './layout'
import { drawScene, evolved, fixRound, plain, quality, underCards } from './scenes.fixtures'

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
  ] as const) {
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
