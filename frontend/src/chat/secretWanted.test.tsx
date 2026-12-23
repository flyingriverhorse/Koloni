import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { api } from '../api/client'
import { ChangeActions } from '../changes/ChangeActions'
import { agent, assistantMessage, convState, fileChange, run, toolCall, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

const handlers = { onRemoveQueued: vi.fn(), onOpenChange: vi.fn(), onDecide: vi.fn() }
const STARTED = { message_id: 'm', started_at: '2026-10-05T10:00:02Z' }

test('a secret is typed on a hidden card and sent once: its value is nowhere on the page, before or after', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  const state = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r', 'running', { name: 'Lead' })],
    messages: [userMessage('r', 'go'), assistantMessage('m', 'r', '')],
    toolCalls: [
      toolCall('1', 'r', 'ask_secret', 'pending', '{"name":"STRIPE_API_KEY","why":"to charge the test card"}', STARTED),
    ],
  })
  const { container } = render(<MessageList {...handlers} state={state} />)
  expect(screen.getByText(/asks for/)).toHaveTextContent('Orchestrator asks for STRIPE_API_KEY')
  expect(screen.getByText('“to charge the test card”')).toBeInTheDocument()
  const field = screen.getByLabelText('Value of STRIPE_API_KEY')
  expect(field).toHaveAttribute('type', 'password')
  expect(field).toHaveAttribute('autocomplete', 'new-password')
  await userEvent.type(field, 'plain-words-given')
  expect(container.innerHTML).not.toContain('plain-words-given')
  await userEvent.click(screen.getByRole('button', { name: 'Give' }))
  expect(post).toHaveBeenLastCalledWith('/tool-calls/1/secret', { value: 'plain-words-given' })
  expect(field).toHaveValue('')
  await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
  expect(post).toHaveBeenLastCalledWith('/tool-calls/1/secret', { value: null })
  post.mockRestore()
})

// (0.2.1's k-yol-kartsiz: KOLONİ's own file tools ask Full auto's judge, no card - their row says what KOLONİ saw)
test('a file step the judge was asked of says on its row what KOLONİ saw, and how it ended', () => {
  const saw =
    "KOLONİ saw: it is Codex's settings for this whole computer: changing it affects every project. KOLONİ's judge let it through: The user asked for it."
  const state = convState({
    runs: [run('r', 'completed')],
    agents: [agent('r', 'completed', { name: 'Lead' })],
    messages: [userMessage('r', 'go'), assistantMessage('m', 'r', 'done')],
    toolCalls: [
      toolCall('1', 'r', 'read_file', 'succeeded', '{"path":"C:/Users/me/.codex/config.toml"}', {
        ...STARTED,
        why_asked: saw,
        result: 'model = "o"',
      }),
    ],
  })
  render(<MessageList {...handlers} state={state} />)
  expect(screen.getByText(saw)).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Allow once' })).not.toBeInTheDocument()
})

test('a change outside the project says so', () => {
  render(
    <ChangeActions
      change={fileChange('f', 'r', { path: 'C:\\work\\api\\app.py', status: 'applied' })}
      onDecide={vi.fn()}
    />,
  )
  expect(screen.getByText('outside the project')).toBeInTheDocument()
})
