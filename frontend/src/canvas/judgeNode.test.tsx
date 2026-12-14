import { cleanup, render } from '@testing-library/react'
import { type Node, type NodeProps, ReactFlowProvider } from '@xyflow/react'
import { afterEach, describe, expect, test, vi } from 'vitest'
import type { ChatTeamState } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { type AgentData, deriveGraph, type TeamData } from './deriveGraph'
import { type JudgeData, judgeData } from './judgeNode'
import { JudgeNode } from './nodes'
import { drawScene, evolved, underCards } from './scenes.fixtures'

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

type Held = Pick<ChatTeamState, 'judge_rounds' | 'pick_rounds'>

/** The Evolve scene (two rounds of two Coders: c1 c2, then c3 c4), with the row's record. */
function scene(record: Held = {}): ConvState {
  const state = evolved()
  const web = structuredClone(state.conversation.teams[0])
  Object.assign(web.state!, record)
  return {
    ...state,
    conversation: { ...state.conversation, teams: [web] },
    runs: state.runs.map(run => ({ ...run, teams: [web] })),
  }
}

/** Round 2 (c3, c4) did not beat round 1's pick (c2); a third round (c5, c6) starts from c2's work. */
function thirdRound(): ConvState {
  const state = scene({
    pick_rounds: [
      { agent: 'c2', by: 'user', goes_on: 'c2', said: '' },
      { agent: 'c3', by: 'user', goes_on: 'c2', said: '' },
    ],
  })
  const web = state.conversation.teams[0]
  web.state!.agents.push('c5', 'c6')
  web.state!.passes.push({ part: 'build', agents: ['c5', 'c6'] })
  const like = state.agents.find(a => a.id === 'c4')!
  state.agents.push({ ...like, id: 'c5', name: 'Coder 5' }, { ...like, id: 'c6', name: 'Coder 6' })
  return state
}

const FRAME = 'team:r:web'
const ROUND_2 = {
  read: ['c3', 'c4', 'c2'],
  kept: 'c2',
  names: { c2: 'Coder 2', c3: 'Coder 3', c4: 'Coder 4' },
  asked: true,
  model: 'Local · fake-qwen',
  readings: [
    { c3: 40, c4: 90, c2: 70 },
    { c3: 45, c4: 85, c2: 70 },
  ],
  line: null,
}
const ROUND_1 = { ...ROUND_2, read: ['c1', 'c2'], kept: null, readings: [{ c1: 40, c2: 70 }] }

const into = (graph: ReturnType<typeof deriveGraph>, id: string) =>
  graph.edges.filter(e => e.target === id).map(e => e.source)

describe('the Judge on the canvas', () => {
  test('no record (a row from before): no Judge', () => {
    const graph = deriveGraph(scene())
    expect(graph.nodes.filter(n => n.kind === 'judge')).toEqual([])
  })

  test('asked in a round: a node in its frame under that round, a line from each of its own it read - none from the work kept, which its card names (the owner’s, 11 Dec)', () => {
    const graph = deriveGraph(scene({ judge_rounds: [ROUND_1, ROUND_2] }))
    const [first, second] = ['c1', 'c3'].map(one => graph.nodes.find(n => n.id === `judge:${FRAME}:${one}`)!)
    expect(second).toMatchObject({ kind: 'judge', team: FRAME, runId: 'r' })
    expect(second.round).toBeUndefined() // (the newest round is drawn in full)
    expect(into(graph, second.id).sort()).toEqual(['agent:c3', 'agent:c4'])
    // Round 1's folds with its round's line.
    const c1 = graph.nodes.find(n => n.id === 'agent:c1')!
    expect(first.round).toBe(c1.round)
    expect(first.round).toBeTruthy()
    // In the candidates' column: each after its round's candidates.
    const { columns } = graph.nodes.find(n => n.id === FRAME)!.data as TeamData
    const ids = columns.find(one => one.ids.includes('agent:c3'))!.ids
    expect(ids.indexOf(second.id)).toBe(ids.indexOf('agent:c4') + 1)
    expect(ids.indexOf(first.id)).toBe(ids.indexOf('agent:c2') + 1)
  })

  test('due but not asked: no node (its card says why)', () => {
    const line = 'Judge not asked: the Judge role is off'
    const graph = deriveGraph(scene({ judge_rounds: [{ ...ROUND_2, asked: false, readings: [], line }] }))
    expect(graph.nodes.filter(n => n.kind === 'judge')).toEqual([])
  })

  test('once picked, the work that went on says so on its card', () => {
    const graph = deriveGraph(scene({ pick_rounds: [{ agent: 'c4', by: 'judge', goes_on: 'c4', said: '' }] }))
    expect((graph.nodes.find(n => n.id === 'agent:c4')!.data as AgentData).picked).toBe(
      "picked by KOLONİ, on the Judge's word",
    )
    expect((graph.nodes.find(n => n.id === 'agent:c3')!.data as AgentData).picked).toBeUndefined()
  })

  test("since 0.2.0 the card says KOLONİ's why, the pick's own record - no Checks node", () => {
    const pick = { agent: 'c4', by: 'koloni' as const, goes_on: 'c4', said: 'because it has the highest score' }
    const graph = deriveGraph(scene({ pick_rounds: [pick] }))
    expect((graph.nodes.find(n => n.id === 'agent:c4')!.data as AgentData).picked).toBe(
      'picked by KOLONİ - because it has the highest score',
    )
    expect(graph.nodes.filter(n => n.kind === 'checks')).toEqual([])
  })

  test('a round that did not beat the work kept: the work kept, of the round before, goes on', () => {
    const picks = [
      { agent: 'c2', by: 'user' as const, goes_on: 'c2', said: '' },
      { agent: 'c3', by: 'orchestrator' as const, goes_on: 'c2', said: '' },
    ]
    const graph = deriveGraph(scene({ pick_rounds: picks }))
    // Round 1's work line on to round 2 leaves its pick alone.
    const out = graph.edges.filter(e => e.work && ['agent:c1', 'agent:c2'].includes(e.source))
    expect(new Set(out.map(e => e.source))).toEqual(new Set(['agent:c2']))
    expect(out.map(e => e.target).sort()).toEqual(['agent:c3', 'agent:c4'])
    expect((graph.nodes.find(n => n.id === 'agent:c3')!.data as AgentData).picked).toBe(
      'picked by the Orchestrator · did not beat the work kept, which went on',
    )
    expect((graph.nodes.find(n => n.id === 'agent:c2')!.data as AgentData).picked).toBe('picked by you')
  })

  test('a third round after one that did not beat the work kept starts from that work: its line on from it', () => {
    const state = thirdRound()
    const graph = deriveGraph(state)
    const out = graph.edges.filter(e => e.work && ['agent:c3', 'agent:c4', 'agent:c2'].includes(e.source))
    const on = out.filter(e => ['agent:c5', 'agent:c6'].includes(e.target))
    expect(new Set(on.map(e => e.source))).toEqual(new Set(['agent:c2']))
    expect(on.map(e => e.target).sort()).toEqual(['agent:c5', 'agent:c6'])
  })

  test('its card: scores by name, readings, KOLONİ’s line - what a model wrote cut', () => {
    expect(judgeData(ROUND_2)).toEqual({
      model: 'Local · fake-qwen',
      scores: 'Coder 3: 40 · 45, Coder 4: 90 · 85, Coder 2 (the work kept): 70 · 70',
      said: 'two readings',
    })
    const level = judgeData({ ...ROUND_1, readings: [], line: 'Judge not counted: it scored them level' })
    expect(level).toEqual({ model: 'Local · fake-qwen', scores: null, said: 'Judge not counted: it scored them level' })
    const long = judgeData({ ...ROUND_1, names: { c1: 'x'.repeat(100), c2: 'Coder 2' } })
    expect(long.scores!.startsWith(`${'x'.repeat(31)}…: 40`)).toBe(true)
  })
})

