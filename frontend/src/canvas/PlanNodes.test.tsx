import { fireEvent, render, screen } from '@testing-library/react'
import { type Node, type NodeProps, ReactFlowProvider } from '@xyflow/react'
import { expect, test, vi } from 'vitest'
import { GoalNode, StepNode } from './PlanNodes'
import type { GoalData, StepData } from './planMap'
import { NodeActions } from './toggleGroup'

const step = (over: Partial<StepData>) => {
  const data: StepData = {
    n: 1,
    name: 'A page to add them',
    look: 'wait',
    row: 0,
    team: [],
    back: [],
    shared: [],
    line: 'Not begun',
    said: over.line ?? 'Not begun',
    lost: false,
    tries: [],
    more: 0,
    gone: [],
    running: false,
    ...over,
  }
  return (
    <ReactFlowProvider>
      <StepNode {...({ data } as unknown as NodeProps<Node<StepData & Record<string, unknown>>>)} />
    </ReactFlowProvider>
  )
}
const shown = (over: Partial<StepData>) => render(step(over))
const LONG =
  'A page to add an address, to change it and to take it away again, for guests and for those who are signed in too'
const coder = {
  id: 'a',
  name: 'Coder',
  model: null,
  since: null,
  until: null,
  line: 'Reads',
  look: 'run' as const,
  under: 0,
}

test('a long name is whole under the pointer, and to who hears the page', () => {
  shown({ name: LONG, look: 'run', running: true, line: 'Reads', said: '', team: [coder] })
  expect(screen.getByText(LONG)).toHaveAttribute('title', LONG)
  expect(screen.getByRole('button', { name: new RegExp(LONG) })).toBeVisible()
  expect(screen.getByText('Reads')).toBeVisible()
})

test('how a point is known stands on a line of its own, whatever mark the point ends with', () => {
  const points = [
    { point: 'Products sort by unit price.', met: true, shown_by: 'The kept sorted() does it' },
    { point: 'It fits a phone', met: false },
  ]
  render(
    <ReactFlowProvider>
      <GoalNode
        {...({ data: { points, over: true, found: [] } } as unknown as NodeProps<
          Node<GoalData & Record<string, unknown>>
        >)}
      />
    </ReactFlowProvider>,
  )
  expect(screen.getByText('The kept sorted() does it')).toHaveClass('plan-shown')
  expect(screen.getByText('Not shown')).toHaveClass('plan-shown')
  expect(screen.queryByText(/\.,/)).toBeNull()
})

test('a step’s agents are boxes of their own under it: pressed, their window opens, not the step', () => {
  const mate = (name: string, line: string) => ({ ...coder, id: name, name, line })
  const openAgent = vi.fn()
  const pressed = vi.fn()
  render(
    // eslint-disable-next-line jsx-a11y/no-static-element-interactions, jsx-a11y/click-events-have-key-events
    <div onClick={pressed}>
      <NodeActions.Provider value={{ openAgent }}>
        {step({ look: 'run', team: [mate('Coder', 'Writes order.js'), mate('Coder 2', 'Reads app.js')], said: '' })}
      </NodeActions.Provider>
    </div>,
  )
  const [own, first, second] = screen.getAllByRole('button')
  expect(own).not.toHaveTextContent('Coder')
  expect(first).toHaveTextContent(/Coder.*Writes order\.js/)
  expect(second).toHaveTextContent(/Coder 2.*Reads app\.js/)
  fireEvent.click(second)
  expect(openAgent.mock.calls).toEqual([['Coder 2']])
  expect(pressed).not.toHaveBeenCalled()
})

test('one an agent opened stands further in, on a line from that one’s foot; the next beside it hangs on the last beside it', () => {
  const { container } = shown({
    team: [0, 1, 2, 1, 0].map((under, i) => ({ ...coder, id: `a${i}`, name: `A${i}`, under })),
  })
  const styles = Array.from(container.querySelectorAll<HTMLElement>('.step-agent'), one => [
    one.style.getPropertyValue('--under'),
    one.style.getPropertyValue('--up'),
  ])
  expect(styles).toEqual([
    ['0', '10px'],
    ['1', '10px'],
    ['2', '10px'],
    ['1', '94px'],
    ['0', '210px'],
  ])
})

test('what one of a step’s agents found and to whom it went back is said at its box, moving while it is mended', () => {
  const mate = (id: string) => ({ ...coder, id, name: id })
  const back = (from: string, found: number, active: boolean, past?: string) => ({
    from,
    to: 'Coder',
    found,
    active,
    past,
    said: `${found} on the way`,
    look: past ? ('done' as const) : ('mending' as const),
  })
  const { container } = shown({
    team: ['Coder', 'Tester', 'Reviewer', 'Tester 2'].map(mate),
    back: [back('Tester', 3, false), back('Reviewer', 1, true), back('Tester 2', 2, false, '2 findings, then 1')],
  })
  expect(
    Array.from(container.querySelectorAll('.step-back-count'), one => [one.textContent, one.getAttribute('title')]),
  ).toEqual([
    ['33 on the way, back to Coder', '3 on the way, back to Coder'],
    ['11 on the way, back to Coder', '1 on the way, back to Coder'],
    ['22 findings, then 1, back to Coder', '2 findings, then 1, back to Coder'],
  ])
  expect(container.querySelectorAll('.step-back-past')).toHaveLength(1)
  expect(container.querySelectorAll('.step-back-tip')).toHaveLength(3)
  expect(container.querySelectorAll('.step-back-run')).toHaveLength(1)
})

test('what an agent found has its mark on its box, and on the step it went on from', () => {
  const agent = { id: 'T', model: null, since: null, until: null, look: 'done' as const, under: 0 }
  shown({
    look: 'begun',
    team: [
      {
        ...agent,
        name: 'Tester',
        line: '1 of 3 mended · looked 2 times',
        found: 'mending',
        looks: 'Looked 2 times: 2, then 3',
      },
    ],
    gone: [{ id: 'R', name: 'Reviewer', to: 3, line: '1 finding, mended', found: 'done' }],
  })
  const box = screen.getByRole('button', { name: /Tester.*Being mended.*1 of 3 mended/ })
  expect(box.querySelector('.step-said')).toHaveAttribute('title', 'Looked 2 times: 2, then 3')
  expect(screen.getByRole('img', { name: 'Being mended' }).querySelector('svg')).toHaveClass('spin')
  expect(screen.getByRole('button', { name: /Reviewer.*Dealt with.*1 finding, mended/ })).toHaveClass('plan-step')
})

test('a score is said in two places at most, and what went wrong under a tick is not green', () => {
  const way = { name: 'Coder', atWork: false, taken: true }
  shown({ look: 'done', tries: [{ ...way, score: 0.8333333333333334 }], line: 'Coder taken, 0.83' })
  expect(screen.getByText('0.83')).toBeVisible()
  shown({ look: 'done', lost: true, line: 'Failed: boom' })
  expect(screen.getByText('Failed: boom').parentElement).toHaveClass('plan-step-lost')
})
