import { describe, expect, test } from 'vitest'
import type { View } from '../api/types'
import type { PlanRow } from '../state/applyEvent'
import { agent, note, run } from '../test-fixtures'
import type { GraphEdge, GraphNode } from './deriveGraph'
import { type Direction, bestColumns, crosses, layoutGraph, nearest, withPut } from './layout'
import { at, finding, handed, mapOf, planWaits, planWork, row, shows, worker } from './planMap.fixtures'
import { agentTop } from './bestWay'
import { STEP_W, crewOf, mapSize } from './planLayout'

const FOUND = {
  id: 'f',
  run_id: 'w',
  from_agent_id: 'Reviewer',
  to_agent_id: 'Coder',
  kind: 'findings' as const,
  content: '- one',
  created_at: at(9),
}
const after = (...of: number[]) => ({ after: of })
/** Six steps, one that goes past a row, one sent back; an agent of no step, and when it is done. */
const six = () =>
  planWork(
    [
      shows(
        [
          row(1, 'completed'),
          row(2, 'inProgress', { ...after(1), step: 'A page to add them and to change them, with a long name' }),
          row(3, 'pending', after(1)),
          row(4, 'pending', after(1)),
          row(5, 'pending', after(2, 3)),
          row(6, 'pending', after(5, 4)),
        ],
        [{ point: 'It runs', met: false }],
      ),
    ],
    [worker('Coder', 2, 10), worker('Reviewer', 6, 1, 8), worker('Scout', null, 1), worker('Scout 2', null, 1)],
    { channelMessages: [FOUND] },
  )

const boxesOf = (nodes: GraphNode[], { positions, sizes }: ReturnType<typeof layoutGraph>) =>
  nodes.map(node => {
    const size =
      sizes[node.id] ??
      (['step', 'goal'].includes(node.kind)
        ? mapSize(node)
        : { width: 220, height: node.kind === 'attachment' ? 52 : 80 })
    return { id: node.id, ...positions[node.id], ...size }
  })

/** A step's own box and its agents' under it, further in: there a line back from one of them runs, or to one. */
const partsOf = (node: GraphNode, box: ReturnType<typeof boxesOf>[number], down: boolean) => {
  const crew = down ? crewOf(node) : 0
  const [own, inset] = [box.height - crew, crew && 28]
  return [
    { ...box, height: own },
    { ...box, x: box.x + inset, width: box.width - inset, y: box.y + own, height: crew },
  ]
}

/** No box on another, and no line through a box but at its two ends. */
function clean(nodes: GraphNode[], edges: GraphEdge[], layout: ReturnType<typeof layoutGraph>) {
  const boxes = boxesOf(nodes, layout)
  const hits: string[] = []
  for (const [i, a] of boxes.entries())
    for (const b of boxes.slice(i + 1))
      if (a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height)
        hits.push(`${a.id} on ${b.id}`)
  for (const edge of edges) {
    const line = layout.trunks[edge.id]
    if (!line) continue
    line.slice(1).forEach((to, i) => {
      const leg = { x1: line[i].x, y1: line[i].y, x2: to.x, y2: to.y }
      for (const box of boxes) {
        const back = edge.findings !== undefined && [edge.source, edge.target].includes(box.id)
        const node = nodes.find(one => one.id === box.id)!
        if (crosses(leg, back ? partsOf(node, box, true) : [box])) hits.push(`${edge.id} through ${box.id}`)
      }
    })
  }
  return hits
}

/** Two steps beside each other, whose Coders were sent back: by one of its step, by one of the other, by one of no step. */
const back = () => {
  const found = (id: string, step: number | null) =>
    worker(id, step, 5, 6, { role_name: 'Tester', findings: [finding('Coder'), finding('UI designer')] })
  return planWork(
    [shows([row(1, 'completed'), row(2, 'inProgress', after(1)), row(3, 'inProgress', after(1)), row(4, 'pending')])],
    [
      worker('Coder', 2, 1),
      found('Tester', 2),
      worker('UI designer', 3, 1, undefined, { role_name: 'UI designer' }),
      found('Tester 2', 3),
      found('Tester 3', null),
    ],
    {
      channelMessages: handed(
        ...['Tester', 'Tester 2', 'Tester 3'].map((id): [string, string, 'report'] => [id, 'w', 'report']),
        ['w', 'Coder', 'message'],
        ['w', 'UI designer', 'message'],
      ),
    },
  )
}

