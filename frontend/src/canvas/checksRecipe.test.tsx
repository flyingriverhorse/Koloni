import { expect, test } from 'vitest'
import type { Agent, ChannelMessage, ChatTeam, ChatTeamState, Message } from '../api/types'
import { agent, assistantMessage, conversation, convState, run, toolCall } from '../test-fixtures'
import type { Loop } from './checksLoop'
import type { ChecksData } from './checksNode'
import { deriveGraph, type TeamData } from './deriveGraph'
import { foldGraph, noOut } from './foldGraph'
import { checksOutLine, checksOutWays, COL_GAP, crosses, layoutGraph, NODE_H, NODE_W } from './layout'

// tuval-kontrol-dongusu, the recipe case (the approved mockup checks-recipe-v1, the user's three live screens): in a recipe's
// turn the frame keeps the recipe's own steps, left to right; KOLONİ's looks, and the Coders of its send-back rounds, are the
// Checks · KOLONİ box - the frame's last part, inside it, right of the steps. No line from the Orchestrator into the frame but
// its door; no label floating between.

type Row = NonNullable<Message['checked']>[number]
const row = (state: Row['state'], text: string, more: Partial<Row> = {}): Row => ({
  kind: 'tests',
  state,
  text,
  command: null,
  started_at: null,
  counts: null,
  ...more,
})
type Pass = NonNullable<Message['passes']>[number]
const checked = (rows: Row[], passes: Pass[]): Message => ({
  ...assistantMessage('k', 'r', ''),
  role: 'checked',
  agent_id: null,
  checked: rows,
  passes,
})
/** A pass of KOLONİ's checks as the backend writes it (`app.checked.proof.new_pass`). */
const pass = (n: number, more: Partial<Pass> = {}): Pass => ({
  n,
  kind: 'check',
  tests: 'passed',
  looks: [],
  why: null,
  sent: null,
  fixers: [],
  diagnosis: null,
  tier: null,
  ...more,
})
const looked = (agent_id: string, role: string, verdict: string | null) => ({ agent_id, role, verdict })
const step = (id: string, name: string, state: 'done' | 'now' | 'next') => ({
  id,
  name,
  state,
  round: 0,
  own_check: false,
  left_out: [],
  group: false,
})
const STEPS = [step('reproduce', 'Reproduce it', 'done'), step('fix', 'Fix it', 'done'), step('end', 'You', 'next')]
const team = (agents: string[], passes: ChatTeamState['passes'], steps = STEPS): ChatTeam => ({
  team_id: 'api',
  recipe_id: null,
  no_recipe: false,
  picked_by: 'user',
  why: null,
  state: {
    run_id: 'r',
    team: 'Backend / API',
    recipe: 'Bugfix',
    status: 'ready',
    why: null,
    steps,
    agents,
    ended_ready: false,
    passes,
  },
})
type Finding = NonNullable<Agent['findings']>[number]
const blocking: Finding = {
  what: 'shellrun.py:12 runs with shell=True',
  kind: 'security',
  role: 'Orchestrator',
  blocking: true,
}

/** An agent of the turn and the call that opened it, `seq` in the turn's order - KOLONİ's own (`koloni_proof_…`) or the Lead's. */
function opened(id: string, role: string, name: string, seq: number, kolonis: boolean, over: Partial<Agent> = {}) {
  const call = toolCall(`s${id}`, 'r', 'spawn_agent', 'succeeded', '{}', {
    seq,
    provider_call_id: kolonis ? `koloni_proof_review_${id}` : `call_${id}`,
  })
  return {
    agent: {
      ...agent('r', 'completed', { id, role_name: role, name, parent_agent_id: 'r', depth: 1, tool_call_id: call.id }),
      ...over,
    },
    call,
  }
}
const testRun = (id: string, seq: number) =>
  toolCall(id, 'r', 'run_command', 'succeeded', '{"command":"python -m pytest -q"}', {
    seq,
    provider_call_id: `koloni_proof_${id}`,
  })

