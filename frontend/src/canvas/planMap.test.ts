import { expect, test } from 'vitest'
import { agent, command, convState, fileChange, question, run, toolCall, userMessage } from '../test-fixtures'
import type { Agent, View } from '../api/types'
import { looksOf } from '../agents/foundLooks'
import { foundState, isMended } from '../agents/foundWords'
import { stepLists } from '../chat/stepList'
import type { ConvState, PlanRow } from '../state/applyEvent'
import { type AgentData, activityOf, deriveGraph } from './deriveGraph'
import { nodeOf } from './foldGraph'
import { type GoalData, type StepData, waitsOf, withPlanMaps } from './planMap'
import {
  at,
  finding,
  handed,
  lookedAnew,
  mapOf,
  mended,
  mendsItself,
  notes,
  planWaits,
  planWork,
  row,
  sentBack,
  shows,
  sixLooks,
  taken,
  worker,
} from './planMap.fixtures'

const jobOf = (state: ReturnType<typeof planWork>) =>
  (mapOf(state).nodes.find(node => node.kind === 'agent')!.data as AgentData).job

test('an approved plan is its steps by what they wait for, under one Orchestrator; its small box is gone', () => {
  const state = planWork([
    shows([
      row(1),
      row(2, 'pending', { after: [1] }),
      row(3, 'pending', { after: [1] }),
      row(4, 'pending', { after: [2, 3] }),
    ]),
  ])
  const { nodes, lines, boxes } = mapOf(state)
  expect(nodes.map(node => node.id)).toEqual(['request:w', 'agent:w', 'step:w:1', 'step:w:2', 'step:w:3', 'step:w:4'])
  expect(boxes.map(box => box.row)).toEqual([0, 1, 1, 2])
  expect(lines).toEqual(['W..1', '1..2', '1..3', '2..4', '3..4'])
  expect(jobOf(state)).toBe('4 steps, none started')
})

const sentWith = [
  row(1, 'pending', { after: [], who: 'the Coder' }),
  row(2, 'inProgress', { after: [1], who: 'Orchestrator' }),
  row(3, 'pending', { after: [1] }),
]
const kindsOf = (state: ConvState) => mapOf(state).nodes.map(node => node.kind)

test('a plan that waits is drawn by the steps sent with it, in its card’s words, and stands nowhere else', () => {
  const state = planWaits(sentWith)
  const { boxes, lines, edges } = mapOf(state)
  expect(kindsOf(state)).toEqual(['request', 'agent', 'step', 'step', 'step'])
  expect(boxes.map(({ name, look, said, row, team }) => [name, look, said, row, team.length])).toEqual([
    ['Keep it', 'wait', 'For the Coder', 0, 0],
    ['Show it', 'wait', 'For the Orchestrator, after 1', 1, 0],
    ['Test it', 'wait', 'After 1', 1, 0],
  ])
  expect(lines).toEqual(['W..1', '1..2', '1..3'])
  expect(edges.some(edge => edge.plan)).toBe(false)
  expect(jobOf(state)).toBe('Waits for your yes')
  // The chat has the card: no list of steps, nor a row of the call.
  expect([stepLists(state).lists.size, stepLists(state).calls]).toEqual([0, []])
})

test('with no steps sent, or others than the card’s, a plan that waits is its small box', () => {
  const small = ['request', 'plan', 'agent']
  const lost = row(3, 'pending', { after: [9] })
  // (The card's own words, at other places than the card has them.)
  const crossed = [row(1), row(3, 'pending', { step: 'test it.' }), row(2, 'pending', { step: 'Show it' })]
  const others = [
    [],
    sentWith.slice(0, 2),
    [...sentWith, row(4)],
    [row(1), row(2), row(2)],
    [row(1), row(2), lost],
    crossed,
  ]
  for (const sent of others) expect(kindsOf(planWaits(sent))).toEqual(small)
  const bare = sentWith.map(({ id: _id, ...step }) => step)
  expect(kindsOf(planWaits(bare))).toEqual(small)
})

test('a step put between others before the approval stands in its place, whatever number it was sent with', () => {
  const plan = {
    text: ['Menu', 'Hours', 'Proofread', 'Link them', 'Try it'].map((one, i) => `${i + 1}. ${one}`).join('\n'),
    status: 'proposed' as const,
    model_id: 'big',
    strongest: false,
  }
  const after = new Map([
    [1, []],
    [2, []],
    [5, [1, 2]],
    [3, [5]],
    [4, [3]],
  ])
  const { boxes, lines } = mapOf(
    planWaits(
      [...after].map(([id, on]) => row(id, 'pending', { after: on })),
      { plan },
    ),
  )
  expect(boxes.map(({ n, name, said }) => [n, name, said])).toEqual([
    [1, 'Menu', 'Not begun'],
    [2, 'Hours', 'Not begun'],
    [3, 'Proofread', 'After 1 and 2'],
    [4, 'Link them', 'After 3'],
    [5, 'Try it', 'After 4'],
  ])
  expect(lines).toEqual(['W..1', 'W..2', '1..3', '2..3', '3..4', '4..5'])
})

test('who is meant for a step is said as it was written, a role with its article', () => {
  const said = (who: string) => mapOf(planWaits([row(1, 'pending', { who }), row(2), row(3)])).box(1).said
  expect(
    ['Coder', 'UI designer', 'the Coder', 'Orchestrator', 'two Coders', 'Coders', 'you', 'Coder + Tester'].map(said),
  ).toEqual(
    ['a Coder', 'a UI designer', 'the Coder', 'the Orchestrator', 'two Coders', 'Coders', 'you', 'Coder + Tester'].map(
      who => `For ${who}`,
    ),
  )
})

test('turned down, or left behind by a later answer, it is its small box; while that is written it waits', () => {
  const plan = planWaits(sentWith).runs[0].plan!
  expect(kindsOf(planWaits(sentWith, { plan: { ...plan, status: 'rejected' } }))).toEqual(['request', 'plan', 'agent'])
  const later = (status: 'running' | 'completed') =>
    planWaits(sentWith, {}, { runs: [run('w', 'completed', { plan }), run('x', status)] })
  expect(kindsOf(later('completed'))).toContain('plan')
  expect(kindsOf(later('running'))).toContain('step')
})

test('a plan that went on to a later answer’s card is drawn there; one being written shows no list', () => {
  const plan = { ...planWaits(sentWith).runs[0].plan!, of: 'p' }
  const went = planWaits(
    [],
    {},
    {
      runs: [run('p', 'completed'), run('w', 'completed', { plan })],
      agents: [agent('p', 'completed'), agent('w', 'completed')],
      toolCalls: [{ ...shows(sentWith, undefined, 'p'), agent_id: 'p' }],
    },
  )
  expect(kindsOf(went)).toEqual(['request', 'agent', 'step', 'step', 'step'])
  expect(stepLists(went).lists.size).toBe(0)
  const writing = planWaits(sentWith, { plan: null, plan_turn: true, status: 'running' })
  expect(kindsOf(writing)).toEqual(['request', 'plan', 'agent'])
  expect(stepLists(writing).lists.size).toBe(0)
})

test('a line another one leads to already is not drawn; a circle and a number no step has are dropped, the rest drawn', () => {
  const after = (...of: number[]) => ({ after: of })
  const surplus = mapOf(planWork([shows([row(1), row(2, 'pending', after(1)), row(3, 'pending', after(1, 2))])]))
  expect(surplus.lines).toEqual(['W..1', '1..2', '2..3'])
  // (As a call of before the server dropped them would have it.)
  const odd = mapOf(
    planWork([shows([row(1, 'pending', after(3)), row(2, 'pending', after(1, 9)), row(3, 'pending', after(2, 3))])]),
  )
  expect(odd.lines).toEqual(['3..1', '1..2', 'W..3'])
  expect(odd.boxes.map(box => box.row)).toEqual([1, 2, 0])
})

test('with no word of what waits for what the steps stand one under the other, in the list’s order', () => {
  const { boxes, lines } = mapOf(
    planWork([shows([row(1, 'completed'), row(2), row(3)], [{ point: 'It runs', met: false }])]),
  )
  expect(boxes.map(box => box.row)).toEqual([0, 1, 2])
  expect(lines).toEqual(['W>1', '1>2', '2..3', '3..G'])
})

