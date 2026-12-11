import { cleanup } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { ChatTeamState } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { deriveGraph } from './deriveGraph'
import { foldGraph } from './foldGraph'
import { JUDGE_GAP, layoutGraph, NODE_H, NODE_W, ROW_GAP, TEAM_FOOT } from './layout'
import { along, type Drawn, drawScene, evolved } from './scenes.fixtures'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

type Judged = NonNullable<ChatTeamState['judge_rounds']>[number]
const nameOf = (id: string) => (id === 'c1' ? 'Coder' : `Coder ${id.slice(1)}`)
const judged = (read: string[], kept: string | null): Judged => ({
  read,
  kept,
  names: Object.fromEntries(read.map(id => [id, nameOf(id)])),
  asked: true,
  model: 'Local · fake-qwen',
  readings: [Object.fromEntries(read.map(id => [id, 90])), Object.fromEntries(read.map(id => [id, 92]))],
  line: null,
})

/**
 * The owner's pictures of 11 Dec: an Evolve of `passes` rounds of two Coders (c1 c2, c3 c4 …), a Judge reading each round -
 * the work kept of a round before too -, the left one picked, round 3's pick not beating round 2's, which went on; `running`:
 * its last round still at work, no Judge yet (the second picture), else done and picked (the first).
 */
function rounds(passes: number, running = false): ConvState {
  const state = evolved()
  const web = structuredClone(state.conversation.teams[0])
  const pair = (k: number) => [`c${2 * k + 1}`, `c${2 * k + 2}`]
  const ids = Array.from({ length: passes }, (_, k) => pair(k)).flat()
  web.state.agents = [...web.state.agents.filter(id => !id.startsWith('c')), ...ids]
  web.state.passes = Array.from({ length: passes }, (_, k) => ({ part: 'build', agents: pair(k) }))
  web.state.steps[0] = { ...web.state.steps[0], round: passes - 1, rounds: Math.max(passes, 2) }
  if (running) web.state.status = 'running'
  let kept = ''
  web.state.judge_rounds = []
  web.state.pick_rounds = []
  for (let k = 0; k < passes - (running ? 1 : 0); k++) {
    web.state.judge_rounds.push(judged([...pair(k), ...(kept ? [kept] : [])], kept || null))
    kept = k === 2 ? kept : pair(k)[0]
    web.state.pick_rounds.push({ agent: pair(k)[0], by: k % 2 ? 'judge' : 'user', goes_on: kept })
  }
  const like = state.agents.find(a => a.id === 'c4')!
  const at = (id: string) => (running && ids.indexOf(id) >= ids.length - 2 ? { status: 'running' as const } : {})
  return {
    ...state,
    conversation: { ...state.conversation, teams: [web] },
    runs: state.runs.map(run => ({ ...run, teams: [web], ...(running && { status: 'running' as const }) })),
    agents: [
      ...state.agents.filter(a => !a.id.startsWith('c')),
      ...ids.map(id => ({ ...like, id, name: nameOf(id), ...at(id) })),
    ],
  }
}

/** Every earlier round of `passes` opened. */
const opened = (passes: number) =>
  Object.fromEntries(Array.from({ length: passes - 1 }, (_, n) => [`round:team:r:web:build:${n}`, true]))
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
 * An Evolve frame's lines as drawn (the owner's, 11 Dec: one spine, no side channel): those with an end in it, and what is wrong
 * with them - a point left of its cards (in the gutter its door's fork and the rounds' lines ran down), or inside a card not
 * its own; a line round to round not straight down the pair's middle into the next round's line.
 */
function spine({ nodes, edges }: Drawn) {
  const frame = nodes.find(n => n.kind === 'team')!
  const inside = (n: { x: number; y: number }) =>
    n.x >= frame.x && n.x < frame.x + frame.width && n.y >= frame.y && n.y < frame.y + frame.height
  const cards = nodes.filter(n => n.kind !== 'team' && !n.parent && inside(n))
  const left = Math.min(...cards.map(c => c.x))
  const ours = edges.filter(e => e.target === frame.id || cards.some(c => c.id === e.source || c.id === e.target))
  const found: string[] = []
  for (const e of ours) {
    const points = every(e.d)
    if (points.some(([x, y]) => x > frame.x + 1 && x < left - 1 && y > frame.y && y < frame.y + frame.height))
      found.push(`${e.id} left of the cards`)
    for (const c of cards.filter(one => one.id !== e.source && one.id !== e.target))
      if (points.some(([x, y]) => x > c.x + 2 && x < c.x + c.width - 2 && y > c.y + 2 && y < c.y + c.height - 2))
        found.push(`${e.id} through ${c.id}`)
    const into = nodes.find(n => n.id === e.target)!
    const middle = into.x + into.width / 2
    if (e.id.startsWith('spine:') && points.some(([x]) => Math.abs(x - middle) > 2)) found.push(`${e.id} not straight`)
  }
  const kinds = {
    door: ours.filter(e => e.target === frame.id).length,
    brackets: ours.filter(e => e.target.startsWith('judge:')).length,
    spine: ours.filter(e => e.id.startsWith('spine:')).length,
    checks: ours.filter(e => e.target.startsWith('checks:')).length,
  }
  return { found, kinds, lines: ours.filter(e => !e.source.startsWith('checks:')).length }
}

