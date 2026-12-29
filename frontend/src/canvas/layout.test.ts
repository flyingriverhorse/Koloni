import { expect, test } from 'vitest'
import { agent, command, convState, fileChange, note, run, toolCall, userMessage } from '../test-fixtures'
import { deriveGraph, type GraphEdge, type GraphNode, type NodeKind } from './deriveGraph'
import { foldAll, foldGraph } from './foldGraph'
import {
  bestColumns,
  LEAST_ZOOM,
  COL_GAP,
  type Direction,
  FILE_H,
  FILES_HEAD,
  FOUND_GAP,
  NODE_H,
  NODE_W,
  ROW_GAP,
  STEP_DOWN,
  bendOf,
  keepInside,
  layoutGraph,
  withPut,
} from './layout'
import { topicOf } from './thread.fixtures'
import { oneTurn } from './turns'

const node = (id: string, kind: NodeKind, runId: string, parent?: string, data: object = {}) =>
  ({ id, kind, runId, refId: id, parent, agentId: parent?.split(':')[1], data }) as GraphNode
const agentNode = (id: string, parentId: string | null = null, data: object = {}) =>
  ({
    id: `agent:${id}`,
    kind: 'agent',
    runId: 'a',
    refId: id,
    agentId: id,
    data: { parentId, ...data },
  }) as unknown as GraphNode

const FIRST = NODE_W + COL_GAP // where a turn's lead stands, right of the request
/** From an agent to the column of those it opened: every agent is one small node (the user's, 5 Nov). */
const STEP = NODE_W + COL_GAP

interface Rect {
  id: string
  x: number
  y: number
  w: number
  h: number
}

/** Where every node is on the canvas itself, and how big, as the layout has it. */
function rects(nodes: GraphNode[], direction: Direction = 'right'): Map<string, Rect> {
  const { positions, sizes } = layoutGraph(nodes, [], direction)
  const placed = new Map<string, Rect>()
  for (const n of nodes) {
    // a group comes before what is inside it
    const parent = n.parent ? placed.get(n.parent)! : { x: 0, y: 0 }
    const size = sizes[n.id] ?? { width: NODE_W, height: n.kind === 'attachment' ? 52 : NODE_H }
    placed.set(n.id, {
      id: n.id,
      x: parent.x + positions[n.id].x,
      y: parent.y + positions[n.id].y,
      w: size.width,
      h: size.height,
    })
  }
  return placed
}
const overlap = (a: Rect, b: Rect) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h
const contains = (box: Rect, r: Rect) =>
  r.x >= box.x && r.y >= box.y && r.x + r.w <= box.x + box.w && r.y + r.h <= box.y + box.h

/** The two things a layout must always give, whichever way the work goes: boxes hold what is in them, and nothing sits on
 * anything else. */
function expectSound(nodes: GraphNode[]) {
  for (const direction of ['right', 'down'] as const) expectSoundTo(nodes, direction)
}
function expectSoundTo(nodes: GraphNode[], direction: Direction) {
  const placed = rects(nodes, direction)
  for (const n of nodes) {
    if (n.parent) expect(contains(placed.get(n.parent)!, placed.get(n.id)!), `${n.parent} holds ${n.id}`).toBe(true)
    // within one box, and among the boxes themselves - the cards of what was shared too
    for (const other of nodes) {
      if (other.id < n.id && other.parent === n.parent) {
        expect(overlap(placed.get(n.id)!, placed.get(other.id)!), `${n.id} on ${other.id}`).toBe(false)
      }
    }
  }
  // what is inside a box (the files of a message) stays clear of the box's own header
  for (const n of nodes) {
    const box = n.parent && placed.get(n.parent)
    if (box) expect(placed.get(n.id)!.y).toBeGreaterThanOrEqual(box.y + FILES_HEAD)
  }
}

test('an agent with nothing inside is as big as a node, and so is its turn', () => {
  const { positions: pos, sizes } = layoutGraph(
    [node('request:a', 'request', 'a'), agentNode('a'), node('request:b', 'request', 'b')],
    [],
    'right',
  )
  expect(sizes['agent:a']).toEqual({ width: NODE_W, height: NODE_H })
  expect(pos['request:b']).toEqual({ x: 0, y: NODE_H + ROW_GAP })
})

test('a sub-agent’s box stands right of its parent’s, one under the other, and nothing overlaps', () => {
  const nodes = [
    node('request:a', 'request', 'a'),
    agentNode('lead'),
    agentNode('kid', 'lead'),
    agentNode('grand', 'kid'),
    agentNode('kid2', 'lead'),
    node('request:b', 'request', 'b'),
  ]
  const { positions: pos } = layoutGraph(nodes, [], 'right')
  expect(pos['agent:lead']).toEqual({ x: FIRST, y: 0 })
  // the sub-tree starts level with its parent, one column further right
  expect(pos['agent:kid']).toEqual({ x: FIRST + STEP, y: 0 })
  expect(pos['agent:grand']).toEqual({ x: FIRST + 2 * STEP, y: 0 })
  expect(pos['agent:kid2']).toEqual({ x: FIRST + STEP, y: NODE_H + ROW_GAP })
  // the next turn starts below everything this one used
  expect(pos['request:b']).toEqual({ x: 0, y: NODE_H + ROW_GAP + NODE_H + ROW_GAP })
  expectSound(nodes)
})

test('two boxes one under the other that a findings line joins stand further apart, either way round (slice 84d)', () => {
  const nodes = [
    node('request:a', 'request', 'a'),
    agentNode('lead'),
    agentNode('rev', 'lead'),
    agentNode('fix', 'lead'),
    agentNode('test', 'lead'),
  ]
  const found = (source: string, target: string): GraphEdge => ({ id: 'f', source, target, active: false, findings: 1 })
  const below = (edges: GraphEdge[]) => {
    const { positions: pos } = layoutGraph(nodes, edges, 'right')
    return [pos['agent:fix'].y - (pos['agent:rev'].y + NODE_H), pos['agent:test'].y - (pos['agent:fix'].y + NODE_H)]
  }
  expect(below([])).toEqual([ROW_GAP, ROW_GAP])
  expect(below([found('agent:rev', 'agent:fix')])).toEqual([FOUND_GAP, ROW_GAP])
  expect(below([found('agent:test', 'agent:fix')])).toEqual([ROW_GAP, FOUND_GAP])
  // (any other line between them leaves the gap as it was)
  expect(below([{ id: 't', source: 'agent:rev', target: 'agent:fix', active: false, talk: true }])).toEqual([
    ROW_GAP,
    ROW_GAP,
  ])
  expect(FOUND_GAP).toBeGreaterThanOrEqual(2 * ROW_GAP)
})

test('a discussion stands outside the boxes, in the column right of the agent that opened it', () => {
  const nodes = [
    node('request:a', 'request', 'a'),
    agentNode('lead'),
    { ...node('discussion:d', 'discussion', 'a'), agentId: 'lead' },
    agentNode('kid', 'lead'),
    agentNode('kid2', 'lead'),
  ]
  const { positions: pos } = layoutGraph(nodes, [], 'right')
  expect(pos['discussion:d']).toEqual({ x: FIRST + STEP, y: 0 })
  expect(pos['agent:kid']).toEqual({ x: FIRST + STEP, y: NODE_H + ROW_GAP })
  expectSound(nodes)
})