test('a step added on the way that says no wait stands under all before it; those begun side by side stay so', () => {
  const at = (id: string, step: number, from: number, to?: number) => worker(id, step, from, to)
  const list = [
    row(1, 'completed'),
    row(2, 'completed'),
    row(3, 'completed', { after: [1, 2] }),
    row(4, 'completed', { after: [3] }),
    row(5, 'inProgress', { added: true }),
    row(6, 'pending', { added: true }),
  ]
  const { boxes, lines } = mapOf(planWork([shows(list)], [at('A', 1, 1, 5), at('B', 2, 2, 6), at('T', 5, 20)]))
  expect(boxes.map(box => box.row)).toEqual([0, 0, 1, 2, 3, 4])
  // One sent a message later was over at its report all the same.
  const report = { id: 'r', run_id: 'w', from_agent_id: 'A', to_agent_id: 'w', kind: 'report' as const, content: '' }
  const asked = planWork([shows([row(1, 'completed'), row(2)])], [at('A', 1, 1, 25), at('B', 2, 20)], {
    channelMessages: [{ ...report, created_at: worker('A', 1, 5).created_at }],
  })
  expect(mapOf(asked).lines).toContain('1>2')
  expect(lines).toContain('4>5')
  // Nobody said what waits for what: who worked when does.
  const bare = [row(1, 'completed'), row(2, 'completed'), row(3)]
  const together = mapOf(planWork([shows(bare)], [at('A', 1, 1, 5), at('B', 2, 2, 6)]))
  expect(together.boxes.map(box => box.row)).toEqual([0, 0, 1])
  // (The list's first, one begun when the other was over.)
  const late = [row(1, 'completed'), row(2, 'completed'), row(3, 'pending', { after: [2] })]
  const apart = mapOf(planWork([shows(late)], [at('A', 1, 1, 5), at('B', 2, 6, 9)]))
  expect(apart.boxes.map(box => box.row)).toEqual([0, 1, 2])
})

test('a list of three steps is drawn without a plan; one of two, none and one of an old chat are not', () => {
  const plain = (steps: number, old = false) => {
    const list = Array.from({ length: steps }, (_, i) =>
      row(i + 1, i ? 'pending' : 'inProgress', old ? { id: undefined } : {}),
    )
    const state = convState({
      runs: [run('w', 'running')],
      agents: [agent('w')],
      messages: [userMessage('w', 'x')],
      toolCalls: steps ? [shows(list)] : [],
    })
    return { ...mapOf(state), same: withPlanMaps(state, deriveGraph(state)).nodes, was: deriveGraph(state).nodes }
  }
  expect(plain(3).boxes.map(box => [box.n, box.name])).toEqual([
    [1, 'Step 1'],
    [2, 'Step 2'],
    [3, 'Step 3'],
  ])
  // (Before 0.2.4 a list had no numbers: it stays as it was.)
  for (const none of [plain(2), plain(0), plain(3, true)]) expect(none.same).toEqual(none.was)
})

test('waiting: who is meant for it and those not done that it waits for; nothing known, that it is not begun', () => {
  const { said, lines } = mapOf(
    planWork([
      shows([
        row(1, 'completed'),
        row(2),
        row(3, 'pending', { after: [1, 2], who: 'Coder' }),
        row(4, 'pending', { after: [1, 2], who: 'Orchestrator' }),
        row(5, 'pending', { after: [3, 4], who: 'UI designer', added: true }),
        row(6, 'pending', { after: [1], who: 'Auditor' }),
      ]),
    ]),
  )
  expect([2, 3, 4, 5, 6].map(n => said(n)[1])).toEqual([
    'Not begun',
    'For a Coder, after 2',
    'For the Orchestrator, after 2',
    'For a UI designer, after 3 and 4. Added on the way',
    'For an Auditor',
  ])
  expect(lines).toContain('1>3')
  expect(lines).toContain('2..3')
})

test('at work comes from an agent alone: its live line, whatever the list says of the step', () => {
  const state = planWork(
    [shows([row(1, 'completed'), row(2, 'inProgress', { who: 'Tester' }), row(3)])],
    [worker('Coder', 1, 1), worker('Coder 2', 3, 1)],
  )
  const { said, box, nodes } = mapOf(state)
  expect(said(1)).toEqual(['run', 'Waiting for the model…'])
  expect(said(3)[0]).toBe('run')
  // The list says it is under way, and nobody is on it: no agent is drawn, nor said to work.
  expect(said(2)).toEqual(['begun', 'Begun, the Orchestrator says'])
  expect(box(2).team).toEqual([])
  expect(box(1).team).toMatchObject([
    {
      id: 'Coder',
      name: 'Coder',
      model: 'qwen',
      since: at(1),
      until: null,
      look: 'run',
      line: 'Waiting for the model…',
    },
  ])
  // (What its agent's box says is not said twice.)
  expect([box(1).said, box(2).said]).toEqual(['', 'Begun, the Orchestrator says'])
  // (Those steps' agents hang under them, in the same node.)
  expect(nodes.filter(node => node.kind === 'agent').map(node => node.id)).toEqual(['agent:w'])
  expect(jobOf(state)).toBe('1 of 3 done, 2 at work')
})

test('the Orchestrator is on a step it says is under way, while it works and nobody else could be meant', () => {
  const steps = [row(1, 'inProgress', { who: 'Orchestrator' }), row(2, 'inProgress'), row(3)]
  expect(mapOf(planWork([shows(steps)])).said(1)).toEqual(['run', 'The Orchestrator works on it'])
  expect(mapOf(planWork([shows(steps)])).said(2)[0]).toBe('run')
  expect(mapOf(planWork([shows(steps)], [worker('Coder', 3, 1)])).said(2)[0]).toBe('begun')
})

test('an agent that asks: its question on its step, and one that waits for you on the Orchestrator', () => {
  const state = planWork([shows([row(1, 'completed'), row(2, 'inProgress'), row(3)])], [worker('Coder', 2, 1)], {
    questions: [question('q', 'w', { agent_id: 'Coder', question: 'May a guest keep one?\nI need to know.' })],
  })
  expect(mapOf(state).said(2)).toEqual(['asks', 'Asks: May a guest keep one?'])
  expect(jobOf(state)).toBe('1 of 3 done, 1 waits for you')
})

test('an agent’s question goes to the Orchestrator: it waits for you once that asks you', () => {
  const call = toolCall('a', 'w', 'ask_user', 'running', '{"question":"May a guest keep one?"}', { agent_id: 'Coder' })
  const state = planWork([shows([row(1, 'inProgress'), row(2)]), call], [worker('Coder', 1, 1)])
  expect(mapOf(state).said(1)).toEqual(['run', 'Asks the Orchestrator: May a guest keep one?'])
  const asked = { ...state, questions: [question('q', 'w', { agent_id: 'w', question: 'Guests too?' })] }
  expect(mapOf(asked).said(1)).toEqual(['asks', 'Asks: May a guest keep one?'])
})

test('a report that is a heading alone is told by it', () => {
  const said = (report: string) =>
    mapOf(planWork([shows([row(1, 'completed'), row(2)])], [worker('Coder', 1, 1, 7, { report })])).box(1).line
  expect(['## All 14 pass', '## All 14 pass\n\n', '## Done\nIt is in.'].map(said)).toEqual([
    'All 14 pass',
    'All 14 pass',
    'It is in',
  ])
})

test('an agent whose plan is full is not drawn as one that broke', () => {
  const full = worker('Coder', 1, 1, 7, { status: 'failed', failure: 'rate_limited', error: 'limit' })
  const broke = worker('Tester', 1, 1, 7, { status: 'failed', error: 'boom' })
  const { box } = mapOf(planWork([shows([row(1, 'inProgress'), row(2, 'pending')])], [full, broke], {}))
  expect(box(1).team.map(({ id, look }) => [id, look])).toEqual([
    ['Coder', 'limit'],
    ['Tester', 'lost'],
  ])
})

