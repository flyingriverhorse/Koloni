import { expect, test } from 'vitest'
import type { ConvState } from '../state/applyEvent'
import { agent, fileChange, run } from '../test-fixtures'
import { foundWords } from '../agents/foundWords'
import { type HandOn, handOns, onTheWay } from './handOns'
import {
  at,
  finding,
  handed,
  mapOf,
  mended,
  mendsItself,
  planWork,
  row,
  sentBack,
  shows,
  worker,
} from './planMap.fixtures'

const lines = (state: ConvState) =>
  handOns(state).map(
    ({ from, to, found, active, over }) => `${from} > ${to}: ${found}${over ? ', over' : active ? ', at work' : ''}`,
  )
const changed = (state: ConvState, id: string, over: object): ConvState => ({
  ...state,
  agents: state.agents.map(one => (one.id === id ? { ...one, ...over } : one)),
})
const then = (state: ConvState, ...rows: Parameters<typeof handed>): ConvState => ({
  ...state,
  channelMessages: [...state.channelMessages, ...handed(...rows)],
})

test('sent back by a message after each report: one line a pair, with what must change, the last at work', () => {
  // (The second Security reviewer looked again at what the first one found.)
  expect(lines(sentBack())).toEqual(['Tester > Coder: 1', 'Security reviewer 2 > Coder: 1, at work'])
  expect(lines(changed(sentBack(), 'Coder', { status: 'completed' })).filter(one => one.includes('at work'))).toEqual(
    [],
  )
})

test('once the finder has looked again its line is gone, and what it finds then is on its way only when it is handed on', () => {
  const again = then(sentBack(), ['Coder', 'w', 'reply'], ['w', 'Tester', 'message'])
  // (While it looks, what it found before still stands.)
  expect(lines(again)).toContain('Tester > Coder: 1')
  const clean = changed(then(again, ['Tester', 'w', 'reply']), 'Tester', { findings: [] })
  expect(lines(clean).filter(one => one.startsWith('Tester'))).toEqual([])
  const anew = changed(clean, 'Tester', { findings: [finding(), finding()] })
  expect(lines(anew).filter(one => one.startsWith('Tester'))).toEqual([])
  expect(lines(then(anew, ['w', 'Coder', 'message']))).toEqual([
    'Security reviewer 2 > Coder: 1',
    'Tester > Coder: 2, at work',
  ])
})

const base = (found: ReturnType<typeof finding>[], rows: Parameters<typeof handed>, more: Partial<ConvState> = {}) =>
  sentBack({
    agents: [
      agent('w'),
      worker('Coder', 1, 1),
      worker('Tester', 1, 5, 6, { role_name: 'Tester', findings: found }),
      worker('Reviewer', 1, 7, 8, { role_name: 'Reviewer', findings: [] }),
      worker('Researcher', 1, 7, 8, { role_name: 'Researcher' }),
      worker('UI designer', 1, 7, 8, { role_name: 'UI designer' }),
    ],
    channelMessages: handed(['Tester', 'w', 'report'], ...rows),
    ...more,
  })

test('looked at again by a new one of that role: gone once it has said what it found, on the same step and opened since', () => {
  const state = (over: object, rows: Parameters<typeof handed> = [['Tester 2', 'w', 'report']]) => {
    const first = base(
      [finding()],
      [['w', 'Coder', 'message'], ['Coder', 'w', 'reply'], ['w', 'Tester 2', 'task'], ...rows],
    )
    const second = worker('Tester 2', 1, 20, 21, { role_name: 'Tester', findings: [], ...over })
    return lines({ ...first, agents: [...first.agents, second] })
  }
  const stands = ['Tester > Coder: 1, at work']
  expect(state({})).toEqual([])
  // Not yet over; ended without a word of what it found; for another step.
  expect(state({ findings: null }, [])).toEqual(stands)
  expect(state({ findings: null })).toEqual(stands)
  expect(state({ step: 2 })).toEqual(stands)
  // Opened beside the first, and only its report came later.
  const beside = base([finding()], [])
  const both = [...beside.agents, worker('Tester 2', 1, 5, 9, { role_name: 'Tester', findings: [] })]
  const rows = handed(
    ['w', 'Tester 2', 'task'],
    ['Tester', 'w', 'report'],
    ['w', 'Coder', 'message'],
    ['Tester 2', 'w', 'report'],
  )
  expect(lines({ ...beside, agents: both, channelMessages: rows })).toEqual(stands)
})