test('a discussion opened by the lead, and one by a sub-agent: each in its opener’s next column, nothing overlaps', () => {
  const nodes = [
    node('request:a', 'request', 'a'),
    agentNode('lead'),
    agentNode('kid', 'lead'),
    agentNode('grand', 'kid'),
    agentNode('kid2', 'lead'),
    // opened by a sub-agent: it stands in that agent's next column
    { ...node('discussion:k', 'discussion', 'a'), agentId: 'kid' },
    { ...node('discussion:d', 'discussion', 'a'), agentId: 'lead' },
    node('request:b', 'request', 'b'),
    { ...agentNode('b'), runId: 'b' },
  ]
  const { positions: pos } = layoutGraph(nodes, [], 'right')
  expect(pos['discussion:d']).toEqual({ x: FIRST + STEP, y: 0 })
  expect(pos['agent:kid']).toEqual({ x: FIRST + STEP, y: NODE_H + ROW_GAP })
  expect(pos['discussion:k']).toEqual({ x: FIRST + 2 * STEP, y: pos['agent:kid'].y })
  expect(pos['request:b'].y).toBeGreaterThan(pos['agent:kid2'].y + NODE_H)
  expectSound(nodes)
})

test('records with a discussion and notes: the graph drawn from them is sound, open or closed', () => {
  const ids = ['lead', 'a1', 'a2']
  const state = convState({
    runs: [run('r'), run('s')],
    messages: [userMessage('r', 'x'), userMessage('s', 'y')],
    agents: [
      ...ids.map((id, index) =>
        agent('r', 'completed', {
          id,
          parent_agent_id: index ? 'lead' : null,
          depth: index ? 1 : 0,
          role_name: `Role ${index}`,
        }),
      ),
      agent('s', 'running', { id: 'next' }),
    ],
    toolCalls: ids.map((id, index) =>
      toolCall(String(index + 1), 'r', 'read_file', 'succeeded', '{}', { agent_id: id }),
    ),
    fileChanges: ids.flatMap(id => [1, 2].map(n => fileChange(`f${n}-${id}`, 'r', { agent_id: id }))),
    discussions: [
      {
        id: 'd',
        run_id: 'r',
        agent_id: 'lead',
        tool_call_id: 'x',
        topic: 'Ship it?',
        status: 'ended',
        outcome: 'agreed',
        round: 1,
        max_rounds: 3,
        created_at: '2026-10-05T10:00:02Z',
        ended_at: '2026-10-05T10:00:09Z',
        members: ids.map(id => ({ agent_id: id, status: 'in' as const, opened_here: false })),
      },
    ],
    boardPosts: [
      note('n1', 'r', { agent_id: 'a1' }),
      note('n2', 'r', { agent_id: null }),
      note('n3', 's', { agent_id: 'next' }),
    ],
  })
  const whole = deriveGraph(state)
  expect(
    whole.nodes
      .filter(n => n.kind === 'shared' || n.kind === 'discussion')
      .map(n => n.id)
      .sort(),
  ).toEqual(['discussion:d', 'shared:r:agent:a1', 'shared:r:top', 'shared:s:top'])
  expectSound(foldGraph(whole, foldAll(whole, true)).nodes)
  expectSound(foldGraph(whole, foldAll(whole, false)).nodes)
  expectSound(foldGraph(whole, {}).nodes)
})

test('a large turn: six agents, each with tools, commands, files and own sub-agents - each one small node, none overlap', () => {
  const ids = ['lead', 'a1', 'a2', 'a3', 'a4', 'a5']
  const cli = { origin: 'cli' as const }
  let seq = 0
  const state = convState({
    runs: [run('r')],
    messages: [userMessage('r', 'x')],
    agents: ids.map((id, index) =>
      agent('r', 'running', {
        id,
        // a chain and a fan: a1 and a2 under the lead, a3 under a1, a4 and a5 under a2
        parent_agent_id: [null, 'lead', 'lead', 'a1', 'a2', 'a2'][index],
        depth: [0, 1, 1, 2, 2, 2][index],
        role_name: `Role ${index}`,
      }),
    ),
    toolCalls: ids.flatMap(id => [
      toolCall(String(++seq), 'r', 'read_file', 'succeeded', '{}', { agent_id: id }),
      toolCall(`sub-${id}`, 'r', 'claude__Agent', 'running', '{}', { ...cli, agent_id: id, seq: ++seq }),
      toolCall(`in-${id}`, 'r', 'claude__Read', 'succeeded', '{}', {
        ...cli,
        agent_id: id,
        seq: ++seq,
        parent_call_id: `sub-${id}`,
      }),
      toolCall(`run-${id}`, 'r', 'run_command', 'succeeded', '{}', {
        ...cli,
        agent_id: id,
        seq: ++seq,
        parent_call_id: `sub-${id}`,
      }),
      toolCall(String(++seq), 'r', 'claude__Grep', 'succeeded', '{}', { ...cli, agent_id: id }),
    ]),
    commands: ids.flatMap(id => [
      command(`k-in-${id}`, 'r', { agent_id: id, tool_call_id: `run-${id}` }),
      ...[1, 2, 3].map(n => command(`k${n}-${id}`, 'r', { agent_id: id })),
    ]),
    fileChanges: ids.flatMap(id =>
      [1, 2, 3, 4].map(n => fileChange(`f${n}-${id}`, 'r', { agent_id: id, path: `${n}.py` })),
    ),
  })
  const whole = deriveGraph(state)
  const graph = foldGraph(whole, foldAll(whole, true))
  // 1 request, and an agent's node each: what it did is counted on it (the user's, 5 Nov)
  expect(graph.nodes).toHaveLength(1 + 6)
  expect(graph.nodes.filter(n => n.kind === 'agent').map(n => (n.data as { summary: string }).summary)).toEqual(
    Array(6).fill('3 tools · 4 commands · 4 files · 1 own sub-agent'),
  )
  expect(Object.values(layoutGraph(graph.nodes, [], 'right').sizes)).toEqual(
    Array(6).fill({ width: NODE_W, height: NODE_H }),
  )
  expectSound(graph.nodes)

  const started = performance.now()
  for (let i = 0; i < 20; i += 1) layoutGraph(foldGraph(deriveGraph(state), {}).nodes, [], 'right')
  // records to places, twenty times over: each a small part of the time a person would
  // notice (the bound is loose on purpose: the test machine may be busy)
  expect((performance.now() - started) / 20).toBeLessThan(100)
})

test('a node dragged by hand is kept inside its box when the box is smaller than it was', () => {
  const box = { width: 200, height: 300 }
  const size = { width: 100, height: 50 }
  expect(keepInside({ x: 40, y: 60 }, size, box)).toEqual({ x: 40, y: 60 })
  expect(keepInside({ x: 500, y: 290 }, size, box)).toEqual({ x: 100, y: 250 })
  expect(keepInside({ x: -8, y: -3 }, size, box)).toEqual({ x: 0, y: 0 })
  // a box smaller than the node itself: its corner, not a place outside on the other side
  expect(keepInside({ x: 5, y: 5 }, { width: 400, height: 50 }, box)).toEqual({ x: 0, y: 5 })
  // and never over the box's header, where it is folded and dragged from
  expect(keepInside({ x: 40, y: 10 }, size, box, 104)).toEqual({ x: 40, y: 104 })
})