const ways: [Direction, number][] = [
  ['down', 5],
  ['down', 3],
  ['down', 2],
  ['down', 1],
  ['right', 5],
]
test.each(ways)('going %s, %i in a row: nothing on another, no line through a box', (direction, columns) => {
  const { nodes, edges } = mapOf(six())
  const own = edges.filter(e => nodes.some(n => n.id === e.source))
  const layout = layoutGraph(nodes, own, direction, columns)
  expect(clean(nodes, own, layout)).toEqual([])
  // Every line of the map has its way.
  expect(own.filter(e => !layout.trunks[e.id])).toEqual([])
  expect(Math.min(...Object.values(layout.positions).map(p => (direction === 'down' ? p.x : p.y)))).toBe(0)
})

test.each(ways)(
  'sent back, going %s, %i in a row: the lines beside a step’s agents have room, no line through a box',
  (direction, columns) => {
    const { nodes, edges, box } = mapOf(back())
    expect([2, 3].map(n => box(n).back.length)).toEqual([1, 1])
    const layout = layoutGraph(nodes, edges, direction, columns)
    expect(edges.filter(e => e.findings !== undefined && layout.trunks[e.id])).toHaveLength(4)
    expect(clean(nodes, edges, layout)).toEqual([])
    const boxes = boxesOf(nodes, layout)
    for (const step of boxes.filter(one => ['step:w:2', 'step:w:3'].includes(one.id))) {
      const beside = { ...step, x: step.x + step.width, width: 30 }
      expect(
        boxes.filter(
          b =>
            b.x < beside.x + 30 &&
            beside.x < b.x + b.width &&
            b.y < beside.y + beside.height &&
            beside.y < b.y + b.height,
        ),
      ).toEqual([])
    }
  },
)

test('steps that wait for nothing between them stand side by side, those that wait under them; the message beside the Orchestrator', () => {
  const { nodes, edges } = mapOf(six())
  const { positions: p } = layoutGraph(nodes, edges, 'down', 5)
  expect(new Set([2, 3, 4].map(n => p[`step:w:${n}`].y)).size).toBe(1)
  const down = ['agent:w', 'step:w:1', 'step:w:2', 'step:w:5', 'step:w:6', 'goal:w'].map(id => p[id].y)
  expect(down).toEqual([...down].sort((a, b) => a - b))
  expect(p['request:w'].y).toBe(p['agent:w'].y)
  expect(p['request:w'].x).toBeLessThan(p['agent:w'].x)
  expect(p['agent:Scout'].x).toBeGreaterThan(p['agent:w'].x)
})

/** How many steps stand in each row on a canvas this wide, and whether the message stands over the Orchestrator. */
function drawnOn(width: number, { nodes, edges }: Pick<ReturnType<typeof mapOf>, 'nodes' | 'edges'>, now = 1) {
  const columns = bestColumns(nodes, edges, { width, height: 700 }, now)
  const layout = layoutGraph(nodes, edges, 'down', columns)
  const p = layout.positions
  const tops = nodes.filter(node => node.kind === 'step').map(node => p[node.id].y)
  expect(clean(nodes, edges, layout)).toEqual([])
  return {
    p,
    rows: [...new Set(tops)].sort((a, b) => a - b).map(top => tops.filter(one => one === top).length),
    over: p['request:w'].y < p['agent:w'].y,
  }
}
const beside = (count: number) => {
  const all = Array.from({ length: count }, (_, i) => i + 1)
  return [...all.map(n => row(n, 'pending', after())), row(count + 1, 'pending', after(...all))]
}
const NARROW = [326, 430] // (a phone's canvas, and one beside the chat)