test('done: its files, else its findings, else the first words of its report, else that the Orchestrator did it', () => {
  const idea = { what: 'x', kind: 'code' as const, role: 'Coder', blocking: false }
  const done = [1, 2, 3, 5, 6, 7, 8].map(n => row(n, 'completed'))
  const state = planWork(
    [shows([...done, row(4, 'completed', { who: 'Orchestrator' })])],
    [
      worker('Coder', 1, 1, 7),
      worker('Reviewer', 2, 1, 7, { findings: [] }),
      worker('Tester', 3, 1, 7, { report: '\n## Done\n\n### Checks\nran:\nAll 14 pass.\n\nmore' }),
      worker('Security reviewer', 5, 1, 7, { findings: [idea, idea] }),
      worker('Coder 2', 6, 1, 7, { status: 'failed', error: 'boom' }),
      worker('Coder 3', 7, 1, 7, { status: 'cancelled' }),
    ],
    {
      fileChanges: [
        fileChange('a', 'w', { agent_id: 'Coder', path: 'a.py', additions: 100, deletions: 9 }),
        fileChange('b', 'w', { agent_id: 'Coder', path: 'a.py', additions: 40, deletions: 0 }),
        fileChange('c', 'w', { agent_id: 'Coder', path: 'b.py', additions: 2, deletions: 0, status: 'in_copy' }),
        fileChange('d', 'w', { agent_id: 'Coder', path: 'c.py', status: 'rejected' }),
        // (K172: a trial page it deleted again)
        fileChange('e', 'w', { agent_id: 'Coder', path: 'trial.html', kind: 'create' }),
        fileChange('f', 'w', { agent_id: 'Coder', path: 'trial.html', kind: 'delete', tool_call_id: null }),
      ],
    },
  )
  const { said, box } = mapOf(state)
  expect([1, 2, 3, 4, 5, 8].map(said)).toEqual([
    ['done', '2 files, +142 −9'],
    ['done', 'No findings'],
    ['done', 'All 14 pass'],
    ['done', 'By the Orchestrator'],
    ['done', '2 suggestions'],
    ['done', 'Done'],
  ])
  // Ticked, and its agent did not get to its end: how that ended, not "Done".
  expect([6, 7].map(n => [box(n).lost, box(n).line])).toEqual([
    [
      true,
      activityOf(
        state.agents.find(one => one.id === 'Coder 2')!,
        state.runs[1],
        state,
      ),
    ],
    [
      true,
      activityOf(
        state.agents.find(one => one.id === 'Coder 3')!,
        state.runs[1],
        state,
      ),
    ],
  ])
  expect(box(6).line).not.toBe('Done')
  expect(jobOf(state)).toBe('All 8 done')
  const over = {
    ...state,
    runs: [state.runs[0], run('w', 'completed', { started_at: at(0), ended_at: at(34) })],
    agents: state.agents.map(one => (one.id === 'w' ? { ...one, ended_at: at(34) } : one)),
  }
  expect(jobOf(over)).toBe('All 8 done, in 34m 00s')
})

test('all ticked while an agent works or asks: not over, and the map says who', () => {
  const list = shows(
    [row(1, 'completed'), row(2, 'completed'), row(3, 'completed')],
    [{ point: 'It runs', met: false }],
  )
  const goal = (state: ReturnType<typeof planWork>) => mapOf(state).nodes.at(-1)!.data as GoalData
  const works = planWork([list], [worker('Coder', 2, 1), worker('Tester', 3, 1)], {
    questions: [question('q', 'w', { agent_id: 'Tester', question: 'Which?' })],
  })
  expect([jobOf(works), goal(works).over]).toEqual(['3 of 3 done, 1 at work, 1 waits for you', false])
  const back = planWork([list], [worker('Coder', 2, 1, 4)])
  expect([jobOf(back), goal(back).over]).toEqual(['All 3 done', true])
})

test('all ticked while an agent of no step is at work: not over either', () => {
  const list = shows([row(1, 'completed'), row(2, 'completed'), row(3, 'left_out')], [{ point: 'It runs', met: false }])
  const goal = (state: ReturnType<typeof planWork>) => mapOf(state).nodes.find(n => n.kind === 'goal')!.data as GoalData
  const works = planWork([list], [worker('Scout', null, 1)])
  expect([jobOf(works), goal(works).over]).toEqual(['2 of 2 done, 1 at work', false])
  expect(jobOf(planWork([list], [worker('Scout', null, 1, 3)]))).toBe('All 2 done')
})

test('every step left out: nothing is said to be done', () => {
  const list = shows([row(1, 'left_out'), row(2, 'left_out'), row(3, 'left_out')], [{ point: 'It runs', met: false }])
  const none = planWork([list])
  expect(jobOf(none)).toBe('Every step left out')
  expect((mapOf(none).nodes.find(n => n.kind === 'goal')!.data as GoalData).over).toBe(false)
  expect(jobOf(planWork([list], [worker('Scout', null, 1)]))).toBe('Every step left out, 1 at work')
})

test('of one step left of an approved plan it is said as of one', () => {
  expect(jobOf(planWork([shows([row(1), row(2, 'left_out')])]))).toBe('1 step, none started')
})

test('left out with an agent still on it: who works or asks is said first', () => {
  const state = planWork(
    [shows([row(1, 'left_out'), row(2, 'left_out'), row(3)])],
    [worker('Coder', 1, 1), worker('Tester', 2, 1)],
    { questions: [question('q', 'w', { agent_id: 'Tester', question: 'Which?' })] },
  )
  const { said, box } = mapOf(state)
  expect(said(1)).toEqual(['run', `Left out. ${activityOf(state.agents[2], state.runs[1], state)}`])
  expect(said(2)).toEqual(['asks', 'Left out. Asks: Which?'])
  expect(box(1).running).toBe(true)
})

test('steps that each wait for all before them are drawn in no time', () => {
  // (Every path was walked: 24 steps took 0.4 s, and each one more doubled it.)
  const all = (status: 'completed' | 'left_out' | 'pending') =>
    Array.from({ length: 30 }, (_, i) => row(i + 1, status, { after: Array.from({ length: i }, (_, j) => j + 1) }))
  const began = performance.now()
  for (const status of ['pending', 'completed', 'left_out'] as const)
    waitsOf(all(status).map(one => ({ ...one, n: one.id! })))
  for (const status of ['pending', 'completed', 'left_out'] as const) mapOf(planWork([shows(all(status))]))
  expect(performance.now() - began).toBeLessThan(5000)
})

test('a step of a wholly new list is not a further round of the old one that had its number', () => {
  const list = (words: string[], status: 'completed' | 'inProgress') =>
    shows(words.map((step, i) => row(i + 1, i ? 'pending' : status, { step })))
  const old = list(['Look', 'Write', 'Tell'], 'completed')
  const line = (words: string[]) => mapOf(planWork([old, list(words, 'inProgress')])).box(1).line
  expect(line(['Mend the login', 'Try it', 'Say so'])).toBe('The Orchestrator works on it')
  expect(line(['Look at it', 'Write', 'Tell'])).toContain('Second round')
})

test('a file an agent made is in its step’s panel, or stands by the agent no step has', () => {
  const state = planWork(
    [shows([row(1, 'inProgress'), row(2), row(3)])],
    [worker('Coder', 1, 1), worker('Scout', null, 1)],
  )
  const made = (id: string) =>
    ({ id: `v${id}`, agent_id: id, run_id: 'w', path: `out/${id}.html`, kind: 'page', note: null }) as unknown as View
  const { nodes, edges, box } = mapOf(state, ['Coder', 'Scout', 'w'].map(made))
  const by = edges.filter(e => e.shared).map(e => [e.source, e.target])
  expect(by).toEqual([['agent:Scout', 'output:w:Scout']])
  expect(nodes.filter(node => node.kind === 'shared')).toHaveLength(1)
  expect(box(1).shared.flatMap(card => card.rows.map(one => one.path))).toEqual(['out/Coder.html'])
})

