import { readFileSync } from 'node:fs'
import { fireEvent, render, screen, within } from '@testing-library/react'
import { type Node, type NodeProps, Position, ReactFlowProvider } from '@xyflow/react'
import { describe, expect, test, vi } from 'vitest'
import type { Agent, Merge, View } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { agent, convState, fileChange, run, userMessage } from '../test-fixtures'
import { type CrewData, crewsOf, holdsOf, placesOf } from './bestWay'
import { CrewNode } from './CrewNode'
import type { GraphEdge, GraphNode } from './deriveGraph'
import { type Direction, crosses, layoutGraph } from './layout'
import { at, finding, handed, mapOf, mended, planWaits, planWork, row, shows, taken, worker } from './planMap.fixtures'
import { mapSize } from './planLayout'
import { GoalNode, StepAgent } from './PlanNodes'
import { NodeActions } from './toggleGroup'

type CrewProps = NodeProps<Node<CrewData & Record<string, unknown>>>

const way = (name: string, from: number, to?: number, over: Partial<Agent> = {}) =>
  worker(name, null, from, to, { try_round: 1, ...over })
// (As the server keeps it: a card not taken is `interrupted` and `waits`, tests/test_best_way.py.)
const measured = (now: number | null, { before, ...more }: { before?: number; round?: number; why?: string } = {}) => {
  // (What is not known of it is null.)
  const values = [{ what: 'Load', before: before ? `${before}` : null, now: now === null ? null : `${now}` }]
  return { waits: true, tried: { values, round: 1, rounds: 3, ...more } } as NonNullable<Merge['taken']>
}
const takenIn = (id: string, minute: number, tried = measured(null)): Merge => ({
  ...taken(id, 'applied', { ...tried, waits: false }),
  decided_at: at(minute),
})

const committed = (undone: boolean) =>
  ({ state: 'committed', message: '', sha: 'abc', undone }) as unknown as Merge['commit']

/** A request with no list of steps: its Orchestrator, at work, and those it opened. */
const noPlan = (agents: Agent[], over: Partial<ConvState> = {}) =>
  convState({
    runs: [run('w', 'running', { started_at: at(0) })],
    messages: [userMessage('w', 'Two ways, take the best')],
    agents: [agent('w'), ...agents],
    ...over,
  })

const crewsIn = ({ nodes }: ReturnType<typeof mapOf>) => nodes.filter(node => node.kind === 'crew')
/** Of each row under the boxes: its round, what its frame says, and each box as it reads. */
const read = (state: ConvState) =>
  crewsIn(mapOf(state)).map(({ data }) => {
    const { round, note, team } = data as CrewData
    const said = team.map(({ name, way: mark, look }) =>
      [name, mark?.now[0]?.value, mark?.taken && 'taken', mark?.why, mark?.left && 'left', look === 'lost' && 'lost']
        .filter(Boolean)
        .join(' '),
    )
    return [round, note, ...said]
  })
/** "W>0", "0>1", "2>G": every line between the boxes, a row of ways by its place. */
const linesOf = ({ edges }: ReturnType<typeof mapOf>) => {
  const name = (id: string) => (id === 'agent:w' ? 'W' : id === 'goal:w' ? 'G' : id.replace(/^(step|crew):w:/, '$1 '))
  return edges.filter(e => e.step).map(e => `${name(e.source)} ${e.step === 'done' ? '>' : '..'} ${name(e.target)}`)
}

test('a job of no ways has no frame, whoever looks at it, and a request of no list is drawn as it was', () => {
  const plain = [worker('Coder', 1, 1, 3), worker('Tester', 1, 4, 5, { role_name: 'Tester', findings: [finding()] })]
  const listed = mapOf(planWork([shows([row(1, 'inProgress'), row(2), row(3)])], plain))
  expect(crewsIn(listed)).toEqual([])
  expect(listed.box(1).team.map(one => [one.name, one.way])).toEqual([
    ['Coder', undefined],
    ['Tester', undefined],
  ])
  const { nodes } = mapOf(noPlan(plain.map(one => ({ ...one, step: null }))))
  expect(nodes.map(node => node.kind)).toEqual(['request', 'agent', 'agent', 'agent'])
})

test('with no plan: a frame under the Orchestrator, a box for each way, what was measured once there is something', () => {
  const both = [way('Coder', 1), way('Coder 2', 1)]
  const begun = mapOf(noPlan(both))
  expect(read(noPlan(both))).toEqual([[1, '', 'Coder', 'Coder 2']])
  expect(linesOf(begun)).toEqual(['W > crew 0'])
  expect(begun.nodes.map(node => node.kind)).toEqual(['request', 'agent', 'crew'])
  expect(begun.nodes[1].data).toMatchObject({ job: '2 ways in 1 round' })
  // One is measured, the other works on: nothing is taken, and nobody says none was.
  const one = noPlan([way('Coder', 1, 5), both[1]], {
    merges: [taken('Coder', 'interrupted', measured(78, { before: 91 }))],
  })
  expect(read(one)).toEqual([[1, 'Load: 91', 'Coder 78', 'Coder 2']])
})

test('the one taken says why, the other is left; one that failed says so and stays; a Tester stands outside, after them', () => {
  const state = noPlan(
    [
      way('Coder', 1, 5),
      way('Coder 2', 1, 6),
      way('Coder 3', 1, 3, { status: 'failed', error: 'boom' }),
      worker('Tester', null, 8, 9, { role_name: 'Tester', findings: [] }),
    ],
    {
      merges: [
        taken('Coder', 'interrupted', measured(78, { before: 91 })),
        takenIn('Coder 2', 7, measured(80, { before: 91, why: 'lighter' })),
      ],
    },
  )
  expect(read(state)).toEqual([
    [1, 'Load: 91', 'Coder 78 left', 'Coder 2 80 taken lighter', 'Coder 3 lost'],
    [null, '', 'Tester'],
  ])
  expect(linesOf(mapOf(state))).toEqual(['W > crew 0', 'crew 0 > crew 1'])
  expect(crewsIn(mapOf(state)).map(node => (node.data as CrewData).joins)).toEqual([true, false])
  // Taken by the user, with no reason and nothing measured on record: nothing is made up.
  const bare = noPlan([way('Coder', 1, 5), way('Coder 2', 1, 6)], {
    merges: [{ ...takenIn('Coder', 7), taken: null }],
  })
  expect(read(bare)).toEqual([[1, '', 'Coder taken', 'Coder 2 left']])
})

