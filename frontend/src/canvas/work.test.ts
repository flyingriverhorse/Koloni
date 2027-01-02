import { expect, test } from 'vitest'
import type { CanvasThing } from '../api/types'
import type { ConvState, PlanRow } from '../state/applyEvent'
import { agent, convState, note, run, userMessage } from '../test-fixtures'
import { deriveGraph } from './deriveGraph'
import { arrange, besideWork, laidNow, takesAll } from './drawn'
import { NODE_H, NODE_W, layoutGraph, withPut } from './layout'
import { mapOf, planWork, row, shows, worker } from './planMap.fixtures'
import { isMap, mapSize } from './planLayout'
import type { StepData } from './planMap'
import { anchorOf, asPut, boxSize, boxesIn, isLine, letGo, madeWay, onMap, putOnMap } from './work'

const group = (id: string, more: Partial<CanvasThing> = {}): CanvasThing => ({ id, title: id, by: 'model', ...more })
const GROUPS = [
  group('todo', { holds: 'waiting' }),
  group('now', { holds: 'working' }),
  group('over', { holds: 'done' }),
]
const work = (steps: PlanRow[], agents = [worker('Coder', 2, 1)]): ConvState => planWork([shows(steps)], agents)
const NONE = new Set<string>()
const inGroups = (state: ConvState, things: CanvasThing[], ...picked: string[]) =>
  Object.fromEntries(
    boxesIn(mapOf(state).nodes, things, state.agents, NONE, picked).map(box => [
      box.id.replace('step:w:', ''),
      box.in + (box.hidden ? ' (folded)' : ''),
    ]),
  )

test('a group that fills itself has each step as it stands now, and lets go of it as that changes', () => {
  const list = (...all: PlanRow['status'][]) => all.map((status, i) => row(i + 1, status))
  expect(inGroups(work(list('completed', 'inProgress', 'pending', 'left_out')), GROUPS)).toEqual({
    1: 'over',
    2: 'now',
    3: 'todo',
  })
  const later = work(list('completed', 'completed', 'inProgress', 'left_out'), [worker('Coder', 2, 1, 5)])
  expect(inGroups(later, GROUPS)).toEqual({ 1: 'over', 2: 'over', 3: 'now' })
  // One put in a group by name stays there, and one given a place on the map is in none.
  const said: CanvasThing[] = [
    group('ship'),
    { id: 'step:w:1', in: 'ship' },
    { id: 'step:w:2', at: [0, 500] },
    { id: 'step:w:3', mark: true },
  ]
  expect(inGroups(later, [...GROUPS, ...said])).toEqual({ 1: 'ship', 3: 'now' })
  // An agent of a step's has no box of its own: what is said of it is said of the step.
  expect(inGroups(later, [group('ship'), { id: 'agent:Coder', in: 'ship' }])).toEqual({ 2: 'ship' })
})

test('without a list of steps the agents fill them - never the Orchestrator', () => {
  const of = (id: string, status: Parameters<typeof agent>[1]) =>
    agent('r', status, { id, parent_agent_id: 'r', depth: 1 })
  const state = convState({
    runs: [run('r')],
    messages: [userMessage('r', 'go')],
    agents: [agent('r'), of('a', 'running'), of('b', 'failed'), of('c', 'proposed')],
  })
  const { nodes } = deriveGraph(state)
  const found = boxesIn(nodes, [...GROUPS, { id: 'agent:r', in: 'over' }], state.agents, NONE)
  expect(Object.fromEntries(found.map(box => [box.id, box.in]))).toEqual({
    'agent:a': 'now',
    'agent:b': 'over',
    'agent:c': 'todo',
  })
})