test('two makers and a finder each: each line goes to the maker of its own step', () => {
  const rows: Parameters<typeof handed> = [
    ['Tester', 'w', 'report'],
    ['Tester 2', 'w', 'report'],
    ['w', 'Coder', 'message'],
    ['w', 'Coder 2', 'message'],
  ]
  const two = (role: string | null, step = 2) =>
    sentBack({
      agents: [
        agent('w'),
        worker('Coder', 1, 1),
        worker('Tester', 1, 5, 6, { role_name: 'Tester', findings: [finding(role), finding(role)] }),
        worker('Coder 2', 2, 1),
        worker('Tester 2', step, 5, 6, { role_name: 'Tester', findings: [finding(role)] }),
      ],
      fileChanges: ['Coder', 'Coder 2'].map(id => fileChange(id, 'w', { agent_id: id })),
      channelMessages: handed(...rows),
    })
  const own = ['Tester > Coder: 2, at work', 'Tester 2 > Coder 2: 1, at work']
  expect(lines(two('Coder'))).toEqual(own)
  expect(lines(two(null))).toEqual(own)
  // A finder of a step where nobody made anything: the role decides.
  expect(lines(two('Coder', 3))).toEqual(['Tester > Coder: 2, at work', 'Tester 2 > Coder: 1, at work'])
})

test('gone on with on another step: its first round is over, and that of another of its role, at work beside it, is not', () => {
  const found = (id: string, step: number, over: object = {}) =>
    worker(id, step, 5, 6, { role_name: 'Tester', findings: [finding()], ...over })
  const state = sentBack({
    agents: [
      ...[agent('w'), worker('Coder', 1, 1), found('Tester', 1), worker('Coder 2', 2, 1), found('Tester 2', 2)],
      found('Tester b', 3, { created_at: at(45), continues_id: 'Tester', findings: [] }),
    ],
    fileChanges: ['Coder', 'Coder 2'].map(id => fileChange(id, 'w', { agent_id: id })),
    channelMessages: handed(
      ['Tester', 'w', 'report', 'x', [finding()]],
      ['Tester 2', 'w', 'report', 'x', [finding()]],
      ['w', 'Coder', 'message'],
      ['w', 'Coder 2', 'message'],
      ['w', 'Tester b', 'task'],
      ['Tester b', 'w', 'report', 'x', []],
    ),
  })
  expect(lines(state)).toEqual(['Tester > Coder: 1, over', 'Tester 2 > Coder 2: 1, at work'])
})

test('sent back again for the same findings, it is at work on them again', () => {
  const rows: Parameters<typeof handed> = [
    ['w', 'Coder', 'message'],
    ['Coder', 'w', 'reply'],
    ['w', 'Coder', 'message', 'Still broken'],
  ]
  expect(lines(base([finding()], rows))).toEqual(['Tester > Coder: 1, at work'])
})

test('no line where the message cannot be about findings', () => {
  const none = (state: ConvState) => expect(lines(state)).toEqual([])
  // Nobody found anything, or only ideas.
  none(base([], [['w', 'Coder', 'message']]))
  none(base([finding('Coder', false)], [['w', 'Coder', 'message']]))
  // To the one that found them, or one that only looks or reads.
  none(base([finding()], [['w', 'Tester', 'message']]))
  none(base([finding(null)], [['w', 'Reviewer', 'message']]))
  none(base([finding(null)], [['w', 'Researcher', 'message']]))
  // A note to one at work, words between two agents, and a message from before the report.
  none(base([finding()], [['w', 'Coder', 'note']]))
  none(base([finding()], [['Reviewer', 'Coder', 'message']]))
  none(base([finding()], [], { channelMessages: handed(['w', 'Coder', 'message'], ['Tester', 'w', 'report']) }))
  // For another agent that is here.
  none(base([finding('UI designer')], [['w', 'Coder', 'message']]))
})