test('left out: it stays, with why or that no reason was given, and what waited for it waits for what it did', () => {
  const { said, lines, nodes } = mapOf(
    planWork([
      shows([
        row(1, 'completed'),
        row(2, 'left_out', { after: [1], why: 'there is such a page' }),
        row(3, 'pending', { after: [2] }),
        row(4, 'left_out'),
      ]),
    ]),
  )
  expect(said(2)).toEqual(['out', 'Left out: there is such a page'])
  expect(said(4)).toEqual(['out', 'Left out: no reason given'])
  expect(lines).toEqual(['W>1', '1..2', '1>3', '3..4'])
  expect(nodes).toHaveLength(6)
})

test('sent back: the step is in its second round, the line of its findings goes back to it, and the finder looks again', () => {
  const steps = (four: 'completed' | 'inProgress', six: 'completed' | 'pending') => [
    row(1, 'completed'),
    row(4, four, { after: [1] }),
    row(5, 'completed', { after: [4] }),
    row(6, six, { after: [5] }),
  ]
  const finding = { what: 'x', kind: 'code' as const, role: 'Coder', blocking: true }
  const found = {
    id: 'f',
    run_id: 'w',
    from_agent_id: 'Reviewer',
    to_agent_id: 'Coder 3',
    kind: 'findings' as const,
    content: 'Findings:\n- one\n- two',
    created_at: at(20),
  }
  const reviewer = worker('Reviewer', 6, 10, 15, { role_name: 'Reviewer', findings: [finding, finding] })
  const lists = [shows(steps('completed', 'completed')), shows(steps('inProgress', 'pending'))]
  const state = planWork(lists, [worker('Coder 2', 4, 1, 5), reviewer, worker('Coder 3', 4, 20)], {
    channelMessages: [found],
  })
  const { said, box, edges } = mapOf(state)
  expect(said(4)).toEqual(['run', 'Second round: mends 2 findings'])
  // (Round after round: who made it, then who mends it.)
  expect(box(4).team.map(one => one.id)).toEqual(['Coder 2', 'Coder 3'])
  expect([box(4).said, box(6).said]).toEqual(['Second round: mends 2 findings', 'Looks again after 4'])
  expect(said(6)).toEqual(['wait', '2 findings. Looks again after 4'])
  const back = (all: typeof edges) => all.filter(e => e.findings).map(e => [e.source, e.target, e.past ?? e.findings])
  expect(back(edges)).toEqual([['step:w:6', 'step:w:4', 2]])
  const doneWith = [['step:w:6', 'step:w:4', '2 findings']]
  // Mended: the round stays on the box, and the line back, quiet.
  const mendedBy = (minute: number) =>
    state.agents.map(a => (a.id === 'Coder 3' ? { ...a, status: 'completed' as const, ended_at: at(minute) } : a))
  const mended = mapOf({
    ...state,
    agents: mendedBy(25),
    toolCalls: [...lists, shows(steps('completed', 'pending'))],
  })
  expect(mended.said(4)).toEqual(['done', 'Done, second round'])
  expect(back(mended.edges)).toEqual(doneWith)
  // Begun once more for another reason: what was mended is not said again.
  const third = mapOf({
    ...state,
    agents: [...mendedBy(25), worker('Coder 4', 4, 30)],
    toolCalls: [...lists, shows(steps('completed', 'completed')), shows(steps('inProgress', 'pending'))],
  })
  expect(third.said(4)[1]).not.toContain('finding')
  expect(third.said(4)[1]).toContain('Third round')
  expect(back(third.edges)).toEqual(doneWith)
  // Looked at again by the same agent, which finds nothing: its step says so.
  const clean = (all: typeof state.agents) => all.map(a => (a.id === 'Reviewer' ? { ...a, findings: [] } : a))
  const looked = mapOf({
    ...state,
    agents: clean(mendedBy(25)),
    toolCalls: [...lists, shows(steps('completed', 'completed'))],
  })
  expect(looked.said(6)).toEqual(['done', 'No findings, second round'])
  expect(back(looked.edges)).toEqual(doneWith)
  // By a new Reviewer: the step goes by that look, and each box says what its own agent found.
  const anew = mapOf({
    ...state,
    agents: [...mendedBy(25), worker('Reviewer 2', 6, 26, 30, { role_name: 'Reviewer', findings: [] })],
    toolCalls: [...lists, shows(steps('completed', 'completed'))],
  })
  expect(anew.said(6)).toEqual(['done', 'No findings, second round'])
  expect(anew.box(6).team.map(one => one.line)).toEqual(['2 findings', 'No findings'])
  expect(back(anew.edges)).toEqual(doneWith)
  // The first is asked something after that: its end moves, its look does not.
  const asked = mapOf({
    ...state,
    agents: [
      ...mendedBy(25).map(a => (a.id === 'Reviewer' ? { ...a, ended_at: at(32) } : a)),
      worker('Reviewer 2', 6, 26, 30, { role_name: 'Reviewer', findings: [] }),
    ],
    channelMessages: [
      found,
      { ...found, id: 'r', from_agent_id: 'Reviewer', to_agent_id: 'w', kind: 'report', created_at: at(15) },
    ],
    toolCalls: [...lists, shows(steps('completed', 'completed'))],
  })
  expect(asked.said(6)).toEqual(['done', 'No findings, second round'])
  const open = mapOf({ ...state, agents: clean(state.agents) })
  expect(open.said(4)).toEqual(['run', 'Second round: mends 2 findings'])
  expect(back(open.edges)).toEqual([['step:w:6', 'step:w:4', 2]])
})

test('sent back by a message inside one step: its box has the lines, and there is no line to itself', () => {
  const back = (state: ConvState) =>
    mapOf(state)
      .box(1)
      .back.map(one => [one.from, one.past ?? one.found, one.active])
  const { edges } = mapOf(sentBack())
  expect(back(sentBack())).toEqual([
    ['Tester', 1, false],
    ['Security reviewer 2', 1, true],
  ])
  expect(edges.filter(e => e.findings !== undefined)).toEqual([])
  // Ticked, with nobody at work on it: nothing there says something is wrong.
  const over = sentBack({ toolCalls: [shows([row(1, 'completed'), row(2)])] })
  const agents = over.agents.map(one => (one.id === 'Coder' ? { ...one, status: 'completed' as const } : one))
  expect(back({ ...over, agents })).toEqual([
    ['Tester', '1 finding', false],
    ['Security reviewer 2', '1 finding', false],
  ])
})

/** A record of 29 Dec, second for second: a Tester found two things, the Orchestrator mended them, the same Tester found one
 *  more, the Orchestrator tried that too and took it back, and ticked the step - or did, at `ticked`. All of it is over. */
test('a step done in an earlier request says who did it there, by its words; one nobody had is only done', () => {
  const on = (run_id: string) => ({ run_id, parent_agent_id: run_id })
  const was = planWork(
    [
      shows([row(1, 'completed'), row(2, 'completed'), row(3)]),
      shows(
        [row(1, 'completed', { step: 'Step 2' }), row(2, 'completed', { step: 'Step 1' }), row(3, 'inProgress')],
        undefined,
        'n',
      ),
    ],
    [worker('Coder', 1, 1, 5), worker('Tester', 1, 5, 6), agent('n'), worker('Writer', 3, 20, undefined, on('n'))],
  )
  const state = {
    ...was,
    runs: [...was.runs.map(one => ({ ...one, status: 'completed' as const })), run('n', 'running', { by_user: true })],
    messages: [...was.messages, userMessage('n', 'go on')],
  }
  const lines = withPlanMaps(state, deriveGraph(state))
    .nodes.filter(node => node.kind === 'step' && node.runId === 'n')
    .map(node => (node.data as StepData).line)
  expect(lines.slice(0, 2)).toEqual(['Done', 'Done before, by Coder and Tester'])
})

