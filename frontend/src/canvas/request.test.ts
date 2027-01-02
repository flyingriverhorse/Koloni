import { expect, test } from 'vitest'
import type { Attachment } from '../api/types'
import { agent, assistantMessage, convState, note, run, toolCall, userMessage } from '../test-fixtures'
import { type AgentData, deriveGraph, statusWords } from './deriveGraph'
import { layoutGraph } from './layout'
import { requestOf } from './thread.fixtures'
import { timeline } from './timeline'
import { answersOf, currentTurn, frontTurn, oneTurn, startsNewTurn, turnOf, turnRows } from './turns'

// One request of the user's is one picture (0.2.3): the message, its agents, their reports and the answers they woke.

const ms = (s: number) => Date.parse('2026-10-05T10:00:00Z') + s * 1000
const at = (s: number) => new Date(ms(s)).toISOString()
const box = (graph: ReturnType<typeof deriveGraph>, id: string) => {
  const data = graph.nodes.find(n => n.id === `agent:${id}`)!.data as AgentData
  return statusWords(data)
}

test('a message, its agents and the answers their reports woke are one row and one picture', () => {
  const state = requestOf()
  const rows = turnRows(state)
  expect(rows.map(r => [r.runId, r.text, r.agents, r.ended, r.atWork])).toEqual([
    ['a', 'build it and test it', 2, 'done', 0],
  ])
  // Any of its answers picked is that picture.
  expect(['a', 'w1', 'w2'].map(id => currentTurn(rows, turnOf(state, id)))).toEqual(['a', 'a', 'a'])
  const own = oneTurn(deriveGraph(state), 'a')
  expect(own.nodes.map(n => n.id)).toEqual([
    'request:a',
    'agent:a',
    'agent:coder',
    'agent:tester',
    'agent:w1',
    'agent:w2',
  ])
  // Each woken answer hangs from the agent whose report woke it, right of it; nothing runs back.
  expect(own.edges.map(e => e.id)).toEqual([
    'request:a>agent:a',
    'agent:a>agent:coder',
    'agent:a>agent:tester',
    'agent:coder>agent:w1',
    'agent:tester>agent:w2',
  ])
  const { positions } = layoutGraph(own.nodes, own.edges, 'right')
  for (const e of own.edges) expect(positions[e.target].x, e.id).toBeGreaterThan(positions[e.source].x)
  expect(positions['agent:w1'].y).toBe(positions['agent:coder'].y)
  expect(positions['agent:w2'].y).toBe(positions['agent:tester'].y)
})

test('an answer woken with no agent’s report on record hangs from the answer before it', () => {
  // (GitHub's checks woke it, or its report's record is still on its way)
  const state = { ...requestOf(70), messages: [userMessage('a', 'build it')] }
  expect(oneTurn(deriveGraph(state), 'a').edges.map(e => e.id)).toContain('agent:a>agent:w1')
})

test('what a woken answer’s Orchestrator noted stands beside its own box, not beside the first’s', () => {
  const state = { ...requestOf(), boardPosts: [note('p', 'w1', { agent_id: 'w1' })] }
  const own = oneTurn(deriveGraph(state), 'a')
  const { positions } = layoutGraph(own.nodes, own.edges, 'right')
  const [card, woke] = [positions['shared:w1:top'], positions['agent:w1']]
  expect(card.y).toBe(woke.y)
  expect(card.x).toBeGreaterThan(woke.x)
})

test('talk between a woken answer and the agent that woke it is counted on the line they share', () => {
  const talk = {
    id: 't',
    run_id: 'w1',
    from_agent_id: 'w1',
    to_agent_id: 'coder',
    kind: 'message' as const,
    content: 'go on',
    created_at: '2026-10-05T10:01:10Z',
  }
  const { edges } = deriveGraph({ ...requestOf(70), channelMessages: [talk] })
  const between = edges.filter(e => [e.source, e.target].every(id => id === 'agent:w1' || id === 'agent:coder'))
  expect(between).toMatchObject([{ id: 'agent:coder>agent:w1', messages: 1 }])
})

test('the answer of one whose first answer is not on the page stands alone, as before', () => {
  const state = convState({
    runs: [run('w', 'completed', { woken: true, by_user: false, woken_by: 'gone' })],
    agents: [agent('w', 'completed')],
    messages: [assistantMessage('m', 'w', 'Done.')],
  })
  expect(turnRows(state).map(r => r.runId)).toEqual(['w'])
  expect(oneTurn(deriveGraph(state), 'w').nodes.map(n => n.id)).toEqual(['agent:w'])
})