test('three steps that wait for nothing between them stand side by side on any canvas, who waits for them under the middle one', () => {
  const strays = ['A', 'B', 'C'].map(name => worker(name, null, 1))
  for (const agents of [[], strays])
    for (const width of [...NARROW, 1440]) {
      const { p, rows } = drawnOn(width, mapOf(planWork([shows(beside(3))], agents)))
      expect(rows, `${width}`).toEqual([3, 1])
      expect(p['step:w:4'].x).toBe(p['step:w:2'].x)
    }
})

test('of more than three as many stand in a row as its steps have room for, never fewer than a row of three holds', () => {
  const rowsAt = (width: number) =>
    [4, 5, 6].map(n => drawnOn(width, mapOf(planWork([shows(beside(n))]))).rows.join('+'))
  for (const width of NARROW) expect(rowsAt(width)).toEqual(['2+2+1', '3+2+1', '3+3+1'])
  expect(rowsAt(700)).toEqual(['4+1', '3+2+1', '3+3+1'])
  expect(rowsAt(1440)).toEqual(['4+1', '5+1', '3+3+1'])
  // What stands beside the Orchestrator takes none of their room.
  const agents = ['A', 'B'].map(name => worker(name, null, 1))
  expect(drawnOn(700, mapOf(planWork([shows(beside(4))], agents))).rows).toEqual([4, 1])
})

test('steps that wait for each other stand one under the other on any canvas; the message over the Orchestrator only on a phone', () => {
  const series = [row(1), row(2, 'pending', after(1)), row(3, 'pending', after(2))]
  for (const steps of [series, beside(3)]) {
    const on = [326, 430, 1440].map(width => drawnOn(width, mapOf(planWork([shows(steps)]))))
    expect(on.map(one => one.over)).toEqual([true, false, false])
    if (steps === series)
      expect(on.map(one => one.rows)).toEqual([
        [1, 1, 1],
        [1, 1, 1],
        [1, 1, 1],
      ])
  }
})

test('the map of a plan that waits and that of its work have the same places', () => {
  const steps = [row(1, 'pending', after()), row(2, 'pending', after()), row(3, 'pending', after(1, 2))]
  const titles = ['Keep it', 'Show it', 'Test it'] // (the card's: `planWaits`)
  const work = planWork([shows(steps.map((one, i) => ({ ...one, step: titles[i] })))])
  for (const width of [...NARROW, 1440])
    expect(drawnOn(width, mapOf(planWaits(steps))).p).toEqual(drawnOn(width, mapOf(work)).p)
})

test('agents that name no step, as many as there are, stand clear of the map on a narrow canvas too', () => {
  const rows = [row(1, 'inProgress'), row(2, 'pending', { after: [1] }), row(3, 'pending', { after: [1] })]
  const { nodes, edges } = mapOf(
    planWork(
      [shows(rows)],
      ['A', 'B', 'C', 'D'].map(name => worker(name, null, 1)),
    ),
  )
  expect(nodes.filter(node => node.kind === 'agent')).toHaveLength(5)
  for (const direction of ['down', 'right'] as const)
    for (const columns of [1, 2, 5])
      expect(clean(nodes, edges, layoutGraph(nodes, edges, direction, columns))).toEqual([])
})

test('one that an agent of no step opened hangs under it, further in, on a line down from it that crosses no box', () => {
  const opened = (id: string, by: string, depth = 2) => worker(id, null, 2, undefined, { parent_agent_id: by, depth })
  const state = planWork(
    [shows([row(1, 'inProgress'), row(2, 'pending', { after: [1] }), row(3, 'pending', { after: [1] })])],
    [worker('A', null, 1), worker('B', null, 1), opened('A1', 'A'), opened('A2', 'A'), opened('Deep', 'A1', 3)],
  )
  const { nodes, edges } = mapOf(state, [made('A')])
  for (const direction of ['down', 'right'] as const)
    for (const columns of [1, 5]) {
      const layout = layoutGraph(nodes, edges, direction, columns)
      expect(clean(nodes, edges, layout)).toEqual([])
      const [along, across] = direction === 'down' ? (['y', 'x'] as const) : (['x', 'y'] as const)
      const p = layout.positions
      const inOrder = ['A', 'A1', 'Deep', 'A2', 'B'].map(id => p[`agent:${id}`])
      expect(inOrder.map(one => one[along])).toEqual(inOrder.map(one => one[along]).sort((a, b) => a - b))
      expect(inOrder.map(one => one[across] - inOrder[0][across])).toEqual([0, 28, 56, 28, 0])
    }
})