const clock = (time: string) => `2026-12-29T${time}Z`
const recorded = (ticked = '22:27:10') => {
  const steps = (four: 'inProgress' | 'completed') => [...[1, 2, 3].map(n => row(n, 'completed')), row(4, four)]
  const own = (path: string, time: string) => fileChange(time, 'w', { path, created_at: clock(time) })
  const [must, idea] = [finding(null), finding(null, false)]
  const times = ['22:23:12', '22:24:20', '22:24:50', '22:26:17']
  const state = planWork(
    [
      { ...shows(steps('inProgress')), ended_at: clock('22:23:10') },
      { ...shows(steps('completed')), ended_at: clock(ticked) },
    ],
    [worker('Tester', 4, 0, 1, { role_name: 'Tester', created_at: clock('22:23:12'), findings: [must] })],
    {
      fileChanges: [
        own('web/app.js', '22:24:38'),
        own('web/style.css', '22:24:39'),
        own('web/app.js', '22:26:40'),
        own('web/app.js', '22:26:55'),
      ],
      channelMessages: handed(
        ['w', 'Tester', 'task'],
        ['Tester', 'w', 'report', 'Two.', [must, must, idea, idea, idea, idea]],
        ['w', 'Tester', 'message', 'Look again'],
        ['Tester', 'w', 'reply', 'One more.', [must]],
      ).map((one, i) => ({ ...one, created_at: clock(times[i]) })),
    },
  )
  return { ...state, runs: state.runs.map(one => ({ ...one, status: 'completed' as const })) }
}
const went = (state: ConvState) =>
  mapOf(state)
    .edges.filter(e => e.findings !== undefined)
    .map(e => [e.source, e.target, e.past ?? e.said ?? e.findings, e.active])

/** What the pointer shows on each of them. */
const whys = (state: ConvState) =>
  mapOf(state)
    .edges.filter(e => e.findings !== undefined)
    .map(e => e.whys)

test('six looks, over: the line says in one line how all of it stands, the pointer what each look found', () => {
  const { box, edges } = mapOf(sixLooks())
  // (What the fourth look left unsaid was seen again in the fifth; of the Reviewer's last, one is open.)
  expect(went(sixLooks())).toEqual([
    ['step:w:2', 'agent:w', '39 mended, 15 left', false],
    ['step:w:3', 'agent:w', '6 mended, 1 open', false],
  ])
  expect(edges.flatMap(e => (e.findings === undefined ? [] : [[e.look, e.findings]]))).toEqual([
    ['left', 54],
    ['open', 7],
  ])
  // (The answer over, its step not ticked: the same.)
  const steps = [row(1, 'completed'), row(2, 'completed'), row(3, 'inProgress')]
  expect(went({ ...sixLooks(), toolCalls: [shows(steps)] })[1]).toEqual([
    'step:w:3',
    'agent:w',
    '6 mended, 1 open',
    false,
  ])
  const [six, two] = whys(sixLooks())
  expect(six).toMatch(/^16 mended, then 10 findings: 7 mended, 3 left, then .*, then 4 findings: 3 mended, 1 left\n/)
  expect(two).toBe('7 findings: 4 mended, 3 open, then 3 findings: 2 mended, 1 open')
  expect(box(2).team[0]).toMatchObject({
    line: '54 findings: 39 mended, 15 left on purpose · looked 6 times',
    found: 'left',
  })
  expect(box(3).team[0]).toMatchObject({ line: '7 findings: 6 mended, 1 open · looked 2 times', found: 'open' })
})

test('seen again at the next look and mended then, it is not said to be open: nor are all said to be mended', () => {
  const looks = (then: ReturnType<typeof finding>[]) => {
    const rows: Parameters<typeof handed> = [
      ['w', 'Tester', 'task'],
      ['Tester', 'w', 'report', 'x', [mended(), finding()]],
      ['w', 'Tester', 'message'],
      ['Tester', 'w', 'reply', 'x', then],
    ]
    const tester = worker('Tester', 2, 40, 43, { role_name: 'Tester', findings: then })
    const state = planWork([shows([row(1, 'completed'), row(2, 'completed')])], [worker('Coder', 1, 1, 5), tester], {
      channelMessages: handed(...rows),
    })
    const runs = state.runs.map(one => ({ ...one, status: 'completed' as const }))
    const { edges, box } = mapOf({ ...state, runs })
    const { past, look } = edges.find(e => e.findings !== undefined)!
    return [look, past, box(2).team[0].line]
  }
  expect(looks([mended()])).toEqual(['done', '2 mended', '2 mended · looked 2 times'])
  expect(looks([])).toEqual(['done', '1 mended', '1 mended · looked 2 times'])
  expect(looks([finding()])).toEqual(['open', '1 mended, 1 open', '2 findings: 1 mended, 1 open · looked 2 times'])
})

test('while what the newest look found is being mended, the box says that look alone; once all is over, all of them', () => {
  const state = (over: boolean) => {
    const then = [mended(), finding()]
    const tester = worker('Tester', 2, 40, 43, { role_name: 'Tester', findings: then })
    const all = planWork([shows([row(1, 'completed'), row(2, 'inProgress')])], [worker('Coder', 1, 1, 5), tester], {
      fileChanges: [fileChange('own', 'w', { created_at: at(44) })],
      channelMessages: handed(
        ['w', 'Tester', 'task'],
        ['Tester', 'w', 'report', 'x', [mended()]],
        ['w', 'Tester', 'message'],
        ['Tester', 'w', 'reply', 'x', then],
      ),
    })
    return over ? { ...all, runs: all.runs.map(one => ({ ...one, status: 'completed' as const })) } : all
  }
  const says = (of: ConvState) => mapOf(of).box(2).team[0]
  expect(says(state(false))).toMatchObject({
    line: '2 findings: 1 mended, 1 being mended · looked 2 times',
    found: 'mending',
  })
  expect(says(state(true))).toMatchObject({ line: '3 findings: 2 mended, 1 open · looked 2 times', found: 'open' })
})

test('a round that is over stays on the finished map: a quiet line, how it stands, and the finder’s box says its looks', () => {
  const { box } = mapOf(recorded())
  expect(went(recorded())).toEqual([['step:w:4', 'agent:w', '1 open', false]])
  expect(whys(recorded())).toEqual(['2 findings, then 1'])
  expect(box(4).team[0].looks).toBe('Looked 2 times: 2 findings, then 1')
  expect(box(4).team[0].line).toBe('1 finding, open · looked 2 times')
  expect(box(4).said).toBe('')
  // Changed once the step was ticked, and nothing said of it: the box says that it is open, so the line stays.
  expect(went(recorded('22:26:20'))).toEqual(went(recorded()))
  // Without the map there is no line of what is over.
  expect(deriveGraph(recorded()).edges.filter(e => e.findings !== undefined)).toEqual([])
})

test('ideas the Orchestrator says it mended: a quiet line to its box, how many of all, and the finder’s box says it too', () => {
  const four = ['step:w:2', 'agent:w', '3 mended, 1 open', false]
  expect(went(notes())).toEqual([four])
  expect(mapOf(notes()).box(2).team[0].looks).toBe(
    'Looked 2 times: 4 suggestions: 3 mended, 1 open, then 2 suggestions',
  )
  // Its word is enough: a change its CLI made is not always on record - nor is the step's tick in its way.
  expect(went(notes(undefined, { fileChanges: [] }))).toEqual([four])
  // Not said: suggestions have no line, and nothing is guessed.
  const unsaid = notes([1, 2, 3].map(() => finding(null, false)))
  expect(went(unsaid)).toEqual([])
  expect(mapOf(unsaid).box(2).team[0].looks).toBe('Looked 2 times: 4 suggestions, then 2 suggestions')
})