test('one taken in and undone since is not the one taken, nor what a later round begins with; its round stays a frame of its own', () => {
  const undone = { ...takenIn('Coder 2', 7, measured(74, { before: 62, why: 'lighter' })), commit: committed(true) }
  const merges = [taken('Coder', 'interrupted', measured(70, { before: 62 })), undone]
  const ways = [way('Coder', 1, 5), way('Coder 2', 1, 6)]
  const begun = way('Coder 3', 10, undefined, { try_round: 2 })
  expect(read(noPlan([...ways, begun], { merges }))).toEqual([
    [1, 'Load: 62 · none taken', 'Coder 70 left', 'Coder 2 74 left'],
    [2, 'Load: 62', 'Coder 3'],
  ])
  // (...and of another job of the same answer.)
  const other = { ...begun, try_round: 1 }
  expect(read(noPlan([...ways, other], { merges })).map(([round, , ...boxes]) => [round, boxes.length])).toEqual([
    [1, 2],
    [1, 1],
  ])
  expect(read(noPlan(ways, { merges: [merges[0], { ...undone, commit: committed(false) }] }))[0]).toContain(
    'Coder 2 74 taken lighter',
  )
})

test('a later round is a frame of its own under the first, and begins with what that one left; one sent back opens none', () => {
  const second = [way('Coder 3', 10, 14, { try_round: 2 }), way('Coder 4', 10, undefined, { try_round: 2 })]
  const merges = [
    taken('Coder', 'interrupted', measured(70, { before: 62 })),
    takenIn('Coder 2', 7, measured(74, { before: 62 })),
    taken('Coder 3', 'interrupted', measured(85, { round: 2, before: 74 })),
  ]
  const state = noPlan([way('Coder', 1, 5), way('Coder 2', 1, 6), worker('Mender', null, 8, 9), ...second], { merges })
  expect(read(state)).toEqual([
    [1, 'Load: 62', 'Coder 70 left', 'Coder 2 74 taken'],
    [null, '', 'Mender'],
    [2, 'Load: 74', 'Coder 3 85', 'Coder 4'],
  ])
  expect(mapOf(state).nodes.find(node => node.id === 'agent:w')!.data).toMatchObject({ job: '4 ways in 2 rounds' })
  // The one taken goes on in the next answer, to mend: the same box, in its own round.
  const on = way('Coder 2 on', 20, undefined, {
    continues_id: 'Coder 2',
    try_round: null,
    run_id: 'x',
    parent_agent_id: 'x',
  })
  const next = {
    ...state,
    runs: [
      { ...state.runs[0], status: 'completed' as const },
      run('x', 'running', { woken: 'report', woken_by: 'w' } as never),
    ],
    agents: [...state.agents, agent('x'), on],
  }
  expect(read(next).map(([round, , ...names]) => [round, names.length])).toEqual([
    [1, 2],
    [null, 1],
    [2, 2],
  ])
  expect(read(next)[0]).toContain('Coder 2 on 74 taken')
})

test('none was taken is said once the round is over, never while the Orchestrator may still choose', () => {
  const both = [way('Coder', 1, 5), way('Coder 2', 1, 6)]
  const merges = [
    taken('Coder', 'interrupted', measured(78, { before: 91 })),
    taken('Coder 2', 'interrupted', measured(74, { before: 91 })),
  ]
  expect(read(noPlan(both, { merges }))).toEqual([[1, 'Load: 91', 'Coder 78', 'Coder 2 74']])
  const over = { runs: [run('w', 'completed')], merges }
  expect(read(noPlan(both, over))).toEqual([[1, 'Load: 91 · none taken', 'Coder 78 left', 'Coder 2 74 left']])
  // With nothing on record that could be taken - plans that were only written -, it is not known.
  expect(read(noPlan(both, { runs: [run('w', 'completed', { plan_turn: true })] }))).toEqual([
    [1, 'plans', 'Coder', 'Coder 2'],
  ])
})

const planned = (n: number, first: 'inProgress' | 'completed', more: Agent[] = [], over: Partial<ConvState> = {}) =>
  planWork(
    [shows([row(1, first), row(2, 'pending', { after: [1] }), row(3, 'pending', { after: [2] })])],
    [way('Coder', 1, 5, { step: 1 }), way('Coder 2', 1, 6, { step: n }), ...more],
    {
      merges: [taken('Coder', 'interrupted', measured(78)), takenIn('Coder 2', 7, measured(80, { why: 'lighter' }))],
      ...over,
    },
  )

test('with a plan: under the step they were opened for, before those that wait for it; its steps stay as they are', () => {
  const state = planned(1, 'completed', [worker('Tester', 2, 8, undefined, { role_name: 'Tester' })])
  state.merges.forEach((card, i) =>
    card.files.push({ path: `${i}.py`, kind: 'new', state: 'ready', additions: 5 + i, deletions: 0 }),
  )
  const map = mapOf(state)
  expect(map.boxes.map(box => box.name)).toEqual(['Step 1', 'Step 2', 'Step 3'])
  expect(linesOf(map)).toEqual(['step 1 > crew 0', 'W > step 1', 'crew 0 > step 2', 'step 2 .. step 3'])
  expect([map.box(1).team, map.box(1).more]).toEqual([[], 0])
  // The step came to what the one taken did, which its box says already.
  expect(map.box(1).line).toMatch(/^1 file, \+6 /)
  expect(map.box(1).said).toBe('')
  expect(map.box(2).team.map(one => one.name)).toEqual(['Tester'])
  // One opened for the same step after them stands under their frame.
  const looked = planned(1, 'inProgress', [worker('Tester', 1, 8, undefined, { role_name: 'Tester' })])
  expect(read(looked).map(([round, , ...names]) => [round, names.length])).toEqual([
    [1, 2],
    [null, 1],
  ])
  expect(linesOf(mapOf(looked))).toContain('crew 1 .. step 2')
  // That none was taken stands on the frame, not in the step.
  expect(mapOf(planned(1, 'completed', [], { merges: [] })).box(1).line).not.toMatch(/None taken/)
})