function turn(
  parts: ReturnType<typeof opened>[],
  runs: number[],
  frame: ChatTeam | ChatTeam[],
  rows: Row[],
  checks: Pass[],
  said: ChannelMessage[] = [],
) {
  const frames = Array.isArray(frame) ? frame : [frame]
  return convState({
    conversation: { ...conversation, teams_mode: 'manual', teams: frames },
    runs: [{ ...run('r', 'completed'), teams: frames }],
    agents: [agent('r', 'completed'), ...parts.map(one => one.agent)],
    toolCalls: [...parts.map(one => one.call), ...runs.map((seq, n) => testRun(`p${n}`, seq))],
    channelMessages: said,
    messages: [checked(rows, checks)],
  })
}

const merge = { report: 'Verdict: MERGE\n\n## Findings\nnone', findings: [] }
const hold = { report: 'Verdict: HOLD', findings: [blocking] }

/** Case 1 (the first live screen): thin Bugfix, a security-touching fix - three looks, two send-back rounds, on hold. */
function looksAndFixes() {
  const parts = [
    opened('d1', 'Debugger', 'Debugger', 1, false),
    opened('c1', 'Coder', 'Coder', 2, false),
    opened('rv1', 'Reviewer', 'Reviewer', 4, true, merge),
    opened('sr1', 'Security reviewer', 'Security reviewer', 5, true, hold),
    opened('f1', 'Coder', 'Coder 2', 6, false),
    opened('rv2', 'Reviewer', 'Reviewer 2', 8, true, merge),
    opened('sr2', 'Security reviewer', 'Security reviewer 2', 9, true, hold),
    opened('f2', 'Coder', 'Coder 3', 10, false),
    opened('rv3', 'Reviewer', 'Reviewer 3', 12, true, merge),
    opened('sr3', 'Security reviewer', 'Security reviewer 3', 13, true, hold),
  ]
  // (KOLONİ's send-back reran Fix it: its two Coders are passes of the recipe's step too, as the recipe run keeps them.)
  const passes = [
    { part: 'reproduce', agents: ['d1'] },
    { part: 'fix', agents: ['c1'] },
    { part: 'fix', agents: ['f1'] },
    { part: 'fix', agents: ['f2'] },
  ]
  const rows = [
    row('passed', 'Tests passed: python -m pytest -q - 46 passed', {
      command: 'python -m pytest -q',
      counts: { passed: 46, failed: 0, skipped: 0, unit: 'tests' },
    }),
    row('note', 'Sent back to fix: 2 of 2 rounds (1 blocking finding; 1 blocking finding)', { kind: 'rounds' }),
    row('failed', 'Review: Security reviewer (x) - HOLD, 1 findings, 1 blocking', { kind: 'review' }),
    row('failed', 'Still on hold after 2 fix rounds: you decide (Fix it)', { kind: 'review' }),
  ]
  const checks = [
    pass(1, {
      looks: [looked('rv1', 'Reviewer', 'MERGE'), looked('sr1', 'Security reviewer', 'HOLD')],
      why: '1 blocking finding',
      sent: 'fix',
      fixers: ['f1'],
    }),
    pass(2, {
      looks: [looked('rv2', 'Reviewer', 'MERGE'), looked('sr2', 'Security reviewer', 'HOLD')],
      why: '1 blocking finding',
      sent: 'fix',
      fixers: ['f2'],
    }),
    pass(3, { looks: [looked('rv3', 'Reviewer', 'MERGE'), looked('sr3', 'Security reviewer', 'HOLD')] }),
  ]
  return turn(parts, [3, 7, 11], team(['d1', 'c1', 'f1', 'f2'], passes), rows, checks)
}