const made = (id: string) =>
  ({ id: `v${id}`, agent_id: id, run_id: 'w', path: `out/${id}.html`, kind: 'page', note: null }) as unknown as View

test('what an agent of no step made stands under its box, on a short line, and nothing on anything', () => {
  const { nodes, edges } = mapOf(six(), ['Coder', 'Reviewer', 'Scout', 'w'].map(made))
  const cards = edges.filter(e => e.shared)
  expect(cards.map(card => card.source)).toEqual(['agent:Scout'])
  for (const direction of ['down', 'right'] as const)
    for (const columns of [1, 2, 3, 5]) {
      const layout = layoutGraph(nodes, edges, direction, columns)
      expect(clean(nodes, edges, layout)).toEqual([])
      for (const { id, source, target } of cards) {
        const [box, card] = [source, target].map(one => boxesOf(nodes, layout).find(each => each.id === one)!)
        const { x1, y1, x2, y2 } = layout.lines[id]
        expect([y1, y2]).toEqual([box.y + box.height, card.y])
        expect([x1, x2].every(x => x > box.x && x < box.x + box.width)).toBe(true)
      }
    }
  // Its box dragged, the card and its line go along.
  const auto = layoutGraph(nodes, edges, 'down', 5)
  const at = auto.positions['agent:Scout']
  const put = withPut(nodes, edges, auto, { 'agent:Scout': { x: at.x + 500, y: at.y + 300 } })
  const [line, card] = [put.lines['shared:output:w:Scout'], put.positions['output:w:Scout']]
  expect(line.y2).toBe(card.y)
  expect(card.x).toBe(auto.positions['output:w:Scout'].x + 500)
})

test('what was noted is a card only of an agent no step has: none for each answer of the Orchestrator, none under a step', () => {
  const state = six()
  const rows = JSON.parse(state.toolCalls[0].arguments) as { steps: PlanRow[] }
  const all = {
    ...state,
    runs: [...state.runs, run('x', 'running', { woken: 'report', woken_by: 'w' } as never)],
    agents: [...state.agents, agent('x')],
    toolCalls: [...state.toolCalls, shows(rows.steps, undefined, 'x')],
    boardPosts: [
      note('n1', 'w', { agent_id: 'Coder' }),
      note('n2', 'w', { agent_id: 'Scout' }),
      note('n3', 'w', { agent_id: 'w' }),
      note('n4', 'x', { agent_id: 'x' }),
    ],
  }
  const { nodes, edges } = mapOf(all)
  const cards = nodes.filter(node => node.kind === 'shared')
  expect(cards).toHaveLength(1)
  const from = cards.map(card => edges.find(e => e.target === card.id)?.source)
  expect(from).toEqual(['agent:Scout'])
  for (const direction of ['down', 'right'] as const) {
    const layout = layoutGraph(nodes, edges, direction, 5)
    expect(cards.filter(card => !layout.positions[card.id])).toEqual([])
    expect(clean(nodes, edges, layout)).toEqual([])
  }
})

