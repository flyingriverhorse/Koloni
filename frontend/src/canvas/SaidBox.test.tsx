import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { ReactFlowProvider } from '@xyflow/react'
import { afterEach, expect, test, vi } from 'vitest'
import type { ChannelMessage } from '../api/types'
import { Bubble, SaidBox } from './SaidBox'
import { saidSide } from './saidSide'

const said = (id: string, from: string, kind: ChannelMessage['kind'], content: string): ChannelMessage => ({
  id,
  run_id: 'r',
  from_agent_id: from,
  to_agent_id: from === 'wl' ? 'dl' : 'wl',
  kind,
  content,
  created_at: '2026-11-05T10:00:00Z',
})

test('the user’s (5 Nov): who said what reads as a conversation - a bubble each, the two sides apart, a reply and findings tagged', async () => {
  const onClose = vi.fn()
  render(
    <ReactFlowProvider>
      <SaidBox
        position="top-left"
        title="Web app lead ↔ Data lead"
        said={[
          said('1', 'wl', 'message', 'Which table?'),
          said('2', 'dl', 'reply', 'The `items` one.'),
          said(
            '3',
            'dl',
            'findings',
            '- no index on items | kind: code | role: Coder\n- slow join | kind: code | role: Coder',
          ),
        ]}
        nameOf={id => ({ wl: 'Web app lead', dl: 'Data lead' })[id] ?? id}
        colourOf={() => 'hsl(200 65% 48%)'}
        right={m => m.from_agent_id === 'dl'}
        onClose={onClose}
      />
    </ReactFlowProvider>,
  )
  const box = screen.getByRole('region', { name: 'What was said' })
  expect(within(box).getByText('Web app lead ↔ Data lead')).toBeInTheDocument()
  const bubbles = within(box)
    .getAllByRole('listitem')
    .filter(li => li.classList.contains('said-bubble'))
  expect(
    bubbles.map(b => [
      b.querySelector('b')!.textContent,
      b.classList.contains('said-right'),
      b.querySelector('.tag')?.textContent ?? null,
    ]),
  ).toEqual([
    ['Web app lead', false, null],
    ['Data lead', true, 'reply'],
    ['Data lead', true, 'findings'],
  ])
  // findings a list; a message as Talk draws it
  expect(
    within(bubbles[2])
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual(['no index on items', 'slow join'])
  expect(within(bubbles[1]).getByText('items').tagName).toBe('CODE')
  await userEvent.click(within(box).getByRole('button', { name: 'Close what was said' }))
  expect(onClose).toHaveBeenCalled()
})

test('a report in a bubble is folded as in Talk, KOLONİ’s part apart: what it says first is never under it', async () => {
  const report = {
    ...said(
      '1',
      'wl',
      'report',
      `KOLONİ: this agent changed no file.\n\nIt is there.\n\n## Done\n${'a line more. '.repeat(60)}\n\nWAITS: the work`,
    ),
    koloni_added: { before: 'KOLONİ: this agent changed no file.\n\n', after: '\n\nWAITS: the work' },
  }
  render(<Bubble message={report} from="Coder" to="Orchestrator" both colour="red" right={false} />)
  const bubble = screen.getByRole('listitem')
  expect(bubble).toHaveTextContent(/^Coder → Orchestrator/)
  expect(screen.getByRole('group')).toHaveTextContent('KOLONİ: this agent changed no file.')
  expect(screen.getByText('It is there.')).toBeInTheDocument()
  expect(bubble).not.toHaveTextContent(/WAITS|Done/)
  await userEvent.click(screen.getByRole('button', { name: 'Show all of Coder’s report' }))
  expect(screen.getByRole('heading', { name: 'Done' })).toBeInTheDocument()
  expect(screen.getAllByRole('group')[1]).toHaveTextContent('WAITS: the work')
})

// --- where it opens, and moved (the user's, 6 Nov) ------------------------------------------------

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
  document.body.innerHTML = ''
})

/** What jsdom does not lay out: each element matching a selector at [left, top, width, height]; the rest the stage. */
function laidOut(at: Record<string, [number, number, number, number]>) {
  vi.spyOn(HTMLElement.prototype, 'getBoundingClientRect').mockImplementation(function (this: HTMLElement) {
    const [x, y, width, height] = Object.entries(at).find(([selector]) => this.matches(selector))?.[1] ?? [
      0, 0, 1000, 700,
    ]
    return { x, y, width, height, left: x, top: y, right: x + width, bottom: y + height, toJSON: () => ({}) } as DOMRect
  })
}