test('for whom they are: the role named, and what is for nobody here goes to the one that made it', () => {
  const found = [finding(), finding('UI designer'), finding(null), finding('Debugger')]
  expect(
    lines(
      base(found, [
        ['w', 'Coder', 'message'],
        ['w', 'UI designer', 'message'],
      ]),
    ),
  ).toEqual(['Tester > Coder: 3, at work', 'Tester > UI designer: 1'])
})

test('sent back with one agent, they are not on their way to the next that is sent back for something else', () => {
  const state = base(
    [finding()],
    [
      ['w', 'Coder', 'message'],
      ['Coder', 'w', 'reply'],
      ['w', 'Coder 2', 'message'],
    ],
  )
  const two = { ...state, agents: [...state.agents, worker('Coder 2', 1, 1)] }
  expect(lines(two)).toEqual(['Tester > Coder: 1, at work'])
  // (A new one opened with them: said so by the Orchestrator.)
  const opened = handed(['Tester', 'w', 'report'], ['w', 'Coder', 'message'], ['Tester', 'Coder 2', 'findings', '- x'])
  expect(lines({ ...two, channelMessages: opened })).toEqual([
    'Tester > Coder: 1, at work',
    'Tester > Coder 2: 1, at work',
  ])
})

test('handed to a new agent with its task: as many as must change, till the finder has looked again, in a later answer too', () => {
  const rows: Parameters<typeof handed> = [
    ['w', 'Coder', 'task'],
    ['Tester', 'Coder', 'findings', '- a | kind: code | role: Coder\n- b | kind: ui | role: Coder | suggestion'],
  ]
  expect(lines(base([finding()], rows))).toEqual(['Tester > Coder: 1, at work'])
  expect(lines(base([], [...rows, ['Coder', 'w', 'report'], ['Tester', 'w', 'reply']]))).toEqual([])
  const over = base(
    [finding()],
    [...rows, ['Coder', 'w', 'report'], ['w', 'Tester b', 'task'], ['Tester b', 'w', 'report']],
  )
  const clean = worker('Tester b', null, 20, 21, { role_name: 'Tester', continues_id: 'Tester', findings: [] })
  expect(lines({ ...over, agents: [...over.agents, clean] })).toEqual([])
  // (Only ideas: nothing must change.)
  const ideas = '- a | kind: code | role: Coder | suggestion'
  expect(lines(base([finding('Coder', false)], [['Tester', 'Coder', 'findings', ideas]]))).toEqual([])
})

test('an agent gone on with in a later answer of the request is sent back too; one of another request is not', () => {
  const later = (over: object) => {
    const state = base([finding(null)], [['x', 'Coder 2', 'task']])
    return {
      ...state,
      runs: [...state.runs, run('x', 'running', over)],
      agents: [
        ...state.agents,
        agent('x'),
        worker('Coder 2', 1, 20, undefined, { run_id: 'x', parent_agent_id: 'x', continues_id: 'Coder' }),
      ],
      fileChanges: [fileChange('ch', 'w', { agent_id: 'Coder' })],
    }
  }
  expect(lines(later({ woken: true, woken_by: 'w' }))).toEqual(['Tester > Coder 2: 1, at work'])
  expect(lines(later({}))).toEqual([])
  // (Gone on with once more: what the first of them made is still its own work.)
  const twice = later({ woken: true, woken_by: 'w' })
  const third = worker('Coder 3', 1, 30, undefined, { run_id: 'x', parent_agent_id: 'x', continues_id: 'Coder 2' })
  const again = [
    ...twice.channelMessages.filter(one => one.to_agent_id !== 'Coder 2'),
    ...handed(['x', 'Coder 3', 'task']),
  ]
  expect(lines({ ...twice, agents: [...twice.agents, third], channelMessages: again })).toContain(
    'Tester > Coder 3: 1, at work',
  )
})

