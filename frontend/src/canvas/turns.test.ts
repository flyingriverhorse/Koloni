import { expect, test } from 'vitest'
import { agent, command, convState, fileChange, question, run, toolCall, userMessage } from '../test-fixtures'
import type { Agent, FileChange, Message, Run } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { type AgentData, deriveGraph } from './deriveGraph'
import { filesOf } from './stepRecord'
import {
  currentTurn,
  frontTurn,
  oneTurn,
  openWays,
  rowsInFront,
  startsNewTurn,
  turnRows,
  type TurnRow,
  when,
  workOf,
  workText,
} from './turns'

test('timestamps show the local day only after midnight, even within one batch', () => {
  const at = new Date(2026, 9, 5, 23, 59)
  const time = at.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  const day = at.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  expect(when(at.toISOString(), at)).toBe(time)
  expect(when(at.toISOString(), new Date(2026, 9, 6))).toBe(`${day} ${time}`)
  expect(when('invalid')).toBe('')
})

const byTrigger = (runId: string, content: string): Message => ({
  ...userMessage(runId, content),
  id: `t-${runId}`,
  role: 'trigger',
})
const nightly = { unattended: true, trigger_id: 'tr', trigger_name: 'Nightly look' }

/** Two turns of the user's that are over, one a trigger started, and one of the user's at work. */
const state = () =>
  convState({
    runs: [
      run('a', 'completed'),
      run('b', 'failed'),
      run('n', 'completed', { ...nightly, created_at: '2026-10-05T03:00:00Z' }),
      run('c'),
    ],
    messages: [
      userMessage('a', '\nFix the greeting\nand then the tests'),
      userMessage('b', 'x'.repeat(200)),
      { ...byTrigger('n', 'Look the project over'), created_at: '2026-10-05T03:00:00Z' },
      userMessage('c', 'go on'),
    ],
    agents: [
      agent('a', 'completed'),
      agent('a', 'completed', { id: 'kid', parent_agent_id: 'a', role_name: 'Reviewer', depth: 1 }),
      agent('b', 'failed'),
      agent('n', 'completed'),
      agent('c'),
    ],
    toolCalls: [toolCall('4', 'a', 'read_file', 'succeeded', '{}', { agent_id: 'kid' })],
    fileChanges: [fileChange('f2', 'a', { agent_id: 'kid' })],
  })

test('every turn is a row: what was asked, its work, how it ended - and whether nobody was watching', () => {
  const rows = turnRows(state())
  expect(rows.map(r => r.runId)).toEqual(['a', 'b', 'n', 'c'])
  // Its work (slice 107): the sub-agents it opened - not its Lead - and the files it changed.
  expect(rows[0]).toMatchObject({
    unattended: false,
    text: 'Fix the greeting',
    agents: 1,
    files: 1,
    ended: 'done',
    waits: false,
  })
  expect(workText(rows[0])).toBe('1 agent · 1 file')
  expect(rows[1]).toMatchObject({ text: 'x'.repeat(60) + '…', agents: 0, files: 0, ended: 'failed' })
  expect(workText(rows[1])).toBe('')
  expect(rows[2]).toMatchObject({
    unattended: true,
    triggerName: 'Nightly look',
    ended: 'done',
    at: '2026-10-05T03:00:00Z',
  })
  expect(rows[3]).toMatchObject({ unattended: false, text: 'go on', ended: 'working' })
})

test('the work of an approved plan reads "Approved the plan" in Recent and in the You box, not the plan again', () => {
  const words = 'Go ahead: carry out the approved plan below.\n\nThe approved plan:\n1. Add it\n2. Try it'
  const chat = convState({ runs: [run('a')], messages: [userMessage('a', words)], agents: [agent('a')] })
  expect(turnRows(chat)[0].text).toBe('Approved the plan')
  expect(deriveGraph(chat).nodes[0].data).toMatchObject({ text: 'Approved the plan' })
})

test('a row says how its turn stands by the turn’s own record, and no more', () => {
  const ended = (status: Parameters<typeof run>[1], over = {}) =>
    turnRows(convState({ runs: [run('a', status, over)], messages: [userMessage('a', 'x')] }))[0].ended
  expect(
    (['queued', 'running', 'waiting_approval', 'completed', 'failed', 'cancelled', 'interrupted'] as const).map(s =>
      ended(s, { started_at: 't' }),
    ),
  ).toEqual(['queued', 'working', 'working', 'done', 'failed', 'stopped', 'interrupted'])
  // a turn stopped for its trigger's budget says so
  expect(ended('failed', { ...nightly, error: 'budget: 15 model steps used' })).toBe('over budget')
  // a message taken out of the queue never became a turn
  expect(
    turnRows(convState({ runs: [run('a', 'cancelled', { started_at: null })], messages: [userMessage('a', 'x')] })),
  ).toEqual([])
})