test('while its agents work on, a request says so: in Recent and on the Orchestrator’s box', () => {
  const both = requestOf(30)
  expect(turnRows(both)[0]).toMatchObject({ ended: 'done', atWork: 2 })
  expect(box(deriveGraph(both), 'a')).toBe('Answered · 2 agents at work')
  // A woken answer at work, the Tester still too; and after it.
  expect(turnRows(requestOf(70))[0]).toMatchObject({ ended: 'working', atWork: 1 })
  const one = requestOf(90)
  expect(turnRows(one)[0]).toMatchObject({ ended: 'done', atWork: 1 })
  expect([box(deriveGraph(one), 'a'), box(deriveGraph(one), 'w1')]).toEqual(['Answered · 1 agent at work', 'Done ✓'])
  expect(box(deriveGraph(requestOf()), 'a')).toBe('Done ✓')
  // How it stands is its newest answer's word: one that failed first and was put right is done.
  const failed = requestOf()
  failed.runs[0] = { ...failed.runs[0], status: 'failed' }
  expect(turnRows(failed)[0].ended).toBe('done')
})

test('a woken answer never takes away what the user is looking at', () => {
  expect(startsNewTurn(undefined, run('w1', 'running', { woken: true, by_user: false, woken_by: 'a' }))).toBe(false)
  // Nothing picked, a later message's work in front: the answer woken for the earlier one leaves it there.
  const state = requestOf(70)
  const later = {
    ...state,
    runs: [state.runs[0], run('b', 'completed', { created_at: '2026-10-05T10:00:40Z' }), ...state.runs.slice(1)],
    messages: [...state.messages, userMessage('b', 'and the docs')],
    agents: [...state.agents, agent('b', 'completed'), agent('b', 'completed', { id: 'writer', depth: 1 })],
  }
  const rows = turnRows(later)
  expect(rows.map(r => r.runId)).toEqual(['a', 'b'])
  expect(frontTurn(rows)).toBe('b')
})

test('the timeline shows an agent that works on after its answer, and the answers its report wakes', () => {
  const working = timeline(requestOf(30), 'a', ms(30))!
  expect(working.lanes.map(l => [l.name, l.to, l.atWork])).toEqual([
    ['Orchestrator', ms(20), false],
    ['Coder', ms(30), true],
    ['Tester', ms(30), true],
  ])
  expect([working.atWork, working.length]).toEqual([true, 28_000])
  const state = requestOf()
  // (the call that opened the Tester, on record till the Tester ended)
  const opened = { agent_id: 'a', started_at: at(10), ended_at: at(120) }
  state.toolCalls = [toolCall('s', 'a', 'spawn_agent', 'succeeded', '{}', opened)]
  const over = timeline(state, 'a', ms(500))!
  expect(over.lanes[0].calls).toMatchObject([{ from: ms(10), to: ms(20) }])
  expect(over.lanes.map(l => [l.name, l.from, l.to])).toEqual([
    ['Orchestrator', ms(2), ms(20)],
    ['Coder', ms(10), ms(60)],
    ['Tester', ms(10), ms(120)],
    ['Orchestrator', ms(60), ms(80)],
    ['Orchestrator', ms(120), ms(140)],
  ])
  expect([over.atWork, over.length, over.agents]).toEqual([false, 138_000, 2])
})

test('an agent that waits for several says all of them', () => {
  const kid = (id: string, name: string, status: 'running' | 'completed') =>
    agent('r', status, { id, name, role_name: name, parent_agent_id: 'r', depth: 1 })
  const state = convState({
    runs: [run('r')],
    messages: [userMessage('r', 'x')],
    agents: [
      agent('r', 'waiting'),
      kid('1', 'Coder', 'running'),
      kid('2', 'Planner', 'completed'),
      kid('3', 'Tester', 'running'),
    ],
  })
  expect(box(deriveGraph(state), 'r')).toBe('Waiting for Coder, Tester')
})