test('a box at work, one that waits for the user, and the one picked are seen in a folded group', () => {
  const steps = [row(1, 'completed'), row(2, 'inProgress'), row(3)]
  const things: CanvasThing[] = [
    group('ship', { fold: true }),
    ...[1, 2, 3].map(n => ({ id: `step:w:${n}`, in: 'ship' })),
  ]
  const state = work(steps, [worker('Coder', 2, 1), worker('Tester', 3, 1, undefined, { status: 'proposed' })])
  expect(inGroups(state, things)).toEqual({ 1: 'ship (folded)', 2: 'ship', 3: 'ship' })
  expect(inGroups(work(steps, [worker('Coder', 2, 1, 5)]), things, 'step:w:3')).toEqual({
    1: 'ship (folded)',
    2: 'ship', // (begun: its agent is back, and nobody has said that it is done)
    3: 'ship',
  })
  // (So is the one the user is taken to, whatever else is picked.)
  expect(inGroups(work(steps, [worker('Coder', 2, 1, 5)]), things, 'step:w:3', 'step:w:1')).toEqual({
    1: 'ship',
    2: 'ship',
    3: 'ship',
  })
  // One over, whose changes or question wait for the user, is seen: in a step, and by itself.
  const over = work([row(1, 'completed'), row(2), row(3)], [worker('Coder', 1, 1, 5)])
  const seen = (asking: string[]) =>
    boxesIn(mapOf(over).nodes, things, over.agents, new Set(asking)).filter(box => !box.hidden).length
  expect([seen([]), seen(['agent:Coder'])]).toEqual([0, 1])
  // What is folded away is not drawn, nor a line to it; the group is its title and what is seen.
  const graph = mapOf(state)
  const boxes = boxesIn(graph.nodes, things, state.agents, NONE)
  const drawn = asPut(graph, things.slice(1), boxes, NONE)
  expect(drawn.nodes.map(node => node.id)).not.toContain('step:w:1')
  expect(drawn.edges.some(edge => [edge.source, edge.target].includes('step:w:1'))).toBe(false)
  // A line to a box in a group is drawn while an end of it is picked.
  const lines = (picked?: string) => graph.edges.filter(edge => edge.step && isLine(edge, boxes, picked)).length
  expect(lines()).toBe(0)
  expect(lines('step:w:2')).toBeGreaterThan(0)
  const places = arrange([things[0], ...boxes.filter(box => !box.hidden)], () => ({ width: 200, height: 100 }))
  expect(places.get('step:w:2')).toMatchObject({ x: 16, y: 44 })
  expect(places.get('step:w:3')).toMatchObject({ x: 16, y: 176 })
  expect(arrange([things[0]], () => ({ width: 0, height: 0 })).get('ship')).toMatchObject({ height: 60 })
})

test('a folded step is its name alone - not while one is at work on it; a folded agent has its cards put away', () => {
  const graph = mapOf(
    work([row(1, 'completed'), row(2, 'inProgress'), row(3)], [worker('A', 1, 1, 5), worker('B', 2, 1)]),
  )
  const folded = asPut(
    graph,
    [1, 2].map(n => ({ id: `step:w:${n}`, fold: true })),
    [],
    NONE,
  )
  const team = (n: number) => (folded.nodes.find(node => node.id === `step:w:${n}`)!.data as StepData).team.length
  expect([team(1), team(2)]).toEqual([0, 1])
  const state = convState({
    runs: [run('r')],
    messages: [userMessage('r', 'go')],
    agents: [agent('r'), agent('r', 'completed', { id: 'a', parent_agent_id: 'r', depth: 1 })],
    boardPosts: [note('n', 'r', { agent_id: 'a' })],
  })
  const all = deriveGraph(state)
  expect(all.nodes.some(node => node.id === 'shared:r:agent:a')).toBe(true)
  const bare = asPut(all, [{ id: 'agent:a', fold: true }], [], NONE)
  expect(bare.nodes.map(node => node.id)).toEqual(all.nodes.map(n => n.id).filter(id => id !== 'shared:r:agent:a'))
})