test('a turn in which something waits for the user is marked', () => {
  const waits = (over: Parameters<typeof convState>[0]) =>
    turnRows(
      convState({
        runs: [run('a'), run('b', 'queued')],
        messages: [userMessage('a', 'x'), userMessage('b', 'y')],
        agents: [agent('a')],
        ...over,
      }),
    )[0].waits
  expect(waits({})).toBe(false)
  expect(waits({ commands: [command('k1', 'a', { status: 'proposed' })] })).toBe(true)
  expect(waits({ fileChanges: [fileChange('f1', 'a', { status: 'proposed' })] })).toBe(false)
  expect(waits({ questions: [question('q1', 'a')] })).toBe(true)
  // (0.2.1: an agent about to open waits for its place, not for you)
  expect(waits({ agents: [agent('a'), agent('a', 'queued', { id: 'kid', parent_agent_id: 'a', depth: 1 })] })).toBe(
    false,
  )
  expect(waits({ runs: [run('a', 'waiting_approval'), run('b', 'queued')] })).toBe(true)
  // what waits in another turn is that turn's
  expect(waits({ commands: [command('k1', 'b', { status: 'proposed' })] })).toBe(false)
})

test('a turn with a working copy that was kept and is not decided yet says so - it is over, and does not wait', () => {
  const kept = {
    id: 'g',
    run_id: 'a',
    agent_id: 'a',
    status: 'interrupted' as const,
    files: [],
    kept_in: 'C:\\runtime\\copies\\a\\tree',
    created_at: '',
    decided_at: null,
  }
  const rows = (merge: object) =>
    turnRows(
      convState({
        runs: [run('a', 'interrupted'), run('b')],
        messages: [userMessage('a', 'x'), userMessage('b', 'y')],
        merges: [{ ...kept, ...merge }],
      }),
    )
  expect(rows({}).map(r => [r.kept, r.waits])).toEqual([
    [true, false],
    [false, false],
  ])
  // decided, or one whose folder is gone: nothing is kept any more
  expect(rows({ status: 'applied', kept_in: null })[0].kept).toBe(false)
  expect(rows({ status: 'interrupted', kept_in: null })[0].kept).toBe(false)
})

test('the turn drawn is the newest one the user started, until they pick another', () => {
  const rows = turnRows(state())
  expect(currentTurn(rows, null)).toBe('c')
  expect(currentTurn(rows, 'a')).toBe('a')
  expect(currentTurn(rows, 'n')).toBe('n')
  // a pick that is no turn of this conversation counts for nothing
  expect(currentTurn(rows, 'gone')).toBe('c')
  expect(currentTurn([], null)).toBeNull()
})

test('a turn nobody is watching never becomes the one drawn by itself; alone, it is all there is to draw', () => {
  const later = convState({
    runs: [run('a', 'completed'), run('n', 'running', nightly)],
    messages: [userMessage('a', 'x'), byTrigger('n', 'Look')],
    agents: [agent('a', 'completed'), agent('n')],
  })
  expect(currentTurn(turnRows(later), null)).toBe('a')
  const only = convState({
    runs: [run('m', 'completed', nightly), run('n', 'running', nightly)],
    messages: [byTrigger('n', 'Look')],
  })
  expect(currentTurn(turnRows(only), null)).toBe('n')
})

test('a message still in the queue is not drawn in place of the turn at work', () => {
  const queued = convState({
    runs: [run('a'), run('b', 'queued')],
    messages: [userMessage('a', 'x'), userMessage('b', 'y')],
    agents: [agent('a')],
  })
  expect(currentTurn(turnRows(queued), null)).toBe('a')
  // with nothing else started, it is the newest there is
  const first = convState({ runs: [run('b', 'queued')], messages: [userMessage('b', 'y')] })
  expect(currentTurn(turnRows(first), null)).toBe('b')
})

test('a turn of the user’s that starts takes the canvas back; one a trigger starts does not', () => {
  expect(startsNewTurn(undefined, run('d'))).toBe(true)
  expect(startsNewTurn(run('d', 'queued'), run('d'))).toBe(true)
  // still in the queue, or already known to be at work: nothing new started
  expect(startsNewTurn(undefined, run('d', 'queued'))).toBe(false)
  expect(startsNewTurn(run('d'), run('d'))).toBe(false)
  expect(startsNewTurn(run('d'), run('d', 'completed'))).toBe(false)
  expect(startsNewTurn(undefined, run('d', 'running', nightly))).toBe(false)
})

