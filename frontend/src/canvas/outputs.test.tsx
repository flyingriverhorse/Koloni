import { act, render, renderHook, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { type Node, type NodeProps, ReactFlowProvider } from '@xyflow/react'
import { StrictMode } from 'react'
import { expect, onTestFinished, test, vi } from 'vitest'
import { api } from '../api/client'
import type { View } from '../api/types'
import { useApp } from '../state/store'
import { agent, convState, conversation, run, userMessage } from '../test-fixtures'
import { AT_MOST, useViews } from '../views/views'
import { deriveGraph } from './deriveGraph'
import { foldGraph } from './foldGraph'
import { layoutGraph } from './layout'
import { isOutput, useOutputs } from './outputs'
import type { SharedData } from './sharedColumn'
import { SharedNode } from './SharedNode'
import { ToggleGroup } from './toggleGroup'

// K-belge-ciktilari: what an agent made is a card joined to its box - its count, its first three, the rest unfolded in
// place - and a row opens the Workspace on that file's preview.

const view = (path: string, kind: View['kind'], over: Partial<View> = {}): View => ({
  id: path,
  path,
  kind,
  agent_id: 'r',
  status: 'applied',
  sha: 'abc',
  note: null,
  too_large: false,
  url: `/api/conversations/c/views/${path}/x`,
  at: '2026-11-03T10:00:00Z',
  ...over,
})

const made = [
  view('deck.html', 'html', { note: 'the pitch' }),
  view('report.pdf', 'pdf'),
  view('logo.svg', 'svg'),
  view('chart.png', 'image'),
  view('flow.drawio', 'drawio'),
]
const state = () =>
  convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed', { name: 'Designer' })],
    messages: [userMessage('r', 'make a deck')],
  })

test('a note, the browser’s own screenshots and what no agent made are no outputs', () => {
  expect(made.every(isOutput)).toBe(true)
  expect(isOutput(view('notes.md', 'md'))).toBe(false)
  expect(isOutput(view('.koloni/browser/shots/a.png', 'image'))).toBe(false)
  expect(isOutput(view('.koloni/images/r-1/a.png', 'image'))).toBe(true)
  expect(isOutput(view('a.png', 'image', { agent_id: null }))).toBe(false)
})

function watchReads() {
  vi.useFakeTimers()
  const get = vi.spyOn(api, 'get').mockResolvedValue(made)
  onTestFinished(() => {
    get.mockRestore()
    vi.useRealTimers()
  })
  return get
}

const advance = (ms: number) =>
  act(async () => {
    await vi.advanceTimersByTimeAsync(ms)
  })

test('rapidly reopening the same canvas waits only the rest of the second, including after a failed read', async () => {
  const get = watchReads().mockRejectedValueOnce(new Error('offline'))
  const conv = convState({ conversation: { ...conversation, id: 'output-retry' } })
  const open = () => renderHook(() => useOutputs(conv), { wrapper: StrictMode })
  const first = open()
  await advance(0)
  expect(get).toHaveBeenCalledTimes(1)
  first.unmount()
  await advance(200)
  const second = open()
  await advance(AT_MOST - 201)
  expect(get).toHaveBeenCalledTimes(1)
  await advance(1)
  expect(get).toHaveBeenCalledTimes(2)
  expect(second.result.current).toEqual(made)
  second.unmount()
  const third = open()
  expect(third.result.current).toEqual([])
  third.unmount()
  await advance(AT_MOST)
  expect(get).toHaveBeenCalledTimes(2)
})

test('a new output, project or conversation reads immediately and cancels any deferred read', async () => {
  const get = watchReads()
  const conv = convState({ conversation: { ...conversation, id: 'output-change' } })
  const open = () => renderHook(useOutputs, { initialProps: conv })
  const first = open()
  await advance(0)
  first.unmount()
  const next = open()
  await advance(10)
  expect(get).toHaveBeenCalledTimes(1)
  const shown = { ...conv, shown: 1 }
  next.rerender(shown)
  await advance(0)
  expect(get).toHaveBeenCalledTimes(2)
  const moved = { ...shown, conversation: { ...conv.conversation, project_id: 'p2' } }
  next.rerender(moved)
  expect(next.result.current).toEqual([])
  await advance(0)
  expect(get).toHaveBeenCalledTimes(3)
  next.rerender({ ...moved, conversation: { ...moved.conversation, id: 'output-next' } })
  await advance(0)
  expect(get).toHaveBeenLastCalledWith('/conversations/output-next/views')
  await advance(AT_MOST)
  expect(get).toHaveBeenCalledTimes(4)
})

