import { act, cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ReactFlowProvider, useStoreApi } from '@xyflow/react'
import { type ComponentProps, type ProviderProps, StrictMode, createElement, useEffect, useState } from 'react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { Attachment, Message } from '../api/types'
import type { ConvState } from '../state/applyEvent'
import { agent, command, convState, fileChange, note, run, toolCall, userMessage } from '../test-fixtures'
import { CanvasView } from './CanvasView'
import { canvasServer } from './drawn.fixtures'
import { chainOf, topicOf } from './thread.fixtures'
import { type Actions, NodeActions } from './toggleGroup'

// What the canvas hands its nodes each time it is drawn: its provider is watched.
const handed: Actions[] = []
const provide = NodeActions.Provider
Object.assign(NodeActions, {
  Provider: ({ value, children }: ProviderProps<Actions>) => {
    handed.push(value)
    return createElement(provide, { value }, children)
  },
})

beforeEach(() => {
  localStorage.clear()
  // React Flow watches its pane and its nodes; jsdom has nothing to watch with.
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
})
// (Unmounted first: React Flow's late effects still reach for the stubbed ResizeObserver.)
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

const drawnTo = (direction: 'right' | 'down') => localStorage.setItem('koloni-canvas-direction', direction)

const nightly = { unattended: true, trigger_id: 'tr', trigger_name: 'Nightly look' }
const byTrigger = (runId: string, content: string): Message => ({
  ...userMessage(runId, content),
  id: `t-${runId}`,
  role: 'trigger',
})

/**
 * A turn that is over - a lead with a command, and a Reviewer with a tool call and a change -,
 * one a trigger started, and one of the user's at work with a tool call and a command.
 */
const state = convState({
  runs: [run('a', 'completed'), run('n', 'completed', nightly), run('b')],
  messages: [userMessage('a', 'Fix the greeting'), byTrigger('n', 'Look the project over'), userMessage('b', 'go on')],
  agents: [
    agent('a', 'completed'),
    agent('a', 'completed', { id: 'kid', parent_agent_id: 'a', role_name: 'Reviewer', depth: 1 }),
    agent('n', 'completed'),
    agent('b'),
  ],
  toolCalls: [
    toolCall('4', 'a', 'read_file', 'succeeded', '{"path":"hello.py"}', { agent_id: 'kid' }),
    toolCall('5', 'b', 'read_file', 'succeeded', '{"path":"hello.py"}'),
  ],
  commands: [command('k1', 'a'), command('k2', 'b', { output: 'collected 2 items\n2 passed\n' })],
  fileChanges: [fileChange('f2', 'a', { agent_id: 'kid' })],
})

const node = (id: string) => document.querySelector<HTMLElement>(`.react-flow__node[data-id="${id}"]`)
const drawn = () => Array.from(document.querySelectorAll('.react-flow__node')).map(n => n.getAttribute('data-id'))

/** The canvas with a place for its turns' button, as the top bar gives it. */
function Slotted(props: ComponentProps<typeof CanvasView>) {
  const [slot, setSlot] = useState<HTMLElement | null>(null)
  return (
    <>
      <span ref={setSlot} />
      <CanvasView {...props} turnsIn={slot} />
    </>
  )
}

/** The canvas as the app holds it: the turn picked lives outside it. */
function Held({
  conv = state,
  selectedId = null,
  first = null,
}: {
  conv?: ConvState
  selectedId?: string | null
  first?: string | null
}) {
  const [turnId, setTurnId] = useState<string | null>(first)
  return (
    <>
      <output data-testid="picked">{turnId ?? 'none'}</output>
      <Slotted state={conv} selectedId={selectedId} onSelect={() => {}} turnId={turnId} onTurn={setTurnId} />
    </>
  )
}
/** Recent, opened from its button in the top bar where it is not open. */
const list = () => {
  if (!screen.queryByRole('complementary', { name: 'Recent' }))
    fireEvent.click(screen.getByRole('button', { name: /^Recent/ }))
  return screen.getByRole('complementary', { name: 'Recent' })
}
/** A message's row in Recent. */
const row = (name: RegExp) => {
  const found = Array.from(list().querySelectorAll<HTMLElement>('.turn-row')).find(button =>
    name.test(button.textContent ?? ''),
  )
  if (!found) throw new Error(`no row for ${name}`)
  return found
}
test('the canvas draws the message at work, and no node of any other; Recent lists every message, the trigger’s too, with its work', async () => {
  render(<Held />)
  await waitFor(() => expect(node('agent:b')).not.toBeNull())
  expect(drawn()).toEqual(['request:b', 'agent:b'])
  expect(list().querySelectorAll('.turn-row')).toHaveLength(3)
  expect(row(/Fix the greeting/)).toHaveTextContent('1 agent · 1 file')
  expect(row(/go on/)).toHaveAttribute('aria-current', 'true')
  // (the canvas has no list of its own: it is all the stage's - slice 107)
  expect(screen.queryByRole('navigation')).toBeNull()
})

test('a click on a row draws that turn alone; the trigger’s turn like any other', async () => {
  render(<Held />)
  await userEvent.click(row(/Fix the greeting/))
  await waitFor(() => expect(node('agent:a')).not.toBeNull())
  expect(drawn()).toEqual(['request:a', 'agent:a', 'agent:kid'])
  expect(row(/Fix the greeting/)).toHaveAttribute('aria-current', 'true')
  expect(row(/go on/)).not.toHaveAttribute('aria-current')
  await userEvent.click(row(/Nightly look/))
  await waitFor(() => expect(node('agent:n')).not.toBeNull())
  expect(drawn()).toEqual(['request:n', 'agent:n'])
  expect(node('request:n')).toHaveTextContent('Nightly look · nobody watching')
  expect(screen.getByTestId('picked')).toHaveTextContent('n')
})

test('a turn a trigger starts does not take the canvas: it is added to the list and the turn drawn stays', async () => {
  const { rerender } = render(<Held first="a" />)
  await waitFor(() => expect(node('agent:a')).not.toBeNull())
  const later = {
    ...state,
    runs: [...state.runs, run('m', 'running', nightly)],
    agents: [...state.agents, agent('m')],
    messages: [...state.messages, byTrigger('m', 'Look again')],
  }
  rerender(<Held first="a" conv={later} />)
  expect(list().querySelectorAll('.turn-row')).toHaveLength(4)
  expect(node('agent:a')).not.toBeNull()
  expect(node('agent:m')).toBeNull()
  expect(screen.getByTestId('picked')).toHaveTextContent('a')
  // nor when nothing was picked: the newest turn of the user's is still the one drawn
  render(<Slotted state={later} selectedId={null} onSelect={() => {}} />)
  expect(document.querySelectorAll('.react-flow__node[data-id="agent:m"]')).toHaveLength(0)
})

test('selecting a node of another turn - from the chat, the inspector, an agent’s window - goes to its turn and shows it selected; a file, a command or a call as its agent', async () => {
  const { rerender } = render(<Held />)
  await waitFor(() => expect(node('agent:b')).not.toBeNull())
  expect(node('agent:kid')).toBeNull()

  // the canvas is only told its id: the Reviewer's change is the Reviewer's (the user's, 5 Nov: no node of its own)
  rerender(<Held selectedId="file:f2" />)
  await waitFor(() => expect(node('agent:kid')).not.toBeNull())
  expect(screen.getByTestId('picked')).toHaveTextContent('a')
  expect(node('agent:kid')!.querySelector('.node-selected')).not.toBeNull()
  expect(node('agent:b')).toBeNull()

  // the user goes back to the latest turn while it is still selected: the canvas stays there
  await userEvent.click(row(/go on/))
  await waitFor(() => expect(node('agent:b')).not.toBeNull())
  rerender(<Held selectedId="file:f2" />)
  expect(node('agent:kid')).toBeNull()

  // a command, and one call, likewise
  rerender(<Held selectedId="command:k2" />)
  await waitFor(() => expect(node('agent:b')!.querySelector('.node-selected')).not.toBeNull())
  rerender(<Held selectedId="call:4" />)
  await waitFor(() => expect(node('agent:kid')).not.toBeNull())
  expect(node('agent:kid')!.querySelector('.node-selected')).not.toBeNull()
})