// --- one turn at a time; what a node holds opens over the canvas (slice 18a) ----------------

test('records of three turns: each drawn alone, with its boxes open or closed, is sound and starts at the top', () => {
  const ids = ['lead', 'a1']
  const state = convState({
    runs: [run('r', 'completed'), run('s', 'failed'), run('t')],
    messages: [userMessage('r', 'x'), userMessage('s', 'y'), userMessage('t', 'z')],
    agents: [
      ...ids.map((id, index) => agent('r', 'completed', { id, parent_agent_id: index ? 'lead' : null, depth: index })),
      agent('s', 'failed', { id: 'second' }),
      agent('t', 'running', { id: 'third' }),
    ],
    toolCalls: [...ids, 'second', 'third'].map((id, index) =>
      toolCall(String(index + 1), id === 'second' ? 's' : id === 'third' ? 't' : 'r', 'read_file', 'succeeded', '{}', {
        agent_id: id,
      }),
    ),
    fileChanges: ids.map(id => fileChange(`f-${id}`, 'r', { agent_id: id })),
    boardPosts: [note('n1', 'r', { agent_id: 'a1' })],
  })
  const whole = deriveGraph(state)
  for (const runId of ['r', 's', 't']) {
    const own = oneTurn(whole, runId)
    for (const folds of [{}, foldAll(own, true), foldAll(own, false)]) {
      const drawn = foldGraph(own, folds).nodes
      expect(drawn.every(n => n.runId === runId)).toBe(true)
      expectSound(drawn)
      // whichever turn it is, it is laid out from the canvas's corner: no room is left for another
      expect(layoutGraph(drawn, [], 'right').positions[`request:${runId}`]).toEqual({ x: 0, y: 0 })
    }
  }
})

// --- the project's memory (slice 17) ------------------------------------------------------

/** A turn with a lead and two sub-agents, a discussion and notes; and a second, plain turn. */
const busy = (over: Parameters<typeof convState>[0] = {}, facts: Record<string, string[]> = {}) => {
  const ids = ['lead', 'a1', 'a2']
  return convState({
    runs: [run('r'), run('s')],
    messages: [userMessage('r', 'x'), userMessage('s', 'y')],
    agents: [
      ...ids.map((id, index) =>
        agent('r', 'completed', {
          id,
          parent_agent_id: index ? 'lead' : null,
          depth: index ? 1 : 0,
          role_name: `Role ${index}`,
          facts_given: facts[id] ?? [],
        }),
      ),
      agent('s', 'running', { id: 'next' }),
    ],
    toolCalls: ids.map((id, index) =>
      toolCall(String(index + 1), 'r', 'read_file', 'succeeded', '{}', { agent_id: id }),
    ),
    fileChanges: [fileChange('f1', 'r', { agent_id: 'a1' })],
    discussions: [
      {
        id: 'd',
        run_id: 'r',
        agent_id: 'lead',
        tool_call_id: 'x',
        topic: 'Ship it?',
        status: 'ended',
        outcome: 'agreed',
        round: 1,
        max_rounds: 3,
        created_at: '2026-10-05T10:00:02Z',
        ended_at: '2026-10-05T10:00:09Z',
        members: ids.map(id => ({ agent_id: id, status: 'in' as const, opened_here: false })),
      },
    ],
    boardPosts: [note('n1', 'r', { agent_id: 'a1' })],
    ...over,
  })
}

test('a turn in which memory played no part is laid out exactly as it was before memory', () => {
  // Pinned from the layout as it stood before the memory node was added.
  const whole = deriveGraph(busy())
  expect(whole.nodes.map(n => n.id)).toMatchInlineSnapshot(`
    [
      "request:r",
      "agent:lead",
      "agent:a1",
      "agent:a2",
      "shared:r:agent:a1",
      "request:s",
      "agent:next",
      "discussion:d",
    ]
  `)
  expect(layoutGraph(foldGraph(whole, foldAll(whole, true)).nodes, [], 'right')).toMatchInlineSnapshot(`
    {
      "groups": [],
      "lines": {},
      "positions": {
        "agent:a1": {
          "x": 580,
          "y": 108,
        },
        "agent:a2": {
          "x": 580,
          "y": 216,
        },
        "agent:lead": {
          "x": 290,
          "y": 0,
        },
        "agent:next": {
          "x": 290,
          "y": 324,
        },
        "discussion:d": {
          "x": 580,
          "y": 0,
        },
        "request:r": {
          "x": 0,
          "y": 0,
        },
        "request:s": {
          "x": 0,
          "y": 324,
        },
        "shared:r:agent:a1": {
          "x": 870,
          "y": 0,
        },
      },
      "sizes": {
        "agent:a1": {
          "height": 80,
          "width": 220,
        },
        "agent:a2": {
          "height": 80,
          "width": 220,
        },
        "agent:lead": {
          "height": 80,
          "width": 220,
        },
        "agent:next": {
          "height": 80,
          "width": 220,
        },
        "shared:r:agent:a1": {
          "height": 52,
          "width": 234,
        },
      },
      "trunks": {},
      "ways": {},
    }
  `)
})

test('records with a discussion, notes and memory: the graph drawn from them is sound, open or closed', () => {
  const state = busy(
    {
      toolCalls: [
        toolCall('1', 'r', 'read_file', 'succeeded', '{}', { agent_id: 'lead' }),
        toolCall('2', 'r', 'remember', 'succeeded', '{"text":"The port is 8790."}', { agent_id: 'a1' }),
        toolCall('3', 'r', 'recall', 'succeeded', '{"query":"port"}', { agent_id: 'a2' }),
      ],
    },
    { lead: ['f1'], a1: ['f1'], a2: ['f1'] },
  )
  const whole = deriveGraph(state)
  expect(
    whole.nodes
      .filter(n => !n.parent && n.kind !== 'agent' && n.kind !== 'request')
      .map(n => n.id)
      .sort(),
  ).toEqual(['discussion:d', 'shared:r:agent:a1', 'shared:r:agent:a2', 'shared:r:top'])
  for (const folds of [foldAll(whole, true), foldAll(whole, false), {}]) {
    const drawn = foldGraph(whole, folds)
    expect(drawn.nodes.some(n => n.id === 'shared:r:agent:a2')).toBe(true)
    expectSound(drawn.nodes)
  }
  // K-shared-bagli: the memory's part is on the cards. batch-26 (the user's): everyone's card - the Lead was given a
  // fact - stands beside the Lead, level with it, and what hangs off the Lead starts that much lower; nothing else moves.
  const [before, after] = [deriveGraph(busy()), whole].map(g =>
    layoutGraph(foldGraph(g, foldAll(g, true)).nodes, [], 'right'),
  )
  const lower = after.sizes['shared:r:top'].height + ROW_GAP
  for (const id of ['request:r', 'agent:lead']) expect(after.positions[id]).toEqual(before.positions[id])
  expect(after.positions['shared:r:top']).toEqual({
    x: before.positions['agent:lead'].x + after.sizes['agent:lead'].width + COL_GAP,
    y: 0,
  })
  for (const id of ['agent:a1', 'agent:a2', 'discussion:d'])
    expect(after.positions[id]).toEqual({ ...before.positions[id], y: before.positions[id].y + lower })
})