test('one turn’s graph has that turn’s nodes and lines and no other’s', () => {
  const whole = deriveGraph(state())
  const own = oneTurn(whole, 'a')
  expect(own.nodes.map(n => n.id)).toEqual(['request:a', 'agent:a', 'agent:kid'])
  expect(own.nodes.every(n => n.runId === 'a')).toBe(true)
  expect(own.edges.map(e => e.id)).toEqual(['request:a>agent:a', 'agent:a>agent:kid'])
  // the nodes are the ones the whole graph has
  expect(own.nodes[0]).toBe(whole.nodes[0])
  // a turn a trigger started begins at the trigger's message
  expect(oneTurn(whole, 'n').nodes.map(n => n.id)).toEqual(['request:n', 'agent:n'])
  expect(oneTurn(whole, null)).toEqual({ nodes: [], edges: [] })
})

test('a turn with a secret’s card open waits for you, its agent at work', () => {
  const card = toolCall('s', 'r', 'ask_secret', 'pending', '{"name":"API_KEY"}', { started_at: '2026-12-22' })
  const [one] = turnRows(
    convState({ runs: [run('r', 'running')], messages: [userMessage('r', 'x')], toolCalls: [card] }),
  )
  expect(one).toMatchObject({ waits: true, ended: 'working' })
})

// --- what the canvas has in front (slice 107) ---------------------------------------------------

const row = (runId: string, over: Partial<TurnRow> = {}): TurnRow => ({
  runId,
  unattended: false,
  text: runId,
  triggerName: null,
  agents: 0,
  files: 0,
  ended: 'done',
  atWork: 0,
  answering: over.ended === 'working',
  waits: false,
  kept: false,
  at: '2026-10-05T10:00:00Z',
  ...over,
})

test('slice 107: in front, while nothing is picked - what waits for you, else what is at work, else the last work', () => {
  // none: the newest is drawn (currentTurn's own rule)
  expect(frontTurn([])).toBeNull()
  expect(frontTurn([row('a'), row('b')])).toBeNull()
  // a trigger's turns never take it, whatever they did
  expect(frontTurn([row('n', { unattended: true, agents: 2, ended: 'working', waits: true })])).toBeNull()
  // the last message with work, past the plain answers after it
  expect(frontTurn([row('w', { files: 1 }), row('x', { agents: 1 }), row('p')])).toBe('x')
  // a message at work - not one still queued behind it
  expect(frontTurn([row('w', { agents: 1 }), row('r', { ended: 'working' }), row('q', { ended: 'queued' })])).toBe('r')
  // what waits for you comes first: a plan to approve, say, though a later message is at work
  expect(frontTurn([row('p', { waits: true }), row('r', { ended: 'working' })])).toBe('p')
})

/** /best at :00, its first answer over at :01; a message at :02 while its two ways are at work, till :05. `chose`: how the
 *  answer that chooses stands, `later`: the messages after. */
const written = (ways: Agent['status'], chose?: Run['status'], ...later: number[]) => {
  const at = (minute: number) => `2026-10-05T10:0${minute}:00Z`
  const ended = (status: string, minute: number) => (status === 'running' ? null : at(minute))
  const ask = (id: string, minute: number) => ({ ...userMessage(id, id), created_at: at(minute) })
  const way = (id: string) =>
    agent('best', ways, { id, depth: 1, try_round: 1, started_at: at(1), ended_at: ended(ways, 5) })
  return convState({
    runs: [
      run('best', 'completed', { created_at: at(0), ended_at: at(1) }),
      run('readme', 'completed', { created_at: at(2), ended_at: at(3) }),
      ...(chose ? [run('woken', chose, { woken: true, woken_by: 'best', ended_at: ended(chose, 7) })] : []),
      ...later.map(minute => run(`m${minute}`, 'running', { created_at: at(minute) })),
    ],
    messages: [ask('best', 0), ask('readme', 2), ...later.map(minute => ask(`m${minute}`, minute))],
    agents: [agent('best', 'completed'), way('one'), way('two'), agent('readme', 'completed')],
    fileChanges: [fileChange('f', 'readme')],
  })
}
const inFront = (state: ConvState) => frontTurn(rowsInFront(state, turnRows(state)))