test('where one step has room, your message and its files stand over the Orchestrator, not left of it', () => {
  const state = six()
  const file = {
    id: 'a',
    message_id: state.messages.at(-1)!.id,
    name: 'x.png',
    size: 10,
    mime: 'image/png',
    given_to: [],
    shown_to: {},
  }
  const { nodes, edges } = mapOf({ ...state, attachments: [file as never] })
  expect(nodes.some(node => node.kind === 'attachment')).toBe(true)
  const layout = layoutGraph(nodes, edges, 'down', 1)
  const at = (id: string) => boxesOf(nodes, layout).find(one => one.id === id)!
  const middleOf = (id: string) => at(id).x + at(id).width / 2
  expect(at('request:w').y + at('request:w').height).toBeLessThan(at('agent:w').y)
  expect(middleOf('request:w')).toBe(middleOf('agent:w'))
  expect(clean(nodes, edges, layout)).toEqual([])
  const line = layout.trunks['request:w>agent:w']
  expect(line.at(-1)).toEqual({ x: middleOf('agent:w'), y: at('agent:w').y })
  // Its box moved a little: the line still goes down to the other.
  const to = { x: at('request:w').x + 20, y: at('request:w').y }
  const moved = withPut(nodes, edges, layout, { 'request:w': to })
  expect(moved.trunks['request:w>agent:w'].at(-1)).toEqual(line.at(-1))
})

test('what a step at work does now, on one row or two, moves nothing under it', () => {
  const y = (task: string) => {
    const { nodes, edges } = mapOf(six())
    const all = nodes.map(node => (node.id === 'step:w:2' ? { ...node, data: { ...node.data, line: task } } : node))
    return layoutGraph(all as GraphNode[], edges, 'down', 5).positions['step:w:5'].y
  }
  expect(y('Reads')).toBe(y('Edits a_file_with_a_long_name.py, the one of the address page'))
})

test('a box as high as it was measured moves those under it down', () => {
  const { nodes, edges } = mapOf(six())
  const high = nodes.map(node => (node.id === 'step:w:3' ? { ...node, size: { width: 270, height: 300 } } : node))
  const y = (all: GraphNode[]) => layoutGraph(all, edges, 'down', 5).positions['step:w:5'].y
  expect(y(high) - y(nodes)).toBe(300 - mapSize(nodes.find(node => node.id === 'step:w:2')!).height)
  expect(clean(high, edges, layoutGraph(high, edges, 'down', 5))).toEqual([])
})

test('a box dragged takes its lines along; the others stay', () => {
  const { nodes, edges } = mapOf(six())
  const auto = layoutGraph(nodes, edges, 'down', 5)
  const to = { x: 900, y: auto.positions['step:w:4'].y + 60 }
  const { trunks } = withPut(nodes, edges, auto, { 'step:w:4': to })
  const moved = trunks['step:w:1>step:w:4']
  expect(moved.at(-1)).toEqual({ x: to.x + STEP_W / 2, y: to.y })
  expect(trunks['step:w:1>step:w:2']).toEqual(auto.trunks['step:w:1>step:w:2'])
})

test('a row that is broken: what waits for its first half does not turn under it, where it would seem to lead to the second', () => {
  const rows = [row(1, 'inProgress'), ...[2, 3, 4, 5, 6].map(n => row(n, 'pending', after(1)))]
  const { nodes, edges } = mapOf(
    planWork([shows([...rows, row(7, 'pending', after(2, 3, 4, 5, 6)), row(8, 'pending', after(2))])]),
  )
  const { positions: p, trunks } = layoutGraph(nodes, edges, 'down', 2)
  expect(p['step:w:5'].y).toBeGreaterThan(p['step:w:2'].y) // (the second half)
  const line = trunks[edges.find(e => e.source === 'step:w:2' && e.target === 'step:w:7')!.id]
  const turns = line.filter((to, i) => i && to.y === line[i - 1].y && to.x !== line[i - 1].x)
  expect(turns.map(to => to.y > p['step:w:5'].y)).toEqual([true])
})