test('a plan that has a step for each way: the frame stands in their place and says their words, the count and their panel stay', () => {
  const steps = (after: number[]) => [
    row(1, 'completed', { after: [], step: 'First way: # in the note' }),
    row(2, 'completed', { after, step: 'Second way: a field of its own' }),
    row(3, 'pending', { after: [1, 2] }),
  ]
  const state = { ...planned(2, 'completed'), toolCalls: [shows(steps([]))] }
  const map = mapOf(state)
  expect(read(state)).toEqual([[1, '', 'Coder 78 left', 'Coder 2 80 taken lighter']])
  expect(map.boxes.map(box => box.n)).toEqual([3])
  const { team, hidden } = crewsIn(map)[0].data as CrewData
  expect(team.map(one => one.way!.what)).toEqual(['First way: # in the note', 'Second way: a field of its own'])
  expect(hidden.map(node => node.id)).toEqual(['step:w:1', 'step:w:2'])
  expect(linesOf(map)).toEqual(['W > crew 0', 'crew 0 > step 3'])
  expect(map.nodes.find(node => node.id === 'agent:w')!.data).toMatchObject({ job: '2 of 3 done' })
  for (const direction of ['down', 'right'] as const)
    standClear(map.nodes, map.edges, layoutGraph(map.nodes, map.edges, direction, 5))
  // One of them waits for the other: no line goes back up, nor from the frame to itself.
  expect(linesOf(mapOf({ ...state, toolCalls: [shows(steps([1]))] }))).toEqual(['W > crew 0', 'crew 0 > step 3'])
  // Something else on one of them, or two ways on one: the steps keep their boxes, and none says that nothing was taken.
  const more = mapOf({
    ...state,
    agents: [...state.agents, worker('Tester', 1, 8, 9, { role_name: 'Tester', findings: [] })],
  })
  expect(more.boxes.map(box => box.n)).toEqual([1, 2, 3])
  const third = mapOf({ ...state, agents: [...state.agents, way('Coder 3', 1, 5, { step: 1 })] })
  expect(third.boxes.map(box => box.n)).toEqual([1, 2, 3])
  expect(third.box(1).line).not.toMatch(/None taken/)
})

test('a way says what way it is, by the job it was given; none given, nothing is made up', () => {
  const whats = (state: ConvState) =>
    crewsIn(mapOf(state)).flatMap(node => (node.data as CrewData).team.map(one => one.way?.what))
  expect(whats(noPlan([way('Coder', 1, 5, { job: 'Tag: in the note, with #' }), way('Coder 2', 1)]))).toEqual([
    'Tag: in the note, with #',
    null,
  ])
})

test('a plan and two rounds of one step: a frame under the other, and the steps as they were', () => {
  const steps = [row(1, 'inProgress'), row(2, 'pending', { after: [1] }), row(3, 'pending', { after: [2] })]
  const second = [
    way('Coder 3', 10, 14, { step: 1, try_round: 2 }),
    way('Coder 4', 10, undefined, { step: 1, try_round: 2 }),
  ]
  const state = planWork(
    [shows(steps)],
    [way('Coder', 1, 5, { step: 1 }), way('Coder 2', 1, 6, { step: 1 }), ...second],
    {
      merges: [
        taken('Coder', 'interrupted', measured(70, { before: 62 })),
        takenIn('Coder 2', 7, measured(74, { before: 62 })),
      ],
    },
  )
  expect(read(state)).toEqual([
    [1, 'Load: 62', 'Coder 70 left', 'Coder 2 74 taken'],
    [2, 'Load: 74', 'Coder 3', 'Coder 4'],
  ])
  const map = mapOf(state)
  expect(map.boxes.map(box => box.name)).toEqual(['Step 1', 'Step 2', 'Step 3'])
  expect(linesOf(map)).toEqual([
    'step 1 > crew 0',
    'crew 0 > crew 1',
    'W > step 1',
    'crew 1 .. step 2',
    'step 2 .. step 3',
  ])
  for (const direction of ['down', 'right'] as const)
    standClear(map.nodes, map.edges, layoutGraph(map.nodes, map.edges, direction, 5))
})

test('a way that goes on in the next answer is where its findings lead, also those it was handed before', () => {
  const state = lookedAt(noPlan, null)
  const on = way('Coder on', 20, undefined, {
    continues_id: 'Coder',
    try_round: null,
    run_id: 'x',
    parent_agent_id: 'x',
  })
  const next = {
    ...state,
    runs: [
      { ...state.runs[0], status: 'completed' as const },
      run('x', 'running', { woken: 'report', woken_by: 'w' } as never),
    ],
    agents: [
      ...state.agents.map(one =>
        one.id === 'Coder' ? { ...one, status: 'completed' as const, ended_at: at(15) } : one,
      ),
      agent('x'),
      on,
    ],
  }
  const found = mapOf(next).edges.filter(one => one.findings !== undefined)
  expect(found.map(one => one.ends)).toEqual([['agent:Tester', 'agent:Coder on']])
})