test('an Evolve of four rounds opened (the owner’s, 11 Dec): its door, its brackets, its spine, one line into Checks - nothing else', async () => {
  const { found, kinds, lines } = spine(await drawScene(rounds(4), opened(4)))
  expect(found).toEqual([])
  expect(kinds).toEqual({ door: 1, brackets: 8, spine: 3, checks: 1 })
  expect(lines).toBe(1 + 8 + 3 + 1)
})

test('an Evolve folded, at work, of one round or of eleven: nothing in its gutter, nothing through a card, its spine straight', async () => {
  const cases: [string, ConvState, Record<string, boolean>, number][] = [
    ['its rounds folded', rounds(4), {}, 3],
    ['at work after two rounds, both opened', rounds(3, true), opened(3), 2],
    ['one round', rounds(1), {}, 0],
    ['eleven rounds opened', rounds(11), opened(11), 10],
  ]
  for (const [name, state, folds, steps] of cases) {
    const { found, kinds } = spine(await drawScene(state, folds))
    expect(found, name).toEqual([])
    expect(kinds.spine, name).toBe(steps)
    expect(kinds.door, name).toBe(1)
    cleanup()
    vi.restoreAllMocks()
  }
})

test('a Judge under the pair it read stands centred under it, a row’s gap under the cards, room over the next round', () => {
  const g = foldGraph(deriveGraph(rounds(4)), opened(4))
  const { positions } = layoutGraph(g.nodes, g.edges)
  for (const [a, b, next] of [
    ['c1', 'c2', 'round:team:r:web:build:1'],
    ['c3', 'c4', 'round:team:r:web:build:2'],
    ['c5', 'c6', 'round:team:r:web:build:3'],
  ]) {
    const [left, right, j] = [positions[`agent:${a}`], positions[`agent:${b}`], positions[`judge:team:r:web:${a}`]]
    expect(j.x + NODE_W / 2, a).toBe((left.x + right.x + NODE_W) / 2)
    expect(j.y - (left.y + 80), a).toBeGreaterThanOrEqual(ROW_GAP)
    expect(positions[next].y - (j.y + 80), a).toBeGreaterThanOrEqual(JUDGE_GAP)
  }
})

test('a step that ran in rounds but is no Evolve keeps its work lines, and no line of its newest round', () => {
  // (`evolved()`'s step says no rounds in all: a loop of rounds as a review's is drawn.)
  const g = deriveGraph(evolved())
  expect(g.edges.filter(e => e.id.startsWith('spine:'))).toEqual([])
  expect(g.edges.filter(e => e.id.startsWith('work:team:r:web>')).length).toBeGreaterThan(0)
  expect(g.nodes.filter(n => n.kind === 'round').length).toBe(1)
})

test('a pair of candidates that is no Evolve is laid out as on the release tip: its Judge at the column’s left, a row’s gap under', () => {
  const state = evolved()
  const web = structuredClone(state.conversation.teams[0])
  web.state.judge_rounds = [judged(['c3', 'c4'], null)]
  const g = foldGraph(deriveGraph({ ...state, conversation: { ...state.conversation, teams: [web] } }), {})
  const { positions, sizes } = layoutGraph(g.nodes, g.edges)
  const [c3, judge] = [positions['agent:c3'], positions['judge:team:r:web:c3']]
  expect(judge.x).toBe(c3.x)
  expect(judge.y).toBe(c3.y + sizes['agent:c3'].height + ROW_GAP)
  // (Its round's line close over its cards, as before.)
  expect(c3.y - positions['round:team:r:web:build:0'].y).toBeLessThanOrEqual(32 + 14)
})

test('a stopped Evolve of one round leaves room for its foot: its lowest card, the Judge, ends above "stopped: …"', () => {
  const state = rounds(1)
  Object.assign(state.conversation.teams[0].state, {
    status: 'stopped',
    why: 'stopped: rule broken - a test was removed',
  })
  const g = foldGraph(deriveGraph(state), {})
  const { positions, sizes } = layoutGraph(g.nodes, g.edges)
  const frame = g.nodes.find(n => n.kind === 'team')!
  const members = g.nodes.filter(n => n.team === frame.id && positions[n.id])
  const lowest = Math.max(...members.map(n => positions[n.id].y + (sizes[n.id]?.height ?? NODE_H)))
  expect(members.some(n => n.kind === 'judge')).toBe(true)
  expect(lowest).toBeLessThanOrEqual(positions[frame.id].y + sizes[frame.id].height - TEAM_FOOT)
})