test('mended by the Orchestrator itself: its changes after the report take up what nobody else was given, till the next look', () => {
  expect(lines(mendsItself())).toEqual(['Reviewer > w: 3, at work'])
  const again: Parameters<typeof handed> = [['w', 'Reviewer', 'message', 'Look again']]
  expect(lines(mendsItself(again))).toEqual(['Reviewer > w: 3'])
  // Looked at again: gone, and anew with what was found then, once it changes something for that.
  const looked = (over: Partial<ConvState> = {}) =>
    mendsItself([...again, ['Reviewer', 'w', 'reply', 'One left.', [finding()]]], {
      reviewer: { findings: [finding()] },
      ...over,
    })
  expect(lines(looked())).toEqual([])
  const own = (minute: number, over = {}) => fileChange(`own${minute}`, 'w', { created_at: at(minute), ...over })
  expect(lines(looked({ fileChanges: [own(41.5), own(43.5)] }))).toEqual(['Reviewer > w: 1, at work'])
  // The second look said nothing of findings: the old ones, still on record, do not come back.
  const said: Parameters<typeof handed> = [...again, ['Reviewer', 'w', 'reply', 'All of it is mended.']]
  expect(lines(mendsItself(said, { fileChanges: [own(41.5), own(43.5)] }))).toEqual([])
  // Nothing taken up: only words, a change from before the report, one turned down or not known whose.
  const none = (state: ConvState) => expect(lines(state)).toEqual([])
  none(mendsItself(again, { fileChanges: [] }))
  none(mendsItself([['w', 'Reviewer', 'reply']], { fileChanges: [] }))
  none(mendsItself([], { fileChanges: [own(40.5)] }))
  // ...or a trial page, made and deleted again.
  none(mendsItself([], { fileChanges: [own(42, { kind: 'create' }), own(42.5, { kind: 'delete' })] }))
  none(mendsItself([], { fileChanges: [own(42, { status: 'rejected' }), own(42, { origin: 'beside' })] }))
  // Nothing found, or only ideas.
  none(mendsItself([], { reviewer: { findings: [] } }))
  none(mendsItself([], { reviewer: { findings: [finding('Coder', false)] } }))
  // Given to the Coder: they are the Coder's.
  expect(lines(mendsItself([['w', 'Coder', 'message']]))).toEqual(['Reviewer > Coder: 3'])
})

test('mended by the Orchestrator itself, and looked at by a new one of that role: still while it looks, gone once it has', () => {
  const task: Parameters<typeof handed> = [['w', 'Reviewer 2', 'task']]
  const state = (rows: typeof task, found: ReturnType<typeof finding>[] | null) => {
    const first = mendsItself(rows)
    return {
      ...first,
      agents: [...first.agents, worker('Reviewer 2', 2, 42, 43, { role_name: 'Reviewer', findings: found })],
    }
  }
  expect(lines(state(task, null))).toEqual(['Reviewer > w: 3'])
  const over = state([...task, ['Reviewer 2', 'w', 'report']], [])
  expect(lines(over)).toEqual([])
  // What it changes after that is for something else.
  const later = fileChange('later', 'w', { created_at: at(50) })
  expect(lines({ ...over, fileChanges: [...over.fileChanges, later] })).toEqual([])
})

test('what the Orchestrator said became of a finding goes before what the record lets one think', () => {
  const [idea, left] = [finding('Coder', false), { ...finding(), became: 'left' as const }]
  const back = (...found: ReturnType<typeof finding>[]) => handOns(base(found, [['w', 'Coder', 'message']]))
  const [coder] = back(mended(finding(), 'Coder'), mended(idea, 'Coder'), finding(), idea)
  expect(coder).toMatchObject({ to: 'Coder', active: true })
  expect(onTheWay([coder], false).said).toBe('2 of 4 mended')
  expect(onTheWay([coder], true)).toMatchObject({ said: '2 mended, 2 not answered', look: 'unsaid' })
  // Nothing left to do: none of it is on its way.
  expect(back(mended(finding(), 'Coder'), left)).toMatchObject([{ over: true, active: false }])
  // Sent to the Coder, and mended by the Orchestrator all the same: each has its own.
  expect(back(finding(), mended()).map(one => [one.to, onTheWay([one], false).said])).toEqual([
    ['Coder', '1 finding'],
    ['w', '1 finding, mended'],
  ])
  // Left alone, and nothing changed: no line.
  expect(handOns(base([left], []))).toEqual([])
})