test('it opens on the canvas’s right, at its top and above the buttons at its foot - else where it opened before', () => {
  for (const name of ['react-flow', 'react-flow__controls', 'chat'])
    document.body.append(Object.assign(document.createElement('div'), { className: name }))
  const canvas: [number, number, number, number] = [0, 0, 1000, 700]
  const chat: [number, number, number, number] = [14, 400, 420, 286]
  laidOut({ '.react-flow': canvas, '.react-flow__controls': [950, 450, 36, 235], '.chat': chat })
  // At React Flow's 15px panel margin.
  expect(saidSide()).toEqual({ position: 'top-right', style: { marginTop: 15, marginRight: 15 } })
  // The chat put at the top right: the top left, as before.
  laidOut({
    '.react-flow': canvas,
    '.react-flow__controls': [950, 450, 36, 235],
    '.chat': [600, 0, 400, 300],
  })
  expect(saidSide()).toEqual({ position: 'top-left' })
  // Too short between the top and the buttons: its foot, the chat being at the top left.
  laidOut({
    '.react-flow': canvas,
    '.react-flow__controls': [950, 300, 36, 235],
    '.chat': [14, 14, 420, 300],
  })
  expect(saidSide()).toEqual({ position: 'bottom-left' })
})

test('beside the open chat’s column (0.1.4) it opens at the canvas’s top just past the column - where no window lies there', () => {
  for (const name of ['react-flow', 'chat', 'agent-window'])
    document.body.append(Object.assign(document.createElement('div'), { className: name }))
  const at: Record<string, [number, number, number, number]> = {
    '.react-flow': [0, 0, 1376, 800],
    '.chat': [0, 0, 420, 800],
  }
  // An agent's window at the top right: not on the right, nor under the column - past it.
  laidOut({ ...at, '.agent-window': [842, 14, 520, 360] })
  expect(saidSide()).toEqual({ position: 'top-left', style: { marginLeft: 428 } })
})

test('dragged by its head it goes where it is put, inside the canvas, and is there again next time; its grip moves it with the arrow keys; Close still closes', async () => {
  laidOut({ '.canvas-said': [600, 58, 360, 200] })
  const onClose = vi.fn()
  const box = () => screen.getByRole('region', { name: 'What was said' })
  const shown = () => (
    <ReactFlowProvider>
      <SaidBox
        position="top-right"
        title="What Coder said"
        said={[said('1', 'wl', 'message', 'Hi')]}
        nameOf={id => id}
        colourOf={() => 'red'}
        right={() => false}
        onClose={onClose}
      />
    </ReactFlowProvider>
  )
  const { unmount } = render(shown())
  const head = box().querySelector('.canvas-said-head')!
  expect(box()).not.toHaveClass('moved')
  fireEvent.pointerDown(head, { pointerId: 1, button: 0, clientX: 700, clientY: 70 })
  fireEvent.pointerMove(head, { pointerId: 1, clientX: 500, clientY: 170 })
  fireEvent.pointerUp(head, { pointerId: 1 })
  expect(box()).toHaveClass('moved')
  // Its left 400px in, its foot 342px up the 700px canvas.
  expect([box().style.getPropertyValue('--x'), box().style.getPropertyValue('--y')]).toEqual(['400px', '342px'])
  // Never out of the canvas.
  fireEvent.pointerDown(head, { pointerId: 2, button: 0, clientX: 700, clientY: 70 })
  fireEvent.pointerMove(head, { pointerId: 2, clientX: 5000, clientY: -5000 })
  fireEvent.pointerUp(head, { pointerId: 2 })
  expect([box().style.getPropertyValue('--x'), box().style.getPropertyValue('--y')]).toEqual(['640px', '500px'])
  unmount()
  render(shown())
  expect(box().style.getPropertyValue('--x')).toBe('640px')
  fireEvent.keyDown(within(box()).getByRole('button', { name: 'Move this box' }), { key: 'ArrowDown' })
  expect(box().style.getPropertyValue('--y')).toBe('484px')
  await userEvent.click(within(box()).getByRole('button', { name: 'Close what was said' }))
  expect(onClose).toHaveBeenCalled()
  expect(box().style.getPropertyValue('--y')).toBe('484px')
})