test('going down, what an agent noted stands beside its own box, on a short line, level with it, and what the agent led to under both', () => {
  const state = busy(
    { boardPosts: ['a1', 'a2'].map(id => note(`n-${id}`, 'r', { agent_id: id })), discussions: [] },
    { lead: ['f1'] },
  )
  const g = foldGraph(oneTurn(deriveGraph(state), 'r'), {})
  const cards = [
    ['shared:r:top', 'agent:lead'],
    ['shared:r:agent:a1', 'agent:a1'],
    ['shared:r:agent:a2', 'agent:a2'],
  ]
  const { positions: pos, sizes, lines } = layoutGraph(g.nodes, g.edges, 'down', 5)
  for (const [card, by] of cards) {
    const { x1, y1, x2, y2 } = lines[g.edges.find(e => e.target === card)!.id]
    expect(pos[card].y, card).toBe(pos[by].y)
    expect([x1, x2, y2], card).toEqual([pos[by].x + NODE_W, pos[card].x, y1])
    expect(x2 - x1, card).toBe(24)
    if (by === 'agent:lead')
      expect(pos['agent:a1'].y).toBe(pos[by].y + Math.max(NODE_H, sizes[card].height) + STEP_DOWN)
  }
  expect(pos['agent:a1'].y).toBe(pos['agent:a2'].y)
  // Where five have no room it takes no width: under its box, right of the line that leaves its foot.
  for (const columns of [1, 4]) {
    const { positions: pos, sizes, lines } = layoutGraph(g.nodes, g.edges, 'down', columns)
    for (const [card, by] of cards) {
      const { x1, y1, x2, y2 } = lines[g.edges.find(e => e.target === card)!.id]
      expect([x1, y1, y2], card).toEqual([x2, pos[by].y + NODE_H, pos[card].y])
      expect(pos[card].x, card).toBeGreaterThan(pos[by].x + NODE_W / 2)
      expect(pos[card].x + sizes[card].width, card).toBeLessThan(pos[by].x + NODE_W + 20)
      if (by === 'agent:lead') expect(pos['agent:a1'].y).toBe(pos[card].y + sizes[card].height + STEP_DOWN)
    }
    expect(pos['agent:a1'].y === pos['agent:a2'].y).toBe(columns === 4)
  }
  expectSound(g.nodes)
})

// --- topics (slice 18b) ------------------------------------------------------------------------

test.each([1, 3, 12])(
  'a topic of %i turns: whichever turn is drawn, open or closed, boxes hold their own and nothing overlaps',
  turns => {
    const state = topicOf(turns)
    for (let n = 1; n <= turns; n++) {
      const own = oneTurn(deriveGraph(state), `t${n}`)
      for (const folds of [{}, foldAll(own, true), foldAll(own, false)]) {
        const nodes = foldGraph(own, folds).nodes
        expectSound(nodes)
        expect(layoutGraph(nodes, [], 'right').positions[`request:t${n}`]).toEqual({ x: 0, y: 0 })
      }
    }
  },
)

test('a plan turn’s Plan node stands under its request, and the next turn below both', () => {
  const { positions: pos } = layoutGraph(
    [node('request:a', 'request', 'a'), node('plan:a', 'plan', 'a'), agentNode('a'), node('request:b', 'request', 'b')],
    [],
    'right',
  )
  expect(pos['plan:a']).toEqual({ x: 0, y: NODE_H + ROW_GAP })
  expect(pos['request:b']).toEqual({ x: 0, y: 2 * (NODE_H + ROW_GAP) })
})

test('an approved plan stands over the Lead of its work turn, the request level with the Lead', () => {
  const line: GraphEdge = { id: 'planned:p>agent:a', source: 'planned:p', target: 'agent:a', active: false, plan: true }
  const { positions: pos, lines } = layoutGraph(
    [
      node('request:b', 'request', 'b'),
      node('request:a', 'request', 'a'),
      node('planned:p', 'plan', 'a'),
      agentNode('a'),
    ],
    [line],
    'right',
  )
  const row = NODE_H + ROW_GAP
  // Its line to the Lead is not routed: straight down, the plan right over it.
  expect(lines[line.id]).toBeUndefined()
  expect(pos['planned:p']).toEqual({ x: FIRST, y: row })
  expect(pos['agent:a']).toEqual({ x: FIRST, y: 2 * row })
  expect(pos['request:a']).toEqual({ x: 0, y: 2 * row })
})

test('21 Nov: a compare turn’s second Everyone card stands beside its own Orchestrator, as the first does', () => {
  // (Its card keeps its own run's id: it was laid out as an agent's card, one column further right on a long line.)
  const state = convState({
    runs: [run('s1', 'completed', { compare_id: 'cmp' }), run('s2', 'completed', { compare_id: 'cmp' })],
    messages: [userMessage('s1', 'compare it'), { ...userMessage('s2', 'compare it'), id: 'm-s2' }],
    // (Each Lead was given a fact from the memory: each side has an Everyone card.)
    agents: [agent('s1', 'completed', { facts_given: ['f'] }), agent('s2', 'completed', { facts_given: ['f'] })],
  })
  const g = foldGraph(oneTurn(deriveGraph(state), 's1'), {})
  expect(g.nodes.filter(n => n.kind === 'shared').map(n => n.id)).toEqual(['shared:s1:top', 'shared:s2:top'])
  const { positions: pos, lines } = layoutGraph(g.nodes, g.edges, 'right')
  for (const side of ['s1', 's2']) {
    expect(pos[`shared:${side}:top`], side).toEqual({
      x: pos[`agent:${side}`].x + NODE_W + COL_GAP,
      y: pos[`agent:${side}`].y,
    })
    expect(lines[`shared:shared:${side}:top`], side).toBeDefined()
  }
  expectSound(g.nodes)
})

test('a line close to the box it goes to is bent half way; farther, just left of that box; leftward, never under the cards', () => {
  // (React Flow's 20 px stubs crossed and stepped back where the two were about 21 px apart.)
  expect(bendOf(514, 535)).toEqual({ centerX: 524.5, offset: 0 })
  expect(bendOf(500, 545)).toEqual({ centerX: 525 })
  expect(bendOf(600, 300)).toEqual({ centerX: 280 })
})

/** `n` sub-agents of one Lead, after its message; `kids`: what some of them opened. */
const team = (n: number, kids: Record<string, number> = {}): GraphNode[] => [
  node('request:a', 'request', 'a'),
  agentNode('lead'),
  ...Array.from({ length: n }, (_, i) => agentNode(`s${i}`, 'lead')),
  ...Object.entries(kids).flatMap(([id, m]) => Array.from({ length: m }, (_, i) => agentNode(`${id}-${i}`, id))),
]

/** The line from each agent to those it opened. */
const opens = (nodes: GraphNode[]): GraphEdge[] =>
  nodes.flatMap(({ id, data }) => {
    const parent = (data as { parentId?: string | null }).parentId
    return parent
      ? [{ id: `agent:${parent}>${id}`, source: `agent:${parent}`, target: id, active: false, spawn: true }]
      : []
  })