test('Canvas and Workspace share even an instant answer on opening and after a file is shown', async () => {
  const get = watchReads().mockResolvedValueOnce([made[0]])
  const conv = convState({ conversation: { ...conversation, id: 'output-together' } })
  const { result, rerender } = renderHook(
    state => ({ workspace: useViews(state, false), outputs: useOutputs(state) }),
    { initialProps: conv, wrapper: StrictMode },
  )
  await advance(0)
  expect(get).toHaveBeenCalledTimes(1)
  expect(result.current.workspace.views).toEqual([made[0]])
  expect(result.current.outputs).toEqual([made[0]])
  expect(result.current.workspace.fresh).toEqual([])
  rerender({ ...conv, shown: 1 })
  await advance(0)
  expect(result.current.outputs).toEqual(made)
  await advance(AT_MOST)
  expect(get).toHaveBeenCalledTimes(2)
  expect(result.current.workspace.fresh).toContain('report.pdf')
  act(() => result.current.workspace.see(['report.pdf']))
  expect(result.current.workspace.fresh).not.toContain('report.pdf')
})

test('in one conversation a late answer cannot replace a newer file list', async () => {
  let finish!: (views: View[]) => void
  const get = watchReads().mockReturnValueOnce(
    new Promise<View[]>(resolve => {
      finish = resolve
    }),
  )
  const conv = convState({ conversation: { ...conversation, id: 'output-race' } })
  const { result, rerender } = renderHook(state => useViews(state, false), { initialProps: conv })
  await advance(0)
  rerender({ ...conv, shown: 1 })
  await advance(AT_MOST)
  expect(get).toHaveBeenCalledTimes(2)
  expect(result.current.views).toEqual(made)
  await act(async () => finish([made[0]]))
  expect(result.current.views).toEqual(made)
})

test('rapidly reopening both screens shares the delay, without holding the previous contents', async () => {
  const get = watchReads().mockResolvedValueOnce([made[0]])
  const conv = convState({ conversation: { ...conversation, id: 'output-remount' } })
  const open = () => renderHook(() => ({ workspace: useViews(conv, false), outputs: useOutputs(conv) }))
  const first = open()
  await advance(0)
  first.unmount()
  const next = open()
  await advance(AT_MOST - 1)
  expect(get).toHaveBeenCalledTimes(1)
  expect(next.result.current.workspace.views).toEqual([])
  expect(next.result.current.outputs).toEqual([])
  await advance(1)
  expect(get).toHaveBeenCalledTimes(2)
  expect(next.result.current.outputs).toEqual(made)
})

test('a late reply for an earlier change is dropped even if the latest read failed', async () => {
  let finish!: (views: View[]) => void
  const get = watchReads()
    .mockResolvedValueOnce([made[0]])
    .mockReturnValueOnce(
      new Promise<View[]>(resolve => {
        finish = resolve
      }),
    )
    .mockRejectedValueOnce(new Error('offline'))
  const conv = convState({ conversation: { ...conversation, id: 'output-error' } })
  const { result, rerender } = renderHook(
    state => ({ outputs: useOutputs(state), workspace: useViews(state, false) }),
    { initialProps: conv },
  )
  await advance(0)
  rerender({ ...conv, shown: 1 })
  await advance(0)
  rerender({ ...conv, shown: 2 })
  await advance(0)
  await act(async () => finish(made))
  await advance(AT_MOST)
  expect(get).toHaveBeenCalledTimes(3)
  expect(result.current.workspace.views).toEqual([made[0]])
  expect(result.current.outputs).toEqual([made[0]])
})

test('only an open Workspace polls, sharing new outputs without redrawing an unchanged canvas', async () => {
  const get = watchReads().mockResolvedValueOnce([made[0]])
  const conv = convState({ conversation: { ...conversation, id: 'output-poll' } })
  const { result, rerender } = renderHook(open => ({ workspace: useViews(conv, open), outputs: useOutputs(conv) }), {
    initialProps: false,
  })
  await advance(3000)
  expect(get).toHaveBeenCalledTimes(1)
  rerender(true)
  await advance(2000)
  const updated = result.current.outputs
  expect(updated).toEqual(made)
  expect(result.current.workspace.fresh).toContain('report.pdf')
  await advance(2000)
  expect(result.current.outputs).toBe(updated)
  rerender(false)
  await advance(3000)
  expect(get).toHaveBeenCalledTimes(3)
})