test('an event hands the nodes the same actions as before', async () => {
  const onOpenNode = vi.fn()
  const lead = agent('b', 'waiting', { id: 'lead' })
  const coder = agent('b', 'running', {
    id: 'kid',
    parent_agent_id: 'lead',
    role_name: 'Coder',
    depth: 1,
    provider_name: 'Codex',
    provider_mode: 'native',
  })
  const conv = (agents: (typeof lead)[]) =>
    convState({ runs: [run('b')], messages: [userMessage('b', 'go on')], agents })
  const canvas = (state: ConvState) => (
    <CanvasView state={state} selectedId={null} onSelect={() => {}} onOpenNode={onOpenNode} />
  )
  const { rerender } = render(canvas(conv([lead])))
  await waitFor(() => expect(node('agent:lead')).not.toBeNull())
  const before = handed.at(-1)
  rerender(canvas(conv([lead, coder])))
  await waitFor(() => expect(node('agent:kid')).not.toBeNull())
  // every node reads the actions: a new object would draw each of them again on every event
  expect(handed.at(-1)).toBe(before)
  // (no Raw on a node: it is in the side panel's agent window - the user's, 5 Nov)
  expect(document.querySelector('.react-flow__node button[aria-label^="Raw"]')).toBeNull()
})

// --- topics (slice 18b) ------------------------------------------------------------------------

test('the canvas draws the turn picked of a topic, and nothing of its other turns', async () => {
  render(<Held conv={topicOf(3)} first="t3" />)
  await waitFor(() => expect(node('agent:t3')).not.toBeNull())
  expect(node('agent:t3')).not.toHaveTextContent('continues from')
  // Recent has every message of the chat, whatever its topic
  expect(list().querySelectorAll('.turn-row')).toHaveLength(4)
})

test('slice 107: with nothing picked, the last message with work is in front; a plain one after it is drawn when picked', async () => {
  render(<Held conv={topicOf(3)} />)
  await waitFor(() => expect(node('agent:t3')).not.toBeNull())
  expect(drawn()).toEqual(['request:t3', 'agent:t3', 'agent:coder-t3'])
  expect(row(/message 3/)).toHaveAttribute('aria-current', 'true')
  await userEvent.click(row(/Write the docs/))
  await waitFor(() => expect(node('agent:other')).not.toBeNull())
  expect(drawn()).toEqual(['request:other', 'agent:other'])
  await userEvent.click(row(/message 2/))
  await waitFor(() => expect(node('agent:t2')).not.toBeNull())
  expect(drawn()).toEqual(['request:t2', 'agent:t2', 'agent:coder-t2'])
  expect(screen.getByTestId('picked')).toHaveTextContent('t2')
})

test('a message at work is in front, even with no work yet', async () => {
  const conv = topicOf(2)
  render(
    <Held
      conv={{
        ...conv,
        runs: [...conv.runs, run('now', 'running', { topic_id: 'tb' })],
        messages: [...conv.messages, userMessage('now', 'thanks')],
        agents: [...conv.agents, agent('now')],
      }}
    />,
  )
  await waitFor(() => expect(node('agent:now')).not.toBeNull())
  expect(drawn()).toEqual(['request:now', 'agent:now'])
})

test('a topic is renamed from Recent', async () => {
  const onRenameTopic = vi.fn().mockResolvedValue(undefined)
  render(<Slotted state={topicOf(1)} selectedId={null} onSelect={() => {}} turnId="t1" onRenameTopic={onRenameTopic} />)
  await userEvent.click(within(list()).getByRole('button', { name: 'Rename Fix the greeting' }))
  await userEvent.type(screen.getByRole('textbox', { name: 'Topic name' }), '!{Enter}')
  expect(onRenameTopic).toHaveBeenCalledWith('ta', 'Fix the greeting!')
})

// --- the view when a panel opens beside the stage ----------------------------------------------

/** The canvas with what is selected held outside it, as the app holds it: a click on a node selects it. */
function Selecting({ conv }: { conv: ConvState }) {
  const [selectedId, setSelectedId] = useState<string | null>(null)
  return <CanvasView state={conv} selectedId={selectedId} onSelect={setSelectedId} turnId="t12" />
}

/** jsdom lays nothing out: a stage given a size, nodes measured as the layout takes them, and the view as it is drawn. */
function laidOut() {
  // jsdom lays nothing out: the stage is given a size, and whoever watches it is told when it changes.
  const watchers: { element: Element; told: ResizeObserverCallback }[] = []
  vi.stubGlobal(
    'ResizeObserver',
    class {
      told: ResizeObserverCallback
      constructor(told: ResizeObserverCallback) {
        this.told = told
      }
      observe(element: Element) {
        watchers.push({ element, told: this.told })
      }
      unobserve() {}
      disconnect() {}
    },
  )
  // (React Flow reads the zoom its nodes are drawn at off the page, with a matrix jsdom has none of.)
  vi.stubGlobal(
    'DOMMatrixReadOnly',
    class {
      m22 = 1
    },
  )
  const sized = (element: Element, width: number, height: number) => {
    for (const [name, value] of [
      ['clientWidth', width],
      ['offsetWidth', width],
      ['clientHeight', height],
      ['offsetHeight', height],
    ] as const) {
      Object.defineProperty(element, name, { configurable: true, get: () => value })
    }
  }
  /** Every node is as big as the layout takes it to be: React Flow fits nothing until it has measured them all. */
  const measure = () => {
    for (const { element, told } of watchers) {
      if (!element.matches('.react-flow__node')) continue
      const { width, height } = (element as HTMLElement).style
      sized(element, parseFloat(width) || 200, parseFloat(height) || 104)
      act(() => told([{ target: element } as ResizeObserverEntry], {} as ResizeObserver))
    }
  }
  /** The stage - and React Flow's own pane inside it - becomes this wide, 600 high, and whoever watches is told. */
  const stage = (width: number) => {
    for (const { element, told } of watchers) {
      if (element.matches('.react-flow__node')) continue
      sized(element, width, 600)
      act(() => told([], {} as ResizeObserver))
    }
  }
  const view = () => {
    const [, x, y, zoom] = /translate\((-?[\d.]+)px, ?(-?[\d.]+)px\) scale\((-?[\d.]+)\)/
      .exec(document.querySelector<HTMLElement>('.react-flow__viewport')!.style.transform)!
      .map(Number)
    return { x, y, zoom }
  }
  const moved = () => new Promise(resolve => setTimeout(resolve, 500))
  return { measure, stage, view, moved }
}

test('closing the canvas stops an animated fit at the current position before the viewport is detached', async () => {
  const { measure, stage } = laidOut()
  let read!: ReturnType<typeof useStoreApi>['getState']
  function WatchViewport() {
    const store = useStoreApi()
    useEffect(() => {
      read = store.getState
    }, [store])
    return null
  }
  const { unmount } = render(
    <StrictMode>
      <ReactFlowProvider>
        <WatchViewport />
        <Selecting conv={topicOf(12)} />
      </ReactFlowProvider>
    </StrictMode>,
  )
  await waitFor(() => expect(read().panZoom).toBeTruthy())
  const move = vi.spyOn(read().panZoom!, 'setViewport')
  stage(800)
  measure()
  await waitFor(() => expect(move.mock.calls.some(([, options]) => (options?.duration ?? 0) > 0)).toBe(true))
  const [x, y, zoom] = read().transform
  move.mockClear()
  unmount()
  expect(move).toHaveBeenCalledWith({ x, y, zoom }, undefined)
})