/** Case 2 (the second): the recipe's own loop - Fix it ⇄ Test it, three rounds - and KOLONİ once, no look: its plain box. */
function ownLoop() {
  const steps = [
    step('reproduce', 'Reproduce it', 'done'),
    step('fix', 'Fix it', 'done'),
    step('test', 'Test it', 'done'),
    step('end', 'You', 'next'),
  ]
  const parts = [
    opened('d1', 'Debugger', 'Debugger', 1, false),
    opened('c1', 'Coder', 'Coder', 2, false),
    opened('t1', 'Tester', 'Tester', 3, false),
    opened('c2', 'Coder', 'Coder 2', 4, false),
    opened('t2', 'Tester', 'Tester 2', 5, false),
  ]
  const passes = [
    { part: 'reproduce', agents: ['d1'] },
    { part: 'fix', agents: ['c1'] },
    { part: 'test', agents: ['t1'] },
    { part: 'fix', agents: ['c2'] },
    { part: 'test', agents: ['t2'] },
  ]
  const said: ChannelMessage[] = [
    {
      id: 'm1',
      run_id: 'r',
      from_agent_id: 't1',
      to_agent_id: 'c2',
      kind: 'findings',
      content: '- test_x fails',
      created_at: '2026-10-05T10:00:00Z',
    },
  ]
  const rows = [
    row('failed', 'Tests failed: python -m pytest -q - 1 failed, 77 passed', {
      command: 'python -m pytest -q',
      counts: { passed: 77, failed: 1, skipped: 0, unit: 'tests' },
    }),
    row('note', 'No review: the tests still fail', { kind: 'review' }),
  ]
  return turn(
    parts,
    [6],
    team(['d1', 'c1', 't1', 'c2', 't2'], passes, steps),
    rows,
    [pass(1, { tests: 'failed' })],
    said,
  )
}

/** Case 3 (the third): KOLONİ sent the work back for the tests alone - fewer ran - twice; nothing looked. */
function testsOnly() {
  const parts = [
    opened('d1', 'Debugger', 'Debugger', 1, false),
    opened('c1', 'Coder', 'Coder', 2, false),
    opened('f1', 'Coder', 'Coder 2', 4, false),
    opened('f2', 'Coder', 'Coder 3', 6, false),
  ]
  const passes = [
    { part: 'reproduce', agents: ['d1'] },
    { part: 'fix', agents: ['c1'] },
    { part: 'fix', agents: ['f1'] },
    { part: 'fix', agents: ['f2'] },
  ]
  const rows = [
    row('passed', 'Tests passed: python -m pytest -q - 45 passed', {
      command: 'python -m pytest -q',
      counts: { passed: 45, failed: 0, skipped: 0, unit: 'tests' },
    }),
    row('failed', 'Tests went from 48 to 45 (3 removed)'),
    row('note', 'Sent back to fix: 2 of 2 rounds (tests removed or skipped; tests removed or skipped)', {
      kind: 'rounds',
    }),
    row('failed', 'Not taken in: fewer of its tests run, or more are skipped, after its fix rounds', {
      kind: 'not_taken',
    }),
  ]
  const why = 'tests removed or skipped'
  const checks = [pass(1, { why, sent: 'fix', fixers: ['f1'] }), pass(2, { why, sent: 'fix', fixers: ['f2'] }), pass(3)]
  return turn(parts, [3, 5, 7], team(['d1', 'c1', 'f1', 'f2'], passes), rows, checks)
}

const graphOf = (state: ReturnType<typeof convState>) => foldGraph(deriveGraph(state), {})
const dataIn = (graph: ReturnType<typeof graphOf>) => graph.nodes.find(n => n.kind === 'checks')!.data as ChecksData
const frameIn = (graph: ReturnType<typeof graphOf>) => graph.nodes.find(n => n.kind === 'team')!

/** No line from the Orchestrator to an agent in the frame - its door only; none from the frame's agents but into the box and on. */
function orchestratorReachesTheFrameAtItsDoor(graph: ReturnType<typeof graphOf>) {
  const inFrame = new Set(graph.nodes.filter(n => n.team === frameIn(graph).id).map(n => n.id))
  expect(graph.edges.filter(e => e.source === 'agent:r' && inFrame.has(e.target))).toEqual([])
}