test('a way is as large as its card says, whatever it wrote and deleted on the way; with no card, by its edits', () => {
  const edit = (id: string, by: string, path: string, additions: number, deletions = 0) =>
    fileChange(id, 'w', { agent_id: by, path, additions, deletions, status: 'in_copy' })
  const card = (id: string, files: object[]) => ({ ...taken(id, 'interrupted', measured(70)), files }) as Merge
  const file = (path: string, additions: number | null = null) =>
    ({ path, kind: 'new', state: 'ready', additions, deletions: additions && 0 }) as const
  const names = ['Coder', 'Coder 2', 'Coder 3', 'Coder 4']
  const state = noPlan(
    names.map(name => way(name, 1, 5, { report: 'Nothing to change.' })),
    {
      fileChanges: [
        ...names.map(name => edit(`e-${name}`, name, 'search.py', 211)),
        ...names.map(name => edit(`n-${name}`, name, 'scratch.py', 663)),
        ...names.map(name => edit(`d-${name}`, name, 'scratch.py', 0, 6)),
      ],
      merges: [
        // (Sent back, it has a second card; an empty file has no lines on record.)
        card('Coder', [file('old.py', 9)]),
        { ...card('Coder', [file('search.py', 211), file('__init__.py')]), id: 'again' },
        card('Coder 2', []),
        card('Coder 3', [file('map.png')]),
      ],
    },
  )
  const { team } = crewsIn(mapOf(state))[0].data as CrewData
  expect(team.map(one => one.line)).toEqual(['2 files, +211 −0', 'Nothing to change', '1 file', '2 files, +874 −6'])
})

test('a round begins as the server recorded it before its ways; with nothing recorded yet, as the last one left it', () => {
  type Kept = [what: string, before: string | null, now: string | null]
  /** Of each round two ways: what was measured of its first, and whether that was taken. */
  const rounds = (...all: { kept: Kept[]; taken?: boolean }[]) =>
    noPlan(
      all.flatMap((_, i) =>
        [1, 2].map(n => way(`Coder ${n}`, i * 10 + 1, i * 10 + 5, { id: `${i + 1}-${n}`, try_round: i + 1 })),
      ),
      {
        merges: all.map(({ kept, taken: isIn }, i) => {
          const values = kept.map(([what, before, now]) => ({ what, before, now }))
          const tried = { waits: true, tried: { values, round: i + 1, rounds: 3 } }
          return isIn ? takenIn(`${i + 1}-1`, i * 10 + 6, tried) : taken(`${i + 1}-1`, 'interrupted', tried)
        }),
      },
    )
  const notes = (state: ConvState) => read(state).map(([, note]) => note)
  const first = { kept: [['Search time', '1.8 s', '0.2 s']] as Kept[], taken: true }
  // Another thing is measured in the second: its own record, never the first's value over it.
  const size: Kept = ['Page size', '91 KB', '80 KB']
  expect(notes(rounds(first, { kept: [size], taken: true }))).toEqual(['Search time: 1.8 s', 'Page size: 91 KB'])
  // The same thing again: the server has it as the way taken in left it.
  const again: Kept = ['Search time', '0.2 s', '0.1 s']
  expect(notes(rounds(first, { kept: [again] }))).toEqual(['Search time: 1.8 s', 'Search time: 0.2 s'])
  // Nothing on record of the round: as the last one left it - or, of one that took none, as it found it.
  expect(notes(rounds(first, { kept: [], taken: true }))[1]).toBe('Search time: 0.2 s')
  expect(notes(rounds({ ...first, taken: false }, { kept: [], taken: true }))[1]).toBe('Search time: 1.8 s')
  // What the way taken in came to is not known: neither is what the next began with.
  const unread: Kept = ['Search time', '1.8 s', null]
  expect(notes(rounds({ kept: [unread], taken: true }, { kept: [], taken: true }))).toEqual(['Search time: 1.8 s', ''])
})

test('a plan with a step for each round, and the same names in both: each frame under its own step, nothing twice', () => {
  const steps = [
    row(1, 'completed', { step: 'First round: two ways' }),
    row(2, 'completed', { step: 'Second round: two ways', after: [1] }),
    row(3, 'pending', { after: [2] }),
  ]
  const ways = [1, 2].flatMap(round =>
    ['Coder', 'Coder 2'].map(name =>
      way(name, round * 10, round * 10 + 4, { id: `${name}-${round}`, step: round, try_round: round }),
    ),
  )
  const state = planWork([shows(steps)], ways, {
    merges: [
      takenIn('Coder-1', 15, measured(82, { before: 91 })),
      taken('Coder 2-1', 'interrupted', measured(80, { before: 91 })),
      takenIn('Coder 2-2', 25, measured(85, { round: 2, before: 82 })),
    ],
  })
  const map = mapOf(state)
  expect(read(state)).toEqual([
    [1, 'Load: 91', 'Coder 82 taken', 'Coder 2 80 left'],
    [2, 'Load: 82', 'Coder left', 'Coder 2 85 taken'],
  ])
  expect(linesOf(map).sort()).toEqual([
    'W > step 1',
    'crew 0 > step 2',
    'crew 1 > step 3',
    'step 1 > crew 0',
    'step 2 > crew 1',
  ])
  expect(map.boxes.flatMap(box => box.team)).toEqual([])
  expect(map.nodes.filter(node => node.kind === 'agent')).toHaveLength(1)
})

test('a step whose ways have rounds is taken up again, not in a round of its own; one with none reads as ever', () => {
  const lists = (...all: ('completed' | 'inProgress')[]) =>
    all.map(status => shows([row(1, status), row(2, status), row(3)]))
  const ways = [way('Coder', 1, 5, { step: 1 }), way('Coder 2', 1, 6, { step: 1 })]
  const said = (...all: Parameters<typeof lists>) => {
    const { box } = mapOf(planWork(lists(...all), ways, { merges: [takenIn('Coder', 7)] }))
    return [box(1).line, box(2).line]
  }
  const [done, begun] = ['completed', 'inProgress'] as const
  expect(said(done)).toEqual(['Done', 'Done'])
  const works = 'The Orchestrator works on it'
  expect(said(done, begun)[1]).toBe(`Second round: ${works}`)
  expect(said(done, begun, done)).toEqual(['Done, taken up again', 'Done, second round'])
  expect(said(done, begun, done, begun, done)).toEqual(['Done, taken up again, 2 times', 'Done, third round'])
})