test('going down: the message on top, its Orchestrator under it, over the middle of the agents it opened, what one led to under that one', () => {
  const nodes = team(2, { s0: 1 })
  const { positions: pos, ways } = layoutGraph(nodes, opens(nodes), 'down')
  const row = NODE_H + STEP_DOWN
  expect(pos['agent:s0'].y).toBe(2 * row)
  expect(pos['agent:s1'].y).toBe(2 * row)
  expect(pos['agent:lead']).toEqual({ x: (pos['agent:s0'].x + pos['agent:s1'].x) / 2, y: row })
  expect(pos['request:a']).toEqual({ x: pos['agent:lead'].x, y: 0 })
  expect(pos['agent:s0-0']).toEqual({ x: pos['agent:s0'].x, y: 3 * row })
  expect(ways).toEqual({})
  expectSound(nodes)
})

test('going down, more than five side by side go in rows as even as they come, each under all of the one before; a line to each', () => {
  for (const [n, rows] of [
    [5, [5]],
    [6, [3, 3]],
    [10, [5, 5]],
    [11, [4, 4, 3]],
  ] as const) {
    const nodes = team(n, { s1: 1, 's1-0': 1 })
    const placed = rects(nodes, 'down')
    const { positions: pos, trunks, ways } = layoutGraph(nodes, opens(nodes), 'down')
    const tops = Array.from({ length: n }, (_, i) => pos[`agent:s${i}`].y)
    expect([...new Set(tops)].map(y => tops.filter(top => top === y).length)).toEqual(rows)
    expectSound(nodes)
    // To the side of each, through no box; in one row to its top, with no way of its own.
    const into = Object.entries(trunks)
    expect(into.length, `${n}`).toBe(rows.length > 1 ? n - (rows[0] % 2) : 0)
    for (const [id, points] of into) {
      const [box, end] = [placed.get(id.split('>')[1])!, points[points.length - 1]]
      expect([box.x, box.x + box.w], id).toContain(end.x)
      expect(end.y > box.y && end.y < box.y + box.h, id).toBe(true)
    }
    expect(ways).toEqual({})
  }
})

test('going down, a row is no wider than what can be read: a sub-agent with many of its own goes with fewer beside it', () => {
  const nodes = team(5, { s0: 3, s1: 3 })
  const { positions: pos } = layoutGraph(nodes, [], 'down')
  expect(pos['agent:s1'].y).toBeGreaterThan(pos['agent:s0-0'].y)
  expectSound(nodes)
})

test('going down, a plan and the files stand beside their message, an approved plan before its Orchestrator, a discussion with the agents', () => {
  const nodes = [
    ...team(2),
    node('plan:a', 'plan', 'a'),
    node('attachment:f', 'attachment', 'a'),
    node('attachment:g', 'attachment', 'a'),
    node('planned:p', 'plan', 'a'),
    { ...node('discussion:d', 'discussion', 'a'), agentId: 'lead' },
  ]
  const { positions: pos } = layoutGraph(nodes, [], 'down')
  const xs = ['request:a', 'plan:a', 'attachment:f'].map(id => {
    expect(pos[id].y, id).toBe(0)
    return pos[id].x
  })
  expect(xs).toEqual([...xs].sort((a, b) => a - b))
  // (The files one under the other.)
  expect(pos['attachment:g'].x).toBe(pos['attachment:f'].x)
  expect(pos['attachment:g'].y).toBeGreaterThan(FILE_H)
  expect(pos['planned:p'].y).toBe(pos['agent:lead'].y)
  expect(pos['planned:p'].x).toBeLessThan(pos['agent:lead'].x)
  expect(pos['discussion:d'].y).toBe(pos['agent:s0'].y)
  expect(pos['discussion:d'].x).toBeLessThan(pos['agent:s0'].x)
  // (Here every node is taken to be as high as an agent: of the files, lower, only one.)
  expectSound(nodes.filter(n => n.id !== 'attachment:g'))
})

test('in two columns five agents go two, two and one, what each led to under it', () => {
  const nodes = team(5, { s0: 1, s1: 1, s2: 1, s3: 1, s4: 1 })
  const { positions: pos } = layoutGraph(nodes, [], 'down', 2)
  const rows = [0, 1, 2, 3, 4].map(i => pos[`agent:s${i}`])
  const [left, right] = [rows[0].x, rows[1].x]
  expect(rows.map(at => at.x)).toEqual([left, right, left, right, left])
  // What an agent led to stays under it: the next row starts under the tallest column.
  for (const i of [0, 1, 2, 3, 4])
    expect(pos[`agent:s${i}-0`]).toEqual({ x: rows[i].x, y: rows[i].y + NODE_H + STEP_DOWN })
  expect(rows[2].y).toBe(rows[0].y + 2 * (NODE_H + STEP_DOWN))
})

test('a box of several rows put elsewhere keeps its lines at its side, on the trunk the others have', () => {
  const { nodes, edges } = chain(5, [{ by: ['s0', 's1', 's2', 's3', 's4'] }])
  const auto = layoutGraph(nodes, edges, 'down', 2)
  const ids = ['agent:lead>agent:s1', 'agent:s1>agent:w0']
  const at = auto.positions['agent:s1']
  const put = withPut(nodes, edges, auto, { 'agent:s1': { x: at.x + 60, y: at.y + 30 } })
  const trunks = [auto, put].map(one => ids.map(id => one.trunks[id].map(p => p.x)))
  const side = trunks[1].map((xs, i) => xs[i ? 0 : xs.length - 1])
  expect(side).toEqual([at.x + 60, at.x + 60])
  for (const i of [0, 1])
    expect(trunks[1][i].filter(x => x !== at.x + 60)).toEqual(trunks[0][i].filter(x => x !== at.x))
  expect(put.trunks['agent:lead>agent:s0']).toEqual(auto.trunks['agent:lead>agent:s0'])
})

test('three with their cards under them abreast where they can be read so, not two and one drawn larger', () => {
  const nodes = team(3)
  const { nodes: all, edges } = withCards({ nodes, edges: opens(nodes) }, { 'shared:a:s1': 'agent:s1' })
  const tops = (width: number) => {
    const { positions: pos, trunks } = layoutGraph(
      all,
      edges,
      'down',
      bestColumns(all, edges, { width, height: 850 }, 1),
    )
    return [new Set([0, 1, 2].map(i => pos[`agent:s${i}`].y)).size, Object.keys(trunks).length]
  }
  expect([1000, 494, 430, 330].map(tops)).toEqual([
    [1, 0],
    [1, 0],
    [1, 0],
    [2, 3],
  ])
})