test('case 1: the looks and the send-back Coders are the box - each role once, ×N - and the frame keeps the recipe’s own steps', () => {
  const graph = graphOf(looksAndFixes())
  const loop = dataIn(graph).loop as Loop
  expect(loop).toMatchObject({
    loop: true,
    looks: [
      { name: 'Reviewer', count: 3 },
      { name: 'Security reviewer', count: 3, tone: 'bad' },
    ],
    fixes: [{ name: 'Coder · fix', count: 2 }],
    status: '⟲ 3 looks · 2 fix rounds · on hold',
  })
  const drawn = graph.nodes.map(n => n.id)
  for (const id of ['f1', 'f2', 'rv1', 'sr3']) expect(drawn).not.toContain(`agent:${id}`)
  // (The frame's steps: the Debugger, then the Coder - none of the send-back's, no round of them folded.)
  expect((frameIn(graph).data as TeamData).columns.map(column => column.ids)).toEqual([['agent:d1'], ['agent:c1']])
  expect(graph.nodes.some(n => n.kind === 'round')).toBe(false)
  expect(graph.edges.filter(e => e.target === 'checks:r').map(e => e.source)).toEqual(['agent:c1'])
  orchestratorReachesTheFrameAtItsDoor(graph)
  // The panel's rounds: who looked, the first blocking finding, who fixed it - and why each went back.
  expect(loop.rounds.map(one => [one.looks.map(l => l.name), one.fixed.map(f => f.name), one.why])).toEqual([
    [['Reviewer', 'Security reviewer'], ['Coder 2'], '1 blocking finding'],
    [['Reviewer 2', 'Security reviewer 2'], ['Coder 3'], '1 blocking finding'],
    [['Reviewer 3', 'Security reviewer 3'], [], null],
  ])
  expect(loop.rounds[0].finding).toBe('shellrun.py:12 runs with shell=True')
})

test('case 2: the recipe’s own loop stays in the frame, its line back grey; KOLONİ’s box beside it is plain - no look, nothing sent back', () => {
  const graph = graphOf(ownLoop())
  expect(dataIn(graph).loop).toBeNull()
  // (Its steps that ran more than once fold as the frame's rounds - Fix it, Test it - the last pass of each drawn.)
  const frame = frameIn(graph).id
  expect(graph.nodes.filter(n => n.team === frame && n.kind !== 'checks').map(n => n.id)).toEqual([
    'agent:d1',
    `round:${frame}:fix:0`,
    `round:${frame}:test:0`,
    'agent:c2',
    'agent:t2',
  ])
  expect(deriveGraph(ownLoop()).edges.find(e => e.findings !== undefined)).toMatchObject({
    source: 'agent:t1',
    target: 'agent:c2',
    loopBack: true,
  })
  expect(graph.edges.find(e => e.findings !== undefined)).toMatchObject({
    source: `round:${frame}:test:0`,
    target: 'agent:c2',
    loopBack: true,
  })
  expect(graph.edges.filter(e => e.target === 'checks:r').map(e => e.source)).toEqual(['agent:t2'])
  orchestratorReachesTheFrameAtItsDoor(graph)
})

test('case 3: sent back for the tests alone - the loop’s left end is the tests, “48 → 45 (3 removed)” ⇄ Coder · fix ×2, not taken in', () => {
  const graph = graphOf(testsOnly())
  const loop = dataIn(graph).loop as Loop
  expect(loop).toMatchObject({
    loop: true,
    looks: [{ name: 'Tests', count: 1, said: '48 → 45 (3 removed)', tone: 'bad' }],
    fixes: [{ name: 'Coder · fix', count: 2 }],
    status: '⟲ 2 fix rounds · not taken in',
    dots: ['held', 'held', 'held'],
  })
  for (const id of ['f1', 'f2']) expect(graph.nodes.some(n => n.id === `agent:${id}`)).toBe(false)
  expect(loop.rounds.map(one => one.why)).toEqual(['tests removed or skipped', 'tests removed or skipped', null])
  orchestratorReachesTheFrameAtItsDoor(graph)
})

