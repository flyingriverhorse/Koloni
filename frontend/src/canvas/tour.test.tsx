import { act, render, renderHook, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { OPEN_CANVAS } from '../git/scm'
import { applyEvent } from '../state/applyEvent'
import { useApp } from '../state/store'
import { agent, convState, run, userMessage } from '../test-fixtures'
import { CANVAS, SPACE } from '../views/tabs'
import { CanvasView } from './CanvasView'
import { canvasServer } from './drawn.fixtures'
import { Tour } from './TourStrip'
import { leaveTour, onCanvas, useTour, viewMoved } from './tour'
import { useTaken } from './useTaken'

const ROWS = { id: 'drawn:offers', say: 'Ak is cheapest.' }
const FILE = { id: 'file:notes/trip.md', say: 'The days, <b>one by one</b>.' }

beforeEach(() => {
  viewMoved(null)
  useApp.setState({ conv: convState({ runs: [run('a', 'completed')] }), projectId: 'p1', middles: {} })
})
afterEach(() => {
  act(() => leaveTour())
  vi.useRealTimers()
})

/** As it comes over the chat's events. */
const shows = (places: { id: string; say: string }[], drawn?: boolean) =>
  act(() => useApp.setState(s => ({ conv: applyEvent(s.conv!, null, 'canvas.show', { places, drawn }) })))
const asks = (id: string) =>
  act(() => useApp.setState(s => ({ conv: { ...s.conv!, runs: [...s.conv!.runs, run(id, 'running')] } })))
const strip = () => screen.queryByRole('region', { name: 'Shown to you' })
const press = (name: string) => userEvent.click(screen.getByRole('button', { name }))
const tab = () => useApp.getState().middles.p1?.at ?? CANVAS

test('several places are walked with Back and Next, a file on its tab; the words are plain text', async () => {
  render(<Tour onCanvas />)
  expect(strip()).toBeNull()
  shows([ROWS, FILE, { id: 'changes', say: 'All of it.' }])
  expect(strip()).toHaveTextContent('1 / 3Ak is cheapest.')
  expect(onCanvas(useTour.getState())).toBe('drawn:offers')
  expect(screen.getByRole('button', { name: 'Back' })).toBeDisabled()
  expect(document.body).toHaveFocus() // (nothing is taken from the user's keys)
  await press('Next')
  expect(tab()).toBe('notes/trip.md')
  expect(strip()).toHaveTextContent('The days, <b>one by one</b>.')
  expect(screen.getByRole('status')).toHaveTextContent('2 of 3: The days')
  await press('Next')
  expect(tab()).toBe(SPACE)
  // (Next goes no further: the focus is on Back, not lost.)
  expect(screen.getByRole('button', { name: 'Back' })).toHaveFocus()
  // What is shown in the same answer goes on at its end, and moves nobody.
  shows([ROWS])
  expect(strip()).toHaveTextContent('3 / 4')
  expect(tab()).toBe(SPACE)
  // One place alone, of the next request: no Back, no Next - and from where the tour had taken them it goes there.
  asks('b')
  shows([ROWS])
  expect(strip()).toHaveTextContent(/^Ak is cheapest\.$/)
  expect(tab()).toBe(CANVAS)
})

test('with the keys: F6 goes to it, the arrows walk, Esc leaves and the focus is back', async () => {
  render(
    <>
      <textarea aria-label="Message" />
      <Tour onCanvas />
    </>,
  )
  const box = screen.getByLabelText('Message')
  box.focus()
  shows([ROWS, FILE])
  expect(box).toHaveFocus()
  await userEvent.keyboard('{F6}')
  expect(screen.getByRole('button', { name: 'Next' })).toHaveFocus()
  await userEvent.keyboard('{ArrowRight}')
  expect(strip()).toHaveTextContent('2 / 2')
  await userEvent.keyboard('{ArrowLeft}{ArrowLeft}')
  expect(strip()).toHaveTextContent('1 / 2')
  await userEvent.keyboard('{Escape}')
  expect(strip()).toBeNull()
  expect(box).toHaveFocus()
})

const ways: [string, () => void, boolean?][] = [
  ['another page is open', () => {}, false],
  ['a file is read', () => useApp.getState().showTab('a.md')],
  ['an agent is looked at', () => useApp.setState({ selectedNodeId: 'agent:a' })],
  ['they moved the view since they asked', () => viewMoved(useApp.getState().conv)],
  ['they write', () => {}],
  ['words are marked', () => void vi.spyOn(window, 'getSelection').mockReturnValue('marked' as unknown as Selection)],
]
test.each(ways)(
  'nobody is pulled away while %s: a line says so, and goes there when pressed',
  async (_why, busy, here = true) => {
    const canvasAsked = vi.fn()
    window.addEventListener(OPEN_CANVAS, canvasAsked)
    render(
      <>
        <textarea aria-label="Message" defaultValue={_why === 'they write' ? 'and then' : ''} />
        <Tour onCanvas={here} />
      </>,
    )
    screen.getByLabelText('Message').focus()
    act(busy)
    const was = tab()
    shows([ROWS, FILE])
    shows([FILE])
    expect(useTour.getState().tour).toBeNull()
    expect([tab(), canvasAsked.mock.calls.length]).toEqual([was, 0])
    expect(strip()).toHaveTextContent('To show you: Ak is cheapest. (and 2 more)')
    await press('Show me')
    expect(strip()).toHaveTextContent('1 / 3')
    expect(screen.getByRole('button', { name: 'Next' })).toHaveFocus()
    expect([tab(), canvasAsked.mock.calls.length]).toEqual([CANVAS, 1])
    window.removeEventListener(OPEN_CANVAS, canvasAsked)
    useApp.setState({ selectedNodeId: null })
    vi.restoreAllMocks()
  },
)

test('a view moved for an earlier request is no longer held, and nothing of a chat opened again shows', () => {
  render(<Tour onCanvas />)
  act(() => viewMoved(useApp.getState().conv))
  asks('b')
  shows([ROWS])
  expect(useTour.getState().tour).not.toBeNull()
  const { conv } = useApp.getState()
  act(() => useApp.setState({ conv: null }))
  expect(strip()).toBeNull()
  act(() => useApp.setState({ conv }))
  expect(strip()).toBeNull()
})

test('what was drawn out of sight is offered, and no more once it is seen', () => {
  vi.useFakeTimers()
  render(<Tour onCanvas />)
  const sight: Record<string, boolean | null> = { 'drawn:offers': null, 'drawn:b': true }
  renderHook(() =>
    useTaken(
      { current: null },
      () => null,
      id => sight[id],
    ),
  )
  shows([ROWS, { id: 'drawn:b', say: 'B' }], true)
  const later = () => act(() => vi.advanceTimersByTime(600))
  later()
  expect(strip()).toBeNull() // (not drawn yet: nothing is known)
  sight['drawn:offers'] = false
  later()
  expect(strip()).toHaveTextContent('New on the Canvas, out of sight: Ak is cheapest.')
  sight['drawn:offers'] = true
  later()
  expect(strip()).toBeNull()
})

test('the Canvas goes to a place once it is drawn, and a place that never comes is said to be gone', () => {
  vi.useFakeTimers()
  const centre = { current: null as string | null }
  let there: string | null = null
  render(<Tour onCanvas />)
  const canvas = renderHook(() =>
    useTaken(
      centre,
      () => there,
      () => null,
    ),
  )
  shows([ROWS, { id: 'agent:x', say: 'The Coder.' }])
  expect(centre.current).toBeNull()
  there = 'drawn:offers'
  canvas.rerender()
  expect(centre.current).toBe('drawn:offers')
  centre.current = there = null // (it is there)
  act(() => vi.advanceTimersByTime(5000))
  expect(strip()).not.toHaveTextContent('not on the Canvas')
  act(() => screen.getByRole('button', { name: 'Next' }).click())
  act(() => vi.advanceTimersByTime(5000))
  expect(strip()).toHaveTextContent('The Coder. (It is not on the Canvas now.)')
})

test('on the Canvas the place is ringed: a drawing, the group it is folded away in, an agent of an earlier message', async () => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
  canvasServer([
    { id: 'towns', title: 'Towns', fold: true, by: 'model' },
    { id: 'first', text: 'Two nights', in: 'towns', by: 'model' },
    { id: 'offers', text: 'Ak', by: 'model' },
  ])
  const conv = convState({
    runs: [run('a', 'completed'), run('b', 'completed')],
    messages: [userMessage('a', 'Compare them'), userMessage('b', 'And now?')],
    agents: [agent('a', 'completed'), agent('b', 'completed')],
    canvasSeq: 1,
  })
  const turned = vi.fn()
  const canvas = (turnId: string) => (
    <CanvasView state={conv} selectedId={null} onSelect={() => {}} turnId={turnId} onTurn={turned} />
  )
  const shown = render(canvas('b'))
  const ringed = () => document.querySelector('.canvas-taken')?.getAttribute('data-id')
  const at = (id: string) =>
    act(() => useTour.setState({ tour: { places: [{ id, say: 'x' }], at: 0, n: Math.random() } }))
  at('drawn:offers')
  await waitFor(() => expect(ringed()).toBe('drawn:offers'))
  at('drawn:first')
  await waitFor(() => expect(ringed()).toBe('drawn:towns'))
  at('agent:a')
  expect(turned).toHaveBeenCalledWith('a')
  shown.rerender(canvas('a'))
  await waitFor(() => expect(ringed()).toBe('agent:a'))
  act(() => leaveTour())
  expect(ringed()).toBeUndefined()
  vi.unstubAllGlobals()
})