/** An answer woken by the reports of `by`: its Orchestrator, and the lines from them. */
const woken = (id: string, by: string[]) => ({
  node: agentNode(id, by[0], by.length > 1 ? { wokenBy: by } : {}),
  edges: by.map(one => ({
    id: `agent:${one}>agent:${id}`,
    source: `agent:${one}`,
    target: `agent:${id}`,
    active: false,
  })),
})
/** A request of answers woken one after the other, each opening some agents. */
function chain(first: number, answers: { by: string[]; opens?: number }[]) {
  const nodes = team(first)
  const edges: GraphEdge[] = []
  answers.forEach(({ by, opens: n = 0 }, i) => {
    const one = woken(`w${i}`, by)
    nodes.push(one.node, ...Array.from({ length: n }, (_, k) => agentNode(`w${i}-${k}`, `w${i}`)))
    edges.push(...one.edges)
  })
  const spawned = opens(nodes).filter(e => !edges.some(one => one.target === e.target))
  return {
    nodes,
    edges: [
      { id: 'request:a>agent:lead', source: 'request:a', target: 'agent:lead', active: false },
      ...spawned,
      ...edges,
    ],
  }
}
/** The user's (25 Dec): one agent failed, its answer opened three together, all three woke the last. */
const theirs = () => chain(1, [{ by: ['s0'], opens: 3 }, { by: ['w0-0', 'w0-1', 'w0-2'] }])
const three = ['agent:w0-0', 'agent:w0-1', 'agent:w0-2']

/** No line of the work starts under where it ends, whichever way it goes. */
function expectOnward({ nodes, edges }: ReturnType<typeof chain>, direction: Direction, columns?: number) {
  const { positions: pos } = layoutGraph(nodes, edges, direction, columns)
  for (const e of edges)
    expect(
      direction === 'down' ? pos[e.source].y + NODE_H < pos[e.target].y : pos[e.source].x + NODE_W < pos[e.target].x,
      `${direction} ${columns}: ${e.id}`,
    ).toBe(true)
}

test('the user’s chain in 460 to 520 px: the three opened together abreast, the answer they woke under all of them, in their middle', () => {
  const { nodes, edges } = theirs()
  for (const width of [460, 480, 520]) {
    const columns = bestColumns(nodes, edges, { width, height: 650 }, 1)
    const { positions: pos } = layoutGraph(nodes, edges, 'down', columns)
    expect(new Set(three.map(id => pos[id].y)).size, `${width}`).toBe(1)
    expect(pos['agent:w1'].y).toBe(pos[three[0]].y + NODE_H + STEP_DOWN)
    expect(pos['agent:w1'].x).toBe(pos[three[1]].x)
  }
})

test('an answer woken by several stands after all of them: in rows, in a chain, woken by agents of different answers, either way', () => {
  for (const request of [
    theirs(),
    chain(5, [{ by: ['s0', 's4'], opens: 4 }, { by: ['w0-0', 'w0-3'], opens: 2 }, { by: ['w1-1', 'w1-0'] }]),
    chain(3, [{ by: ['s1'], opens: 2 }, { by: ['s0', 'w0-1'], opens: 1 }, { by: ['s2', 'w1-0'] }]),
    // (One of them led to the other.)
    chain(2, [{ by: ['s1'], opens: 1 }, { by: ['s1', 'w0-0'] }]),
  ]) {
    for (const columns of [1, 2, 3, 5]) expectOnward(request, 'down', columns)
    expectOnward(request, 'right')
    expectSound(request.nodes)
  }
})

test('going down, an agent’s two cards - its notes and what it made - stand by it, one under the other, clear of what is next', () => {
  const { nodes, edges } = theirs()
  const row = { kind: 'notebook', text: 'noted' }
  const ids = ['shared:n', 'output:n']
  const cards = ids.map(id => ({
    ...{ id, kind: 'shared', runId: 'a', refId: id },
    data: { who: id, colour: 'red', projectId: null, runId: 'a', rows: id === 'shared:n' ? [row] : [row, row] },
  })) as unknown as GraphNode[]
  const joined = ids.map(id => ({
    ...{ id: `to:${id}`, source: 'agent:w0-0', target: id },
    ...{ active: false, shared: 'red' },
  })) as unknown as GraphEdge[]
  const { positions: pos, sizes, lines } = layoutGraph([...nodes, ...cards], [...edges, ...joined], 'down', 2)
  const foot = (id: string) => pos[id].y + (sizes[id]?.height ?? NODE_H)
  expect(pos[ids[0]].x).toBe(pos[ids[1]].x)
  expect(pos[ids[0]].y).toBeGreaterThan(foot('agent:w0-0'))
  expect(pos[ids[1]].y).toBeGreaterThan(foot(ids[0]))
  expect(pos['agent:w0-1'].x).toBeGreaterThan(pos[ids[0]].x + sizes[ids[0]].width)
  // (With room for five they stand beside it.)
  const wide = layoutGraph([...nodes, ...cards], [...edges, ...joined], 'down').positions
  expect(ids.map(id => wide[id].x - wide['agent:w0-0'].x)).toEqual([NODE_W + 24, NODE_W + 24])
  expect(wide[ids[0]].y).toBe(wide['agent:w0-0'].y)
  // The second hangs from the first.
  const { x1, x2, y1, y2 } = lines['to:output:n']
  expect([x1 - x2, y1, y2]).toEqual([0, foot(ids[0]), pos[ids[1]].y])
  expect(pos['agent:w0-2'].y).toBeGreaterThan(foot(ids[1]))
  expect(Object.keys(lines).sort()).toEqual(['to:output:n', 'to:shared:n'])
})

test('going right, an answer several woke stands in the row of the first: the notes of the others keep their lines', () => {
  const { nodes, edges } = theirs()
  const by = ['w0-1', 'w0-2']
  const row = { kind: 'notebook', text: 'noted' }
  const cards = by.map(id => ({
    ...{ id: `shared:${id}`, kind: 'shared', runId: 'a', refId: id },
    data: { who: id, colour: 'red', projectId: null, runId: 'a', rows: [row] },
  })) as unknown as GraphNode[]
  const joined = by.map(id => ({
    ...{ id: `to:${id}`, source: `agent:${id}`, target: `shared:${id}` },
    ...{ active: false, shared: 'red' },
  })) as unknown as GraphEdge[]
  const { lines } = layoutGraph([...nodes, ...cards], [...edges, ...joined], 'right')
  expect(Object.keys(lines).sort()).toEqual(['to:w0-1', 'to:w0-2'])
})

test('going right, the cards of an agent with another box after it stand under it, on a line - at the row’s end they were taken for that one’s', () => {
  const { nodes, edges } = withCards(chain(1, [{ by: ['s0'] }]), {
    'shared:s0': 'agent:s0',
    'output:s0': 'agent:s0',
    'shared:w0': 'agent:w0',
  })
  const { positions: pos, sizes, lines } = layoutGraph(nodes, edges, 'right')
  expect(pos['agent:w0'].y).toBe(pos['agent:s0'].y)
  const foot = (id: string) => pos[id].y + (sizes[id]?.height ?? NODE_H)
  for (const [card, over] of [
    ['shared:s0', 'agent:s0'],
    ['output:s0', 'shared:s0'],
  ]) {
    expect(pos[card], card).toEqual({ x: pos['agent:s0'].x, y: foot(over) + 14 })
    const { x1, x2, y1, y2 } = lines[`to:${card}`]
    expect([x1 - x2, y1, y2], card).toEqual([0, foot(over), pos[card].y])
  }
  // The last one's is right of it, as before.
  expect(pos['shared:w0'].x).toBeGreaterThan(pos['agent:w0'].x + NODE_W)
  expectSound(nodes)
})