test('a plan that waits comes after the ways that wrote it', () => {
  const base = planWaits([row(1), row(2, 'pending', { after: [1] }), row(3, 'pending', { after: [2] })])
  const state = { ...base, agents: [...base.agents, way('Coder', 1, 5), way('Coder 2', 1, 6)] }
  state.runs = [{ ...state.runs[0], plan_turn: true }]
  expect(read(state)).toEqual([[1, 'plans', 'Coder', 'Coder 2']])
  expect(linesOf(mapOf(state)).slice(0, 2)).toEqual(['W > crew 0', 'crew 0 .. step 1'])
})

test('two jobs of one request, both of a first round, are two frames once one of the first was taken', () => {
  const one = { step: 0, run: 'w', from: at(1), to: at(3), round: 1, taken: null }
  const all = [
    { ...one, id: 'a' },
    { ...one, id: 'b', taken: at(4) },
    { ...one, id: 'c', from: at(5) },
  ]
  expect(crewsOf(all).map(crew => crew.ids)).toEqual([['a', 'b'], ['c']])
  // None taken, in another answer: after all of the first were over.
  const later = all.map(each => ({ ...each, taken: null, run: each.id === 'c' ? 'x' : 'w' }))
  expect(crewsOf(later).map(crew => crew.ids)).toEqual([['a', 'b'], ['c']])
  // Opened one after another in one answer they are one round.
  expect(crewsOf(all.map(each => ({ ...each, taken: null }))).map(crew => crew.ids)).toEqual([['a', 'b', 'c']])
})

const [two, one] = [[finding(), finding()], [finding()]]
const atWork = handed(['w', 'Tester', 'task'], ['Tester', 'w', 'report', 'x', two], ['w', 'Coder', 'message'])
/** ...it mended them, the Tester found one more, and that was mended too. */
const lookedTwice = handed(
  ['w', 'Tester', 'task'],
  ['Tester', 'w', 'report', 'x', two],
  ['w', 'Coder', 'message'],
  ['Coder', 'w', 'reply'],
  ['w', 'Tester', 'message'],
  ['Tester', 'w', 'reply', 'x', one],
  ['w', 'Coder', 'message'],
  ['Coder', 'w', 'reply'],
)
/** The first way was taken, and a Tester's findings went back to it. */
const lookedAt = (
  state: (agents: Agent[], over: Partial<ConvState>) => ConvState,
  step: number | null,
  { done = false, looks = step }: { done?: boolean; looks?: number | null } = {},
) =>
  state(
    [
      way('Coder', 1, done ? 5 : undefined, { step }),
      way('Coder 2', 1, 6, { step }),
      worker('Tester', looks, 8, 9, { role_name: 'Tester', findings: done ? one : two }),
      worker('Helper', step, 2, 3, { parent_agent_id: 'Coder 2', depth: 2 }),
    ],
    {
      merges: [takenIn('Coder', 7, measured(80, { why: 'It leaves the old notes as they are, and is far lighter' }))],
      fileChanges: [fileChange('f', 'w', { agent_id: 'Coder' })],
      channelMessages: done ? lookedTwice : atWork,
      ...(done && { runs: [run('w', 'completed', { started_at: at(0) })] }),
    },
  )
const inPlan = (agents: Agent[], over: Partial<ConvState>) =>
  planWork(
    [
      shows([
        row(1, over.runs ? 'completed' : 'inProgress'),
        row(2, over.runs ? 'completed' : 'pending', { after: [1] }),
        row(3, 'pending', { after: [1] }),
      ]),
    ],
    agents,
    over,
  )

/** Nothing stands on another, and no line of the steps runs through a box. */
function standClear(nodes: GraphNode[], edges: GraphEdge[], layout: ReturnType<typeof layoutGraph>) {
  const boxes = nodes.map(node => ({
    id: node.id,
    ...layout.positions[node.id],
    ...(layout.sizes[node.id] ?? (node.kind === 'step' ? mapSize(node) : { width: 220, height: 80 })),
  }))
  for (const [i, a] of boxes.entries())
    for (const b of boxes.slice(i + 1))
      expect(
        a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height,
        `${a.id} on ${b.id}`,
      ).toBe(false)
  for (const edge of edges.filter(one => one.step))
    layout.trunks[edge.id].slice(1).forEach((to, i) => {
      const from = layout.trunks[edge.id][i]
      for (const box of boxes)
        expect(crosses({ x1: from.x, y1: from.y, x2: to.x, y2: to.y }, [box]), `${edge.id} through ${box.id}`).toBe(
          false,
        )
    })
}