test('your words sent into a woken answer, and their files, are drawn: under the agent that woke it, joined to that answer’s Orchestrator', () => {
  const state = requestOf()
  state.messages.push({ ...userMessage('w1', 'and the docs'), id: 'word', created_at: at(65) })
  state.attachments = [
    {
      id: 'plan',
      message_id: 'word',
      name: 'plan.md',
      kind: 'text',
      given_to: [],
      shown_to: {},
      size: 9,
      frame_of: null,
    } as unknown as Attachment,
  ]
  const own = oneTurn(deriveGraph(state), 'a')
  expect(own.nodes.filter(n => n.kind === 'request').map(n => [n.id, n.refId])).toEqual([
    ['request:a', 'u-a'],
    ['request:w1', 'word'],
  ])
  expect(own.edges.filter(e => e.target === 'agent:w1').map(e => e.source)).toEqual(['agent:coder', 'request:w1'])
  const { positions: p } = layoutGraph(own.nodes, own.edges, 'right')
  expect(p['request:a']).toEqual({ x: 0, y: 0 })
  const column = ['agent:coder', 'request:w1', 'attachment:plan', 'agent:tester'].map(id => p[id])
  expect(new Set(column.map(one => one.x)).size).toBe(1)
  // One under the other, none on another.
  column.slice(1).forEach((one, i) => expect(one.y - column[i].y).toBeGreaterThanOrEqual(52))
  expect(p['agent:w1'].x).toBeGreaterThan(p['request:w1'].x)
  // The work going down, turned: under that agent, over the answer, in its column.
  const { positions: d } = layoutGraph(own.nodes, own.edges, 'down')
  const down = ['agent:coder', 'request:w1', 'attachment:plan', 'agent:w1'].map(id => d[id])
  down.slice(1).forEach((one, i) => expect(one.y - down[i].y).toBeGreaterThanOrEqual(52))
  expect(new Set(down.slice(1).map(one => one.x)).size).toBe(1)
  expect(d['agent:tester'].y).toBe(d['agent:coder'].y)
})

test('your message that went into work going on is drawn in its picture, and the canvas stays there', () => {
  // (`Run.woken_by` of an answer no report woke: `LivingMixin.work_joined`)
  const state = requestOf(70)
  const own = { woken_by: 'w1', by_user: true, created_at: at(75) }
  const before = state.runs.length
  state.runs.push(run('b', 'running', own))
  state.messages.push({ ...userMessage('b', 'and the docs'), created_at: at(75) })
  state.agents.push(agent('b', 'running', { created_at: at(75) }))
  const rows = turnRows(state)
  expect(rows.map(r => [r.runId, r.ended, r.answering])).toEqual([['a', 'working', true]])
  expect(turnOf(state, 'b')).toBe('a')
  const drawn = oneTurn(deriveGraph(state), 'a')
  expect(drawn.nodes.filter(n => n.kind === 'request').map(n => [n.id, n.refId])).toEqual([
    ['request:a', 'u-a'],
    ['request:b', 'u-b'],
  ])
  expect(drawn.edges.filter(e => e.target === 'agent:b').map(e => e.source)).toEqual(['agent:w1', 'request:b'])
  // Still in the queue: its message alone, on no other box.
  state.runs = [...state.runs.slice(0, before), run('b', 'queued', own)]
  state.agents = state.agents.filter(one => one.id !== 'b')
  const queued = oneTurn(deriveGraph(state), 'a')
  const places = Object.values(layoutGraph(queued.nodes, queued.edges, 'right').positions).map(
    one => `${one.x},${one.y}`,
  )
  expect(queued.nodes.map(n => n.id)).toContain('request:b')
  expect(new Set(places).size).toBe(queued.nodes.length)
})

test('a stopped or failed answer whose agents work on says so too', () => {
  for (const [status, box_, row] of [
    ['cancelled', 'Stopped · 2 agents at work', 'stopped'],
    ['failed', 'Failed · 2 agents at work', 'failed'],
  ] as const) {
    const state = requestOf(30)
    state.runs[0] = { ...state.runs[0], status }
    expect(box(deriveGraph(state), 'a')).toBe(box_)
    expect(turnRows(state)[0]).toMatchObject({ ended: row, atWork: 2 })
  }
})

test('a request of 400 answers, each woken by the one before, is put together at once', () => {
  const runs = [...Array(400).keys()].map(n => run(`r${n}`, 'completed', n ? { woken_by: `r${n - 1}` } : {}))
  const chain = runs.map(one => one.id)
  runs.splice(200, 0, run('other', 'completed'))
  const start = performance.now()
  for (const one of runs)
    expect(answersOf({ runs }, one).map(each => each.id)).toEqual(one.id === 'other' ? ['other'] : chain)
  // (It took 8.8 s when each answer looked its first one up by itself.)
  expect(performance.now() - start).toBeLessThan(3000)
})