test('the Judge’s card shows a hostile name as text, cut - never markup', () => {
  const hostile = '<img src=x onerror="alert(1)"><b>Coder</b>'.repeat(4)
  const data: JudgeData = judgeData({ ...ROUND_1, names: { c1: hostile, c2: 'Coder 2' }, model: '<script>x</script>' })
  render(
    <ReactFlowProvider>
      <JudgeNode {...({ id: 'judge:x', data, selected: false } as unknown as NodeProps<Node<JudgeData>>)} />
    </ReactFlowProvider>,
  )
  expect(document.querySelector('img, b, script')).toBeNull()
  const shown = document.querySelector('.node-body .node-line')!.textContent!
  expect(shown).toContain('<img src=x')
  expect(shown).toContain('…: 40')
  expect(shown.length).toBeLessThan(hostile.length)
  expect(document.querySelector('.node-label')!.textContent).toBe('<script>x</script>')
  expect(document.querySelector('.node-title')!.textContent).toBe('Judge')
})

test('drawn: the Judge under its round, its lines behind no card - the round open or folded', async () => {
  const found: string[] = []
  const picks = [
    { agent: 'c2', by: 'judge' as const, goes_on: 'c2', said: '' },
    { agent: 'c4', by: 'judge' as const, goes_on: 'c4', said: '' },
  ]
  for (const folds of [{}, { 'round:team:r:web:build:0': true }]) {
    const drawn = await drawScene(scene({ judge_rounds: [ROUND_1, ROUND_2], pick_rounds: picks }), folds)
    expect(drawn.nodes.filter(n => n.kind === 'judge').length).toBe(Object.keys(folds).length ? 2 : 1)
    found.push(...underCards(drawn).map(one => `${JSON.stringify(folds)}: ${one}`))
    cleanup()
    vi.restoreAllMocks()
  }
  expect(found).toEqual([])
})

test('drawn: the work kept of a folded round goes on - its lines behind no card', async () => {
  const picks = [
    { agent: 'c2', by: 'judge' as const, goes_on: 'c2', said: '' },
    { agent: 'c3', by: 'user' as const, goes_on: 'c2', said: '' },
  ]
  const drawn = await drawScene(scene({ judge_rounds: [ROUND_1, ROUND_2], pick_rounds: picks }))
  expect(underCards(drawn)).toEqual([])
})

test('drawn: a third round starting from the work kept of the first - its lines behind no card', async () => {
  for (const folds of [{}, { 'round:team:r:web:build:0': true, 'round:team:r:web:build:1': true }]) {
    expect(underCards(await drawScene(thirdRound(), folds)), JSON.stringify(folds)).toEqual([])
    cleanup()
    vi.restoreAllMocks()
  }
})
