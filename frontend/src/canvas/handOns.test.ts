import { expect, test } from 'vitest'
import type { ConvState } from '../state/applyEvent'
import { agent, fileChange, run } from '../test-fixtures'
import { handOns } from './handOns'
import { finding, handed, sentBack, worker } from './planMap.fixtures'

const lines = (state: ConvState) =>
  handOns(state).map(({ from, to, found, active }) => `${from} > ${to}: ${found}${active ? ', at work' : ''}`)
const changed = (state: ConvState, id: string, over: object): ConvState => ({
  ...state,
  agents: state.agents.map(one => (one.id === id ? { ...one, ...over } : one)),
})
const then = (state: ConvState, ...rows: Parameters<typeof handed>): ConvState => ({
  ...state,
  channelMessages: [...state.channelMessages, ...handed(...rows)],
})

test('sent back by a message after each report: one line a pair, with what must change, the last at work', () => {
  expect(lines(sentBack())).toEqual([
    'Security reviewer > Coder: 3',
    'Tester > Coder: 1',
    'Security reviewer 2 > Coder: 1, at work',
  ])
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
    'Security reviewer > Coder: 3',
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

test('handed to a new agent with its task: as many as must change, till the finder has looked again', () => {
  const rows: Parameters<typeof handed> = [
    ['w', 'Coder', 'task'],
    ['Tester', 'Coder', 'findings', '- a | kind: code | role: Coder\n- b | kind: ui | role: Coder | suggestion'],
  ]
  expect(lines(base([finding()], rows))).toEqual(['Tester > Coder: 1, at work'])
  expect(lines(base([], [...rows, ['Coder', 'w', 'report'], ['Tester', 'w', 'reply']]))).toEqual([])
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
})
