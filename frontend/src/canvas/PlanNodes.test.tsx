import { render, screen } from '@testing-library/react'
import { type Node, type NodeProps, ReactFlowProvider } from '@xyflow/react'
import { expect, test } from 'vitest'
import { GoalNode, StepNode } from './PlanNodes'
import type { GoalData, StepData } from './planMap'

const shown = (over: Partial<StepData>) => {
  const data: StepData = {
    n: 1,
    name: 'A page to add them',
    look: 'wait',
    row: 0,
    agent: null,
    team: [],
    shared: [],
    line: 'Not begun',
    lost: false,
    tries: [],
    more: 0,
    running: false,
    ...over,
  }
  render(
    <ReactFlowProvider>
      <StepNode {...({ data } as unknown as NodeProps<Node<StepData & Record<string, unknown>>>)} />
    </ReactFlowProvider>,
  )
}
const LONG =
  'A page to add an address, to change it and to take it away again, for guests and for those who are signed in too'
const coder = { id: 'a', name: 'Coder', model: null, since: null, until: null }

test('a long name is whole under the pointer, and to who hears the page', () => {
  shown({ name: LONG, look: 'run', running: true, line: 'Reads', agent: coder })
  expect(screen.getByText(LONG)).toHaveAttribute('title', LONG)
  expect(screen.getByRole('button', { name: new RegExp(LONG) })).toBeVisible()
  // (What it does now has room for its second line before there is one.)
  expect(screen.getByText('Reads')).toHaveClass('step-live')
})

test('how a point is known stands on a line of its own, whatever mark the point ends with', () => {
  const points = [
    { point: 'Products sort by unit price.', met: true, shown_by: 'The kept sorted() does it' },
    { point: 'It fits a phone', met: false },
  ]
  render(
    <ReactFlowProvider>
      <GoalNode
        {...({ data: { points, over: true } } as unknown as NodeProps<Node<GoalData & Record<string, unknown>>>)}
      />
    </ReactFlowProvider>,
  )
  expect(screen.getByText('The kept sorted() does it')).toHaveClass('plan-shown')
  expect(screen.getByText('Not shown')).toHaveClass('plan-shown')
  expect(screen.queryByText(/\.,/)).toBeNull()
})

test('agents side by side on a step each stand in its box, with what they do', () => {
  const mate = (name: string, line: string) => ({ ...coder, id: name, name, line })
  const team = [mate('Coder', 'Writes order.js'), mate('Coder 2', 'Reads app.js')]
  shown({ look: 'run', agent: coder, team, line: 'Writes order.js', running: true })
  expect(screen.getByRole('button')).toHaveTextContent(/Coder.*Writes order\.js.*Coder 2.*Reads app\.js/)
  expect(screen.getAllByText('Writes order.js')).toHaveLength(1)
})

test('a score is said in two places at most, and what went wrong under a tick is not green', () => {
  const way = { name: 'Coder', atWork: false, taken: true }
  shown({ look: 'done', tries: [{ ...way, score: 0.8333333333333334 }], line: 'Coder taken, 0.83' })
  expect(screen.getByText('0.83')).toBeVisible()
  shown({ look: 'done', lost: true, line: 'Failed: boom' })
  expect(screen.getByText('Failed: boom').parentElement).toHaveClass('plan-step-lost')
})
