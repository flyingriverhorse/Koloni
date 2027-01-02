import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { CanvasThing } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { agent, convState, run, userMessage } from '../test-fixtures'
import { CanvasView } from './CanvasView'
import { canvasServer } from './drawn.fixtures'

const mine = (id: string, at: [number, number], text = id) =>
  ({ id, text, by: 'user', at, size: [200, 120], placed_by: 'user' }) as CanvasThing

let held: ReturnType<typeof canvasServer>
const send = vi.fn()
beforeEach(() => {
  localStorage.clear()
  send.mockReset().mockResolvedValue(null)
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
})
afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

const node = (id: string) => document.querySelector<HTMLElement>(`.react-flow__node[data-id="drawn:${id}"]`)!
const pill = (name: string) => screen.getByRole('button', { name })
const pick = async (id: string, more = {}) => {
  act(() => node(id).focus())
  fireEvent.keyDown(node(id), { key: 'Enter', ...more })
  // (Let go of again: React Flow takes Ctrl for its own only where no other key is held.)
  fireEvent.keyUp(node(id), { key: 'Enter', ...more })
  await waitFor(() => expect(node(id)).toHaveClass('selected'))
}
async function opened(things: CanvasThing[], status: 'completed' | 'running' = 'completed') {
  held = canvasServer(things)
  const conv = convState({
    runs: [run('a', status)],
    messages: [userMessage('a', 'Hello')],
    agents: [agent('a', status)],
    canvasSeq: 1,
  })
  useApp.setState({ conv, send })
  const page = (state: ConvState) => <CanvasView state={state} selectedId={null} onSelect={() => {}} />
  const { rerender } = render(page(conv))
  await waitFor(() => expect(node(things[0].id)).not.toBeNull())
  return { conv, now: (next: ConvState) => rerender(page(next)) }
}
const page = () => [mine('head', [0, 0]), mine('menu', [0, 200]), mine('body', [300, 200])]

test('a box is a note made big enough to draw with', async () => {
  await opened(page())
  await userEvent.click(pill('Add a box'))
  const words = screen.getByRole('textbox', { name: 'Note' })
  await userEvent.type(words, 'Foot{Control>}{Enter}{/Control}')
  await waitFor(() => expect(held.put).toHaveLength(1))
  expect(held.put[0]).toEqual({ id: expect.stringMatching(/^note-/), text: 'Foot', size: [200, 120] })
})

test('boxes added one after another go where the user looks, none on another, and the view stays', async () => {
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(1200)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(800)
  await opened([mine('head', [5000, 0])])
  const view = () => document.querySelector<HTMLElement>('.react-flow__viewport')!.style.transform
  const was = view()
  for (const text of ['One', 'Two', 'Three', 'Four', 'Five']) {
    await userEvent.click(pill('Add a box'))
    await userEvent.type(screen.getByRole('textbox', { name: 'Note' }), `${text}{Control>}{Enter}{/Control}`)
    await waitFor(() => expect(held.put.at(-1)).toMatchObject({ text }))
    expect(view()).toBe(was)
  }
  const at = held.put.map(one => one.at as [number, number])
  for (const [i, [x, y]] of at.entries()) {
    expect(at.slice(i + 1).filter(([a, b]) => Math.abs(a - x) < 232 && Math.abs(b - y) < 152)).toEqual([])
    const shown = node(held.put[i].id as string)
      .style.transform.match(/-?[\d.]+/g)!
      .map(Number)
    const [, left, top, zoom] = /translate\((-?[\d.]+)px, ?(-?[\d.]+)px\) scale\(([\d.]+)\)/.exec(was)!.map(Number)
    const [px, py] = [shown[0] * zoom + left, shown[1] * zoom + top]
    expect([px >= 0, py >= 0, px + 200 * zoom <= 1200, py + 120 * zoom <= 800]).toEqual([true, true, true, true])
  }
})

test('by the keys an arrow is drawn from one box to the next one picked, and Esc leaves it', async () => {
  await opened(page())
  await pick('head')
  fireEvent.keyDown(node('head'), { key: 'c' })
  expect(screen.getByRole('status')).toHaveTextContent('Pick the thing the arrow goes to')
  await pick('body')
  await waitFor(() => expect(held.put).toHaveLength(1))
  expect(held.put[0]).toEqual({ id: expect.stringMatching(/^arrow-/), from: 'head', to: 'body' })
  expect(screen.queryByRole('status')).toBeNull()
  // The same one again is not drawn twice; left with Esc, none is.
  for (const esc of [false, true]) {
    await pick('head')
    fireEvent.keyDown(node('head'), { key: 'c' })
    if (esc) fireEvent.keyDown(node('head'), { key: 'Escape' })
    await pick(esc ? 'menu' : 'body')
  }
  expect(screen.queryByRole('status')).toBeNull()
  expect(held.put).toHaveLength(1)
})

test('Alt and the arrow keys make a box bigger and smaller, kept once they rest', async () => {
  await opened(page())
  await pick('head')
  fireEvent.keyDown(node('head'), { key: 'ArrowRight', altKey: true })
  fireEvent.keyDown(node('head'), { key: 'ArrowRight', altKey: true })
  fireEvent.keyDown(node('head'), { key: 'ArrowUp', altKey: true })
  await waitFor(() => expect(held.put).toHaveLength(1))
  expect(held.put[0]).toEqual({ id: 'head', size: [240, 100] })
  await userEvent.click(pill('Undo'))
  await waitFor(() => expect(held.undone).toHaveLength(0))
  expect(held.things[0].size).toEqual([200, 120])
})

