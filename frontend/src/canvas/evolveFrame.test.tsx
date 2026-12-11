import { cleanup } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { ChatTeamState } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { deriveGraph } from './deriveGraph'
import { foldGraph } from './foldGraph'
import { JUDGE_GAP, layoutGraph, NODE_W, ROW_GAP, TEAM_FOOT } from './layout'
import { along, type Drawn, drawScene, evolved } from './scenes.fixtures'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

type Judged = NonNullable<ChatTeamState['judge_rounds']>[number]
const NAMES = Object.fromEntries(Array.from({ length: 8 }, (_, i) => [`c${i + 1}`, i ? `Coder ${i + 1}` : 'Coder']))
const judged = (read: string[], kept: string | null): Judged => ({
  read,
  kept,
  names: NAMES,
  asked: true,
  model: 'Local · fake-qwen',
  readings: [Object.fromEntries(read.map(id => [id, 90])), Object.fromEntries(read.map(id => [id, 92]))],
  line: null,
})

/**
 * The owner's picture of 11 Dec: an Evolve of four passes of two Coders (c1 c2 … c7 c8), a Judge reading each of the first
 * three rounds - the work kept too -, the left one picked, round 3's pick not beating round 2's, which went on into round 4.
 */
function threeRounds(): ConvState {
  const state = evolved()
  const web = structuredClone(state.conversation.teams[0])
  const more = ['c5', 'c6', 'c7', 'c8']
  web.state.agents.push(...more)
  web.state.passes.push({ part: 'build', agents: ['c5', 'c6'] }, { part: 'build', agents: ['c7', 'c8'] })
  web.state.steps[0].round = 3
  web.state.judge_rounds = [
    judged(['c1', 'c2'], null),
    judged(['c3', 'c4', 'c1'], 'c1'),
    judged(['c5', 'c6', 'c3'], 'c3'),
  ]
  web.state.pick_rounds = [
    { agent: 'c1', by: 'user', goes_on: 'c1' },
    { agent: 'c3', by: 'judge', goes_on: 'c3' },
    { agent: 'c5', by: 'user', goes_on: 'c3' },
  ]
  const like = state.agents.find(a => a.id === 'c4')!
  return {
    ...state,
    conversation: { ...state.conversation, teams: [web] },
    runs: state.runs.map(run => ({ ...run, teams: [web] })),
    agents: [...state.agents, ...more.map(id => ({ ...like, id, name: NAMES[id] }))],
  }
}

const OPEN = Object.fromEntries([0, 1, 2].map(n => [`round:team:r:web:build:${n}`, true]))
type P = [number, number]

/** A path's points every `step` px along it (`along` gives its corners and curves; this, evenly between them). */
function every(d: string, step = 3): P[] {
  const corners = along(d)
  const out: P[] = corners.slice(0, 1)
  for (const [k, [x, y]] of corners.entries()) {
    if (!k) continue
    const [px, py] = corners[k - 1]
    const n = Math.max(1, Math.floor(Math.hypot(x - px, y - py) / step))
    for (let i = 1; i <= n; i++) out.push([px + ((x - px) * i) / n, py + ((y - py) * i) / n])
  }
  return out
}

/**
 * What is wrong with a frame's lines (the e2e's checks, on jsdom's drawing): one through a card not its own; two of other ends -
 * not one card's fork, nor a join into one card - on top of each other for more than 24 px; one along the strip over a
 * finished frame's foot, where its done line is written.
 */
function faults({ nodes, edges }: Drawn): string[] {
  const frame = nodes.find(n => n.kind === 'team')!
  const cards = nodes.filter(n => n.kind !== 'team' && !n.parent && n.x >= frame.x && n.x < frame.x + frame.width)
  const ours = edges
    .filter(e => cards.some(c => c.id === e.source || c.id === e.target))
    .map(e => ({ ...e, points: every(e.d) }))
  const low = Math.max(...cards.map(c => c.y + c.height))
  const foot = frame.y + frame.height - TEAM_FOOT
  const found: string[] = []
  for (const e of ours) {
    for (const c of cards.filter(one => one.id !== e.source && one.id !== e.target))
      if (e.points.some(([x, y]) => x > c.x + 2 && x < c.x + c.width - 2 && y > c.y + 2 && y < c.y + c.height - 2))
        found.push(`${e.id} through ${c.id}`)
    if (e.points.some(([, y]) => y > low + 2 && y < foot)) found.push(`${e.id} along the foot`)
  }
  for (const [i, a] of ours.entries())
    for (const b of ours.slice(i + 1)) {
      if (a.source === b.source || a.target === b.target) continue
      const near = a.points.filter(([x, y]) => b.points.some(([u, v]) => Math.hypot(x - u, y - v) < 8)).length
      if (near * 3 > 24) found.push(`${a.id} on ${b.id} for ${near * 3}px`)
    }
  return found
}

test('an Evolve of three rounds opened (the owner’s, 11 Dec): no line through a card, on another, or along the foot', async () => {
  expect(faults(await drawScene(threeRounds(), OPEN))).toEqual([])
})

test('a Judge under the pair it read stands centred under it, a row’s gap under the cards, room for two lines over the next round', () => {
  const g = foldGraph(deriveGraph(threeRounds()), OPEN)
  const { positions } = layoutGraph(g.nodes, g.edges)
  for (const [a, b, judge, next] of [
    ['c1', 'c2', 'c1', 'round:team:r:web:build:1'],
    ['c3', 'c4', 'c3', 'round:team:r:web:build:2'],
    ['c5', 'c6', 'c5', 'agent:c7'],
  ]) {
    const [left, right, j] = [positions[`agent:${a}`], positions[`agent:${b}`], positions[`judge:team:r:web:${judge}`]]
    expect(j.x + NODE_W / 2, judge).toBe((left.x + right.x + NODE_W) / 2)
    expect(j.y - (left.y + 80), judge).toBeGreaterThanOrEqual(ROW_GAP)
    expect(positions[next].y - (j.y + 80), judge).toBeGreaterThanOrEqual(JUDGE_GAP)
  }
})