test('the canvas stays on an open Best way: what is written meanwhile does not take it, the next message after it does', () => {
  expect(inFront(written('running'))).toBe('best')
  // (the ways are done: the Orchestrator chooses, or opens another round)
  expect(inFront(written('completed', 'running'))).toBe('best')
  expect(inFront(written('running', undefined, 4))).toBe('best')
  // over: it stays where the outcome is read, till the user writes again
  expect(inFront(written('completed', 'completed'))).toBe('best')
  expect(inFront(written('completed', 'completed', 8))).toBe('m8')
  // no Best way: the message at work, or the last with work, as ever
  const none = written('running')
  none.agents = none.agents.map(one => ({ ...one, try_round: null }))
  expect(inFront(none)).toBe('readme')
  expect(openWays(none, none.runs[1].created_at)).toBeNull()
})

test('once a Best way is over, what was written meanwhile comes in front where it is at work or waits for you', () => {
  const meanwhile = (over: Partial<Run>, chose: Run['status'] = 'completed') => {
    const state = written('completed', chose)
    return { ...state, runs: state.runs.map(one => (one.id === 'readme' ? { ...one, ended_at: null, ...over } : one)) }
  }
  expect(inFront(meanwhile({ status: 'running' }))).toBe('readme')
  expect(inFront(meanwhile({ status: 'waiting_approval' }))).toBe('readme')
  // (the Best way is still open: it stays)
  expect(inFront(meanwhile({ status: 'running' }, 'running'))).toBe('best')
  // its answer is over, an agent of it works on
  const works = written('completed', 'completed')
  works.agents = [...works.agents, agent('readme', 'running', { id: 'kid', depth: 1 })]
  expect(inFront(works)).toBe('readme')
})

test('slice 107: a plan to approve waits for you; one decided does not', () => {
  const plan = (status: 'proposed' | 'approved') => ({ text: '1. read', status, model_id: 'm', strongest: false })
  const rows = (status: 'proposed' | 'approved') =>
    turnRows(
      convState({
        runs: [run('p', 'completed', { plan_turn: true, plan: plan(status) })],
        messages: [userMessage('p', 'plan it')],
      }),
    )
  expect(rows('proposed')[0].waits).toBe(true)
  expect(rows('approved')[0].waits).toBe(false)
  // Only the newest plan waits: one asked for anew stays "proposed" on record, and the canvas goes on to the work.
  const told = (second: 'proposed' | 'approved', more: Run[] = []) =>
    turnRows(
      convState({
        runs: [
          run('p', 'completed', { plan: plan('proposed') }),
          run('q', 'completed', { plan: plan(second) }),
          ...more,
        ],
      }),
    ).map(row => row.waits)
  expect(told('proposed')).toEqual([false, true])
  expect(told('approved', [run('w', 'completed')])).toEqual([false, false, false])
  // One goes on waiting while an answer after it is written, and is left behind by one that is over.
  expect(told('proposed', [run('w', 'running')])).toEqual([false, true, false])
  expect(told('proposed', [run('w', 'completed')])).toEqual([false, false, false])
  // (its time is its message's, as the chat says it)
  expect(
    turnRows(
      convState({
        runs: [run('a', 'completed')],
        messages: [{ ...userMessage('a', 'x'), created_at: '2026-10-05T11:11:00Z' }],
      }),
    )[0].at,
  ).toBe('2026-10-05T11:11:00Z')
})

test('a page an answer made and deleted again is counted nowhere; one that stood there before is a changed file (K172)', () => {
  const change = (id: string, path: string, kind: FileChange['kind'], over: Partial<FileChange> = {}) =>
    fileChange(id, 'r', { path, kind, ...over })
  const s = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed')],
    fileChanges: [
      change('1', 'trial.html', 'create'),
      change('2', 'trial.html', 'modify'),
      change('3', 'old.html', 'modify'),
      change('4', 'old.html', 'delete'),
      change('5', 'trial.html', 'delete', { tool_call_id: null }),
      // Made anew after it was deleted, and one whose deletion was taken back: both are there.
      change('6', 'again.html', 'create'),
      change('7', 'again.html', 'delete'),
      change('8', 'again.html', 'create'),
      change('9', 'back.html', 'create'),
      change('10', 'back.html', 'delete', { status: 'reverted' }),
    ],
  })
  expect(workText(workOf(s, ['r']), true)).toBe('3 files changed')
  const box = deriveGraph(s).nodes.find(n => n.kind === 'agent')!
  expect((box.data as AgentData).summary).toBe('3 files')
  expect(filesOf(s, s.agents, false).map(f => f.path)).toEqual(['old.html', 'again.html', 'back.html'])
  // Deleted by a later answer: the first one did make it.
  const later = {
    ...s,
    fileChanges: [change('1', 'a.html', 'create'), { ...change('2', 'a.html', 'delete'), run_id: 's' }],
  }
  expect(workOf(later, ['r']).files).toBe(1)
})