test('case 3, a Coder and a Tester each send-back: one round each, not one an agent', () => {
  const steps = [step('fix', 'Fix it', 'done'), step('test', 'Test it', 'done'), step('end', 'You', 'next')]
  const parts = [
    opened('c1', 'Coder', 'Coder', 1, false),
    opened('t1', 'Tester', 'Tester', 2, false),
    opened('f1', 'Coder', 'Coder 2', 4, false),
    opened('ft1', 'Tester', 'Tester 2', 5, false),
    opened('f2', 'Coder', 'Coder 3', 7, false),
    opened('ft2', 'Tester', 'Tester 3', 8, false),
  ]
  const passes = [
    { part: 'fix', agents: ['c1'] },
    { part: 'test', agents: ['t1'] },
    { part: 'fix', agents: ['f1'] },
    { part: 'test', agents: ['ft1'] },
    { part: 'fix', agents: ['f2'] },
    { part: 'test', agents: ['ft2'] },
  ]
  const rows = [
    row('failed', 'Tests went from 48 to 45 (3 removed)'),
    row('note', 'Sent back to fix: 2 of 2 rounds (tests removed or skipped; tests removed or skipped)', {
      kind: 'rounds',
    }),
    row('failed', 'Not taken in: fewer of its tests run, or more are skipped, after its fix rounds', {
      kind: 'not_taken',
    }),
  ]
  const why = 'tests removed or skipped'
  const checks = [
    pass(1, { why, sent: 'fix', fixers: ['f1', 'ft1'] }),
    pass(2, { why, sent: 'fix', fixers: ['f2', 'ft2'] }),
    pass(3),
  ]
  const loop = dataIn(
    graphOf(turn(parts, [3, 6, 9], team(['c1', 't1', 'f1', 'ft1', 'f2', 'ft2'], passes, steps), rows, checks)),
  ).loop as Loop
  expect(loop.rounds.map(one => [one.fixed.map(f => f.name), one.why])).toEqual([
    [['Coder 2', 'Tester 2'], 'tests removed or skipped'],
    [['Coder 3', 'Tester 3'], 'tests removed or skipped'],
    [[], null],
  ])
  expect(loop).toMatchObject({ dots: ['held', 'held', 'held'], status: '⟲ 2 fix rounds · not taken in' })
})

test('R1: two recipe frames - KOLONİ checks once at the end: one box, each frame lined to it; team 1’s send-back Coder in it', () => {
  const parts = [
    opened('a1', 'Coder', 'Coder', 1, false),
    opened('w1', 'Coder', 'Coder 2', 2, false),
    opened('rv1', 'Reviewer', 'Reviewer', 4, true, { findings: [blocking] }),
    opened('af', 'Coder', 'Coder 3', 5, false),
    opened('rv2', 'Reviewer', 'Reviewer 2', 7, true, { report: 'Verdict: MERGE', findings: [] }),
  ]
  const fix = [step('fix', 'Fix it', 'done'), step('end', 'You', 'next')]
  const api = team(
    ['a1', 'af'],
    [
      { part: 'fix', agents: ['a1'] },
      { part: 'fix', agents: ['af'] },
    ],
    fix,
  )
  const web: ChatTeam = { ...team(['w1'], [{ part: 'fix', agents: ['w1'] }], fix), team_id: 'web' }
  web.state = { ...web.state, team: 'Web app' }
  const checks = [
    pass(1, { looks: [looked('rv1', 'Reviewer', 'HOLD')], why: '1 blocking finding', sent: 'fix', fixers: ['af'] }),
    pass(2, { looks: [looked('rv2', 'Reviewer', 'MERGE')] }),
  ]
  const state = turn(parts, [3, 6], [api, web], [row('passed', 'Tests passed: pytest - 4 passed')], checks)
  const graph = graphOf(state)
  expect(graph.nodes.filter(n => n.kind === 'checks')).toHaveLength(1)
  expect(dataIn(graph).loop).toMatchObject({
    agents: ['rv1', 'rv2', 'af'],
    fixes: [{ name: 'Coder 3 · fix', count: 1 }],
  })
  expect(graph.nodes.some(n => n.id === 'agent:af')).toBe(false)
  // (The box in the turn's last frame, from its last step; the other frame lined to it from the frame itself.)
  expect(
    graph.edges
      .filter(e => e.target === 'checks:r')
      .map(e => e.source)
      .sort(),
  ).toEqual(['agent:w1', 'team:r:api'])
  // (Out of the box to Ready for you, one line for both frames: the other one's work reaches Ready only through it.)
  expect(into(graph, 'ready:r')).toEqual(['checks:r'])
  expect(['team:r:api', 'team:r:web'].map(frame => noOut(graph, frame))).toEqual([true, true])
  // The other frame folded: as it was. The box's frame folded (the other too, or not): the other frame's line into it, the
  // box's frame's on to Ready.
  const folded = (frames: string[]) => foldGraph(deriveGraph(state), Object.fromEntries(frames.map(f => [f, false])))
  expect([into(folded(['team:r:api']), 'checks:r'), into(folded(['team:r:api']), 'ready:r')]).toEqual([
    ['agent:w1', 'team:r:api'],
    ['checks:r'],
  ])
  for (const shut of [['team:r:web'], ['team:r:api', 'team:r:web']]) {
    expect(into(folded(shut), 'team:r:web'), shut.join()).toEqual(['agent:r', 'team:r:api'])
    expect(into(folded(shut), 'ready:r'), shut.join()).toEqual(['team:r:web'])
    expect(noOut(folded(shut), 'team:r:web')).toBe(false)
  }
})