/** Agents the Orchestrator opened, with what was said of their boxes, as they stand on the map. */
function standing(ids: string[], records: CanvasThing[]) {
  const state = convState({
    runs: [run('r')],
    messages: [userMessage('r', 'go')],
    agents: [agent('r'), ...ids.map(id => agent('r', 'running', { id, parent_agent_id: 'r', depth: 1 }))],
  })
  const { nodes, edges } = deriveGraph(state)
  const auto = layoutGraph(nodes, edges, 'down')
  const size = { width: NODE_W, height: NODE_H }
  const puts = putOnMap({ nodes, edges }, auto, records, () => size)
  const { positions } = withPut(nodes, edges, auto, puts)
  const from = anchorOf(nodes, auto)
  const place = (id: string) => [positions[id].x - from.x, positions[id].y - from.y]
  const rects = nodes.map(node => ({ ...positions[node.id], ...size }))
  const overlaps = rects.flatMap((a, i) =>
    rects.slice(i + 1).filter(b => Math.abs(a.x - b.x) < NODE_W && Math.abs(a.y - b.y) < NODE_H),
  )
  return { place, overlaps, auto, nodes }
}

test('a box put by hand stays as others come beside it; a new one the layout sets on it moves', () => {
  const { auto, nodes } = standing(['a', 'b', 'c'], [])
  const from = anchorOf(nodes, auto)
  // Put where the third of three stands; the work grows by two.
  const at: [number, number] = [auto.positions['agent:c'].x - from.x, auto.positions['agent:c'].y - from.y + 20]
  const put = [{ id: 'agent:a', at }]
  const three = standing(['a', 'b', 'c'], put)
  expect(three.place('agent:a')).toEqual(at)
  expect(three.overlaps).toEqual([])
  const five = standing(['a', 'b', 'c', 'd', 'e'], put)
  expect(five.place('agent:a')).toEqual(at)
  expect(five.overlaps).toEqual([])
})

test('the drawings begin beside what made way, not beside what was put by hand', () => {
  const { auto, nodes } = standing(['a', 'b', 'c'], [])
  const size = () => ({ width: NODE_W, height: NODE_H })
  const from = anchorOf(nodes, auto)
  const beside = (id: string, x: number, y: number) => {
    const records = [{ id, at: [x - from.x, y - from.y] as [number, number] }]
    const puts = putOnMap({ nodes, edges: [] }, auto, records, size)
    const way = madeWay(nodes, auto, records, puts)
    return [besideWork(nodes, way, {}).x, Math.max(...Object.values(puts).map(one => one.x + NODE_W))]
  }
  const { x, y } = auto.positions['agent:b']
  const [corner, right] = beside('agent:a', x, y)
  expect(corner).toBeGreaterThan(right)
  expect(beside('agent:a', 5000, y)[0]).toBe(besideWork(nodes, auto, {}).x)
})

test('with groups for all the work the drawings begin under what is left of the map, not right of it', () => {
  const { auto, nodes } = standing(['a', 'b'], [])
  const foot = Math.max(...nodes.map(({ id }) => auto.positions[id].y + NODE_H))
  const [beside, under] = [false, takesAll(GROUPS)].map(below => besideWork(nodes, auto, {}, below))
  expect(beside.y).toBeLessThan(foot)
  expect(under.y).toBeGreaterThan(foot)
  expect(under.x).toBeLessThan(beside.x)
  expect(takesAll(GROUPS.slice(1))).toBe(false)
})