test('files added during a slow first read still appear as new when replies arrive in order', async () => {
  const answers: ((views: View[]) => void)[] = []
  watchReads().mockImplementation(() => new Promise<View[]>(resolve => answers.push(resolve)))
  const conv = convState({ conversation: { ...conversation, id: 'output-in-order' } })
  const { result, rerender } = renderHook(
    state => ({ workspace: useViews(state, false), outputs: useOutputs(state) }),
    { initialProps: conv },
  )
  await advance(0)
  rerender({ ...conv, shown: 1 })
  await advance(0)
  expect(answers).toHaveLength(2)
  await act(async () => answers[0]([made[0]]))
  expect(result.current.outputs).toEqual([made[0]])
  await act(async () => answers[1]([made[0], made[1]]))
  expect(result.current.workspace.fresh).toEqual(['report.pdf'])
})

test('slow polls can advance both lists but a late reply cannot roll either back', async () => {
  const answers: ((views: View[]) => void)[] = []
  watchReads().mockImplementation(() => new Promise<View[]>(resolve => answers.push(resolve)))
  const conv = convState({ conversation: { ...conversation, id: 'output-slow' } })
  const { result } = renderHook(() => ({ workspace: useViews(conv, true), outputs: useOutputs(conv) }))
  await advance(4000)
  expect(answers).toHaveLength(3)
  await act(async () => answers[0]([made[0]]))
  expect(result.current.outputs).toEqual([made[0]])
  await act(async () => answers[2](made))
  await act(async () => answers[1]([made[1]]))
  expect(result.current.outputs).toEqual(made)
  expect(result.current.workspace.views).toEqual(made)
})

test('one card an agent, joined to its box, folded to three and unfolded in place', () => {
  const g = deriveGraph(state(), made)
  const card = g.nodes.find(n => n.id === 'output:r:r')!
  const data = card.data as SharedData
  expect([data.who, data.count]).toEqual(['Designer', '5 outputs'])
  expect(data.rows.map(r => r.text)).toEqual(['deck.html', 'report.pdf', 'logo.svg', '+2 more outputs'])
  expect(data.rows[0]).toMatchObject({
    kind: 'output',
    what: 'html',
    path: 'deck.html',
    title: 'deck.html · the pitch',
  })
  expect(g.edges.find(e => e.target === card.id)).toMatchObject({
    source: 'agent:r',
    shared: { colour: 'var(--accent)' },
  })
  // Laid out as the shared cards are: right of the turn, its line from the box.
  const shut = foldGraph(g, {})
  const placed = layoutGraph(shut.nodes, shut.edges, 'right')
  expect(placed.positions[card.id]).toBeDefined()
  expect(placed.sizes[card.id].height).toBeGreaterThan(0)
  const open = foldGraph(g, { [card.id]: true })
  expect((open.nodes.find(n => n.id === card.id)!.data as SharedData).rows.map(r => r.text)).toEqual([
    'deck.html',
    'report.pdf',
    'logo.svg',
    'chart.png',
    'flow.drawio',
    'Fewer',
  ])
  // Another agent's, or none made: no card.
  expect(
    deriveGraph(state(), [view('a.png', 'image', { agent_id: 'other' })]).nodes.some(n => n.kind === 'shared'),
  ).toBe(false)
})

test('a row opens the Workspace on its preview; “+N more” unfolds the card', async () => {
  const toggle = vi.fn()
  const g = deriveGraph(state(), made)
  render(
    <ReactFlowProvider>
      <ToggleGroup.Provider value={toggle}>
        <SharedNode
          {...({
            id: 'output:r:r',
            data: g.nodes.find(n => n.id === 'output:r:r')!.data,
            selected: false,
          } as unknown as NodeProps<Node<SharedData & Record<string, unknown>>>)}
        />
      </ToggleGroup.Provider>
    </ReactFlowProvider>,
  )
  expect(screen.getByRole('region', { name: 'Designer · 5 outputs: what it made' })).toBeInTheDocument()
  // (The count apart from the name: where there is no room the name alone is cut, canvas.css.)
  expect(screen.getByText('· 5 outputs')).toHaveClass('shared-count')
  await userEvent.click(screen.getByRole('button', { name: 'Preview report.pdf in the Workspace' }))
  expect(useApp.getState().filesAt.key).toBe('preview-of:report.pdf')
  await userEvent.click(screen.getByRole('button', { name: '+2 more outputs' }))
  expect(toggle).toHaveBeenCalledWith('output:r:r')
})