test('as many abreast as can be read, else as many as draw it largest; a few pixels change nothing', () => {
  const rows = (n: number, width: number, height = 650, now = 5) => {
    const nodes = team(n)
    const columns = bestColumns(nodes, opens(nodes), { width, height }, now)
    const { positions: pos } = layoutGraph(nodes, opens(nodes), 'down', columns)
    const tops = Array.from({ length: n }, (_, i) => pos[`agent:s${i}`].y)
    return [...new Set(tops)].map(y => tops.filter(top => top === y).length)
  }
  const at = (width: number) => [1, 2, 3, 5, 6].map(n => rows(n, width).join('+'))
  expect(at(910)).toEqual(['1', '2', '3', '5', '3+3'])
  expect(at(480)).toEqual(['1', '2', '3', '2+2+1', '2+2+2'])
  expect(at(328)).toEqual(['1', '2', '2+1', '2+2+1', '2+2+2'])
  // Dragged to and fro over the width at which they change, they stay as they are.
  const nodes = team(3)
  const best = (width: number, now: number) => bestColumns(nodes, opens(nodes), { width, height: 650 }, now)
  const turn = Array.from({ length: 200 }, (_, i) => 500 - i).find(width => best(width, 5) !== 5)!
  const narrow = best(turn, 5)
  expect([1, 5, 10, 20].map(by => best(turn + by, narrow))).toEqual([narrow, narrow, narrow, narrow])
  expect(best(turn + 60, narrow)).toBe(5)
})

test('a long chain that is read in parts is as wide as can be read, those opened together abreast', () => {
  const long = chain(
    2,
    Array.from({ length: 6 }, (_, i) => ({ by: i ? [`w${i - 1}-0`, `w${i - 1}-1`] : ['s0', 's1'], opens: 2 })),
  )
  for (const [width, abreast] of [
    [910, true],
    [480, true],
    [230, false],
  ] as const) {
    const columns = bestColumns(long.nodes, long.edges, { width, height: 650 }, 5)
    const { positions: pos } = layoutGraph(long.nodes, long.edges, 'down', columns)
    expect(pos['agent:w5-0'].y === pos['agent:w5-1'].y, `${width}`).toBe(abreast)
  }
})

/** Your words sent into the answer `id`, with so many files. */
const word = (id: string, files: number) => ({
  nodes: [
    { id: `request:${id}`, kind: 'request', runId: 'a', refId: id, into: id, data: { text: 'and this' } },
    ...Array.from({ length: files }, (_, i) => ({
      ...{ id: `attachment:${id}-${i}`, kind: 'attachment', runId: 'a', refId: `${id}-${i}`, into: id },
      data: { name: 'names.txt', label: 'TXT', colour: 'red', meta: '1 line' },
    })),
  ] as unknown as GraphNode[],
  edges: [
    { id: `request:${id}>agent:${id}`, source: `request:${id}`, target: `agent:${id}`, active: false },
    ...Array.from({ length: files }, (_, i) => ({
      ...{ id: `handed:${id}-${i}`, source: `attachment:${id}-${i}`, target: `agent:${id}`, active: false },
    })),
  ] as GraphEdge[],
})

test.each([
  // (The canvas, less its buttons.)
  [420, 1],
  [420, 2],
  [520, 1],
  [520, 2],
  [970, 1],
  [970, 2],
])(
  'going down, your words sent into an answer take no column: at %i px those opened together are abreast, the words and their %i file(s) over their answer',
  (canvas, files) => {
    const requests = {
      both: [chain(2, [{ by: ['s0', 's1'], opens: 2 }, { by: ['w0-0', 'w0-1'] }]), ['w0']],
      one: [chain(2, [{ by: ['s0'], opens: 2 }, { by: ['w0-1'] }]), ['w0', 'w1']],
    } as const
    for (const [name, [request, into]] of Object.entries(requests)) {
      const words = into.map(id => word(id, files))
      const nodes = [...request.nodes, ...words.flatMap(one => one.nodes)]
      const edges = [...request.edges, ...words.flatMap(one => one.edges)]
      const room = { width: canvas - 41, height: 650 }
      const columns = bestColumns(nodes, edges, room, 5)
      const { positions: pos } = layoutGraph(nodes, edges, 'down', columns)
      // Who stands beside whom is as it is without the words.
      const bare = layoutGraph(
        [...request.nodes],
        [...request.edges],
        'down',
        bestColumns([...request.nodes], [...request.edges], room, 5),
      )
      for (const n of request.nodes) expect(pos[n.id].x, `${name} ${n.id}`).toBe(bare.positions[n.id].x)
      if (name === 'both') expect(pos['agent:s0'].y, name).toBe(pos['agent:s1'].y)
      expect(pos['agent:w0-0'].y, name).toBe(pos['agent:w0-1'].y)
      for (const id of into) {
        const stack = [
          `request:${id}`,
          ...Array.from({ length: files }, (_, i) => `attachment:${id}-${i}`),
          `agent:${id}`,
        ]
        expect(new Set(stack.map(one => pos[one].x)).size, `${name} ${id}`).toBe(1)
        const tops = stack.map(one => pos[one].y)
        expect(tops, `${name} ${id}`).toEqual([...tops].sort((a, b) => a - b))
      }
      const xs = nodes.map(n => pos[n.id].x)
      expect((Math.max(...xs) + NODE_W - Math.min(...xs)) * LEAST_ZOOM, name).toBeLessThan(room.width)
      expectOnward({ nodes, edges }, 'down', columns)
      expectSound(nodes)
    }
  },
)

test.each([1, 3])(
  'going down, your %i file(s) stand beside your message while all is read so, under it in a narrower canvas: they make nothing smaller there',
  files => {
    const request = chain(2, [])
    const own = word('lead', files)
    const nodes = [...request.nodes, ...own.nodes.slice(1).map(n => ({ ...n, into: undefined }))]
    const edges = [...request.edges, ...own.edges.slice(1)]
    const [message, first] = ['request:a', 'attachment:lead-0']
    // (300 px: two side by side can be read there; with the files in a column beside them they could not)
    for (const [width, under] of [
      [800, false],
      [300, true],
    ] as const) {
      const columns = bestColumns(nodes, edges, { width, height: 650 }, 5)
      const { positions: pos, ways } = layoutGraph(nodes, edges, 'down', columns)
      expect(pos[first].x === pos[message].x, `${width}`).toBe(under)
      expect(pos['agent:s0'].y, `${width}`).toBe(pos['agent:s1'].y)
      if (under) {
        const right = Math.max(...nodes.map(n => pos[n.id].x)) + NODE_W
        expect(right - Math.min(...nodes.map(n => pos[n.id].x))).toBe(2 * NODE_W + 40)
        // Your message's line goes straight on, out from under them.
        expect(ways['request:a>agent:lead']).toBeUndefined()
        expect(pos['agent:lead'].y).toBe(pos[`attachment:lead-${files - 1}`].y + FILE_H + STEP_DOWN)
      }
      expectOnward({ nodes, edges }, 'down', columns)
    }
    expectSound(nodes)
  },
)

