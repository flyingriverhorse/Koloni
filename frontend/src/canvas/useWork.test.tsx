import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { useState } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { CanvasThing } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { agent, convState, run, userMessage } from '../test-fixtures'
import { CanvasView } from './CanvasView'
import { canvasServer } from './drawn.fixtures'
import { NODE_W } from './layout'
import { planWork, row, shows, worker } from './planMap.fixtures'

beforeEach(() => {
  localStorage.clear()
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

const node = (id: string) => document.querySelector<HTMLElement>(`.react-flow__node[data-id="${id}"]`)
const at = (id: string) =>
  node(id)!
    .style.transform.match(/-?[\d.]+/g)!
    .map(Number)
/** Whether a box stands on a drawn group. */
const isIn = (id: string, group: string) => {
  const [[x, y], [left, top]] = [at(id), at(`drawn:${group}`)]
  const { width, height } = node(`drawn:${group}`)!.style
  return x >= left && x < left + parseFloat(width) && y >= top && y < top + parseFloat(height)
}
function Page({ state }: { state: ConvState }) {
  const [selected, select] = useState<string | null>(null)
  return <CanvasView state={state} selectedId={selected} onSelect={select} />
}
const group = (id: string, more: Partial<CanvasThing>): CanvasThing => ({ id, title: id, by: 'model', ...more })

const steps = (second: 'inProgress' | 'completed', ended?: number) =>
  planWork(
    [shows([row(1, 'completed'), row(2, second, { after: [1] }), row(3, 'pending', { after: [2] })])],
    [worker('Coder', 2, 1, ended)],
    { canvasSeq: 1 },
  )

test('a step that ends moves to its group by itself, and a folded group still shows what is at work', async () => {
  const server = canvasServer([
    group('Now', { holds: 'working', fold: true }),
    group('Over', { holds: 'done' }),
    { id: 'step:w:2', mark: true },
  ])
  const { rerender } = render(<Page state={steps('inProgress')} />)
  await waitFor(() => expect(node('drawn:Over')).not.toBeNull())
  expect([isIn('step:w:1', 'Over'), isIn('step:w:2', 'Now'), isIn('step:w:3', 'Over')]).toEqual([true, true, false])
  expect(node('step:w:2')).toHaveClass('work-marked')

  rerender(<Page state={steps('completed', 5)} />)
  await waitFor(() => expect(isIn('step:w:2', 'Over')).toBe(true))
  expect(at('step:w:2')[0]).toBe(at('step:w:1')[0]) // (a column)
  expect(server.put).toEqual([])
  // Folded, the group says how many it holds.
  fireEvent.click(node('drawn:Over')!)
  fireEvent.click(screen.getByRole('button', { name: 'Fold' }))
  await waitFor(() => expect(node('step:w:1')).toBeNull())
  expect(node('drawn:Over')).toHaveTextContent('Over · 2 folded')
})

test('arranged by how it stands, every step is in the column of its state, and when it is done is left on the map', async () => {
  const todo = [
    group('Todo', { holds: 'waiting' }),
    group('Now', { holds: 'working' }),
    group('Over', { holds: 'done' }),
  ]
  canvasServer(todo)
  const state = planWork(
    [
      shows(
        [row(1, 'completed'), row(2, 'inProgress', { after: [1] }), row(3, 'pending', { after: [2] })],
        [{ point: 'It runs', met: false }],
      ),
    ],
    [worker('Coder', 2, 1)],
    { canvasSeq: 1 },
  )
  render(<Page state={state} />)
  await waitFor(() => expect(node('drawn:Todo')).not.toBeNull())
  const where = (n: number) => todo.map(({ id }) => id).filter(id => isIn(`step:w:${n}`, id))
  expect([1, 2, 3].map(where)).toEqual([['Over'], ['Now'], ['Todo']])
  // Under the Orchestrator, over the groups.
  expect(at('goal:w')[1]).toBeGreaterThan(at('agent:w')[1])
  expect(at('goal:w')[1]).toBeLessThan(at('drawn:Todo')[1])
  // The three side by side.
  expect(new Set(todo.map(({ id }) => at(`drawn:${id}`)[1])).size).toBe(1)
})

const two = convState({
  runs: [run('r', 'completed')],
  messages: [userMessage('r', 'go')],
  agents: [
    agent('r', 'completed'),
    ...['a', 'b'].map(id => agent('r', 'completed', { id, parent_agent_id: 'r', depth: 1 })),
  ],
})
const pills = (name: string) => screen.queryAllByRole('button', { name })

test('a box of the work picked lets go of the thing drawn that was, and the other way round', async () => {
  canvasServer([group('ship', {})])
  render(<Page state={{ ...two, canvasSeq: 1 }} />)
  await waitFor(() => expect(node('drawn:ship')).not.toBeNull())
  fireEvent.click(node('drawn:ship')!)
  await waitFor(() => expect(pills('Delete')).toHaveLength(1))
  // Its buttons lie over the canvas, though the group lies under the work.
  expect(Number(pills('Delete')[0].closest<HTMLElement>('.drawn-tools')!.style.zIndex)).toBeGreaterThan(0)
  fireEvent.click(node('agent:b')!)
  await waitFor(() => expect(pills('Mark')).toHaveLength(1))
  expect(pills('Delete')).toHaveLength(0)
  fireEvent.click(node('drawn:ship')!)
  await waitFor(() => expect(pills('Delete')).toHaveLength(1))
  expect(pills('Mark')).toHaveLength(0)
})

const press = (id: string, times: number, key = 'ArrowRight') => {
  for (let i = 0; i < times; i++) fireEvent.keyDown(node(id)!, { key, shiftKey: true })
}

test('a box moved by hand is there after a reload, and Undo puts it back', async () => {
  const server = canvasServer()
  const first = render(<Page state={two} />)
  await waitFor(() => expect(node('agent:b')).not.toBeNull())
  const [stood, lead] = [at('agent:b'), at('agent:r')]
  fireEvent.click(node('agent:b')!)
  press('agent:b', 4)
  const put = at('agent:b')
  expect(put[0]).toBe(stood[0] + 80)
  await waitFor(() => expect(server.put).toHaveLength(1))
  expect(server.put[0]).toEqual({ id: 'agent:b', in: null, at: [put[0] - lead[0], put[1] - lead[1]] })
  await screen.findByRole('button', { name: 'Undo' })
  expect(at('agent:b')).toEqual(put)

  first.unmount()
  render(<Page state={{ ...two, canvasSeq: server.seq }} />)
  await waitFor(() => expect(at('agent:b')).toEqual(put))
  fireEvent.click(screen.getByRole('button', { name: 'Undo' }))
  await waitFor(() => expect(at('agent:b')).toEqual(stood))
})

test('dropped on a group a box is in it, and put back it stands on the map again', async () => {
  const server = canvasServer([group('ship', { at: [0, 0], size: [600, 600] })])
  render(<Page state={{ ...two, canvasSeq: 1 }} />)
  await waitFor(() => expect(node('drawn:ship')).not.toBeNull())
  const stood = at('agent:b')
  fireEvent.click(node('agent:b')!)
  press('agent:b', 20)
  const put = at('agent:b')
  await waitFor(() => expect(server.put[0]).toMatchObject({ id: 'agent:b', in: 'ship' }))
  await screen.findByRole('button', { name: 'Put back' })
  expect(at('agent:b')).toEqual(put)
  fireEvent.click(screen.getByRole('button', { name: 'Put back' }))
  await waitFor(() => expect(at('agent:b')).toEqual(stood))
  expect(node('agent:b')).toHaveFocus()
  fireEvent.click(screen.getByRole('button', { name: 'Mark' }))
  await waitFor(() => expect(node('agent:b')).toHaveClass('work-marked'))
})

test('groups make way for a box put on them, with what is in them, and stand where they were once it is put back', async () => {
  const columns = ['Todo', 'Now', 'Over']
  const groups = (['waiting', 'working', 'done'] as const).map((holds, i) =>
    group(columns[i], { holds, at: [i * 334, 0] }),
  )
  const server = canvasServer(groups)
  const state = planWork([
    shows([row(1, 'completed'), row(2, 'completed'), row(3, 'pending')], [{ point: 'It runs', met: false }]),
  ])
  const page = (canvasSeq: number) => <Page state={{ ...state, canvasSeq }} />
  const { rerender } = render(page(1))
  await waitFor(() => expect(node('drawn:Todo')).not.toBeNull())
  const stood = () => columns.map(id => at(`drawn:${id}`))
  const isEachIn = () => [isIn('step:w:3', 'Todo'), isIn('step:w:1', 'Over'), isIn('step:w:2', 'Over')]
  const [before, lead] = [stood(), at('agent:w')]
  expect(isEachIn()).toEqual([true, true, true])

  // On the first of them, and what it holds.
  const put: [number, number] = [before[0][0] - lead[0], before[0][1] + 40 - lead[1]]
  Object.assign(server, { seq: 2, things: [...groups, { id: 'goal:w', at: put, placed_by: 'user' }] })
  rerender(page(2))
  await waitFor(() => expect(at('goal:w')).toEqual([before[0][0], before[0][1] + 40]))
  // In the order they stood in, clear of it and of each other, each step still in its own.
  const [todo, now, over] = stood()
  expect(todo[0]).toBeGreaterThanOrEqual(at('goal:w')[0] + NODE_W)
  expect([now[0] - todo[0] >= 302, over[0] - now[0] >= 302]).toEqual([true, true])
  expect(isEachIn()).toEqual([true, true, true])

  Object.assign(server, { seq: 3, things: groups })
  rerender(page(3))
  await waitFor(() => expect(stood()).toEqual(before))
})
