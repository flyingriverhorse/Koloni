import { render, screen } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import type { Message } from '../api/types'
import { agent, assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn(), onDecideCommand: vi.fn() }

// `planning_mixin.STARTED_BY`, as tests/test_start_plan.py has it.
const PLAN =
  'The Orchestrator took your message "yes, go ahead" as your yes to the plan, so its work starts. If you did not mean that, press Stop.'
const DESIGN =
  'The Orchestrator took your message "fine\nbut in blue" as your yes to the design, so its work starts from the plan as it changed it, which stands on the card above. If you did not mean that, press Stop.'
const ASKED =
  'The Orchestrator took your message "why is there a step 3?", with your answer "Yes" to "Shall I start?", as your yes to the plan, so its work starts. If you did not mean that, press Stop.'
const WRITTEN = 'The approved plan is in the project: .koloni/plans/2026-12-30-hello.md'

const said = (id: string, content: string): Message => ({
  ...assistantMessage(id, 'r', content),
  role: 'koloni',
  agent_id: null,
})

test.each([
  ['running', PLAN],
  ['running', DESIGN],
  ['completed', PLAN],
  ['completed', DESIGN],
  ['completed', ASKED],
  ['cancelled', PLAN],
] as const)('a message read as your yes to a plan stands open over the steps (%s)', (status, line) => {
  const over = status !== 'running'
  const state = convState({
    runs: [run('r', status, over ? { ended_at: '2026-10-05T10:00:32Z' } : {})],
    agents: [agent('r', status)],
    messages: [
      userMessage('r', 'Approved the plan'),
      said('k1', line),
      said('k2', WRITTEN),
      assistantMessage('m', 'r', 'I read it first.'),
      assistantMessage('m2', 'r', 'It greets twice.'),
    ],
    toolCalls: [toolCall('1', 'r', 'read_file', 'succeeded', '{"path":"a.py"}', { message_id: 'm' })],
  })
  const { container } = render(<MessageList {...handlers} state={state} />)
  const shown = screen.getByText((_, el) => el?.getAttribute('role') === 'note' && el.textContent === line)
  expect(shown.closest('details')).toBeNull()
  const steps = screen.getByText('I read it first.')
  expect(shown.compareDocumentPosition(steps) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  // Over, the steps are folded - and KOLONİ's other line of the work with them.
  const fold = container.querySelector('details.turn-steps')
  expect(!!fold).toBe(over)
  if (fold) expect(fold).toContainElement(steps)
  if (fold) expect(fold.textContent).toContain('The approved plan is in the project')
})