test('with nothing picked, Do this sends all the user drew, with the line they typed', async () => {
  const model = { ...mine('theirs', [900, 0]), by: 'model' } as CanvasThing
  await opened([...page(), model, { id: 'a1', from: 'menu', to: 'body', by: 'user' } as CanvasThing])
  await userEvent.click(pill('Do this'))
  const form = within(screen.getByRole('form', { name: 'Do this' }))
  expect(form.getByText(/3 boxes, 1 arrow/)).toBeInTheDocument()
  expect(form.getByText(/1 box of the Orchestrator’s stays out/)).toBeInTheDocument()
  expect(form.queryByRole('group')).toBeNull()
  await userEvent.type(form.getByRole('textbox'), 'as a page for the shop{Enter}')
  expect(send).toHaveBeenCalledExactlyOnceWith('as a page for the shop', {
    drawing: [
      { id: 'head', at: [0, 0], size: [200, 120] },
      { id: 'menu', at: [0, 200], size: [200, 120] },
      { id: 'body', at: [300, 200], size: [200, 120] },
    ],
    pasted: [],
  })
  await waitFor(() => expect(screen.queryByRole('form')).toBeNull())
})

test('several picked go alone - or all, if the user says so - and into the answer under way', async () => {
  await opened(page(), 'running')
  await pick('menu')
  fireEvent.keyDown(document, { key: 'Control', ctrlKey: true })
  await pick('body', { ctrlKey: true })
  fireEvent.keyUp(document, { key: 'Control' })
  expect(node('menu')).toHaveClass('selected')
  await userEvent.click(pill('Do this'))
  expect(pill('Only what is picked')).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(pill('Send'))
  const ids = () => send.mock.lastCall![1].drawing.map((one: { id: string }) => one.id)
  expect(send.mock.lastCall).toMatchObject(['', { now: true, pasted: [] }])
  expect(ids()).toEqual(['menu', 'body'])
  await waitFor(() => expect(screen.queryByRole('form')).toBeNull())
  await userEvent.click(pill('Do this'))
  await userEvent.click(pill('All I drew'))
  // (The line has the keys again.)
  await userEvent.keyboard('a page{Enter}')
  expect(ids()).toEqual(['head', 'menu', 'body'])
  expect(send.mock.lastCall![0]).toBe('a page')
})

test('one box goes, and what arrives meanwhile neither closes the form nor takes its words', async () => {
  const { conv, now } = await opened([mine('head', [0, 0])], 'running')
  await userEvent.click(pill('Do this'))
  const form = screen.getByRole('form', { name: 'Do this' })
  expect(form).toHaveTextContent('1 box goes to the Orchestrator')
  await userEvent.type(screen.getByRole('textbox'), 'as a')
  // An agent, another answer with a topic of its own, the Canvas changed.
  held.things = [...held.things, { ...mine('theirs', [900, 0]), by: 'model' } as CanvasThing]
  held.seq = 2
  const next = {
    ...conv,
    agents: [...conv.agents, agent('a', 'running', { id: 'coder', parent_agent_id: 'a' })],
    runs: [...conv.runs, run('b', 'running', { topic_id: 't' })],
    messages: [...conv.messages, userMessage('b', 'And this')],
    canvasSeq: 2,
  }
  act(() => now(next))
  await waitFor(() => expect(node('theirs')).not.toBeNull())
  expect(screen.getByRole('form', { name: 'Do this' })).toBe(form)
  await userEvent.keyboard(' page')
  expect(screen.getByRole('textbox')).toHaveValue('as a page')
})

test('put away while it is sent and opened again, it stays open', async () => {
  let sent = () => {}
  send.mockReturnValueOnce(new Promise<void>(resolve => (sent = resolve)))
  await opened(page())
  await userEvent.click(pill('Do this'))
  await userEvent.click(pill('Send'))
  await userEvent.click(pill('Cancel'))
  await userEvent.click(pill('Do this'))
  await act(async () => sent())
  expect(screen.getByRole('form', { name: 'Do this' })).toBeInTheDocument()
})

test('refused, it says why and keeps the line; Esc puts it away', async () => {
  send.mockRejectedValueOnce(new Error('the drawing holds 30,000 characters'))
  await opened(page())
  await userEvent.click(pill('Do this'))
  await userEvent.type(screen.getByRole('textbox'), 'a page{Enter}')
  expect(await screen.findByRole('alert')).toHaveTextContent('30,000 characters')
  expect(screen.getByRole('textbox')).toHaveValue('a page')
  await userEvent.type(screen.getByRole('textbox'), '{Escape}')
  expect(screen.queryByRole('form')).toBeNull()
  expect(node('head')).not.toBeNull()
})

test('nothing of the user’s on the Canvas: no Do this', async () => {
  await opened([{ ...mine('theirs', [0, 0]), by: 'model' } as CanvasThing])
  expect(screen.queryByRole('button', { name: 'Do this' })).toBeNull()
})