describe.each<[Direction, number]>([
  ['down', 5],
  ['down', 1],
  ['right', 5],
])('going %s, %i in a row', (direction, columns) => {
  test.each([
    ['no plan', 'at work', lookedAt(noPlan, null)],
    ['no plan', 'done', lookedAt(noPlan, null, { done: true })],
    ['a plan', 'at work', lookedAt(inPlan, 1)],
    ['a plan', 'done', lookedAt(inPlan, 1, { done: true })],
    ['a Tester of its own step', 'at work', lookedAt(inPlan, 1, { looks: 2 })],
    ['a Tester of its own step', 'done', lookedAt(inPlan, 1, { looks: 2, done: true })],
  ])('%s, %s: nothing on another, and what a Tester found leads to the box of the way', (plan, stands, state) => {
    const map = mapOf(state)
    const { nodes, edges } = map
    const layout = layoutGraph(nodes, edges, direction, columns)
    standClear(nodes, edges, layout)
    const crews = crewsIn(map)
    const inner = crews.flatMap(node =>
      placesOf(node.data as CrewData, direction === 'down').boxes.map(box => ({
        ...box,
        x: box.x + layout.positions[node.id].x,
        y: box.y + layout.positions[node.id].y,
      })),
    )
    const outside = plan !== 'a Tester of its own step'
    expect(inner.map(box => box.id)).toEqual(['Coder', 'Coder 2', 'Helper', ...(outside ? ['Tester'] : [])])
    const tester = [...crews.flatMap(node => (node.data as CrewData).team), ...map.boxes.flatMap(box => box.team)]
    expect(tester.find(one => one.id === 'Tester')).toMatchObject(
      stands === 'done'
        ? { line: '1 finding, open · looked 2 times', looks: 'Looked 2 times: 2 findings, then 1', found: 'open' }
        : { line: '2 findings', found: 'mending' },
    )
    const found = edges.filter(one => one.findings !== undefined)
    expect(found.map(one => [one.past ?? one.findings, one.active, one.target, one.ends?.[1]])).toEqual([
      [stands === 'done' ? '1 open' : 2, stands !== 'done', 'crew:w:0', 'agent:Coder'],
    ])
    const line = layout.trunks[found[0].id]
    const boxOf = (id: string) => inner.find(box => box.id === id)!
    // (The way that stands first: on the side it stands on, outside the frame.)
    const sideOf = (box: ReturnType<typeof boxOf>) =>
      direction === 'down' ? { x: box.x, y: box.y + box.height / 2 } : { x: box.x + box.width / 2, y: box.y }
    const across = direction === 'down' ? 'x' : 'y'
    expect(Math.min(...line.map(p => p[across]))).toBeLessThanOrEqual(layout.positions['crew:w:0'][across] - 42)
    expect(line.at(-1)).toEqual(sideOf(boxOf('Coder')))
    if (outside) expect(line[0]).toEqual(sideOf(boxOf('Tester')))
    // ...past the other ways, through none of them.
    line.slice(1).forEach((to, i) => {
      expect(crosses({ x1: line[i].x, y1: line[i].y, x2: to.x, y2: to.y }, inner)).toBe(false)
    })
  })
})

test('what was found after a round has its mark in the box of who found it', () => {
  const found = [mended(finding(), 'Coder'), finding()]
  const map = mapOf(
    inPlan(
      [
        way('Coder', 1, undefined, { step: 1 }),
        way('Coder 2', 1, 6, { step: 1 }),
        worker('Tester', 1, 8, 9, { role_name: 'Tester', findings: found }),
      ],
      {
        merges: [takenIn('Coder', 7)],
        channelMessages: handed(
          ['w', 'Tester', 'task'],
          ['Tester', 'w', 'report', 'x', found],
          ['w', 'Coder', 'message'],
        ),
      },
    ),
  )
  render(
    <ReactFlowProvider>
      {crewsIn(map).map(({ id, data }) => (
        <CrewNode key={id} {...({ data, sourcePosition: Position.Bottom } as unknown as CrewProps)} />
      ))}
    </ReactFlowProvider>,
  )
  expect(
    screen.getByRole('button', { name: /Tester.*Being mended.*2 findings: 1 mended, 1 being mended/ }),
  ).toBeVisible()
  expect(screen.getAllByRole('img', { name: 'Being mended' })).toHaveLength(1)
})

test('a step whose ways are back says that the work is in the project once one is taken, and not once that was undone', () => {
  const back = (merges: Merge[]) =>
    mapOf(
      inPlan([way('Coder', 1, 5, { step: 1 }), way('Coder 2', 1, 6, { step: 1 })], {
        merges,
        fileChanges: [
          fileChange('a', 'w', { agent_id: 'Coder', status: 'merged' }),
          fileChange('b', 'w', { agent_id: 'Coder 2', status: 'in_copy' }),
        ],
      }),
    ).box(1).line
  const other = taken('Coder 2', 'interrupted', measured(null))
  expect(back([takenIn('Coder', 7), other])).toMatch(/Its work is in the project$/)
  expect(back([other, { ...takenIn('Coder', 7), commit: committed(true) }])).not.toMatch(/in the project/)
})

test('with no plan, what the Orchestrator mended itself leads to its box, and is quiet once the answer is over', () => {
  const state = (over: Partial<ConvState> = {}) =>
    noPlan(
      [way('Coder', 1, 5), way('Coder 2', 1, 6), worker('Tester', null, 8, 9, { role_name: 'Tester', findings: two })],
      {
        merges: [takenIn('Coder', 7)],
        fileChanges: [fileChange('f', 'w', { agent_id: 'Coder' }), fileChange('own', 'w', { created_at: at(42) })],
        channelMessages: handed(['w', 'Tester', 'task'], ['Tester', 'w', 'report', 'x', two]),
        ...over,
      },
    )
  const went = (of: ConvState) =>
    mapOf(of)
      .edges.filter(one => one.findings !== undefined)
      .map(one => [one.source, one.target, one.past ?? one.findings])
  expect(went(state())).toEqual([['crew:w:1', 'agent:w', 2]])
  expect(went(state({ runs: [run('w', 'completed')] }))).toEqual([['crew:w:1', 'agent:w', '2 open']])
})

test('what a way made is not drawn round its frame, with a plan or without; what one after them made is, as ever', () => {
  const made = (by: string) =>
    ({ id: by, agent_id: by, run_id: 'w', path: `${by}.html`, kind: 'page', note: null }) as unknown as View
  const ways = (step: number | null) => [way('Coder', 1, 5, { step }), way('Coder 2', 1, 5, { step: step && step + 1 })]
  const tester = worker('Tester', null, 8, 9, { role_name: 'Tester', findings: [] })
  const all = [made('Coder'), made('Coder 2'), made('Tester')]
  const cards = ({ nodes, edges }: ReturnType<typeof mapOf>) =>
    nodes.filter(node => node.kind === 'shared').map(card => edges.find(one => one.target === card.id)?.source)
  const steps = [
    row(1, 'completed', { after: [] }),
    row(2, 'completed', { after: [] }),
    row(3, 'pending', { after: [1, 2] }),
  ]
  // (Of each step its way: the frame stands in their place.)
  expect(cards(mapOf(planWork([shows(steps)], ways(1)), all.slice(0, 2)))).toEqual([])
  const map = mapOf(noPlan([...ways(null), tester]), all)
  expect(cards(map)).toEqual(['crew:w:1'])
  const { positions, sizes } = layoutGraph(map.nodes, map.edges, 'down', 5)
  const card = map.nodes.find(node => node.kind === 'shared')!
  expect(positions[card.id].y).toBeGreaterThan(positions['crew:w:1'].y + sizes['crew:w:1'].height)
})