test('looked at again in a step and an answer of its own: each round has its line, as the boxes and the chat count it', () => {
  const [first, short, then] = ['13 findings: 6 mended, 7 left', '6 mended, 7 left', '1 mended']
  const whole = `${first} on purpose`
  const both = lookedAnew()
  const lineOf = (n: number) => mapOf(both).box(n).team[0].line
  expect(went(both)).toEqual([
    ['step:w:2', 'agent:y', short, false],
    ['step:w:4', 'agent:y', then, false],
  ])
  expect([lineOf(2), lineOf(4)]).toEqual([whole, '14 findings: 7 mended, 7 left on purpose · looked 2 times'])
  expect(mapOf(both).box(4).team[0].looks).toBe(`Looked 2 times: ${first}, then ${then}`)
  // (The chat and the agent's panel are both `Found`.)
  const inChat = (id: string) =>
    looksOf(
      both,
      both.agents.find(one => one.id === id)!,
    ).map(one => foundState(one.findings, one).words)
  expect([inChat('Tester'), inChat('Tester b')]).toEqual([[whole], ['1 suggestion, mended']])
  // All of both said to be mended, in one call after the second.
  const done = { by: 'Orchestrator', became: 'mended' as const, why: null }
  const all = (findings: Agent['findings']) => findings?.map(one => ({ ...one, ...done })) ?? null
  const over = {
    ...both,
    agents: both.agents.map(one => ({ ...one, findings: all(one.findings) })),
    channelMessages: both.channelMessages.map(one => ({ ...one, findings: all(one.findings) })),
  }
  const all13 = '13 mended'
  expect(went(over).map(one => one[2])).toEqual([all13, then])
  expect(mapOf(over).box(4).team[0].looks).toBe(`Looked 2 times: ${all13}, then ${then}`)
  expect(
    looksOf(
      over,
      over.agents.find(one => one.id === 'Tester')!,
    )[0].findings.every(isMended),
  ).toBe(true)
  // The same where it is a new Tester and not the first one gone on with.
  expect(went(lookedAnew({ continues_id: null }))).toEqual(went(both))
})

test('what must change is red till the Orchestrator says that it is done: then how many are mended, as the box says', () => {
  const said = (...which: ReturnType<typeof finding>[]) => went(mendsItself([], { reviewer: { findings: which } }))
  const [must, idea] = [finding(), finding('Coder', false)]
  expect(said(must, must, idea)).toEqual([['step:w:2', 'agent:w', '2 findings', true]])
  expect(said(mended(must), must, idea)).toEqual([
    ['step:w:2', 'agent:w', '3 findings: 1 mended, 2 being mended', true],
  ])
  expect(said(mended(must), mended(must), idea)).toEqual([['step:w:2', 'agent:w', '2 mended, 1 open', false]])
  expect(mapOf(mendsItself([], { reviewer: { findings: [mended(must), idea] } })).box(2).team[0].line).toBe(
    '2 findings: 1 mended, 1 open',
  )
})

test('where several looked again and found nothing more, their step counts what was mended as their boxes do', () => {
  const who = ['Tester', 'Reviewer', 'Security reviewer']
  const { box } = mapOf(
    planWork(
      [shows([row(1, 'completed'), row(2, 'completed', { after: [1] })])],
      [worker('Coder', 1, 1, 5), ...who.map(id => worker(id, 2, 40, 41, { role_name: id, findings: [] }))],
      {
        channelMessages: handed(
          ...who.map((id): Parameters<typeof handed>[0] => ['w', id, 'task']),
          ...who.map((id, i): Parameters<typeof handed>[0] => [id, 'w', 'report', 'x', i ? [mended()] : []]),
          ...who.map((id): Parameters<typeof handed>[0] => ['w', id, 'message']),
          ...who.map((id): Parameters<typeof handed>[0] => [id, 'w', 'reply', 'x', []]),
        ),
      },
    ),
  )
  expect(box(2).team.map(one => one.line)).toEqual([
    'No findings · looked 2 times',
    ...['1 mended · looked 2 times', '1 mended · looked 2 times'],
  ])
  expect(box(2).line).toBe('2 findings, all mended')
})

test('a Coder sent back and looked at again: its line is quiet too, red again only while the next round is on its way', () => {
  const state = (rows: Parameters<typeof handed>, two: PlanRow['status'], left: ReturnType<typeof finding>[]) =>
    planWork(
      [shows([row(1, two), row(2, two), row(3)])],
      [worker('Coder', 1, 1, 5), worker('Reviewer', 2, 40, 41, { role_name: 'Reviewer', findings: left })],
      {
        fileChanges: [fileChange('made', 'w', { agent_id: 'Coder', created_at: at(4) })],
        channelMessages: handed(
          ['w', 'Reviewer', 'task'],
          ['Reviewer', 'w', 'report', 'x', [finding(), finding()]],
          ['w', 'Coder', 'message'],
          ['Coder', 'w', 'reply'],
          ['w', 'Reviewer', 'message'],
          ...rows,
        ),
      },
    )
  const clean = state([['Reviewer', 'w', 'reply', 'x', []]], 'completed', [])
  expect(went(clean)).toEqual([['step:w:2', 'step:w:1', '2 findings', false]])
  expect(mapOf(clean).box(2).team[0].looks).toBe('Looked 2 times: 2 findings, then none')
  expect(mapOf(clean).box(2).team[0]).toMatchObject({ line: 'No findings · looked 2 times', found: 'done' })
  const more: Parameters<typeof handed> = [
    ['Reviewer', 'w', 'reply', 'x', [finding()]],
    ['w', 'Coder', 'message'],
  ]
  expect(went(state(more, 'inProgress', [finding()]))).toEqual([['step:w:2', 'step:w:1', '1 finding', false]])
  expect(went(state(more, 'completed', [finding()]))).toEqual([['step:w:2', 'step:w:1', '1 finding', false]])
  expect(whys(state(more, 'completed', [finding()]))).toEqual(['2 findings, then 1'])
  const again = (n: number) =>
    [...more, ['w', 'Reviewer', 'message'], ['Reviewer', 'w', 'reply', String(n), [finding()]]] as typeof more
  const four = [
    ...again(3),
    ['w', 'Coder', 'message'],
    ['w', 'Reviewer', 'message'],
    ['Reviewer', 'w', 'reply', 'x', []],
  ] as typeof more
  expect(mapOf(state(four, 'completed', [])).box(2).team[0].looks).toBe(
    'Looked 4 times: 2 findings, then 1, then 1, then none',
  )
})

test('mended by the Orchestrator itself: the line goes to its box, and the finder’s says that it looks again', () => {
  const back = (state: ConvState) =>
    mapOf(state)
      .edges.filter(e => e.findings !== undefined)
      .map(e => [e.source, e.target, e.findings, e.active])
  const says = (state: ConvState) => mapOf(state).box(2).team[0].line
  expect(back(mendsItself())).toEqual([['step:w:2', 'agent:w', 3, true]])
  expect(says(mendsItself())).toBe('3 findings, 1 suggestion')
  const looks = { reviewer: { status: 'running' as const, ended_at: null } }
  const again = mendsItself([['w', 'Reviewer', 'message', 'Look again']], looks)
  expect(back(again)).toEqual([['step:w:2', 'agent:w', 3, false]])
  expect(says(again)).toBe('Looks again at 3 findings')
  // (Its step says it once.)
  expect(mapOf(again).box(2).said).toBe('')
  // Nothing on record that was mended: no line.
  const asked = mendsItself([['w', 'Reviewer', 'message', 'Look again']], { ...looks, fileChanges: [] })
  expect([back(asked), says(asked)]).toEqual([[], 'Looks again at 3 findings'])
  // What it waits for goes first.
  const held = (over: object) => says(mendsItself([], { reviewer: { ...looks.reviewer, ...over } }))
  expect(held({ status: 'queued' })).toBe('Waits for its turn')
  expect(held({ status: 'blocked' })).toContain('waits for a file')
  const waits = { agent_id: 'Reviewer', status: 'proposed' as const }
  expect(says({ ...again, commands: [command('c', 'w', waits)] })).not.toContain('again')
  const secret = toolCall('s', 'w', 'ask_secret', 'pending', '{}', { agent_id: 'Reviewer', started_at: at(42) })
  expect(says({ ...again, toolCalls: [...again.toolCalls, secret] })).toContain('secret')
  // It found nothing that must change: neither.
  const ideas = mendsItself([], { reviewer: { ...looks.reviewer, findings: [finding('Coder', false)] } })
  expect(says(ideas)).not.toContain('again')
  // Found by one of no step: the same, whatever is ticked.
  const loose = (two: 'inProgress' | 'left_out') =>
    mendsItself([], { reviewer: { step: null }, toolCalls: [shows([row(1, 'completed'), row(2, two)])] })
  expect(back(loose('inProgress'))).toEqual([['agent:Reviewer', 'agent:w', 3, true]])
  expect(back(loose('left_out'))).toEqual(back(loose('inProgress')))
  // Without a map of steps there is no such line: nothing would say when it is over.
  expect(deriveGraph(mendsItself()).edges.filter(e => e.findings !== undefined)).toEqual([])
})