test('the inspector opening beside a node selected on the canvas does not draw the turn smaller: the zoom stays, and the node is still in view', async () => {
  drawnTo('right')
  const { measure, stage, view, moved } = laidOut()

  // the request, the lead and the Coder in a row - wider than the stage
  render(<Selecting conv={topicOf(12)} />)
  await waitFor(() => expect(node('agent:coder-t12')).not.toBeNull())
  stage(800)
  measure()
  await moved()
  const fitted = view()
  expect(fitted.zoom).toBeLessThan(1)

  // the Coder, at the far right of the turn, is selected by a click: the inspector opens and the stage is half as wide
  fireEvent.click(node('agent:coder-t12')!)
  await waitFor(() => expect(node('agent:coder-t12')!.querySelector('.node-selected')).not.toBeNull())
  stage(400)
  await moved()
  const narrowed = view()
  expect(narrowed.zoom).toBe(fitted.zoom)
  // only moved: the Coder, which the narrower stage would have cut off, is inside it
  const coder = node('agent:coder-t12') as HTMLElement
  const [, left] = /translate\((-?[\d.]+)px/.exec(coder.style.transform)!.map(Number)
  expect(left * fitted.zoom + fitted.x + parseFloat(coder.style.width) * fitted.zoom).toBeGreaterThan(400)
  expect(left * narrowed.zoom + narrowed.x).toBeGreaterThanOrEqual(0)
  expect(left * narrowed.zoom + narrowed.x + parseFloat(coder.style.width) * narrowed.zoom).toBeLessThanOrEqual(400)
})

test('with no turn the canvas says so, and how to start one', () => {
  render(<Slotted state={convState()} selectedId={null} onSelect={() => {}} />)
  expect(screen.getByText('No message yet. Write one to start.')).toBeInTheDocument()
  expect(document.querySelectorAll('.react-flow__node')).toHaveLength(0)
})

test('the empty canvas greets with the bee played once, muted; where motion is reduced, its still picture', () => {
  // (not while the conversation is still being read: it may have messages)
  const { rerender, unmount } = render(<Slotted state={null} selectedId={null} onSelect={() => {}} />)
  expect(document.querySelector('.canvas-empty-bee')).toBeNull()
  rerender(<Slotted state={convState()} selectedId={null} onSelect={() => {}} />)
  const video = document.querySelector('video.canvas-empty-bee') as HTMLVideoElement
  expect(video).toHaveAttribute('src', '/brand/koloni-ari.webm')
  expect(video).toHaveAttribute('aria-hidden', 'true')
  expect(video.muted && video.autoplay && !video.loop && !video.controls).toBe(true)
  unmount()
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === '(prefers-reduced-motion: reduce)' }))
  render(<Slotted state={convState()} selectedId={null} onSelect={() => {}} />)
  expect(document.querySelector('video')).toBeNull()
  expect(document.querySelector('img.canvas-empty-bee')).toHaveAttribute('src', '/brand/koloni_ari_vektor.png')
})

test('the legend: its button among the canvas’s opens what the states, lines and signs mean; Esc closes it, the focus back on the button', async () => {
  render(<Slotted state={state} selectedId={null} onSelect={() => {}} />)
  const button = screen.getByRole('button', { name: 'Canvas legend' })
  button.focus()
  await userEvent.keyboard('{Enter}')
  const legend = screen.getByRole('dialog', { name: 'Canvas legend' })
  expect(legend).toHaveFocus()
  expect(button).toHaveAttribute('aria-expanded', 'true')
  for (const said of [
    'working',
    'waits for you',
    'done',
    'failed',
    'Handed to a sub-agent',
    // (A night's jobs: the line to the Orchestrator's is the work's, one waiting for you dashed as a wait.)
    'The work: from your message to the Orchestrator, and from an agent to the answer its report woke',
    'Waits for a file another agent holds',
    // (Talk on a spawn line keeps that line's colour: only a line of its own has the pair's.)
    'Talk between two agents: on the line that already joins them, or else on a line of its own - “💬 2 messages”. A line of its own has its pair’s colour (talk on a line already there keeps that line’s), and a click shows what was said',
    'From your message to its plan, and from an approved plan to the Orchestrator that carries it out',
    'A member’s line to its discussion: round the members beside it and in, with an arrow',
    // (Every line drawn has its row: a file handed on.)
    'From a file you attached to the agent it was handed to (its dashes never move)',
    'N× same error',
  ])
    expect(within(legend).getByText(said)).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', { name: 'Canvas legend' })).not.toBeInTheDocument()
  expect(button).toHaveFocus()
})

