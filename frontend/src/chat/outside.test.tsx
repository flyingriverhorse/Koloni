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
  const { container } = render(<MessageList {...handlers} state={state} onDecideRole={vi.fn()} />)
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

test('a path outside the project is asked for under its call: once, for its folder, or not', async () => {
  const onDecideRole = vi.fn().mockResolvedValue(undefined)
  const state = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r', 'running', { name: 'Lead' })],
    messages: [userMessage('r', 'go'), assistantMessage('m', 'r', '')],
    toolCalls: [
      // (the folder: where the path really leads, a link followed)
      toolCall('1', 'r', 'read_file', 'pending', '{"path":"C:\\\\x\\\\notes.md"}', {
        ...STARTED,
        outside_folder: 'D:\\real',
      }),
      // not started yet: one of a batch, waiting its turn - nothing is asked
      toolCall('2', 'r', 'read_file', 'pending', '{"path":"C:\\\\y\\\\a.md"}', { message_id: 'm' }),
      // in a folder not there yet: it can be allowed once only
      toolCall('3', 'r', 'write_file', 'pending', '{"path":"C:\\\\new\\\\a.md"}', STARTED),
    ],
  })
  render(<MessageList {...handlers} state={state} onDecideRole={onDecideRole} />)
  expect(screen.getByText(/wants to read/)).toHaveTextContent(
    'Orchestrator wants to read C:\\x\\notes.md, outside the project',
  )
  expect(screen.getAllByRole('button', { name: 'Allow once' })).toHaveLength(2)
  expect(screen.getAllByRole('button', { name: /Allow reading this folder/ })).toHaveLength(1)
  await userEvent.click(screen.getAllByRole('button', { name: 'Allow once' })[0])
  expect(onDecideRole).toHaveBeenLastCalledWith('1', 'approve', 'once')
  await userEvent.click(screen.getByRole('button', { name: 'Allow reading this folder: D:\\real' }))
  expect(onDecideRole).toHaveBeenLastCalledWith('1', 'approve', 'folder')
  await userEvent.click(screen.getAllByRole('button', { name: 'Reject' })[0])
  expect(onDecideRole).toHaveBeenLastCalledWith('1', 'reject')
})

test('a secret file in the project is asked for with the reason the backend gives: once, or not', async () => {
  const onDecideRole = vi.fn().mockResolvedValue(undefined)
  const why = "This is a secret file (keys, passwords): reading it sends what it holds to the model's provider."
  const state = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r', 'running', { name: 'Lead' })],
    messages: [userMessage('r', 'go'), assistantMessage('m', 'r', '')],
    toolCalls: [toolCall('1', 'r', 'read_file', 'pending', '{"path":".env"}', { ...STARTED, why_asked: why })],
  })
  render(<MessageList {...handlers} state={state} onDecideRole={onDecideRole} />)
  expect(screen.getByText(/wants to read/)).toHaveTextContent('Orchestrator wants to read .env')
  expect(screen.getByText(why)).toBeInTheDocument()
  expect(screen.queryByText(/outside the project/)).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /this folder/ })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Allow once' }))
  expect(onDecideRole).toHaveBeenLastCalledWith('1', 'approve', 'once')
  await userEvent.click(screen.getByRole('button', { name: 'Reject' }))
  expect(onDecideRole).toHaveBeenLastCalledWith('1', 'reject')
})

// (0.2.1's k-yol-kartsiz: KOLONİ's own file tools ask Full auto's judge, no card - their row says what KOLONİ saw)
test('a file step the judge was asked of says on its row what KOLONİ saw, and how it ended', () => {
  const saw =
    "KOLONİ saw: it is Codex's settings for this whole computer: changing it affects every project, and it may hold API keys. KOLONİ's judge let it through: The user asked for it."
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

test('a change to a secret file is asked for as a change, and the card does not promise more than it holds', () => {
  const why = "This is a secret file (keys, passwords): reading it sends what it holds to the model's provider."
  const state = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r', 'running', { name: 'Lead' })],
    messages: [userMessage('r', 'go'), assistantMessage('m', 'r', '')],
    toolCalls: [toolCall('1', 'r', 'edit_file', 'pending', '{"path":".env"}', { ...STARTED, why_asked: why })],
  })
  render(<MessageList {...handlers} state={state} />)
  expect(screen.getByText(/wants to change/)).toHaveTextContent('Orchestrator wants to change .env')
  expect(screen.getByText(/script that does not name the file can still read it/)).toBeInTheDocument()
})

test('a change asks to open its folder to changes; a command names the folder it reaches', () => {
  const state = convState({
    runs: [run('r', 'waiting_approval')],
    agents: [agent('r', 'running', { name: 'Lead' })],
    messages: [userMessage('r', 'go'), assistantMessage('m', 'r', '')],
    toolCalls: [
      toolCall('1', 'r', 'edit_file', 'pending', '{"path":"D:/w/a.md"}', { ...STARTED, outside_folder: 'D:\\w' }),
      toolCall('2', 'r', 'run_command', 'pending', '{"command":"type D:/shelf/a.md"}', {
        ...STARTED,
        outside_folder: 'D:\\shelf',
      }),
    ],
  })
  render(<MessageList {...handlers} state={state} onDecideRole={vi.fn()} />)
  expect(screen.getByRole('button', { name: 'Allow changes in this folder: D:\\w' })).toBeInTheDocument()
  expect(screen.getByText(/wants to run a command/)).toHaveTextContent(
    'Orchestrator wants to run a command that reaches D:\\shelf, outside the project',
  )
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
