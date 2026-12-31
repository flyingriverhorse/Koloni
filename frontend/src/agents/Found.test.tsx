import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import type { Agent } from '../api/types'
import { finding, handed, mended, notes } from '../canvas/planMap.fixtures'
import type { ConvState } from '../state/applyEvent'
import { run } from '../test-fixtures'
import { Report } from './agentParts'
import { Found } from './Found'

afterEach(cleanup)

const over = (state: ConvState): ConvState => ({
  ...state,
  runs: state.runs.map(one => ({ ...one, status: 'completed' as const })),
})
const tester = (state: ConvState): Agent => state.agents.find(one => one.id === 'Tester')!
/** Each look's lines, as they are read. */
const lists = () =>
  screen.getAllByRole('list').map(list =>
    within(list)
      .getAllByRole('listitem')
      .map(one => one.textContent),
  )
/** Each look's own line: its mark's name, and its words. */
const heads = () =>
  screen
    .getAllByRole('region')
    .map(
      one => `${within(one).getAllByRole('img')[0].getAttribute('aria-label')}: ${one.firstElementChild!.textContent}`,
    )
const chat = (state: ConvState) => render(<Found state={state} agent={tester(state)} short />)

const MENDED = 'x suggestion · mended by Orchestrator'
// (What is still open is written again at the next look: an earlier one points on.)
const NEXT = 'x suggestion · see its next look'

test('under its row each look has its own list: what became of it, and once the answer is over what was not said', () => {
  chat(notes())
  expect(lists()).toEqual([
    [MENDED, MENDED, MENDED, NEXT],
    ['x suggestion', 'x suggestion'],
  ])
  expect(screen.getAllByRole('region').map(one => one.getAttribute('aria-label'))).toEqual([
    'What Tester found, look 1',
    'What Tester found, look 2',
  ])
  cleanup()
  chat(over(notes()))
  const unsaid = 'x suggestion · open'
  expect(lists()).toEqual([
    [MENDED, MENDED, MENDED, NEXT],
    [unsaid, unsaid],
  ])
  cleanup()
  // An answer its agents' reports woke still works: it may say it yet.
  const woken = over(notes())
  chat({ ...woken, runs: [...woken.runs, run('x', 'running', { woken: true, woken_by: 'w' })] })
  expect(screen.queryByText(/· open/)).toBeNull()
})

test('found again at every look (dosya-31: 10, 9 and 10): only the newest says that nothing was said', () => {
  const [ten, nine] = [10, 9].map(many => Array.from({ length: many }, () => finding(null, false)))
  const looks = handed(
    ['Tester', 'w', 'report', 'x', ten],
    ['Tester', 'w', 'reply', 'x', nine],
    ['Tester', 'w', 'reply', 'x', ten],
  )
  chat(over(notes(undefined, { channelMessages: looks })))
  expect(lists().map(one => [...new Set(one)])).toEqual([[NEXT], [NEXT], ['x suggestion · open']])
  expect(screen.getAllByRole('button', { name: /^Show \d more$/ })).toHaveLength(3)
  cleanup()
  // Gone on with in a later answer, where it looked again.
  const state = over(notes())
  chat({ ...state, agents: [...state.agents, { ...tester(state), id: 'Tester b', continues_id: 'Tester' }] })
  expect(lists()[1]).toEqual([NEXT, NEXT])
})

test('why one is left, who else mended one, and more than five lines behind a button', () => {
  const left = (why: string | null) => ({ ...finding(), became: 'left' as const, by: null, why })
  const found = [
    mended(finding(), 'Coder 2'),
    left('You decide.'),
    left(null),
    finding(),
    finding(),
    finding(),
    finding(),
  ]
  const state = notes(undefined, { channelMessages: handed(['Tester', 'w', 'report', 'Seven.', found]) })
  chat(state)
  expect(lists()).toEqual([['x mended by Coder 2', 'x left on purpose: You decide.', 'x left on purpose', 'x ', 'x ']])
  fireEvent.click(screen.getByRole('button', { name: 'Show 2 more', expanded: false }))
  expect(lists()[0]).toHaveLength(7)
  fireEvent.click(screen.getByRole('button', { name: 'Show less', expanded: true }))
  expect(lists()[0]).toHaveLength(5)
})

test('a later look that found nothing is said; of one that never found anything too', () => {
  const looks = (...rows: ReturnType<typeof finding>[][]) =>
    notes(undefined, {
      channelMessages: handed(
        ...rows.map(one => ['Tester', 'w', 'report', 'x', one] as const).map(one => [...one] as never),
      ),
    })
  chat(looks([mended()], []))
  expect(screen.getByRole('region', { name: 'What Tester found, look 2' })).toHaveTextContent('Look 2: No findings')
  cleanup()
  chat(looks([]))
  expect(heads()).toEqual(['Dealt with: No findings'])
  expect(screen.queryByRole('list')).toBeNull()
})