test('handed on with a task, or opened for it without: only what that agent mended is on its line', () => {
  const lineOf = (one: HandOn) => [one.to, onTheWay([one], false).said]
  // (Its task is written first. Two lines handed to the Coder, and one of them mended by the Orchestrator after all.)
  const two = '- x | kind: code | role: Coder\n- x | kind: code | role: Coder'
  const handedOn = (...found: ReturnType<typeof finding>[]) =>
    handOns(
      base(found, [
        ['w', 'Coder', 'task'],
        ['Tester', 'Coder', 'findings', two],
      ]),
    ).map(lineOf)
  expect(handedOn(finding(), mended())).toEqual([
    ['Coder', '1 finding'],
    ['w', '1 finding, mended'],
  ])
  expect(handedOn(mended(finding(), 'Coder'), mended())).toEqual([
    ['Coder', '1 finding, mended'],
    ['w', '1 finding, mended'],
  ])
  expect(handedOn(mended(), mended())).toEqual([['w', '2 findings, all mended']])
  // A new one, its task in the Orchestrator's own words: a line once it is said to have mended some.
  const opened = (...found: ReturnType<typeof finding>[]) => handOns(base(found, [['w', 'Coder', 'task']])).map(lineOf)
  expect(opened(finding(), finding())).toEqual([])
  expect(opened(mended(finding(), 'Coder'), finding())).toEqual([['Coder', '1 finding, mended']])
})

test('one the finder wrote down for its own role is counted on the line as in its box, and draws none itself', () => {
  // (dosya-31, 30 Dec: a Tester's fault for the Coder, and what it could not try, for a Tester.)
  const found = [finding(), finding('Tester')]
  expect(foundWords(found)).toBe('2 findings')
  const [sent, handedOn] = [
    base(found, [['w', 'Coder', 'message']]),
    base(found, [['Tester', 'Coder', 'findings', '- x | kind: code | role: Coder']]),
  ]
  for (const state of [sent, handedOn]) expect(lines(state)).toEqual(['Tester > Coder: 2, at work'])
  expect(lines(mendsItself([], { reviewer: { findings: [finding(), finding('Reviewer')] } }))).toEqual([
    'Reviewer > w: 2, at work',
  ])
  // Of two it goes to, counted once.
  const two = base(
    [finding(), finding('UI designer'), finding('Tester')],
    [
      ['w', 'Coder', 'message'],
      ['w', 'UI designer', 'message'],
    ],
  )
  expect(lines(two)).toEqual(['Tester > Coder: 2, at work', 'Tester > UI designer: 1'])
  // Nothing in it for anybody else: nobody is sent back with it.
  expect(lines(base([finding('Tester')], [['w', 'Coder', 'message']]))).toEqual([])
})

/** The chat of 30 Dec, shortened: a finder marked as the one that mended it, and one of its name opened for a later step. */
const sameName = (mark: ReturnType<typeof mended> & { by_id?: string }) => {
  const reviewer = { role_name: 'Security reviewer', name: 'Security reviewer' }
  return planWork(
    [shows([row(1, 'completed'), row(2, 'completed'), row(3, 'completed')])],
    [
      worker('Coder', 1, 1, 8),
      worker('first', 1, 9, 13, { ...reviewer, findings: [mark] }),
      worker('later', 3, 45, 50, { ...reviewer, findings: [] }),
    ],
    {
      channelMessages: handed(
        ['w', 'first', 'task'],
        ['first', 'w', 'report', 'x', [mark]],
        ['w', 'later', 'task'],
        ['later', 'w', 'report', 'x', []],
      ),
    },
  )
}

test('one opened later under the same name did not mend it: the finder that mended its own has no line', () => {
  const own = mended(finding(null), 'Security reviewer')
  expect(handOns(sameName(own))).toEqual([])
  expect(handOns(sameName({ ...own, by_id: 'first' }))).toEqual([])
  // The very agent is on record since: that one, whatever another is named.
  expect(handOns(sameName({ ...own, by_id: 'later' })).map(one => [one.from, one.to])).toEqual([['first', 'later']])
  expect(mapOf(sameName(own)).edges.filter(e => e.findings !== undefined)).toEqual([])
  // Beside others on its step, the step's own line does not say it once more, nor leaves out that it is mended.
  const two = sameName(own)
  const idea = { ...mended(finding(null, false)), by: 'Coder' }
  const beside = worker('Tester', 1, 9, 13, { role_name: 'Tester', findings: [idea] })
  expect(mapOf({ ...two, agents: [...two.agents, beside] }).said(1)).toEqual([
    'done',
    '1 finding, 1 suggestion, all mended',
  ])
})