/** What lines go into a node, by their source, in no order. */
const into = (graph: ReturnType<typeof graphOf>, id: string) =>
  graph.edges
    .filter(e => e.target === id)
    .map(e => e.source)
    .sort()

/** The live look's Evolve (2 rounds, two candidates a round), at its end: KOLONİ's checks passed, no look. */
function evolve() {
  const steps = [step('build', 'Try it', 'done'), step('end', 'You', 'next')]
  const parts = ['c1', 'c2', 'c3', 'c4'].map((id, n) =>
    opened(id, 'Coder', n ? `Coder ${n + 1}` : 'Coder', n + 1, false),
  )
  const passes = [
    { part: 'build', agents: ['c1', 'c2'] },
    { part: 'build', agents: ['c3', 'c4'] },
  ]
  const rows = [row('passed', 'Tests passed: python -m pytest -q - 4 passed')]
  return turn(parts, [5], team(['c1', 'c2', 'c3', 'c4'], passes, steps), rows, [pass(1)])
}

test('the Checks box is joined to what it checked - both candidates of the last round, not the first - and on to Ready for you', () => {
  const graph = graphOf(evolve())
  expect(into(graph, 'checks:r')).toEqual(['agent:c3', 'agent:c4'])
  expect(into(graph, 'ready:r')).toEqual(['checks:r'])
  expect(graph.edges.some(e => e.source === 'checks:r' && e.target !== 'ready:r')).toBe(false)
})

test('into Checks: the one agent of a plain last step, every member of a last step at once', () => {
  expect(into(graphOf(ownLoop()), 'checks:r')).toEqual(['agent:t2'])
  expect(into(graphOf(ownLoop()), 'ready:r')).toEqual(['checks:r'])
  const steps = [step('build', 'Build', 'done'), { ...step('reviews', 'Reviews', 'done'), group: true }, STEPS[2]]
  const parts = [
    opened('c1', 'Coder', 'Coder', 1, false),
    ...['rv', 'sc', 'ts'].map((id, n) => opened(id, id, id, n + 2, false)),
  ]
  const passes = [
    { part: 'build', agents: ['c1'] },
    { part: 'reviews', agents: ['rv', 'sc', 'ts'] },
  ]
  const graph = graphOf(turn(parts, [5], team(['c1', 'rv', 'sc', 'ts'], passes, steps), [], [pass(1)]))
  expect(into(graph, 'checks:r')).toEqual(['agent:rv', 'agent:sc', 'agent:ts'])
  expect(into(graph, 'ready:r')).toEqual(['checks:r'])
})

test('into Checks: no line from a candidate stopped before it worked', () => {
  const state = evolve()
  Object.assign(
    state.agents.find(a => a.id === 'c4')!,
    { status: 'cancelled', started_at: null },
  )
  expect(into(graphOf(state), 'checks:r')).toEqual(['agent:c3'])
  // Nor from one that started, then failed or was stopped: what it did is not what was checked.
  for (const status of ['failed', 'cancelled'] as const) {
    const ended = evolve()
    ended.agents.find(a => a.id === 'c4')!.status = status
    expect(into(graphOf(ended), 'checks:r'), status).toEqual(['agent:c3'])
  }
  // A last round none of whose candidates got to work: the round before fed the checks.
  const none = evolve()
  for (const id of ['c3', 'c4'])
    Object.assign(
      none.agents.find(a => a.id === id)!,
      { status: 'failed', started_at: null },
    )
  expect(into(deriveGraph(none), 'checks:r')).toEqual(['agent:c1', 'agent:c2'])
})

