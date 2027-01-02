import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { CanvasThing } from '../api/types'
import { applyEvent } from '../state/applyEvent'
import { agent, convState, run, userMessage } from '../test-fixtures'
import { CanvasView } from './CanvasView'

// What the server holds (app/canvas.py, tested there): here only as much as the page sees of it.
let things: CanvasThing[] = []
let seq = 0
let refuse = false
let asked: { method: string; path: string; body?: Record<string, unknown> }[] = []

const standing = () => ({ seq, things, undo: seq > 0, redo: false })
const answer = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

beforeEach(() => {
  localStorage.clear()
  things = [
    { id: 'offers', text: '| Carrier | Price |\n|---|---|\n| Ak | 62 |', by: 'model' },
    { id: 'pick', text: 'Ak is cheapest', by: 'model' },
    { id: 'a1', from: 'offers', to: 'pick', by: 'model' },
  ] as CanvasThing[]
  seq = 1
  refuse = false
  asked = []
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
  vi.stubGlobal('fetch', async (path: string, init: RequestInit = {}) => {
    const method = init.method ?? 'GET'
    const body = init.body ? JSON.parse(init.body as string) : undefined
    asked.push({ method, path, body })
    if (method === 'GET') return answer(standing())
    if (refuse) return answer({ detail: 'the Canvas holds 200 things at most' }, 422)
    for (const id of body?.remove ?? []) things = things.filter(one => one.id !== id)
    for (const one of body?.put ?? []) {
      const was = things.find(other => other.id === one.id)
      things = was
        ? things.map(other => (other === was ? { ...was, ...one } : other))
        : [...things, { ...one, by: 'user' }]
    }
    seq += 1
    return answer(standing())
  })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const state = convState({
  runs: [run('a', 'completed')],
  messages: [userMessage('a', 'Compare the offers')],
  agents: [agent('a', 'completed')],
  canvasSeq: 1,
})
const page = (conv = state) => <CanvasView state={conv} selectedId={null} onSelect={() => {}} />
const node = (id: string) => document.querySelector<HTMLElement>(`.react-flow__node[data-id="${id}"]`)
// (The Canvas's own requests: another part of the page may ask for something too.)
const sent = (method: string) => asked.filter(one => one.method === method && one.path.includes('/canvas'))
const opened = async () => {
  const shown = render(page())
  await waitFor(() => expect(node('drawn:offers')).not.toBeNull())
  return shown
}

test('a chat with nothing drawn asks for nothing and shows no switch', async () => {
  render(page({ ...state, canvasSeq: 0 }))
  await waitFor(() => expect(node('agent:a')).not.toBeNull())
  expect(sent('GET')).toEqual([])
  expect(screen.queryByRole('group', { name: 'Show on the Canvas' })).toBeNull()
  expect(document.querySelector('[data-id^="drawn:"]')).toBeNull()
})

test('what is drawn stands beside the work, and the switch shows one or both', async () => {
  await opened()
  expect(within(node('drawn:offers')!).getByRole('table', { hidden: true })).toHaveTextContent('Carrier')
  const show = (name: string) => userEvent.click(screen.getByRole('button', { name }))
  await show('Drawings')
  expect(node('agent:a')).toBeNull()
  expect(node('drawn:pick')).not.toBeNull()
  await show('Agents at work')
  expect(node('agent:a')).not.toBeNull()
  expect(node('drawn:pick')).toBeNull()
  await show('Everything')
  expect(node('agent:a')).not.toBeNull()
  expect(node('drawn:pick')).not.toBeNull()
})

test('a change the chat hears of is read', async () => {
  const shown = await opened()
  things = [...things, { id: 'new', text: 'A new one', by: 'model' } as CanvasThing]
  seq = 2
  shown.rerender(page(applyEvent(state, 9, 'canvas.changed', { seq: 2 })))
  expect(await screen.findByText('A new one')).toBeInTheDocument()
  expect(sent('GET')).toHaveLength(2)
})

test('the user adds a note: kept once it has words, never an empty one', async () => {
  await opened()
  const add = () => userEvent.click(screen.getByRole('button', { name: 'Add a note' }))
  await add()
  fireEvent.keyDown(screen.getByRole('textbox', { name: 'Note' }), { key: 'Escape' })
  expect(screen.queryByRole('textbox')).toBeNull()
  // (The next one, before the frame that gives the focus back after Esc: it keeps it.)
  fireEvent.click(screen.getByRole('button', { name: 'Add a note' }))
  await new Promise(resolve => requestAnimationFrame(resolve))
  expect(screen.getByRole('textbox', { name: 'Note' })).toHaveFocus()
  fireEvent.blur(screen.getByRole('textbox', { name: 'Note' }))
  expect(sent('PATCH')).toEqual([])
  await add()
  await userEvent.type(screen.getByRole('textbox', { name: 'Note' }), 'Ask for insurance{Control>}{Enter}{/Control}')
  expect(await screen.findByText('Ask for insurance')).toBeInTheDocument()
  expect(sent('PATCH').map(one => one.body)).toEqual([
    { put: [{ id: expect.stringMatching(/^note-/), text: 'Ask for insurance' }] },
  ])
})

test('words being written are not taken by a change that comes meanwhile, and a refused save keeps them', async () => {
  const shown = await opened()
  const pick = node('drawn:pick')!
  fireEvent.doubleClick(pick.querySelector('.drawn-text')!)
  const box = () => screen.getByRole('textbox', { name: 'Note' })
  await userEvent.type(box(), ', by far')
  // The Orchestrator takes it off meanwhile.
  things = things.filter(one => one.id === 'offers')
  seq = 2
  shown.rerender(page(applyEvent(state, 9, 'canvas.changed', { seq: 2 })))
  await waitFor(() => expect(sent('GET')).toHaveLength(2))
  await waitFor(() => expect(document.querySelectorAll('[data-id^="drawn:"]')).toHaveLength(2))
  expect(box()).toHaveValue('Ak is cheapest, by far')
  refuse = true
  fireEvent.blur(box())
  expect(await screen.findByRole('alert')).toHaveTextContent('200 things at most')
  expect(await screen.findByRole('textbox', { name: 'Note' })).toHaveValue('Ak is cheapest, by far')
  refuse = false
  fireEvent.blur(box())
  await waitFor(() => expect(things.map(one => one.text)).toContain('Ak is cheapest, by far'))
  expect(screen.queryByRole('alert')).toBeNull()
})

test('by the keys: picked, moved a little at a time, its words opened, taken off', async () => {
  await opened()
  const pick = node('drawn:pick')!
  act(() => pick.focus())
  fireEvent.keyDown(pick, { key: 'Enter' })
  await waitFor(() => expect(pick).toHaveClass('selected'))
  fireEvent.keyDown(pick, { key: 'ArrowRight' })
  fireEvent.keyDown(pick, { key: 'ArrowRight' })
  await waitFor(() => expect(sent('PATCH')).toHaveLength(1))
  // (One change for both, and the one that was not moved is kept where it stood.)
  const { put, laid } = sent('PATCH')[0].body as { put: CanvasThing[]; laid: Record<string, number[]> }
  expect(put).toEqual([{ id: 'pick', at: [expect.any(Number), 0] }])
  expect(Object.keys(laid)).toEqual(['offers'])
  fireEvent.keyDown(pick, { key: 'Enter' })
  const box = screen.getByRole('textbox', { name: 'Note' })
  // (In the words, Backspace is a letter's.)
  fireEvent.keyDown(box, { key: 'Backspace' })
  fireEvent.keyDown(box, { key: 'Escape' })
  expect(sent('PATCH')).toHaveLength(1)
  await waitFor(() => expect(pick).toHaveFocus())
  fireEvent.keyDown(pick, { key: 'Delete' })
  await waitFor(() => expect(node('drawn:pick')).toBeNull())
  expect(sent('PATCH')[1].body).toMatchObject({ remove: ['pick'] })
  expect(screen.getByRole('button', { name: 'Add a note' })).toHaveFocus()
})

test('moved and moved back, nothing is saved', async () => {
  await opened()
  const pick = node('drawn:pick')!
  fireEvent.keyDown(pick, { key: 'Enter' })
  await waitFor(() => expect(pick).toHaveClass('selected'))
  fireEvent.keyDown(pick, { key: 'ArrowRight' })
  fireEvent.keyDown(pick, { key: 'ArrowLeft' })
  await new Promise(done => setTimeout(done, 400))
  expect(sent('PATCH')).toEqual([])
})

test('words that come back refused stay in their own editor while another note is written', async () => {
  await opened()
  const write = async (id: string) => {
    fireEvent.doubleClick(node(id)!.querySelector('.drawn-text')!)
    await waitFor(() => expect(node(id)!.querySelector('textarea')).not.toBeNull())
    return node(id)!.querySelector('textarea')!
  }
  const first = await write('drawn:pick')
  // (Another window in front ends nothing.)
  const away = vi.spyOn(document, 'hasFocus').mockReturnValue(false)
  fireEvent.blur(first)
  expect(node('drawn:pick')!.querySelector('textarea')).toBe(first)
  away.mockRestore()
  refuse = true
  fireEvent.change(first, { target: { value: 'Mine' } })
  fireEvent.blur(first)
  const second = await write('drawn:offers')
  await waitFor(() => expect(node('drawn:pick')!.querySelector('textarea')).toHaveValue('Mine'))
  expect(second).toHaveFocus()
})

test('Undo asks for the change before', async () => {
  await opened()
  expect(screen.getByRole('button', { name: 'Redo' })).toBeDisabled()
  await userEvent.click(screen.getByRole('button', { name: 'Undo' }))
  expect(sent('POST').map(one => one.path)).toEqual([`/api/conversations/${state.conversation.id}/canvas/undo`])
})