test('“Follow running” keeps the agent at work in view: a move of the user’s own turns it off, its button on again - and the view goes back to the agent', async () => {
  drawnTo('right')
  const { measure, stage, view, moved } = laidOut()
  const busy = topicOf(12)
  // the Coder of the last turn, at the far right of it, is at work
  const conv = {
    ...busy,
    agents: busy.agents.map(a => (a.id === 'coder-t12' ? { ...a, status: 'running' as const } : a)),
  }
  render(<Selecting conv={conv} />)
  await waitFor(() => expect(node('agent:coder-t12')).not.toBeNull())
  stage(1400)
  measure()
  await moved()
  const follow = screen.getByRole('button', { name: 'Follow running' })
  expect(follow).toHaveAttribute('aria-pressed', 'true')
  const coder = node('agent:coder-t12') as HTMLElement
  const right = () => {
    const [, left] = /translate\((-?[\d.]+)px/.exec(coder.style.transform)!.map(Number)
    const { x, zoom } = view()
    return (left + parseFloat(coder.style.width)) * zoom + x
  }
  expect(right()).toBeLessThanOrEqual(1400)

  // the user zooms in at the left end: the Coder is out of sight, and the canvas no longer follows
  fireEvent.wheel(document.querySelector('.react-flow__pane')!, { deltaY: -800, clientX: 0, clientY: 0 })
  await moved()
  expect(follow).toHaveAttribute('aria-pressed', 'false')
  expect(right()).toBeGreaterThan(1400)

  // on again: the Coder is brought into view
  await userEvent.click(follow)
  expect(follow).toHaveAttribute('aria-pressed', 'true')
  await moved()
  expect(right()).toBeLessThanOrEqual(1400)
})

test('the zoom buttons turn “Follow running” off, as a pan does', async () => {
  render(<Slotted state={state} selectedId={null} onSelect={() => {}} />)
  const follow = screen.getByRole('button', { name: 'Follow running' })
  expect(follow).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(screen.getByRole('button', { name: 'Zoom In' }))
  expect(follow).toHaveAttribute('aria-pressed', 'false')
  await userEvent.click(follow)
  await userEvent.click(screen.getByRole('button', { name: 'Zoom Out' }))
  expect(follow).toHaveAttribute('aria-pressed', 'false')
})

test('the timeline: its button among the canvas’s opens a strip under it for the turn drawn - kept open from visit to visit; a bar opens that agent’s window', async () => {
  const onOpenNode = vi.fn()
  const { unmount } = render(<Slotted state={state} selectedId={null} onSelect={() => {}} onOpenNode={onOpenNode} />)
  const button = screen.getByRole('button', { name: 'Timeline' })
  expect(button).toHaveAttribute('aria-expanded', 'false')
  expect(screen.queryByRole('region', { name: 'Timeline' })).not.toBeInTheDocument()
  button.focus()
  await userEvent.keyboard('{Enter}')
  expect(button).toHaveAttribute('aria-expanded', 'true')
  // The turn drawn (b): its one agent, a row under the table's head.
  const strip = screen.getByRole('region', { name: 'Timeline' })
  expect(within(strip).getAllByRole('row')).toHaveLength(2)
  await userEvent.click(within(strip).getByRole('button', { name: 'Orchestrator' }))
  expect(onOpenNode).toHaveBeenCalledWith('agent', 'b')
  unmount()

  render(<Slotted state={state} selectedId={null} onSelect={() => {}} />)
  const again = screen.getByRole('region', { name: 'Timeline' })
  await userEvent.click(within(again).getByRole('button', { name: 'Close timeline' }))
  expect(screen.queryByRole('region', { name: 'Timeline' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Timeline' })).toHaveFocus()
})

test('a talk line’s words are put away by Esc, and by a selection made elsewhere; read out as they come (K-canvas-dili)', async () => {
  const said = (id: string, from: string, to: string, kind: 'message' | 'reply', content: string) => ({
    id,
    run_id: 'a',
    from_agent_id: from,
    to_agent_id: to,
    kind,
    content,
    created_at: '2026-10-05T10:00:00Z',
  })
  const talked = {
    ...state,
    channelMessages: [
      said('c1', 'a', 'kid', 'message', 'Check the tests too.'),
      said('c2', 'kid', 'a', 'reply', 'There are none.'),
    ],
  }
  const onSelect = vi.fn()
  const props = { state: talked, onSelect, turnId: 'a' }
  const { rerender } = render(<CanvasView {...props} selectedId={null} />)
  const box = () => screen.queryByRole('region', { name: 'What was said' })
  act(() => handed.at(-1)!.showTalk!('agent:a>agent:kid'))
  expect(box()).toHaveTextContent('There are none.')
  expect(box()).toHaveAttribute('aria-live', 'polite')
  fireEvent.keyDown(document.querySelector('.canvas-flow')!, { key: 'Escape' })
  expect(box()).toBeNull()
  act(() => handed.at(-1)!.showTalk!('agent:a>agent:kid'))
  expect(box()).not.toBeNull()
  // Picked elsewhere - in the chat, the inspector: its words go.
  rerender(<CanvasView {...props} selectedId="agent:a" />)
  expect(box()).toHaveTextContent('There are none.') // (the Orchestrator's own talk: picked, it says it)
  // Esc in the box puts the pick away too.
  fireEvent.keyDown(within(box()!).getByRole('button', { name: 'Close what was said' }), { key: 'Escape' })
  expect(onSelect).toHaveBeenCalledWith(null)
  rerender(<CanvasView {...props} selectedId="agent:n" />)
  expect(box()).toBeNull()
})

test('picking an agent that said nothing fades the rest, and opens no box of what was said', () => {
  render(<CanvasView state={state} onSelect={() => {}} turnId="a" selectedId="agent:kid" />)
  expect(screen.queryByRole('region', { name: 'What was said' })).toBeNull()
})

test('a discussion picked lights who took part; pointed at, it fades nothing', async () => {
  // (The user, 4 Nov: pointing at one darkened the whole canvas; a click lights, as any other node's does.)
  const at = '2026-10-05T10:00:00Z'
  const conv = convState({
    runs: [run('d')],
    messages: [userMessage('d', 'talk it over')],
    agents: [
      agent('d'),
      agent('d', 'completed', { id: 'rev', parent_agent_id: 'd', role_name: 'Reviewer', depth: 1 }),
      agent('d', 'completed', { id: 'res', parent_agent_id: 'd', role_name: 'Researcher', depth: 1 }),
    ],
    discussions: [
      {
        id: 't',
        run_id: 'd',
        agent_id: 'd',
        tool_call_id: 'x',
        topic: 'Keep hi?',
        status: 'ended',
        outcome: 'agreed',
        round: 1,
        max_rounds: 3,
        created_at: at,
        ended_at: at,
        members: ['d', 'rev'].map(agent_id => ({ agent_id, status: 'in' as const, opened_here: false })),
      },
    ] as unknown as ConvState['discussions'],
  })
  const faded = (id: string) => node(id)!.classList.contains('canvas-faded')
  const { rerender } = render(<CanvasView state={conv} onSelect={() => {}} selectedId={null} />)
  await waitFor(() => expect(node('discussion:t')).not.toBeNull())
  fireEvent.mouseEnter(node('discussion:t')!)
  await act(() => new Promise(done => setTimeout(done, 50)))
  expect(['agent:d', 'agent:rev', 'agent:res'].map(faded)).toEqual([false, false, false])
  rerender(<CanvasView state={conv} onSelect={() => {}} selectedId="discussion:t" />)
  await waitFor(() => expect(faded('agent:res')).toBe(true))
  expect([faded('agent:d'), faded('agent:rev'), faded('discussion:t')]).toEqual([false, false, false])
})

/** A line's last two corners as drawn: where it comes into its card from. */
const lastLeg = (id: string) => {
  const d = document.querySelector(`.react-flow__edge[data-id="${id}"] .react-flow__edge-path`)?.getAttribute('d') ?? ''
  return [...d.matchAll(/(-?[\d.]+)[ ,](-?[\d.]+)/g)].map(m => [Number(m[1]), Number(m[2])]).slice(-2)
}

/** A line as drawn: its classes, its path's style, whether it has an arrow, and its label - null for none. */
const look = (id: string) => {
  const line = document.querySelector(`.react-flow__edge[data-id="${id}"]`)
  const path = line?.querySelector('.react-flow__edge-path')
  const label = line?.querySelector('.react-flow__edge-text')
  return [
    line?.getAttribute('class'),
    path?.getAttribute('style'),
    path?.hasAttribute('marker-end'),
    label && `${label.textContent} in ${label.getAttribute('style')}`,
  ]
}

test.each([
  ['right', 'right'],
  ['down', 'foot'],
] as const)(
  'option A (the user’s, 21 Nov), the work going %s: members beside their discussion join one line at its %s and come in there, arrowed, in their own colour',
  async (direction, _side) => {
    drawnTo(direction)
    const down = direction === 'down'
    // (The screenshot: the Discussion over Coder and Reviewer in one column, their dotted lines out of their right dots and
    // back behind the cards into its left one.)
    const { measure, stage } = laidOut()
    const at = '2026-10-05T10:00:00Z'
    const sub = (id: string, role: string) =>
      agent('d', 'completed', { id, parent_agent_id: 'd', role_name: role, depth: 1 })
    const conv = convState({
      runs: [run('d')],
      messages: [userMessage('d', 'talk it over')],
      agents: [agent('d'), sub('rev', 'Reviewer'), sub('res', 'Researcher')],
      discussions: [
        {
          id: 't',
          run_id: 'd',
          agent_id: 'd',
          tool_call_id: 'x',
          topic: 'Keep hi?',
          status: 'ended',
          outcome: 'agreed',
          round: 1,
          max_rounds: 3,
          created_at: at,
          ended_at: at,
          members: ['rev', 'res', 'd'].map(agent_id => ({ agent_id, status: 'in' as const, opened_here: true })),
        },
      ] as unknown as ConvState['discussions'],
    })
    render(<CanvasView state={conv} onSelect={() => {}} selectedId={null} />)
    await waitFor(() => expect(node('agent:res')).not.toBeNull())
    measure()
    stage(1200)
    await waitFor(() =>
      expect(document.querySelector('.react-flow__edge[data-id="agent:res>discussion:t"]')).not.toBeNull(),
    )
    for (const id of ['agent:rev>discussion:t', 'agent:res>discussion:t']) {
      expect(look(id).slice(0, 3)).toEqual([
        'react-flow__edge react-flow__edge-lane nopan selectable',
        'stroke: var(--member-line); stroke-width: 1.5; stroke-dasharray: 2 5;',
        true,
      ])
      // In from the right: its last leg runs leftward into the card. (Going down: from under it, up.)
      const [[x1, y1], [x2, y2]] = lastLeg(id)
      if (down) expect(y1, id).toBeGreaterThan(y2)
      else expect(x1, id).toBeGreaterThan(x2)
    }
    // The Orchestrator's own line into it, from the column before, as it was - in the members' colour; its lines to them grey.
    expect(look('agent:d>discussion:t').slice(0, 3)).toEqual([
      `react-flow__edge react-flow__edge-${down ? 'round' : 'default'} nopan selectable`,
      'stroke: var(--member-line); stroke-width: 1.5; stroke-dasharray: 2 5;',
      false,
    ])
    const [[o1, u1], [o2, u2]] = lastLeg('agent:d>discussion:t')
    if (down) expect(u1).toBeLessThan(u2)
    else expect(o1).toBeLessThan(o2)
    expect(look('agent:d>agent:rev')[1]).toBe('stroke: var(--border-strong); stroke-width: 1.5; stroke-dasharray: 6 5;')
  },
)

test('a line says what it is: a spawn dashed, in the accent at work; findings and talk between agents of no frame counted on it; a file handed; a wait - picked, its own lit', async () => {
  drawnTo('right')
  const { measure, stage } = laidOut()
  // (A label is measured with getBBox, which jsdom has none of.)
  Object.defineProperty(SVGElement.prototype, 'getBBox', {
    configurable: true,
    value: () => ({ x: 0, y: 0, width: 40, height: 10 }),
  })
  const said = (id: string, from: string, to: string, kind: 'message' | 'findings', content: string) => ({
    id,
    run_id: 'r',
    from_agent_id: from,
    to_agent_id: to,
    kind,
    content,
    created_at: '2026-10-05T10:00:00Z',
  })
  const file: Attachment = {
    id: 'f',
    conversation_id: 'c',
    message_id: 'u-r',
    frame_of: null,
    name: 'spec.md',
    kind: 'text',
    mime: 'text/plain',
    size: 10,
    summary: '1 line',
    given_to: ['c'],
    shown_to: {},
    created_at: '2026-10-05T10:00:00Z',
  }
  const sub = (id: string, role: string, status: 'running' | 'completed' | 'blocked', over = {}) =>
    agent('r', status, { id, role_name: role, parent_agent_id: 'r', depth: 1, ...over })
  const conv = convState({
    runs: [run('r')],
    messages: [userMessage('r', 'fix it')],
    agents: [
      agent('r'),
      sub('c', 'Coder', 'running'),
      sub('v', 'Reviewer', 'completed'),
      sub('w', 'Tester', 'blocked', { waiting_for: { agent_id: 'c', agent_name: 'Coder', path: 'a.txt' } }),
    ],
    attachments: [file],
    channelMessages: [
      said('f1', 'v', 'c', 'findings', '- one | kind: code | role: Coder'),
      said('m1', 'r', 'v', 'message', 'Look.'),
    ],
  })
  try {
    const { rerender } = render(<CanvasView state={conv} selectedId={null} onSelect={() => {}} />)
    await waitFor(() => expect(node('agent:w')).not.toBeNull())
    measure()
    stage(1200)
    await waitFor(() =>
      expect(document.querySelector('.react-flow__edge[data-id="waits:agent:w>agent:c"]')).not.toBeNull(),
    )
    expect(look('agent:r>agent:c')).toEqual([
      'react-flow__edge react-flow__edge-default nopan animated selectable',
      'stroke: var(--accent); stroke-width: 2; stroke-dasharray: 6 5;',
      false,
      null,
    ])
    // The Orchestrator's talk with its own sub-agent: square, arrowed, its 💬 a button naming the two (not "1 message").
    expect(look('agent:r>agent:v')).toEqual([
      'react-flow__edge react-flow__edge-lane nopan selectable',
      'stroke: var(--border-strong); stroke-width: 1.5; stroke-dasharray: 6 5;',
      true,
      null,
    ])
    expect(
      screen.getByRole('button', { name: 'Orchestrator and Reviewer talked: 1 message, the last: Look.' }),
    ).toHaveTextContent('💬 1')
    // (The Coder it was handed to is at work on it.)
    expect(look('findings:v>c')).toEqual([
      'react-flow__edge react-flow__edge-lane edge-findings nopan animated selectable',
      'stroke: var(--accent); stroke-width: 2; stroke-dasharray: 8 3;',
      true,
      null,
    ])
    expect(screen.getByText('1 finding')).toHaveClass('edge-arc')
    expect(within(screen.getByText('1 finding')).getByRole('img', { name: 'Being mended' })).toBeInTheDocument()
    expect(screen.getByText('back to Coder')).toHaveClass('visually-hidden')
    // (The Tester waits for the Coder two cards up its column: round their right, arrowed into the Coder's side.)
    expect(look('waits:agent:w>agent:c')).toEqual([
      'react-flow__edge react-flow__edge-lane edge-waits nopan selectable',
      'stroke: var(--border-strong); stroke-width: 1; stroke-dasharray: 3 4;',
      true,
      null,
    ])
    const [[x1], [x2]] = lastLeg('waits:agent:w>agent:c')
    expect(x1).toBeGreaterThan(x2)
    expect(look('handed:attachment:f>agent:c')).toEqual([
      'react-flow__edge react-flow__edge-default edge-handed nopan selectable',
      'stroke: var(--accent); stroke-width: 1.5; stroke-dasharray: 5 4;',
      false,
      null,
    ])
    // The Reviewer picked: its lines lit and thick, the rest faded - its nodes too.
    rerender(<CanvasView state={conv} selectedId="agent:v" onSelect={() => {}} />)
    await waitFor(() => expect(look('findings:v>c')[0]).toContain('edge-lit'))
    expect(look('findings:v>c').slice(0, 2)).toEqual([
      'react-flow__edge react-flow__edge-lane edge-findings edge-lit nopan animated selectable',
      'stroke: var(--accent); stroke-width: 3; stroke-dasharray: 8 3;',
    ])
    expect(look('waits:agent:w>agent:c')[0]).toBe(
      'react-flow__edge react-flow__edge-lane edge-waits edge-faded nopan selectable',
    )
    expect(
      ['agent:r', 'agent:v', 'agent:c', 'agent:w'].map(id => node(id)?.classList.contains('canvas-faded')),
    ).toEqual([false, false, false, true])
  } finally {
    Reflect.deleteProperty(SVGElement.prototype, 'getBBox')
  }
})

test('more files than a few are one box, folded with Collapse all and opened with Expand all; a turn with no work on record says so', async () => {
  const file = (id: string): Attachment => ({
    id,
    conversation_id: 'c',
    message_id: 'u-r',
    frame_of: null,
    name: `${id}.md`,
    kind: 'text',
    mime: 'text/plain',
    size: 10,
    summary: '1 line',
    given_to: [],
    shown_to: {},
    created_at: '2026-10-05T10:00:00Z',
  })
  const conv = convState({
    runs: [run('r')],
    messages: [userMessage('r', 'read these')],
    agents: [agent('r')],
    attachments: ['a', 'b', 'c', 'd', 'e'].map(file),
  })
  render(<CanvasView state={conv} selectedId={null} onSelect={() => {}} />)
  await waitFor(() => expect(node('files:r')).not.toBeNull())
  expect(node('attachment:a')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Expand all' }))
  await waitFor(() => expect(node('attachment:a')).not.toBeNull())
  // The files inside their box, which is as big as the layout made it.
  expect(node('files:r')).toHaveClass('parent')
  expect(node('files:r')?.style.width).toBe('248px')
  await userEvent.click(screen.getByRole('button', { name: 'Collapse all' }))
  await waitFor(() => expect(node('attachment:a')).toBeNull())
  cleanup()
  // A turn of no message and no agent.
  render(<Slotted state={convState({ runs: [run('a', 'completed')] })} selectedId={null} onSelect={() => {}} />)
  expect(screen.getByText('Nothing of this message’s work is on record yet.')).toHaveClass('canvas-empty muted')
  expect(document.querySelector('.canvas-empty-bee')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Collapse all' })).toBeNull()
})

test('a closed box of files keeps their line: one dashed line from the box to the agent handed them', async () => {
  const { measure, stage } = laidOut()
  const file = (id: string): Attachment => ({
    id,
    conversation_id: 'c',
    message_id: 'u-r',
    frame_of: null,
    name: `${id}.md`,
    kind: 'text',
    mime: 'text/plain',
    size: 10,
    summary: '1 line',
    given_to: ['r'],
    shown_to: {},
    created_at: '2026-10-05T10:00:00Z',
  })
  const conv = convState({
    runs: [run('r')],
    messages: [userMessage('r', 'read these')],
    agents: [agent('r')],
    attachments: ['a', 'b', 'c', 'd', 'e'].map(file),
  })
  render(<CanvasView state={conv} selectedId={null} onSelect={() => {}} />)
  await waitFor(() => expect(node('files:r')).not.toBeNull())
  measure()
  stage(1200)
  await waitFor(() => expect(document.querySelectorAll('.react-flow__edge.edge-handed')).toHaveLength(1))
  expect(document.querySelector('.react-flow__edge.edge-handed')?.getAttribute('data-id')).toMatch(/@files:r>agent:r$/)
})

test('the box of what was said is titled by the talk line’s two, or by the agent picked', () => {
  const said = (id: string, from: string, to: string, kind: 'message' | 'reply', content: string) => ({
    id,
    run_id: 'a',
    from_agent_id: from,
    to_agent_id: to,
    kind,
    content,
    created_at: '2026-10-05T10:00:00Z',
  })
  const talked = {
    ...state,
    channelMessages: [
      said('c1', 'a', 'kid', 'message', 'Check the tests too.'),
      said('c2', 'kid', 'a', 'reply', 'There are none.'),
    ],
  }
  const { rerender } = render(<CanvasView state={talked} onSelect={() => {}} turnId="a" selectedId={null} />)
  const title = () => document.querySelector('.canvas-said-title')?.textContent
  expect(title()).toBeUndefined()
  act(() => handed.at(-1)?.showTalk?.('agent:a>agent:kid'))
  expect(title()).toBe('Orchestrator ↔ Reviewer')
  rerender(<CanvasView state={talked} onSelect={() => {}} turnId="a" selectedId="agent:kid" />)
  expect(title()).toBe('What Reviewer said and was told')
  rerender(<CanvasView state={talked} onSelect={() => {}} turnId="a" selectedId="agent:a" />)
  expect(title()).toBe('What Orchestrator said and was told')
})

/** Where a node is drawn along the way the work goes, on a stage 600 high and as wide as `stage` made it. */
const drawnAt = (id: string, { x, y, zoom }: { x: number; y: number; zoom: number }, down: boolean) => {
  const { transform, width, height } = (node(id) as HTMLElement).style
  const [, left, top] = /translate\((-?[\d.]+)px, ?(-?[\d.]+)px/.exec(transform)!.map(Number)
  const [at, size, from] = down ? [top, height, y] : [left, width, x]
  return { from: at * zoom + from, to: (at + parseFloat(size)) * zoom + from }
}

test.each(['right', 'down'] as const)(
  'a long request going %s opens at its newest end, at a size that can be read; Fit View shows all of it; a view of the user’s own stays as answers come',
  async direction => {
    drawnTo(direction)
    const down = direction === 'down'
    const room = down ? 600 : 1400
    const { measure, stage, view, moved } = laidOut()
    const at = (id: string) => drawnAt(id, view(), down)
    const { rerender } = render(<Selecting conv={chainOf(7)} />)
    await waitFor(() => expect(node('agent:r6')).not.toBeNull())
    stage(1400)
    measure()
    await moved()
    expect(view().zoom).toBe(0.7)
    expect(at('agent:r6').to).toBeLessThanOrEqual(room)
    expect(at('agent:r6').from).toBeGreaterThan(room / 2)
    // A panel beside it: still the newest end, at the same size.
    stage(1000)
    await moved()
    expect(view().zoom).toBe(0.7)
    expect(at('agent:r6').to).toBeLessThanOrEqual(down ? 600 : 1000)
    expect(at('agent:r6').from).toBeGreaterThan(300)
    stage(1400)
    await moved()

    await userEvent.click(screen.getByRole('button', { name: 'Fit View' }))
    await moved()
    expect(at('request:r0').from).toBeGreaterThanOrEqual(0)
    expect(at('agent:r6').to).toBeLessThanOrEqual(room)
    // Another answer comes: all of it is still what the user asked for.
    rerender(<Selecting conv={chainOf(9)} />)
    await waitFor(() => expect(node('agent:r8')).not.toBeNull())
    measure()
    await moved()
    expect(at('request:r0').from).toBeGreaterThanOrEqual(0)
    expect(at('agent:r8').to).toBeLessThanOrEqual(room)

    fireEvent.wheel(document.querySelector('.react-flow__pane')!, { deltaY: -300, clientX: 0, clientY: 0 })
    await moved()
    const own = view()
    rerender(<Selecting conv={chainOf(12)} />)
    await waitFor(() => expect(node('agent:r11')).not.toBeNull())
    measure()
    await moved()
    expect(view()).toEqual(own)
  },
)

test('the work goes down; one button turns it to the right and back, kept in this browser, with what was picked and where the focus is', async () => {
  const { measure, stage, view, moved } = laidOut()
  const kept = canvasServer()
  const { unmount } = render(<Selecting conv={chainOf(7)} />)
  await waitFor(() => expect(node('agent:r6')).not.toBeNull())
  stage(1400)
  measure()
  await moved()
  /** From the message to its Orchestrator, as the page has them. */
  const step = () =>
    ['request:r0', 'agent:r0'].map(id =>
      /translate\((-?[\d.]+)px, ?(-?[\d.]+)px/
        .exec((node(id) as HTMLElement).style.transform)!
        .slice(1)
        .map(Number),
    )
  const [message, lead] = step()
  expect([lead[0] - message[0], lead[1] > message[1]]).toEqual([0, true])
  const side = () => node('agent:r0')!.querySelector('.react-flow__handle.source')!.getAttribute('data-handlepos')
  expect(side()).toBe('bottom')
  fireEvent.click(node('agent:r6')!)
  // (A view of the user's own: turned, the canvas looks again for itself.)
  fireEvent.wheel(document.querySelector('.react-flow__pane')!, { deltaY: -300, clientX: 0, clientY: 0 })

  await userEvent.click(screen.getByRole('button', { name: 'Draw the work to the right' }))
  await moved()
  const [first, second] = step()
  expect([second[0] > first[0], second[1] - first[1]]).toEqual([true, 0])
  expect(side()).toBe('right')
  expect(node('agent:r6')!.querySelector('.node-selected')).not.toBeNull()
  expect(drawnAt('agent:r6', view(), false).from).toBeGreaterThanOrEqual(0)
  expect(drawnAt('agent:r6', view(), false).to).toBeLessThanOrEqual(1400)
  expect(screen.getByRole('button', { name: 'Draw the work down' })).toHaveFocus()

  // A box put by hand is there again once the work is drawn that way again.
  await userEvent.click(screen.getByRole('button', { name: 'Draw the work down' }))
  await moved()
  const r0 = () => (node('agent:r0') as HTMLElement).style.transform
  fireEvent.click(node('agent:r0')!)
  const from = r0()
  for (let i = 0; i < 3; i++) fireEvent.keyDown(node('agent:r0')!, { key: 'ArrowRight', shiftKey: true })
  const put = r0()
  expect(put).not.toBe(from)
  await waitFor(() => expect(kept.put).toHaveLength(1))
  await userEvent.click(screen.getByRole('button', { name: 'Draw the work to the right' }))
  await waitFor(() => expect(side()).toBe('right'))
  expect(step()[1][1]).toBe(step()[0][1])
  await userEvent.click(screen.getByRole('button', { name: 'Draw the work down' }))
  await waitFor(() => expect(r0()).toBe(put))
  await userEvent.click(screen.getByRole('button', { name: 'Draw the work to the right' }))

  // Kept: the next chat is drawn the same way.
  unmount()
  render(<Selecting conv={chainOf(2)} />)
  expect(await screen.findByRole('button', { name: 'Draw the work down' })).toBeInTheDocument()
})

test('the rows follow the canvas’s width once it stands still - not while the view is the user’s own, and a box they dragged stays', async () => {
  const { measure, stage, moved } = laidOut()
  const kept = canvasServer()
  const state = convState({
    runs: [run('r', 'completed')],
    messages: [userMessage('r', 'go')],
    agents: [
      agent('r', 'completed'),
      ...[0, 1, 2, 3, 4].map(i => agent('r', 'completed', { id: `s${i}`, parent_agent_id: 'r', depth: 1 })),
    ],
  })
  render(<Selecting conv={state} />)
  await waitFor(() => expect(node('agent:s4')).not.toBeNull())
  const at = (id: string) => (node(id) as HTMLElement).style.transform
  const rows = () => new Set([0, 1, 2, 3, 4].map(i => /, ?(-?[\d.]+)px/.exec(at(`agent:s${i}`))![1])).size
  stage(1400)
  measure()
  await moved()
  expect(rows()).toBe(1)
  // A panel beside it, no smaller window: the rows stay.
  stage(700)
  await moved()
  expect(rows()).toBe(1)
  act(() => void window.dispatchEvent(new Event('resize')))
  stage(530)
  expect(rows()).toBe(1)
  await waitFor(() => expect(rows()).toBe(3))
  // Put somewhere by hand (the arrow keys, 20 px each): it is there after the rows change too.
  fireEvent.click(node('agent:s4')!)
  for (let i = 0; i < 3; i++) fireEvent.keyDown(node('agent:s4')!, { key: 'ArrowRight', shiftKey: true })
  // (From the Orchestrator: as its rows come and go, a box put beside the work stays beside it.)
  const fromLead = () => {
    const [[x, y], [leadX, leadY]] = ['agent:s4', 'agent:r'].map(id =>
      at(id)
        .match(/-?[\d.]+/g)!
        .map(Number),
    )
    return [x - leadX, y - leadY]
  }
  const [put, other] = [fromLead(), at('agent:s3')]
  await waitFor(() => expect(kept.put).toHaveLength(1))
  act(() => void window.dispatchEvent(new Event('resize')))
  stage(970)
  await waitFor(() => expect(at('agent:s3')).not.toBe(other))
  expect(fromLead()).toEqual(put)
  act(() => void window.dispatchEvent(new Event('resize')))
  stage(530)
  await waitFor(() => expect(at('agent:s3')).toBe(other))
  // The view moved by the user: the rows wait until they give it back.
  fireEvent.wheel(document.querySelector('.react-flow__pane')!, { deltaY: -300, clientX: 0, clientY: 0 })
  act(() => void window.dispatchEvent(new Event('resize')))
  stage(1400)
  await moved()
  expect(rows()).toBe(3)
  await userEvent.click(screen.getByRole('button', { name: 'Fit View' }))
  // (One row, and the one put by hand.)
  await waitFor(() => expect(rows()).toBe(2))
  expect(fromLead()).toEqual(put)
})

test('a box put elsewhere has its note card with it, also once the work was turned and back', async () => {
  const { measure, stage, moved } = laidOut()
  const kept = canvasServer()
  const state = convState({
    runs: [run('r', 'completed')],
    messages: [userMessage('r', 'go')],
    agents: [
      agent('r', 'completed'),
      ...['a', 'b'].map(id => agent('r', 'completed', { id, parent_agent_id: 'r', depth: 1 })),
    ],
    boardPosts: ['a', 'b'].map(id => note(`n-${id}`, 'r', { agent_id: id })),
  })
  render(<Selecting conv={state} />)
  await waitFor(() => expect(node('shared:r:agent:b')).not.toBeNull())
  stage(1400)
  measure()
  await moved()
  const x = (id: string) => Number(/\((-?[\d.]+)px/.exec((node(id) as HTMLElement).style.transform)![1])
  const [a, b] = [x('agent:a'), x('agent:b')]
  fireEvent.click(node('agent:b')!)
  for (let i = 0; i < 3; i++) fireEvent.keyDown(node('agent:b')!, { key: 'ArrowRight', shiftKey: true })
  const put = x('agent:b')
  expect(put).toBeGreaterThan(b)
  const drawn = () => ['agent:a', 'shared:r:agent:a', 'agent:b', 'shared:r:agent:b'].map(x)
  // (Each beside its box.)
  const beside = [a, a + 244, put, put + 244]
  expect(drawn()).toEqual(beside)
  await waitFor(() => expect(kept.put).toHaveLength(1))
  const fromLead = put - x('agent:r')
  await userEvent.click(screen.getByRole('button', { name: 'Draw the work to the right' }))
  await waitFor(() => expect(x('agent:a')).toBeGreaterThan(x('agent:r')))
  // (Turned too, it is as far from the Orchestrator as it was put.)
  expect(x('agent:b') - x('agent:r')).toBe(fromLead)
  await userEvent.click(screen.getByRole('button', { name: 'Draw the work down' }))
  await waitFor(() => expect(drawn()).toEqual(beside))
})

const rectOf = Element.prototype.getBoundingClientRect
/** What matches lies there, over the stage: jsdom lays nothing out. */
const lyingAt = (selector: string, rect: { left: number; top: number; width: number; height: number }) =>
  vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function (this: Element) {
    return this.matches(selector) ? (rect as DOMRect) : rectOf.call(this)
  })

test('the canvas’s buttons take their room from the rows: beside the chat no box opens under it', async () => {
  const { measure, stage, moved } = laidOut()
  lyingAt('.react-flow__controls', { left: 248, top: 300, width: 28, height: 185 })
  const state = convState({
    runs: [run('r', 'completed')],
    messages: [userMessage('r', 'go')],
    agents: [
      agent('r', 'completed'),
      ...['a', 'b'].map(id => agent('r', 'completed', { id, parent_agent_id: 'r', depth: 1 })),
    ],
  })
  render(
    <div className="stage">
      <Selecting conv={state} />
    </div>,
  )
  await waitFor(() => expect(node('agent:b')).not.toBeNull())
  const y = (id: string) => /, ?(-?[\d.]+)px/.exec((node(id) as HTMLElement).style.transform)![1]
  act(() => void window.dispatchEvent(new Event('resize')))
  // (290 px hold two at the least size, the 248 left of the buttons one.)
  stage(290)
  measure()
  await moved()
  await waitFor(() => expect(y('agent:a')).not.toBe(y('agent:b')))
})

/** Two agents side by side on a stage of 1170, the chat over its left 420. */
async function besideTheChat() {
  const canvas = laidOut()
  lyingAt('.chat', { left: 0, top: 0, width: 420, height: 600 })
  const state = convState({
    runs: [run('r', 'completed')],
    messages: [userMessage('r', 'go')],
    agents: [
      agent('r', 'completed'),
      ...['a', 'b'].map(id => agent('r', 'completed', { id, parent_agent_id: 'r', depth: 1 })),
    ],
  })
  const at = (selectedId: string | null) => (
    <div className="stage">
      <div className="chat" />
      <CanvasView state={state} selectedId={selectedId} onSelect={() => {}} />
    </div>
  )
  const { rerender } = render(at(null))
  await waitFor(() => expect(node('agent:b')).not.toBeNull())
  canvas.stage(1170)
  canvas.measure()
  await canvas.moved()
  return {
    ...canvas,
    /** Picked - on the canvas, or elsewhere - or let go; the inspector open beside the stage, or closed. */
    pick: async (id: string | null, wide: number, here = true) => {
      if (id && here) fireEvent.click(node(id)!)
      rerender(at(id))
      if (!here) await canvas.moved()
      canvas.stage(wide)
      await canvas.moved()
    },
    clear: () =>
      ['agent:a', 'agent:b'].map(id => {
        const { from, to } = drawnAt(id, canvas.view(), false)
        return from >= 420 && to <= 850
      }),
  }
}

test('a box picked keeps the one beside it clear of the chat as the inspector opens; let go, the view is as it was', async () => {
  const { view, pick, clear } = await besideTheChat()
  const before = view()
  await pick('agent:b', 850)
  expect(clear()).toEqual([true, true])
  const held = view()
  await pick('agent:a', 850)
  expect(view()).toEqual(held)
  await pick(null, 1170)
  expect(view()).toEqual(before)
})

test('so does one picked elsewhere; a view the user moved stays theirs', async () => {
  const { view, moved, pick, clear } = await besideTheChat()
  const before = view()
  await pick('agent:b', 850, false)
  expect(clear()).toEqual([true, true])
  await pick(null, 1170)
  expect(view()).toEqual(before)
  fireEvent.wheel(document.querySelector('.react-flow__pane')!, { deltaY: -40, clientX: 0, clientY: 0 })
  await moved()
  const own = view()
  expect(own).not.toEqual(before)
  await pick('agent:a', 1170)
  await pick(null, 1170)
  expect(view()).toEqual(own)
})

test("in a view of the user's own the boxes stay where they are as the stage reaches under the chat again", async () => {
  const { view, moved, stage } = await besideTheChat()
  const edge = (left: number, width: number) => {
    lyingAt('.canvas-flow, .react-flow', { left, top: 0, width, height: 600 })
    stage(width)
  }
  edge(420, 750)
  await moved()
  fireEvent.wheel(document.querySelector('.react-flow__pane')!, { deltaY: -40, clientX: 0, clientY: 0 })
  await moved()
  const own = view()
  edge(0, 1170)
  await moved()
  expect(view()).toEqual({ ...own, x: own.x + 420 })
})

/** Seven answers going down, the last at work, on a stage of 1400 by 600: at its newest end. */
async function longOne(conv: ConvState = chainOf(7)) {
  const canvas = laidOut()
  const { rerender } = render(<Selecting conv={conv} />)
  await waitFor(() => expect(node('agent:r6')).not.toBeNull())
  canvas.stage(1400)
  canvas.measure()
  await canvas.moved()
  return { ...canvas, rerender, at: (id: string) => drawnAt(id, canvas.view(), true) }
}

test('in a long request the first box picked stays in view as its panel opens, though the end is at work', async () => {
  const { stage, view, moved, at } = await longOne()
  fireEvent.click(node('agent:r0')!)
  await waitFor(() => expect(node('agent:r0')!.querySelector('.node-selected')).not.toBeNull())
  stage(1000)
  await moved()
  expect(view().zoom).toBe(0.7)
  expect(at('agent:r0').from).toBeGreaterThanOrEqual(0)
  expect(at('agent:r0').to).toBeLessThanOrEqual(600)
})

test('a panel that opens after the user moved the view leaves it theirs, though what is at work is out of sight', async () => {
  const { stage, view, moved, at } = await longOne()
  fireEvent.wheel(document.querySelector('.react-flow__pane')!, { deltaY: -800, clientX: 0, clientY: 0 })
  await moved()
  const own = view()
  expect(at('agent:r6').from).toBeGreaterThan(600)
  stage(1000)
  await moved()
  expect(view()).toEqual(own)
})

test('so in a request of one answer: its agents at work do not pull back a view the user moved', async () => {
  const subs = [0, 1, 2, 3].map(i => agent('r', 'running', { id: `s${i}`, parent_agent_id: 'r', depth: 1 }))
  const { stage, measure, view, moved } = laidOut()
  render(
    <Selecting
      conv={convState({ runs: [run('r')], messages: [userMessage('r', 'go')], agents: [agent('r'), ...subs] })}
    />,
  )
  await waitFor(() => expect(node('agent:s3')).not.toBeNull())
  stage(1400)
  measure()
  await moved()
  fireEvent.wheel(document.querySelector('.react-flow__pane')!, { deltaY: -800, clientX: 0, clientY: 0 })
  await moved()
  const own = view()
  expect(drawnAt('agent:s3', own, true).to).toBeGreaterThan(600)
  stage(1000)
  await moved()
  expect(view()).toEqual(own)
})

test('the first answer and the last both at work: the newest end, never smaller than can be read', async () => {
  const chain = chainOf(7)
  const early = chain.agents.map(one => (one.id === 'coder-r0' ? { ...one, status: 'running' as const } : one))
  const { stage, view, moved, at, rerender, measure } = await longOne({ ...chain, agents: early })
  for (const wide of [1400, 1000]) {
    stage(wide)
    await moved()
    expect(view().zoom).toBe(0.7)
    expect(at('agent:r6').to).toBeLessThanOrEqual(600)
    expect(at('agent:r6').from).toBeGreaterThanOrEqual(0)
  }
  // Another begins: what is at work changed, and is followed.
  const next = chainOf(8)
  rerender(<Selecting conv={{ ...next, agents: next.agents.map(one => early.find(a => a.id === one.id) ?? one) }} />)
  await waitFor(() => expect(node('agent:r7')).not.toBeNull())
  measure()
  await moved()
  expect(view().zoom).toBe(0.7)
  expect(at('agent:r7').to).toBeLessThanOrEqual(600)
})

test.each(['Zoom In', 'Zoom Out'])(
  '%s is the user’s own move: new work and a panel leave the view as it is',
  async name => {
    const { stage, view, moved, rerender, measure } = await longOne()
    const before = view().zoom
    await userEvent.click(screen.getByRole('button', { name }))
    await moved()
    const own = view()
    expect(own.zoom).not.toBe(before)
    rerender(<Selecting conv={chainOf(9)} />)
    await waitFor(() => expect(node('agent:r8')).not.toBeNull())
    measure()
    stage(1000)
    await moved()
    expect(view()).toEqual(own)
  },
)

test('a request of one answer is fitted no smaller than the least a fit goes to, however many agents it has', async () => {
  drawnTo('right')
  const { measure, stage, view, moved } = laidOut()
  const subs = Array.from({ length: 40 }, (_, i) =>
    agent('r', 'completed', { id: `s${i}`, parent_agent_id: 'r', depth: 1 }),
  )
  render(
    <Selecting
      conv={convState({
        runs: [run('r', 'completed')],
        messages: [userMessage('r', 'go')],
        agents: [agent('r', 'completed'), ...subs],
      })}
    />,
  )
  await waitFor(() => expect(node('agent:s39')).not.toBeNull())
  stage(1400)
  measure()
  await moved()
  expect(view().zoom).toBe(0.3)
})
