import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { CanvasThing } from '../api/types'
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
  render(<CanvasView state={conv} selectedId={null} onSelect={() => {}} />)
  await waitFor(() => expect(node(things[0].id)).not.toBeNull())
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
  await userEvent.click(pill('Send'))
  expect(ids()).toEqual(['head', 'menu', 'body'])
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