/** `request` with a card under these: what they noted, or - `:top`, by the Orchestrator - everyone's. */
const withCards = ({ nodes, edges }: ReturnType<typeof chain>, cards: Record<string, string>) => ({
  nodes: [
    ...nodes,
    ...(Object.keys(cards).map(id => ({
      ...{ id, kind: 'shared', runId: 'a', refId: id },
      data: { who: id, colour: 'red', projectId: null, runId: 'a', rows: [{ kind: 'notebook', text: 'noted' }] },
    })) as unknown as GraphNode[]),
  ],
  edges: [
    ...edges,
    ...(Object.entries(cards).map(([id, by]) => ({
      ...{ id: `to:${id}`, source: by, target: id },
      ...{ active: false, shared: { colour: 'red' } },
    })) as GraphEdge[]),
  ],
})

test.each(['down', 'right'] as const)(
  'a box put elsewhere takes its cards along, and their lines, going %s: no other card',
  direction => {
    const { nodes, edges } = withCards(theirs(), {
      'shared:a:top': 'agent:lead',
      'output:a:lead': 'agent:lead',
      'shared:a:w0-1': 'agent:w0-1',
      'output:a:w0-1': 'agent:w0-1',
      'shared:a:s0': 'agent:s0',
    })
    const auto = layoutGraph(nodes, edges, direction)
    const by = (id: string, x: number, y: number) => ({ x: auto.positions[id].x + x, y: auto.positions[id].y + y })
    expect(withPut(nodes, edges, auto, {})).toEqual(auto)
    const put = withPut(nodes, edges, auto, { 'agent:w0-1': by('agent:w0-1', 300, -70) })
    const own = ['agent:w0-1', 'shared:a:w0-1', 'output:a:w0-1']
    for (const n of nodes)
      expect(put.positions[n.id], n.id).toEqual(own.includes(n.id) ? by(n.id, 300, -70) : by(n.id, 0, 0))
    for (const [id, l] of Object.entries(auto.lines))
      expect(put.lines[id], id).toEqual(
        own.includes(id.slice(3)) ? { x1: l.x1 + 300, y1: l.y1 - 70, x2: l.x2 + 300, y2: l.y2 - 70 } : l,
      )
    expect(auto.lines).toHaveProperty(['to:shared:a:w0-1'])

    // The Orchestrator's: everyone's card goes along as what it made does. One put elsewhere itself stays there, still joined.
    const box = { 'agent:lead': by('agent:lead', 300, -70) }
    const lead = withPut(nodes, edges, auto, box)
    for (const id of ['shared:a:top', 'output:a:lead']) expect(lead.positions[id], id).toEqual(by(id, 300, -70))
    expect(lead.positions['shared:a:s0']).toEqual(auto.positions['shared:a:s0'])
    const l = auto.lines['to:shared:a:top']
    expect(lead.lines['to:shared:a:top']).toEqual({ x1: l.x1 + 300, y1: l.y1 - 70, x2: l.x2 + 300, y2: l.y2 - 70 })
    const apart = withPut(nodes, edges, auto, { ...box, 'shared:a:top': by('shared:a:top', 0, 200) })
    expect(apart.positions['shared:a:top']).toEqual(by('shared:a:top', 0, 200))
    expect(apart.lines['to:shared:a:top']).toEqual({ x1: l.x1 + 300, y1: l.y1 - 70, x2: l.x2, y2: l.y2 + 200 })
  },
)

test.each(['down', 'right'] as const)(
  'your words put elsewhere take their files along, going %s - not one dragged itself, nor another message’s',
  direction => {
    const request = chain(1, [{ by: ['s0'], opens: 2 }])
    const [into, first] = [word('w0', 2), word('a', 1)]
    const files = first.nodes.slice(1).map(n => ({ ...n, into: undefined }))
    const nodes = [...request.nodes, ...into.nodes, ...files]
    const auto = layoutGraph(nodes, [...request.edges, ...into.edges], direction)
    const by = (id: string, x: number, y: number) => ({ x: auto.positions[id].x + x, y: auto.positions[id].y + y })
    const alone = { x: 5, y: 900 }
    const put = withPut(nodes, request.edges, auto, {
      'request:w0': by('request:w0', 40, 50),
      'attachment:w0-1': alone,
    }).positions
    expect(put['attachment:w0-0']).toEqual(by('attachment:w0-0', 40, 50))
    expect(put['attachment:w0-1']).toEqual(alone)
    expect(put['attachment:a-0']).toEqual(auto.positions['attachment:a-0'])
    // (One that a click moved a pixel was not put anywhere.)
    const clicked = { 'request:w0': by('request:w0', 40, 50), 'attachment:w0-1': by('attachment:w0-1', 1, 0) }
    expect(withPut(nodes, request.edges, auto, clicked).positions['attachment:w0-1']).toEqual(
      by('attachment:w0-1', 41, 50),
    )
    const own = withPut(nodes, request.edges, auto, { 'request:a': by('request:a', 40, 50) }).positions
    expect(own['attachment:a-0']).toEqual(by('attachment:a-0', 40, 50))
    expect(own['attachment:w0-0']).toEqual(auto.positions['attachment:w0-0'])
  },
)

test('the files in a box of them move with it once, not twice; their lines’ ways are let go', () => {
  const nodes = [
    node('request:a', 'request', 'a'),
    node('files:a', 'files', 'a', undefined, { inside: 6 }),
    ...[0, 1].map(i => node(`attachment:${i}`, 'attachment', 'a', 'files:a')),
    agentNode('lead'),
  ]
  const edges = [0, 1].map(i => ({
    ...{ id: `handed:${i}`, source: `attachment:${i}`, target: 'agent:lead', active: false },
  }))
  const auto = layoutGraph(nodes, edges, 'down')
  expect(Object.keys(auto.ways)).toEqual(['handed:0', 'handed:1'])
  const { x, y } = auto.positions['request:a']
  const put = withPut(nodes, edges, auto, { 'request:a': { x: x + 60, y } })
  expect(put.positions['files:a'].x).toBe(auto.positions['files:a'].x + 60)
  expect(put.positions['attachment:1']).toEqual(auto.positions['attachment:1'])
  expect(put.ways).toEqual({})
})

test('a line that goes round the rows is an ordinary one once an end of it was put elsewhere; one moved a pixel by a click keeps its way', () => {
  const nodes = team(6)
  const past = [3, 4, 5].map(i => `waits:agent:s${i}>agent:s0`)
  const waits = past.map((id, i) => ({ id, source: `agent:s${i + 3}`, target: 'agent:s0', active: false, waits: true }))
  const edges = [...opens(nodes), ...waits]
  const auto = layoutGraph(nodes, edges, 'down', 3)
  expect(Object.keys(auto.ways)).toEqual(past)
  const moved = (id: string, by: number) => {
    const { x, y } = auto.positions[id]
    return Object.keys(withPut(nodes, edges, auto, { [id]: { x: x + by, y } }).ways)
  }
  expect(moved('agent:s4', 200)).toEqual([past[0], past[2]])
  expect(moved('agent:s4', 1)).toEqual(past)
  expect(moved('agent:s0', 200)).toEqual([])
  // (One that is no end of them.)
  expect(moved('agent:lead', 200)).toEqual(past)
})