test('a line back runs from the box of the one that found it to that of the one that mends it', () => {
  const { nodes, edges } = mapOf(six())
  const back = edges.find(e => e.findings !== undefined)!
  expect(back.agents).toEqual({ from: 'Reviewer', to: 'Coder' })
  /** How far down the box of its step each end is; the agents' boxes hang at its foot. */
  const ends = (edge: GraphEdge) => {
    const { positions, trunks } = layoutGraph(nodes, [...edges.filter(e => e !== back), edge], 'down', 5)
    const [first, last] = [trunks[edge.id][0], trunks[edge.id].at(-1)!]
    return [first.y - positions[edge.source].y, last.y - positions[edge.target].y]
  }
  const own = [back.source, back.target].map(id => {
    const node = nodes.find(n => n.id === id)!
    return mapSize(node).height - crewOf(node)
  })
  const rows = ends(back)
  rows.forEach((y, i) => expect(y).toBeGreaterThan(own[i]))
  // Several found it, or its box is not shown: at the step's own.
  ends({ ...back, agents: { from: undefined, to: 'gone' } }).forEach((y, i) => expect(y).toBe(own[i] / 2))
})

/** One step, two that wait for it side by side, and one that waits for both; what the one found, back to the other: 0 is the
 *  Orchestrator. */
const sentFrom = (from: number, to: number, direction: Direction, columns: number, waits = [[], [1], [1], [2, 3]]) => {
  const { nodes, edges } = mapOf(
    planWork(
      [shows(waits.map((of, i) => row(i + 1, i + 1 < waits.length ? 'completed' : 'pending', after(...of))))],
      waits.map((_, i) => worker(`A${i + 1}`, i + 1, 1, 2)),
    ),
  )
  const idOf = (n: number) => (n ? `step:w:${n}` : 'agent:w')
  const agents = { from: `A${from}`, to: to ? `A${to}` : undefined }
  const back = { id: 'back', source: idOf(from), target: idOf(to), findings: 1, agents } as GraphEdge
  const all = [...edges, back]
  const layout = layoutGraph(nodes, all, direction, columns)
  const [along, across] = direction === 'down' ? (['y', 'x'] as const) : (['x', 'y'] as const)
  return { nodes, edges: all, back, layout, line: layout.trunks.back, along, across }
}
/** Whether a leg of the one runs beside one of the other, nearer than a line is wide. */
const runsOn = (one: { x: number; y: number }[], other: { x: number; y: number }[]) =>
  one.slice(1).some((to, i) =>
    other.slice(1).some((end, j) =>
      (['x', 'y'] as const).some(k => {
        const o = k === 'x' ? 'y' : 'x'
        const [a, b] = [
          [one[i], to],
          [other[j], end],
        ]
        const isFlat = a[0][k] === a[1][k] && b[0][k] === b[1][k] && Math.abs(a[0][k] - b[0][k]) < 5
        const shared =
          Math.min(Math.max(a[0][o], a[1][o]), Math.max(b[0][o], b[1][o])) -
          Math.max(Math.min(a[0][o], a[1][o]), Math.min(b[0][o], b[1][o]))
        return isFlat && shared > 0
      }),
    ),
  )

describe.each(ways)('a line back, going %s, %i in a row', (direction, columns) => {
  test.each([
    ['from the left one of two to one alone', 2, 1, 'left'],
    ['from the left one, on to one alone', 2, 4, 'left'],
    ['from one alone to the left one', 4, 2, 'left'],
    ['from the left one to the Orchestrator, past your message', 2, 0, 'left'],
    ['from the right one of two to one alone', 3, 1, 'right'],
    ['from the right one, on to one alone', 3, 4, 'right'],
    ['from the right one to the Orchestrator', 3, 0, 'right'],
    ['from one alone to one alone', 4, 1, 'right'],
    ['from one alone to the Orchestrator', 4, 0, 'right'],
    ['from the left one to the one right of it', 2, 3, 'right'],
  ])('%s: on the side with fewer boxes in its way, through none, on no other line', (_, from, to, side) => {
    const { nodes, edges, back, layout, line, across } = sentFrom(from, to, direction, columns)
    expect(clean(nodes, edges, layout)).toEqual([])
    const ends = [line[0][across], line.at(-1)![across]]
    const at = line.map(p => p[across])
    const isLeft = Math.min(...at) < Math.min(...ends)
    expect(isLeft ? 'left' : 'right').toBe(side)
    expect(isLeft && Math.max(...at) > Math.max(...ends)).toBe(false)
    for (const edge of edges.filter(one => one !== back && layout.trunks[one.id]))
      expect(runsOn(line, layout.trunks[edge.id]), edge.id).toBe(false)
    // What it says stands in the middle of it, 74 px wide: the canvas reckons with it.
    if (direction === 'down') expect(nearest(nodes, layout).x).toBeLessThanOrEqual(Math.min(...at) - 36)
    expect(nearest(nodes, layout).y).toBeLessThanOrEqual(Math.min(...line.map(p => p.y)))
  })

  test('one of its ends dragged: it stays on its side, clear of your message', () => {
    for (const to of [0, 4]) {
      const { nodes, edges, back, layout, across } = sentFrom(2, to, direction, columns)
      const at = layout.positions['step:w:2']
      const put = withPut(nodes, edges, layout, { 'step:w:2': { x: at.x + 14, y: at.y + 6 } })
      const line = put.trunks.back
      expect(line[1][across]).toBeLessThan(line[0][across])
      expect(clean(nodes, [back], put)).toEqual([])
    }
  })
})