test('with all its steps in groups the map is the message, the Orchestrator and when it is done', () => {
  const state = planWork([shows([row(1, 'completed'), row(2), row(3)], [{ point: 'It runs', met: false }])])
  const graph = mapOf(state)
  const rest = onMap(graph, boxesIn(graph.nodes, GROUPS, state.agents, NONE))
  expect(rest.nodes.map(node => node.kind)).toEqual(['request', 'agent', 'goal'])
  const { positions } = layoutGraph(rest.nodes, rest.edges, 'down')
  expect(positions['goal:w'].y).toBeGreaterThan(positions['agent:w'].y + NODE_H)
  // With no word of when it is done, it is laid out as a map still: nothing jumps as its last step leaves.
  const bare = mapOf(work([row(1, 'completed'), row(2), row(3)], []))
  const left = onMap(bare, boxesIn(bare.nodes, GROUPS, state.agents, NONE))
  const last = onMap(bare, boxesIn(bare.nodes, GROUPS, state.agents, NONE).slice(1))
  const between = ({ nodes, edges }: typeof left) => {
    const { positions: at } = layoutGraph(nodes, edges, 'down', 5)
    return [at['agent:w'].x - at['request:w'].x, at['agent:w'].y - at['request:w'].y]
  }
  expect([isMap(left.nodes), left.nodes.length]).toEqual([true, 2])
  expect(between(left)).toEqual(between(last))
  const step = graph.nodes.find(node => node.kind === 'step')!
  expect(boxSize(step, {}, true)).toEqual(mapSize(step))
})

test('with all the steps of a group folded away the rest of the map stands where it stood', () => {
  const ship = (fold: boolean): CanvasThing[] => [
    group('ship', { fold }),
    ...[1, 2, 3].map(n => ({ id: `step:w:${n}`, in: 'ship' })),
  ]
  const steps = [row(1, 'completed'), row(2, 'completed'), row(3, 'completed')]
  for (const points of [[{ point: 'It runs', met: true }], undefined]) {
    const state = planWork([shows(steps, points)])
    const graph = mapOf(state)
    const laid = (fold: boolean) => {
      const boxes = boxesIn(graph.nodes, ship(fold), state.agents, NONE)
      const { nodes, edges } = onMap(asPut(graph, ship(fold).slice(1), boxes, NONE), boxes)
      return layoutGraph(nodes, edges, 'down').positions
    }
    expect(Object.keys(laid(true))).toHaveLength(points ? 3 : 2)
    expect(laid(true)).toEqual(laid(false))
  }
})

test('what is kept of a box let go of: a place on the map, one in a group, or none', () => {
  const [step] = mapOf(work([row(1), row(2), row(3)])).nodes.filter(node => node.kind === 'step')
  const drop = (to: [number, number], more: Partial<Parameters<typeof letGo>[2]> = {}) =>
    letGo(
      step,
      { x: to[0], y: to[1] },
      { own: undefined, stood: { x: 0, y: 0 }, group: undefined, anchor: { x: 100, y: 50 }, ...more },
    )
  const own = { id: step.id, at: [1, 1] as [number, number] }
  const place = { x: 1000, y: 200 }
  expect(drop([400, 300])).toEqual({ in: null, at: [300, 250] })
  expect(drop([1040, 300], { group: { ...group('ship'), place } })).toEqual({ in: 'ship', at: [40, 100] })
  expect(drop([1040, 300], { group: { ...group('ship', { fold: true }), place } })).toEqual({ in: 'ship', at: null })
  // A group that fills itself is where one is given back to it; a click moved nothing.
  expect(drop([1040, 300], { group: { ...GROUPS[0], place } })).toBeNull()
  expect(drop([1040, 300], { group: { ...GROUPS[0], place }, own })).toEqual({ in: null, at: null })
  expect(drop([3, 4])).toBeNull()
  expect(drop([3, 4], { own })).toEqual({ in: null, at: [-97, -46] })
})

test('a place kept for what was not moved is never a box’s in a group that fills itself', () => {
  const ship = group('ship')
  const box = { id: 'step:w:1', own: 'agent:Coder', in: 'ship', hidden: false }
  const itself = { id: 'step:w:2', in: 'over', hidden: false }
  const all = [...GROUPS, ship, box, itself]
  const places = arrange(all, () => ({ width: 200, height: 100 }))
  expect(laidNow(all, places, ['todo'])).toMatchObject({ ship: expect.any(Array), 'agent:Coder': [16, 44] })
  expect(Object.keys(laidNow(all, places, []))).toEqual(['todo', 'now', 'over', 'ship', 'agent:Coder'])
})