test('the frame says its round and how it was before; each box its own, is read whole and opens the agent', () => {
  const state = noPlan(
    [way('Coder', 1, 5), way('Coder 2', 1, 6, { job: 'A field of its own' }), worker('Tester', null, 8)],
    {
      merges: [
        taken('Coder', 'discarded', measured(78, { before: 91 })),
        takenIn('Coder 2', 7, measured(80, { before: 91, why: 'lighter' })),
      ],
    },
  )
  const openAgent = vi.fn()
  render(
    <ReactFlowProvider>
      <NodeActions.Provider value={{ openAgent }}>
        {crewsIn(mapOf(state)).map(({ id, data }) => (
          <CrewNode key={id} {...({ data, sourcePosition: Position.Bottom } as unknown as CrewProps)} />
        ))}
      </NodeActions.Provider>
    </ReactFlowProvider>,
  )
  const frame = within(screen.getByRole('group', { name: 'Best way · round 1' }))
  expect(frame.getByText('Best way · round 1')).toBeVisible()
  expect(frame.getByText('Load: 91')).toBeVisible()
  const [left, best] = frame.getAllByRole('button')
  expect(left).toHaveClass('way-left')
  expect(left).toHaveTextContent('Load: 78')
  expect(best).toHaveClass('way-taken')
  expect(best).toHaveTextContent(/Load: 80.*A field of its own.*Taken: lighter/)
  const tester = screen.getByRole('button', { name: /Tester/ })
  expect(tester.closest('.way-frame')).toBeNull()
  expect(tester).not.toHaveTextContent(/Load|Taken/)
  fireEvent.click(left)
  expect(openAgent).toHaveBeenCalledWith('Coder')
})

test('a way not chosen that is back on its card says it waits, asked something since or not: what was seen of it stays', () => {
  const files = [{ path: 'page.html', state: 'waiting', additions: 5, deletions: 2 }] as unknown as Merge['files']
  const boxOf = (status: Merge['status'], kept_in: string | null) => {
    const its = { ...taken('Coder', status, measured(78, { before: 91 })), files, kept_in }
    // (One that only answered a question has no card.)
    const asked = worker('Asked', null, 8, 9, { name: 'Coder', continues_id: 'Coder' })
    const state = noPlan([way('Coder', 1, 5), way('Coder 2', 1, 6), asked], {
      merges: [its, takenIn('Coder 2', 7, measured(80, { before: 91 }))],
    })
    const team = crewsIn(mapOf(state)).flatMap(({ data }) => (data as CrewData).team)
    return team.find(one => one.id === 'Asked')!
  }
  expect(boxOf('discarded', null)).toMatchObject({ line: '1 file, +5 −2', way: { seen: { value: '78' }, left: true } })
  expect(boxOf('interrupted', 'C:/there')).toMatchObject({ line: '1 file, +5 −2, waits on its card' })
})

test('as the app loads its styles: no line of its own to a way, its name whole and its reason on two lines, the rest faded', () => {
  // (main.tsx loads the theme after a component's own styles: a rule of one class less loses to it.)
  const style = document.createElement('style')
  // (A --bg of the test's own: jsdom gives a var() back as what it stands for.)
  style.textContent = ['canvas/bestWay.css', 'theme/canvas.css']
    .map(file => readFileSync(`src/${file}`, 'utf8'))
    .concat(':root { --bg: rgb(1, 2, 3); }')
    .join('')
  document.head.append(style)
  const state = noPlan([way('Coder', 1, 5, { model_id: 'claude-haiku-5-5' }), way('Coder 2', 1, 6)], {
    merges: [taken('Coder', 'interrupted', measured(69)), takenIn('Coder 2', 7, measured(71, { why: 'calmer' }))],
  })
  const { container } = render(
    <ReactFlowProvider>
      {crewsIn(mapOf(state)).map(({ id, data }) => (
        <CrewNode key={id} {...({ data, sourcePosition: Position.Bottom } as unknown as CrewProps)} />
      ))}
    </ReactFlowProvider>,
  )
  const [left, best] = Array.from(container.querySelectorAll('.step-agent'))
  expect(getComputedStyle(left).backgroundColor).toBe('rgb(1, 2, 3)')
  const lines = (of: Element) => getComputedStyle(of).getPropertyValue('-webkit-line-clamp')
  expect(Array.from(best.querySelectorAll('.step-said'), lines)).toEqual(['1', '2'])
  const [name, model, time] = ['b', '.step-model', '.step-time'].map(one => left.querySelector(one)!)
  const shrinks = (of: Element) => Number(getComputedStyle(of).flexShrink)
  expect([name, model, time].map(shrinks)).toEqual([0, 1, 1000])
  expect(model).toHaveAttribute('title', 'claude-haiku-5-5')
  // (jsdom reads no style of a ::before: of the rules that give it a line, the one of more classes takes it away.)
  const rules = Array.from(style.sheet!.cssRules) as CSSStyleRule[]
  const drawn = rules.filter(({ selectorText = '' }) => /^\.step-agent[^ ]*::before$/.test(selectorText))
  const most = Math.max(...drawn.map(rule => rule.selectorText.split('.').length))
  expect(drawn.filter(rule => rule.selectorText.split('.').length === most).map(rule => rule.style.content)).toEqual([
    'none',
  ])
  expect(left.matches('.step-agent.step-agent-top')).toBe(true)
  style.remove()
})