test('its panel says the same of each, with its kind and its role; one of an older chat says nothing of what was not said', () => {
  const state = over(notes())
  render(<Report state={state} agent={{ ...tester(state), report: 'Two more.' }} />)
  expect(lists()[0][0]).toBe('x (code, suggestion) → no role named · mended by Orchestrator')
  expect(lists()[1]).toEqual(Array(2).fill('x (code, suggestion) → no role named · open'))
  cleanup()
  const old = { ...state, channelMessages: [] }
  render(<Report state={old} agent={{ ...tester(state), report: 'Two more.' }} />)
  expect(lists()).toEqual([Array(2).fill('x (code, suggestion) → no role named')])
})

test('the answer over, one line says how all of it stands, and opens; at work the lists stand open', () => {
  const looks = (...rows: ReturnType<typeof finding>[][]) =>
    notes(undefined, {
      channelMessages: handed(...rows.map(one => ['Tester', 'w', 'report', 'x', one] as never)),
    })
  const line = (state: ConvState) => {
    cleanup()
    const { container } = chat(over(state))
    const summary = container.querySelector('details:not([open]) > summary') as HTMLElement
    return `${within(summary).getByRole('img').getAttribute('aria-label')}: ${summary.textContent}`
  }
  const left = { ...finding(), became: 'left' as const, by: null, why: null }
  const six = Array.from({ length: 6 }, () => mended())
  expect(line(looks(six, [mended(), mended()], []))).toBe('Dealt with: Tester: all 8 mended · looked 3 times')
  expect(line(looks([mended(), mended()]))).toBe('Dealt with: Tester: 2 findings, all mended')
  expect(line(looks([mended(), left]))).toBe('Left on purpose: Tester: 2 findings: 1 mended, 1 left on purpose')
  expect(line(looks([mended()], [mended(), finding()]))).toBe(
    'To be mended: Tester: 3 findings: 2 mended, 1 open · looked 2 times',
  )
  // (Not "all": of one of the first look nothing was said.)
  expect(line(looks([mended(), finding()], [mended()]))).toBe('Dealt with: Tester: 2 mended · looked 2 times')
  expect(line(looks([finding()], []))).toBe('Dealt with: Tester: no findings · looked 2 times')
  cleanup()
  expect(chat(looks(six)).container.querySelector('details')).toBeNull()
})

test('what stands in backticks in a finding is code, and a tag in it stands as written', () => {
  const one = { ...finding(), what: '`prices.py:21` takes <b>any</b> age' }
  const { container } = chat(notes(undefined, { channelMessages: handed(['Tester', 'w', 'report', 'x', [one]]) }))
  expect(container.querySelector('.found-what code')).toHaveTextContent('prices.py:21')
  expect(container.querySelector('.found-what')).toHaveTextContent('prices.py:21 takes <b>any</b> age')
})

test('how a look stands is seen at its head and at each finding, and moves on with every word of the Orchestrator', () => {
  const left = { ...finding(), became: 'left' as const, by: null, why: null }
  const says = (found: ReturnType<typeof finding>[], changed: boolean, ended = false) => {
    const state = notes(undefined, {
      ...(!changed && { fileChanges: [] }),
      channelMessages: handed(['w', 'Tester', 'task'], ['Tester', 'w', 'report', 'x', found]),
    })
    const now = {
      ...state,
      agents: state.agents.map(one => (one.id === 'Tester' ? { ...one, findings: found } : one)),
    }
    cleanup()
    chat(ended ? over(now) : now)
    return [...heads(), ...screen.getAllByRole('listitem').map(one => within(one).getByRole('img').ariaLabel)]
  }
  const three = () => [finding(), finding(), finding()]
  const [open, being, done] = ['To be mended', 'Being mended', 'Dealt with']
  const kept = 'Left on purpose'
  expect(says(three(), false)).toEqual([`${open}: 3 findings`, open, open, open])
  // The Orchestrator changed a file since: KOLONİ knows that of itself.
  expect(says(three(), true)).toEqual([`${being}: 3 findings`, being, being, being])
  expect(says([mended(), finding(), finding()], true)).toEqual([
    `${being}: 3 findings: 1 mended, 2 being mended`,
    done,
    being,
    being,
  ])
  expect(says([mended(), mended(), mended()], true)).toEqual([`${done}: 3 findings, all mended`, done, done, done])
  expect(says([mended(), mended(), left], true)).toEqual([
    `${kept}: 3 findings: 2 mended, 1 left on purpose`,
    done,
    done,
    kept,
  ])
  // All is over, and nobody said a word of two: they are the ones to look at.
  expect(says([mended(), finding(), finding()], true, true)).toEqual([
    `${open}: 3 findings: 1 mended, 2 open`,
    done,
    open,
    open,
  ])
})
