import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { CanvasReading, CanvasThing } from '../api/types'
import { agent, convState, run, userMessage } from '../test-fixtures'
import { CanvasView } from './CanvasView'
import { drawnLine, laidOut, said, steps } from './chartLine'

const LOSS = { file: 'log/loss.csv', as: 'line', x: 'epoch', y: ['train', 'held_out'], title: 'Loss by epoch' } as const
const NOTHING: CanvasReading = {
  rows: [],
  total: 0,
  passed: 0,
  missing: [],
  columns: [],
  open: false,
  whose: null,
  read_at: null,
  why: null,
}
const ROWS = [
  [1, 0.9, null],
  [2, 0.5, 0.7],
  [3, 0.4, null],
]

let chart: object
let reading: CanvasReading
let asked: number
let answer: Promise<void> | null
beforeEach(() => {
  asked = 0
  answer = null
  chart = LOSS
  reading = { ...NOTHING, rows: ROWS, total: 3, read_at: '2027-01-02T12:35:00Z' }
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
  vi.stubGlobal('fetch', async (path: string) => {
    const things = [{ id: 'loss', chart, by: 'model' }] as CanvasThing[]
    const ofChart = path.endsWith('/canvas/loss/reading')
    if (ofChart) asked++
    if (ofChart && answer) await answer
    const body = ofChart ? reading : { seq: 1, things, undo: true, redo: false }
    return new Response(JSON.stringify(body), { headers: { 'Content-Type': 'application/json' } })
  })
})
afterEach(() => {
  cleanup()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

const state = convState({
  runs: [run('a', 'completed')],
  messages: [userMessage('a', 'Train it')],
  agents: [agent('a', 'completed')],
  canvasSeq: 1,
})
const opened = async () => {
  render(<CanvasView state={state} selectedId={null} onSelect={() => {}} />)
  const node = await waitFor(() => {
    const found = document.querySelector<HTMLElement>('[data-id="drawn:loss"]')
    expect(found?.querySelector('.chart-from')).toHaveTextContent('From')
    return found!
  })
  return node
}
const slider = (node: HTMLElement) => within(node).getByRole('slider', { hidden: true })

test('a line chart says each point, its gaps and where it is from, to eyes and to a screen reader', async () => {
  const node = await opened()
  await waitFor(() => expect(node).toHaveTextContent('train: first 0.9, last 0.4, least 0.4, most 0.9.'))
  expect(node).toHaveAttribute('aria-label', 'Chart: Loss by epoch')
  expect(node).toHaveTextContent('From log/loss.csv: train, held_out by epoch')
  expect(node).toHaveTextContent('Last read')
  // Told apart by more than colour.
  const dashes = Array.from(node.querySelectorAll('.chart-key line'), line => line.getAttribute('stroke-dasharray'))
  expect(new Set(dashes).size).toBe(2)
  // The newest number there is; then a row of its own, by the keys, which move no chart.
  expect(node.querySelector('.chart-key')).toHaveTextContent('held_out 0.7')
  fireEvent.keyDown(slider(node), { key: 'ArrowLeft' })
  expect(slider(node)).toHaveAttribute('aria-valuetext', 'epoch 2: train 0.5, held_out 0.7')
  fireEvent.keyDown(slider(node), { key: 'Home' })
  expect(slider(node)).toHaveAttribute('aria-valuetext', 'epoch 1: train 0.9, held_out no number')
  expect(node.querySelector('.chart-key')).toHaveTextContent('held_out –epoch 1')
  // It has no words to write in.
  fireEvent.doubleClick(node.querySelector('.drawn-chart')!)
  fireEvent.keyDown(node, { key: 'F2' })
  expect(screen.queryByRole('textbox')).toBeNull()
})

test('it reads its file again by itself, and says where the file is not there, or not as it was told', async () => {
  reading = NOTHING
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const node = await opened()
  await waitFor(() => expect(node).toHaveTextContent('Not there yet'))
  expect(within(node).queryByRole('slider', { hidden: true })).toBeNull()
  const at = '2027-01-02T12:35:00Z'
  reading = {
    ...NOTHING,
    rows: ROWS,
    total: 1200,
    missing: ['acc'],
    columns: ['epoch', 'train'],
    whose: 'Coder 2',
    read_at: at,
  }
  await act(() => vi.advanceTimersByTimeAsync(2_100))
  expect(node).toHaveTextContent('in Coder 2’s working copy')
  expect(node).toHaveTextContent('1,200 rows, 3 drawn')
  expect(node).toHaveTextContent('No column acc in it. It has epoch, train.')
  reading = { ...reading, why: 'a file is 5 MB at most' }
  await act(() => vi.advanceTimersByTimeAsync(2_100))
  expect(node).toHaveTextContent('Not read now: a file is 5 MB at most.')
  expect(slider(node)).toBeInTheDocument()
})

test('a look waits for the one before it, and none is made where Settings covers the page', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const node = await opened()
  await waitFor(() => expect(slider(node)).toBeInTheDocument())
  expect(node).not.toHaveTextContent('left out')
  let come = () => {}
  answer = new Promise(done => (come = done))
  reading = { ...reading, passed: 2 }
  const before = asked
  await act(() => vi.advanceTimersByTimeAsync(9_000))
  expect(asked).toBe(before + 1)
  come()
  await waitFor(() => expect(node).toHaveTextContent('Rows left out, with more cells than the header: 2.'))
  document.body.hidden = true
  const shown = asked
  await act(() => vi.advanceTimersByTimeAsync(9_000))
  document.body.hidden = false
  expect(asked).toBe(shown)
  await act(() => vi.advanceTimersByTimeAsync(2_100))
  expect(asked).toBeGreaterThan(shown)
})

test('bars, numbers and a table: a missing number is said, never drawn as 0', async () => {
  chart = { file: 'a.csv', as: 'bars', x: 'topic', y: ['n'] }
  const topics = [
    ['Late', 372],
    ['Broken <b>', null],
    ['None', 0],
  ]
  reading = { ...reading, rows: topics }
  const node = await opened()
  const rows = await waitFor(() => {
    const found = within(node).getAllByRole('row', { hidden: true })
    expect(found.map(row => row.textContent)).toEqual(['Late372', 'Broken <b>no number', 'None0'])
    return found
  })
  expect(rows.map(row => row.querySelectorAll('.chart-bar span').length)).toEqual([1, 0, 1])
  cleanup()

  chart = { file: 'a.csv', as: 'numbers', x: 'epoch', y: ['train', 'held_out'] }
  reading = { ...reading, rows: ROWS }
  const numbers = await opened()
  await waitFor(() => expect(numbers.querySelector('dl')).toHaveTextContent('train0.4epoch 3held_out0.7epoch 2'))
  cleanup()

  chart = { file: 'a.csv', as: 'table', y: ['a'] }
  reading = { ...reading, rows: [[31, 'x'], [32, null]], total: 32 } // prettier-ignore
  const table = await opened()
  await waitFor(() => expect(table.querySelector('table')).toHaveTextContent('rowa31x32'))
  expect(table).toHaveTextContent('32 rows, the last 2 shown')
})

test('an axis has few round steps, whole ones for whole numbers', () => {
  expect(steps(0.13, 0.87, 4, true)).toEqual([0, 0.2, 0.4, 0.6, 0.8, 1])
  expect(steps(1, 3, 5, false, true)).toEqual([1, 2, 3])
  expect(steps(5, 5, 4, true)).toContain(4)
  expect(steps(0, 0, 4, true).length).toBeGreaterThan(1)
  expect(steps(-3, 7, 4, true)).toEqual([-5, 0, 5, 10])
  expect([0, 0.00001234, 1234567.891, -2.5].map(said)).toEqual(['0', '1.23e-5', '1,234,567.89', '-2.5'])
})

test('a gap breaks the line, and a number between two gaps is a dot', () => {
  const { points, xMarks } = laidOut([[1, 1], [2, 2], [3, null], [4, 4], [5, null], [6, 6], [7, 7]], 1) // prettier-ignore
  const { path, alone } = drawnLine(points[0])
  expect(path.match(/[ML]/g)?.join('')).toBe('MLML')
  expect(alone).toHaveLength(1)
  expect(xMarks.map(mark => mark.text)).toEqual(['2', '4', '6'])
  // Days stand evenly, in the file's order; nothing but gaps draws nothing and breaks nothing.
  expect(laidOut([['Mon', 1], ['Tue', 2], ['Wed', 3]], 1).xMarks.map(one => one.text)).toEqual(['Mon', 'Tue', 'Wed']) // prettier-ignore
  const none = laidOut([[1, null]], 1)
  expect([none.points[0], ...none.yMarks.map(mark => Number.isFinite(mark.at))]).not.toContain(false)
})

test('a fall goes on being seen after first numbers far above it, and the chart says how far they go', () => {
  const fall = Array.from({ length: 40 }, (_, i) => [i, 20_000 - i * 100])
  expect(laidOut(fall, 1).off).toBeNull()
  const far = [[0, 82_014], ...fall.slice(1)]
  const { off, points, yMarks } = laidOut(far, 1)
  expect(off?.text).toBe('↑ first ones up to 82,014')
  expect(yMarks.at(-1)?.text).toBe('20,000')
  expect(points[0][39]!.y - points[0][4]!.y).toBeGreaterThan(80)
  // A rise, as of how many it gets right; and a jump later on is never left out.
  expect(laidOut([[0, 0.1], ...fall.slice(1).map(([x, y]) => [x, 0.95 - y / 1e6])], 1).off?.text).toBe(
    '↓ first ones down to 0.1',
  )
  expect(laidOut([...fall.slice(0, -1), [39, 82_014]], 1).off).toBeNull()
})