test('of more than one thing measured the first is seen, all in the title', () => {
  const values = [
    { what: 'Search time', before: '1.8 s', now: '0.4 s' },
    { what: 'Page size', before: '91 KB', now: '88 KB' },
  ]
  const tried = { values, round: 1, rounds: 1, why: 'faster' }
  const card = (over: object = {}) =>
    ({
      ...taken('Coder', 'applied', { waits: false, tried: { ...tried, ...over } } as never),
      decided_at: at(7),
    }) as Merge
  const state = (merge: Merge) => noPlan([way('Coder', 1, 5), way('Coder 2', 1)], { merges: [merge] })
  const crew = (of: ConvState) => crewsIn(mapOf(of))[0].data as CrewData
  const { note, whole, team } = crew(state(card()))
  expect([note, whole]).toEqual(['Search time: 1.8 s', 'Search time: 1.8 s · Page size: 91 KB'])
  render(<StepAgent agent={team[0]} up={0} />)
  expect(screen.getByText('0.4 s')).toHaveAttribute('title', 'Search time: 0.4 s\nPage size: 88 KB')
  // Nothing measured, and a card of before there were values: no number anywhere.
  for (const values of [[], undefined]) {
    const none = crew(state(card({ values, score: 80, before: 91 })))
    expect([none.note, none.team[0].way!.now]).toEqual(['', []])
  }
})

test('beside what was measured, how much of what is looked for holds - of each way; not said, nothing stands there', () => {
  const tried = (looked: object) => ({ waits: true, tried: { values: [], round: 1, rounds: 1, ...looked } }) as never
  const misses = [
    { number: 2, what: 'Works offline', why: 'it asks a server' },
    { number: 4, what: 'Nothing else changes', why: null },
  ]
  const merges = [
    taken('Coder', 'interrupted', tried({ looked_for: 4, misses })),
    { ...taken('Coder 2', 'applied', tried({ looked_for: 4, misses: [] })), decided_at: at(7) },
    taken('Coder 3', 'interrupted', tried({ looked_for: 4, misses: null })),
    taken('Coder 4', 'interrupted', tried({})),
  ]
  const names = ['Coder', 'Coder 2', 'Coder 3', 'Coder 4']
  const { team } = crewsIn(
    mapOf(
      noPlan(
        names.map(name => way(name, 1, 5)),
        { merges },
      ),
    ),
  )[0].data as CrewData
  const { container } = render(team.map(one => <StepAgent key={one.id} agent={one} up={0} />))
  const boxes = Array.from(container.querySelectorAll('.step-agent'), box => box.querySelector('.way-holds'))
  expect(boxes.map(one => one?.textContent)).toEqual(['2/4 hold', '4/4 hold', undefined, undefined])
  expect(boxes.map(one => one?.getAttribute('title'))).toEqual([
    '2 of 4 things looked for hold, by the Orchestrator. Not: Works offline - it asks a server; Nothing else changes',
    '4 of 4 things looked for hold, by the Orchestrator.',
    undefined,
    undefined,
  ])
  // Of the one taken: what it lacked may have been mended in the project since.
  expect(holdsOf({ looked_for: 4, misses } as never, true)?.whole).toBe(
    '2 of 4 things looked for hold, by the Orchestrator as it chose; what was mended since is not counted',
  )
})

test('what the job is done by is not said to be unmeasured where KOLONİ measured its ways', () => {
  const list = shows([row(1, 'completed'), row(2, 'completed', { after: [1] })], [{ point: 'It is fast', met: true }])
  const said = (merges: Merge[]) => {
    const state = planWork([list], [way('Coder', 1, 5, { step: 1 }), way('Coder 2', 1, 5, { step: 1 })], { merges })
    const { data } = mapOf(state).nodes.find(node => node.kind === 'goal')!
    const props = { data } as unknown as Parameters<typeof GoalNode>[0]
    const { container, unmount } = render(
      <ReactFlowProvider>
        <GoalNode {...props} />
      </ReactFlowProvider>,
    )
    const words = container.querySelector('small')!.textContent
    unmount()
    return words
  }
  expect(said([takenIn('Coder', 7, measured(80, { before: 91 }))])).toBe('In the Orchestrator’s words.')
  // Nothing was measured of them, or it came to nothing.
  for (const merges of [[], [takenIn('Coder', 7)]])
    expect(said(merges)).toBe('In the Orchestrator’s words: KOLONİ did not measure it.')
})

test('a round is told by one thing measured: the frame and its boxes say the same, never another in its place', () => {
  type Kept = [what: string, before: string | null, now: string | null]
  const round = (...all: Kept[][]) => {
    const names = all.map((_, i) => `Coder ${i + 1}`)
    const merges = all.map((kept, i) => {
      const values = kept.map(([what, before, now]) => ({ what, before, now }))
      return taken(names[i], 'interrupted', { waits: true, tried: { values, round: 2, rounds: 3 } })
    })
    const state = noPlan(
      names.map(name => way(name, 1, 5)),
      { merges },
    )
    const { note, team } = crewsIn(mapOf(state))[0].data as CrewData
    const { container, unmount } = render(team.map(one => <StepAgent key={one.id} agent={one} up={0} />))
    const said = Array.from(
      container.querySelectorAll('.step-agent'),
      box => box.querySelector('.way-now')?.textContent,
    )
    unmount()
    return [note, ...said]
  }
  // The first command gave nothing of one way: its box does not say its size as if it were its time.
  expect(
    round(
      [
        ['Time', '9 s', '2 s'],
        ['Size', '91 KB', '80 KB'],
      ],
      [
        ['Time', '9 s', null],
        ['Size', '91 KB', '70 KB'],
      ],
    ),
  ).toEqual(['Time: 9 s', 'Time: 2 s', undefined])
  // It gave nothing of any: the next that did.
  expect(
    round([
      ['Time', '9 s', null],
      ['Size', '91 KB', '80 KB'],
    ]),
  ).toEqual(['Size: 91 KB', 'Size: 80 KB'])
  // Not known of the project as it was: the boxes alone say it.
  expect(round([['Time', null, '2 s']])).toEqual(['', 'Time: 2 s'])
})