test('no Checks drawn - none ran, or the turn is still at its steps -: the frame’s own line to Ready for you stays', () => {
  const none = evolve()
  none.messages = []
  none.toolCalls = none.toolCalls.filter(c => !c.provider_call_id.startsWith('koloni_proof_'))
  const graph = graphOf(none)
  expect(graph.nodes.some(n => n.kind === 'checks')).toBe(false)
  expect(into(graph, 'ready:r')).toEqual(['team:r:api'])
  none.runs[0].status = 'running'
  none.runs[0].teams![0].state!.status = 'running'
  expect(into(graphOf(none), 'ready:r')).toEqual(['team:r:api'])
})

test('Checks at work: the lines into it, none out of it - nor the frame’s - till its Checked section is written', () => {
  const at = evolve()
  at.messages = []
  at.runs[0].status = 'running'
  at.runs[0].teams![0].state!.status = 'running'
  at.toolCalls = [
    ...at.toolCalls.filter(c => !c.provider_call_id.startsWith('koloni_proof_')),
    toolCall('p0', 'r', 'run_command', 'running', '{"command":"python -m pytest -q"}', {
      seq: 5,
      provider_call_id: 'koloni_proof_p0',
    }),
  ]
  const graph = graphOf(at)
  expect(into(graph, 'checks:r')).toEqual(['agent:c3', 'agent:c4'])
  expect(into(graph, 'ready:r')).toEqual([])
  expect(graph.edges.find(e => e.target === 'checks:r')!.active).toBe(true)
  // (A card asked meanwhile is not the checks' end; a turn stopped in them is: Ready for you follows.)
  at.runs[0].status = 'waiting_approval'
  expect(into(graphOf(at), 'ready:r')).toEqual([])
  at.runs[0].status = 'cancelled'
  expect(into(graphOf(at), 'ready:r')).toEqual(['checks:r'])
})

test('an old run’s frame with no passes on record: no line into Checks, the frame’s own to Ready for you, as before', () => {
  const old = evolve()
  old.runs[0].teams![0].state!.passes = []
  const graph = graphOf(old)
  expect(into(graph, 'checks:r')).toEqual([])
  expect(into(graph, 'ready:r')).toEqual(['team:r:api'])
})

test('the line out of Checks to Ready for you passes under the frame’s card of what it shared - opened to all its rows - not through it', () => {
  const state = evolve()
  for (const name of ['spec', 'plan', 'notes', 'api', 'ui', 'db', 'ops'])
    state.toolCalls.push(
      toolCall(`w-${name}`, 'r', 'write_shared', 'succeeded', '{}', {
        agent_id: 'c3',
        result: `written: .koloni/shared/backend-api/${name}.md - every team reads it`,
      }),
    )
  const card = 'shared:r:team:r:api'
  const line = (opened: boolean) => {
    const graph = foldGraph(deriveGraph(state), { [card]: opened })
    const { positions, sizes } = layoutGraph(graph.nodes, graph.edges)
    const rect = (id: string) => ({ ...positions[id], ...(sizes[id] ?? { width: NODE_W, height: NODE_H }) })
    const [box, frame, shared, ready] = ['checks:r', 'team:r:api', card, 'ready:r'].map(rect)
    return { points: checksOutLine(box, frame, shared, ready), boxes: [box, shared] }
  }
  // (Its first rows: clear of the box's middle - straight across, as a frame's line is drawn.)
  expect(line(false).points).toBeNull()
  const { points, boxes } = line(true)
  expect(points).not.toBeNull()
  for (const [a, b] of points!.slice(1).map((p, i) => [points![i], p]))
    expect(crosses({ x1: a.x, y1: a.y, x2: b.x, y2: b.y }, boxes), JSON.stringify([a, b])).toBe(false)
  // The canvas's way round (`checksOutWays`), from where the box was dragged: its line follows it.
  const graph = foldGraph(deriveGraph(state), { [card]: true })
  const { positions, sizes } = layoutGraph(graph.nodes, graph.edges)
  const ways = (moved: Record<string, { x: number; y: number }>) => {
    const rect = (id: string) => ({
      ...(moved[id] ?? positions[id]),
      ...(sizes[id] ?? { width: NODE_W, height: NODE_H }),
    })
    return checksOutWays(graph.nodes, graph.edges, rect, id => !!positions[id])
  }
  const at = positions['checks:r']
  const [still, dragged] = [ways({}), ways({ 'checks:r': { x: at.x - 60, y: at.y + 10 } })]
  expect(still.map(way => way.id)).toEqual(['checks:r>ready:r'])
  expect(still[0].points).toEqual(points)
  expect(dragged[0].points[0]).toEqual({ x: still[0].points[0].x - 60, y: still[0].points[0].y + 10 })
})