test.each(['down', 'right'] as Direction[])(
  'going %s, one that mends dragged beside the last box: the line back to it takes the other side, behind no box',
  direction => {
    const { nodes, edges, back, layout, line, along, across } = sentFrom(2, 4, direction, 5)
    expect(line[1][across]).toBeLessThan(line[0][across])
    // (When it is done, under the last step: right of that box, or below it.)
    const goal: GraphNode = {
      ...{ id: 'goal', kind: 'goal', runId: 'w', refId: 'w' },
      data: { points: [], over: true, undone: false, measured: false, found: [] },
    }
    const last = layout.positions['step:w:4']
    const [long, wide] = direction === 'down' ? ['height', 'width'] : ['width', 'height']
    const goalAt = { ...last, [along]: last[along] + 300 }
    const auto = { ...layout, positions: { ...layout.positions, goal: goalAt } }
    const size = mapSize(goal) as unknown as Record<string, number>
    expect(size[long]).toBeGreaterThan(0)
    const to = { ...goalAt, [across]: goalAt[across] + size[wide] + 60 }
    const all = [...nodes, goal]
    const put = withPut(all, edges, auto, { 'step:w:4': to })
    expect(clean(all, [back], put)).toEqual([])
    const drawn = put.trunks.back
    expect(drawn[1][across]).toBeGreaterThan(drawn[0][across])
  },
)

test('on the left it keeps clear of a line of the work that goes past a row there', () => {
  // (The last waits for the left one of two too: that line passes the row of the one that waits for the right one.)
  const waits = [[], [1], [1], [3], [2, 4]]
  for (const [direction, columns] of ways)
    for (const to of [0, 1, 5]) {
      const { nodes, edges, layout, line } = sentFrom(2, to, direction, columns, waits)
      const past = layout.trunks['step:w:2>step:w:5']
      expect(past.length).toBeGreaterThan(2)
      expect(runsOn(line, past)).toBe(false)
      expect(clean(nodes, edges, layout)).toEqual([])
    }
})

test('on the left a line back meets an agent’s box under the one that box hangs on; the Orchestrator at its top', () => {
  const { layout, line } = sentFrom(2, 0, 'down', 5)
  const right = sentFrom(3, 0, 'down', 5)
  const [p, own] = [
    layout.positions['step:w:2'],
    mapSize(sentFrom(2, 0, 'down', 5).nodes.find(n => n.id === 'step:w:2')!),
  ]
  const crew = p.y + own.height - agentTop([{ look: 'done' }]) + 8
  // (The one it hangs on ends 24 px down that box, which is 50 high.)
  expect(line[0]).toEqual({ x: p.x + 28, y: crew + 37 })
  expect(right.line[0].y).toBe(
    right.layout.positions['step:w:3'].y + own.height - agentTop([{ look: 'done' }]) + 8 + 25,
  )
  const lead = layout.positions['agent:w']
  expect(line.at(-1)).toEqual({ x: lead.x + 110, y: lead.y })
  expect(Math.min(...line.map(at => at.x))).toBeLessThan(layout.positions['request:w'].x)
})