test('found, its step ticked and another opened again for it: the line to the Orchestrator is there till it says what became of them', () => {
  // (The live order of 1 Jan 2027: the user saw the finder's mark turn amber, and no line.)
  const lists = (['pending', 'completed', 'inProgress'] as const).map((one, i) => ({
    ...shows([row(1, one === 'pending' ? 'completed' : one), row(2, one === 'pending' ? 'inProgress' : 'completed')]),
    ended_at: at([39, 41.2, 41.3][i]),
  }))
  const state = (findings: Agent['findings'], ended = false) => {
    const channelMessages = handed(['w', 'Reviewer', 'task'], ['Reviewer', 'w', 'report', 'x', findings])
    const all = mendsItself([], { toolCalls: lists, channelMessages, reviewer: { findings } })
    return ended ? { ...all, runs: all.runs.map(one => ({ ...one, status: 'completed' as const })) } : all
  }
  const line = (of: ConvState) => [went(of)[0]?.slice(2), mapOf(of).box(2).team[0].found]
  const three = [finding(), finding(), finding(null)]
  expect(line(state(three))).toEqual([['3 findings', true], 'mending'])
  expect(line(state([mended(), ...three.slice(1)]))).toEqual([
    ['3 findings: 1 mended, 2 being mended', true],
    'mending',
  ])
  expect(line(state(three.map(one => mended(one))))).toEqual([['3 mended', false], 'done'])
  // All is over, and nothing was said: open, both of them.
  expect(line(state(three, true))).toEqual([['3 open', false], 'open'])
})

test('sent back by a message from other steps, or by one of no step: one line for each two boxes, theirs counted together', () => {
  const [coder, ...finders] = sentBack().agents.filter(one => one.depth === 1)
  const state = (...steps: (number | null)[]) =>
    sentBack({
      toolCalls: [shows([row(1, 'inProgress'), row(2, 'completed'), row(3)])],
      agents: [
        ...sentBack().agents.filter(one => one.depth === 0),
        ...[coder, ...finders].map((one, i) => ({ ...one, step: steps[i] })),
      ],
    })
  const back = (of: ConvState) =>
    mapOf(of)
      .edges.filter(e => e.findings !== undefined)
      .map(e => [e.source, e.target, e.findings, e.active])
  expect(back(state(1, 2, 2, 3))).toEqual([
    ['step:w:2', 'step:w:1', 4, false],
    ['step:w:3', 'step:w:1', 1, true],
  ])
  expect(back(state(null, 2, 2, null))).toEqual([
    ['step:w:2', 'agent:Coder', 4, false],
    ['agent:Security reviewer 2', 'agent:Coder', 1, true],
  ])
})

test('an agent that names no step, or one the list has not, stands beside the Orchestrator, and one it opened under it', () => {
  const state = planWork(
    [shows([row(1), row(2), row(3)])],
    [
      worker('Scout', null, 1),
      worker('Lost', 9, 1),
      worker('Coder', 1, 1),
      worker('Helper', null, 2, undefined, { parent_agent_id: 'Coder', depth: 2 }),
      worker('Under', null, 2, undefined, { parent_agent_id: 'Scout', depth: 2 }),
    ],
  )
  const { nodes, edges } = mapOf(state)
  expect(nodes.filter(node => node.kind === 'agent').map(node => node.id)).toEqual([
    'agent:w',
    'agent:Scout',
    'agent:Under',
    'agent:Lost',
  ])
  expect(edges.filter(e => e.spawn).map(e => [e.source, e.target])).toEqual([
    ['agent:w', 'agent:Scout'],
    ['agent:Scout', 'agent:Under'],
    ['agent:w', 'agent:Lost'],
  ])
  // One of a step picked elsewhere is found at the box that stands for it.
  expect(nodeOf({ nodes, edges }, 'agent:Helper')?.id).toBe('step:w:1')
})

test('one a step’s agent opened hangs under that one, whichever answer goes on with it; never without it where not all fit', () => {
  const list = shows([row(1, 'inProgress'), row(2), row(3)])
  const opened = (id: string, by: string, from: number, to?: number, over = {}) =>
    worker(id, null, from, to, { parent_agent_id: by, depth: 2, ...over })
  const teamOf = (...agents: Parameters<typeof planWork>[1] & object) => {
    const { team, more } = mapOf(planWork([list], agents)).box(1)
    return [team.map(one => [one.id, one.under]), more]
  }
  const two = [worker('Coder', 1, 1), worker('Coder 2', 1, 2), opened('Tests', 'Coder', 3, 5)]
  expect(teamOf(...two, opened('Deeper', 'Tests', 4, 5, { depth: 3 }))).toEqual([
    [
      ['Coder', 0],
      ['Tests', 1],
      ['Deeper', 2],
      ['Coder 2', 0],
    ],
    0,
  ])
  const goesOn = worker('Again', 1, 6, undefined, { continues_id: 'Coder' })
  expect(teamOf(worker('Coder', 1, 1, 5), opened('Tests', 'Coder', 3, 5), goesOn)).toEqual([
    [
      ['Again', 0],
      ['Tests', 1],
    ],
    0,
  ])
  // Four at most: the one at work, with the older one that opened it, and the newest.
  const over = ['A', 'B', 'C', 'D', 'E'].map((id, i) => worker(id, 1, i + 1, i + 2))
  expect(teamOf(...over, opened('Tests', 'A', 9))).toEqual([
    [
      ['A', 0],
      ['Tests', 1],
      ['D', 0],
      ['E', 0],
    ],
    2,
  ])
})

test('two agents on one step: both are named, and the one at work says how it stands; over, its agent back, where its work stands', () => {
  const two = [worker('Coder', 1, 1, 3), worker('Coder 2', 1, 2)]
  expect(mapOf(planWork([shows([row(1, 'inProgress'), row(2)])], two)).box(1)).toMatchObject({
    look: 'run',
    team: [{ look: 'done' }, { id: 'Coder 2', look: 'run' }],
  })
  const back = planWork([shows([row(1, 'inProgress'), row(2)])], [worker('Coder', 1, 1, 3, { report: 'It is in' })])
  expect(mapOf(back).said(1)).toEqual(['begun', 'It is in. The Orchestrator reads it'])
})

test('agents side by side on one step: each is named with its own line, and each is counted', () => {
  const list = shows([row(1, 'inProgress'), row(2), row(3)])
  const works = planWork([list], [worker('Coder', 1, 1), worker('Coder 2', 1, 2)])
  expect(
    mapOf(works)
      .box(1)
      .team.map(one => one.name),
  ).toEqual(['Coder', 'Coder 2'])
  expect(jobOf(works)).toBe('0 of 3 done, 2 at work')
  const over = [worker('Coder', 1, 1, 3, { report: 'Search is in' }), worker('Coder 2', 1, 2)]
  const { team } = mapOf(planWork([list], over)).box(1)
  expect(team.map(one => [one.name, one.line === 'Search is in'])).toEqual([
    ['Coder', true],
    ['Coder 2', false],
  ])
  const many = Array.from({ length: 6 }, (_, i) => worker(`Coder ${i}`, 1, 1))
  const box = mapOf(planWork([list], many)).box(1)
  expect([box.team.length, box.more]).toEqual([4, 2])
})

test('the answers a report woke are one Orchestrator, the list the last of them showed', () => {
  const state = planWork(
    [shows([row(1, 'inProgress'), row(2)]), shows([row(1, 'completed'), row(2)], undefined, 'x')],
    [worker('Coder', 1, 1, 3), agent('x')],
  )
  state.runs = [
    state.runs[0],
    run('w', 'completed', { started_at: at(0), ended_at: at(2) }),
    run('x', 'running', { woken: 'report', woken_by: 'w' } as never),
  ]
  const { nodes, edges } = mapOf(state)
  expect(nodes.filter(node => node.kind === 'agent').map(node => node.id)).toEqual(['agent:x'])
  expect(nodeOf({ nodes, edges }, 'agent:w')?.id).toBe('agent:x')
  expect(jobOf(state)).toBe('1 of 2 done')
})