test('the frame’s own dot for Ready for you: hidden while its Checks carry the line, or will - folded while they run too', () => {
  const done = evolve()
  expect(noOut(graphOf(done), 'team:r:api')).toBe(true)
  // Folded, the line is its own again: the dot shows.
  expect(noOut(foldGraph(deriveGraph(done), { 'team:r:api': false }), 'team:r:api')).toBe(false)
  const at = evolve()
  at.messages = []
  at.runs[0].status = 'running'
  at.toolCalls.push(
    toolCall('p9', 'r', 'run_command', 'running', '{"command":"pytest"}', { provider_call_id: 'koloni_proof_p9' }),
  )
  for (const folds of [{}, { 'team:r:api': false }]) {
    const graph = foldGraph(deriveGraph(at), folds)
    expect([into(graph, 'ready:r'), noOut(graph, 'team:r:api')], JSON.stringify(folds)).toEqual([[], true])
  }
  // No Checks: the frame's own line, its dot.
  const none = evolve()
  none.messages = []
  none.toolCalls = []
  expect(noOut(graphOf(none), 'team:r:api')).toBe(false)
})

test('a folded frame: its Checks hidden in it, the line to Ready for you leaves the frame', () => {
  const graph = foldGraph(deriveGraph(evolve()), { 'team:r:api': false })
  expect(graph.nodes.some(n => n.kind === 'checks')).toBe(false)
  expect(into(graph, 'ready:r')).toEqual(['team:r:api'])
})

test('layout: the box is the frame’s last part - right of its last step, inside it, clear of its edges and of every other node', () => {
  // (And the plain node of six lines: as tall as they are, the frame round all of it - 30 Nov, it was laid out as two.)
  const long = ownLoop()
  long.messages.find(m => m.role === 'checked')!.checked!.push(...[1, 2, 3, 4].map(n => row('note', `note ${n}`)))
  for (const state of [looksAndFixes(), ownLoop(), testsOnly(), long]) {
    const graph = graphOf(state)
    const { positions, sizes } = layoutGraph(graph.nodes, graph.edges)
    const rect = (id: string) => ({ ...positions[id], ...(sizes[id] ?? { width: NODE_W, height: NODE_H }) })
    const [box, frame] = [rect('checks:r'), rect(frameIn(graph).id)]
    if (state === long) expect([dataIn(graph).lines.length, box.height]).toEqual([6, 163])
    const steps = graph.nodes.filter(n => n.team === frameIn(graph).id && n.kind !== 'checks').map(n => rect(n.id))
    expect(box.x).toBe(Math.max(...steps.map(one => one.x + one.width)) + COL_GAP)
    expect(
      box.x > frame.x &&
        box.y > frame.y &&
        box.x + box.width < frame.x + frame.width &&
        box.y + box.height < frame.y + frame.height,
    ).toBe(true)
    for (const node of graph.nodes.filter(n => n.id !== 'checks:r' && n.kind !== 'team' && positions[n.id])) {
      const at = rect(node.id)
      const apart =
        at.x + at.width <= box.x || box.x + box.width <= at.x || at.y + at.height <= box.y || box.y + box.height <= at.y
      expect(apart, node.id).toBe(true)
    }
  }
})