test('your message into the work going on: its map goes on, with the step you added and the one you dropped', () => {
  const after = [
    row(1, 'inProgress'),
    row(2, 'left_out', { why: 'you dropped it' }),
    row(3, 'pending', { added: true }),
  ]
  const state = planWork(
    [shows([row(1, 'inProgress'), row(2)]), shows(after, undefined, 'x')],
    [worker('Coder', 1, 1), agent('x')],
  )
  state.runs = [
    state.runs[0],
    run('w', 'completed', { started_at: at(0), ended_at: at(2) }),
    run('x', 'running', { woken_by: 'w', by_user: true, started_at: at(3) }),
  ]
  state.messages.push(userMessage('x', 'no 2, but 3 too'))
  const { nodes, edges, box } = mapOf(state)
  expect(nodes.filter(node => node.kind === 'request').map(node => node.id)).toEqual(['request:w', 'request:x'])
  expect(edges.filter(edge => ['request:w', 'request:x'].includes(edge.source)).map(edge => edge.target)).toEqual([
    'agent:x',
    'agent:x',
  ])
  expect(box(1).team.map(one => one.name)).toEqual(['Coder'])
  expect([2, 3].map(id => box(id).said)).toEqual(['Left out: you dropped it', 'Not begun. Added on the way'])
})

test('when it is done: a box under what nothing waits for, a point not met as it was said', () => {
  const points = [
    { point: 'It is kept', met: true, shown_by: '5 tests' },
    { point: 'It fits a phone', met: false },
  ]
  const { nodes, lines } = mapOf(
    planWork([
      shows([row(1, 'completed'), row(2, 'completed', { after: [1] }), row(3, 'left_out', { after: [2] })], points),
    ]),
  )
  expect(nodes.at(-1)).toMatchObject({ id: 'goal:w', kind: 'goal', data: { points, over: true } })
  expect(lines).toEqual(['W>1', '1>2', '2..3', '2>G'])
})

test('a step whose agents are back says where its work stands, from the record alone', () => {
  const back = (over: Partial<ConvState> = {}, coder: Partial<Agent> = {}) => {
    const state = planWork([shows([row(1, 'inProgress'), row(2), row(3)])], [worker('Coder', 1, 1, 3, coder)], over)
    return mapOf(state).box(1).said
  }
  const change = (status: 'in_copy' | 'merged' | 'applied') => ({
    fileChanges: [fileChange('f', 'w', { agent_id: 'Coder', status })],
  })
  expect(back()).toBe('The Orchestrator reads it')
  expect(back(change('in_copy'))).toBe('Back, waits to be taken in')
  expect([back(change('merged')), back(change('applied'))]).toEqual(Array(2).fill('Its work is in the project'))
  expect(back({ ...change('in_copy'), merges: [taken('Coder', 'pending')] })).toBe('Back, waits to be taken in')
  // (What the merge did not take is still in its copy.)
  expect(back({ ...change('in_copy'), merges: [taken('Coder', 'applied')] })).toBe('Its work is in the project')
  const over = [run('w', 'completed', { started_at: at(0), ended_at: at(9) })]
  expect(back({ runs: over })).toBe('Back. Not said to be done')
  expect(back({ runs: over }, { status: 'failed', error: 'boom' })).toContain('Not said to be done')
})

test('a done step says so where its work was undone since, or thrown away by the user', () => {
  const card = taken('Coder', 'applied')
  const line = (merge: typeof card) =>
    mapOf(planWork([shows([row(1, 'completed'), row(2)])], [worker('Coder', 1, 1, 3)], { merges: [merge] })).box(1).line
  expect(line(card)).not.toContain('Undone')
  expect(line({ ...card, commit: { ...card.commit, undone: true } as never })).toMatch(/Undone since$/)
  expect(line({ ...card, status: 'rejected' })).toMatch(/Thrown away by you$/)
})

test('one stopped after it was sent on is not said to have its work in the project, though its first went in', () => {
  const said = (...coders: Agent[]) =>
    mapOf(
      planWork([shows([row(1, 'inProgress'), row(2)])], coders, {
        fileChanges: [fileChange('f', 'w', { agent_id: 'Coder', status: 'merged' })],
        merges: [taken('Coder', 'applied')],
      }),
    ).box(1).line
  const first = (status: Agent['status']) => worker('Coder', 1, 1, 3, { status })
  const on = (status: Agent['status']) => worker('Coder b', 1, 4, 5, { status, continues_id: 'Coder' })
  expect(said(first('completed'))).toContain('Its work is in the project')
  expect(said(first('completed'), on('completed'))).toContain('Its work is in the project')
  // (Sent on in the same answer it is the same record, else one that goes on from it.)
  for (const line of [said(first('cancelled')), said(first('completed'), on('cancelled'))])
    expect(line).toBe('Stopped. The Orchestrator reads it')
})

test('a card thrown away leaves nothing waiting, on the line of its own agent alone', () => {
  const said = (coders: Agent[], on: string, card: string) =>
    mapOf(
      planWork([shows([row(1, 'inProgress'), row(2)])], coders, {
        fileChanges: [fileChange('f', 'w', { agent_id: on, status: 'in_copy' })],
        merges: [taken(card, 'discarded')],
      }),
    ).box(1).line
  const gone = [worker('Coder', 1, 1, 3), worker('Coder b', 1, 4, 5, { status: 'cancelled', continues_id: 'Coder' })]
  // (The card or the rows may be on either record of the one that was gone on with.)
  for (const line of [said(gone, 'Coder', 'Coder'), said(gone, 'Coder b', 'Coder')])
    expect(line).toBe('Stopped. The Orchestrator reads it')
  const two = [worker('Coder', 1, 1, 3), worker('Tester', 1, 1, 3)]
  expect(said(two, 'Coder', 'Tester')).toContain('Back, waits to be taken in')
})

test('one sent on with another step leaves what it found where it found it, and that stands as it does everywhere', () => {
  const call = (name: string, minute: number, args: object, id: string) =>
    toolCall(id, 'w', name, 'succeeded', JSON.stringify(args), { started_at: at(minute) })
  const said = (first: ReturnType<typeof finding>[], ...more: Parameters<typeof handed>) =>
    planWork(
      [
        shows([row(1, 'completed'), row(2, 'inProgress', { who: 'Reviewer' }), row(3)]),
        call('spawn_agent', 5, { role: 'Reviewer', step: 2 }, 'open'),
        call('message_agent', 41.5, { to: 'reviewer', step: '3', message: 'Look again' }, 'on'),
      ],
      [worker('Reviewer', 3, 5, 44, { role_name: 'Reviewer', tool_call_id: 'open', findings: first })],
      { channelMessages: handed(['w', 'Reviewer', 'task'], ['Reviewer', 'w', 'report', 'Read.', first], ...more) },
    )
  const there = (...args: Parameters<typeof said>) => mapOf(said(...args)).box(2)
  const row2 = { id: 'Reviewer', name: 'Reviewer', to: 3 }
  expect(there([finding()])).toMatchObject({ look: 'begun', line: 'Its agent went on with step 3', team: [] })
  expect(there([finding()]).gone).toEqual([{ ...row2, line: '1 finding', short: '1 finding', found: 'open' }])
  const again: Parameters<typeof handed> = [
    ['w', 'Reviewer', 'message'],
    ['Reviewer', 'w', 'reply', 'x', []],
  ]
  expect(there([finding()], ...again).gone).toEqual([
    { ...row2, line: '1 finding', short: '1 finding', found: 'quiet' },
  ])
  expect(there([mended()], ...again).gone).toEqual([
    { ...row2, line: '1 finding, mended', short: '1 mended', found: 'done' },
  ])
  // On the step it is on now it is an agent as any, with both its looks.
  expect(mapOf(said([mended()], ...again)).box(3)).toMatchObject({
    gone: [],
    team: [{ line: '1 mended · looked 2 times' }],
  })
  // No call that names a step: nothing is guessed.
  const state = said([finding()])
  expect(mapOf({ ...state, toolCalls: state.toolCalls.slice(0, 1) }).box(2).gone).toEqual([])
})
