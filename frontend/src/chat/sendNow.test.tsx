import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { resetStoreForTests, useApp } from '../state/store'
import { agent, convState, question, run } from '../test-fixtures'
import { Composer } from './Composer'

afterEach(() => {
  resetStoreForTests()
  vi.unstubAllGlobals()
})

const props = {
  running: true,
  permissionMode: 'full_auto' as const,
  onSend: vi.fn().mockResolvedValue(null),
  onStop: vi.fn(),
  onPermissionMode: vi.fn(),
}

test('while a turn runs, Send now is Enter’s and goes into the turn; After this turn queues; with no turn, Send alone', async () => {
  const onSend = vi.fn().mockResolvedValue(null)
  const { rerender } = render(<Composer {...props} onSend={onSend} />)
  const box = screen.getByLabelText('Message')
  expect(box).toHaveAttribute('placeholder', 'Write to the Orchestrator - it reads it while it answers…')
  const now = screen.getByRole('button', { name: 'Send now' })
  const later = screen.getByRole('button', { name: 'After this answer' })
  expect(now).toHaveAttribute('title', 'Send now: the Orchestrator reads it while it answers')
  expect(later).toHaveAttribute('title', 'After this answer: it waits in the queue and gets an answer of its own')
  await userEvent.type(box, 'how is it going?{Enter}')
  expect(onSend).toHaveBeenLastCalledWith('how is it going?', false, undefined, undefined, true)
  await userEvent.type(box, 'then this')
  await userEvent.click(later)
  expect(onSend).toHaveBeenLastCalledWith('then this', false)
  await userEvent.type(box, 'and now')
  await userEvent.click(now)
  expect(onSend).toHaveBeenLastCalledWith('and now', false, undefined, undefined, true)
  expect(screen.queryByRole('status', { name: /Queued/ })).toBeNull()
  rerender(<Composer {...props} running={false} onSend={onSend} />)
  expect(screen.getByRole('button', { name: 'Send' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'After this answer' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'Send now' })).toBeNull()
})

test('while the Orchestrator’s question is open, Enter sends the words now - its answer - and After this answer still queues', async () => {
  useApp.setState({
    conv: convState({
      runs: [run('r', 'waiting_approval')],
      agents: [agent('r', 'waiting')],
      questions: [question('q', 'r')],
    }),
  })
  const onSend = vi.fn().mockResolvedValue(null)
  render(<Composer {...props} scope="c" onSend={onSend} />)
  await userEvent.type(screen.getByLabelText('Message'), 'finalWord please.{Enter}')
  expect(onSend).toHaveBeenLastCalledWith('finalWord please.', false, undefined, undefined, true)
  await userEvent.type(screen.getByLabelText('Message'), 'then the docs')
  await userEvent.click(screen.getByRole('button', { name: 'After this answer' }))
  expect(onSend).toHaveBeenLastCalledWith('then the docs', false)
})

test('a word sent now that the turn does not take waits in the queue, and the box says why under it', async () => {
  const onSend = vi.fn().mockResolvedValue('this answer takes no message now (it writes a plan)')
  render(<Composer {...props} onSend={onSend} />)
  await userEvent.type(screen.getByLabelText('Message'), 'one more thing{Enter}')
  expect(await screen.findByText('Queued: this answer takes no message now (it writes a plan)')).toHaveAttribute(
    'role',
    'status',
  )
  // (The next word sent says its own.)
  onSend.mockResolvedValueOnce(null)
  await userEvent.type(screen.getByLabelText('Message'), 'more{Enter}')
  expect(screen.queryByText(/^Queued:/)).toBeNull()
})

test('the store sends now: true and gives back why it was queued', async () => {
  const posted = vi.fn(
    async () =>
      new Response(JSON.stringify({ message: {}, run: {}, queued_why: 'the answer was ending' }), {
        status: 201,
        headers: { 'Content-Type': 'application/json' },
      }),
  )
  vi.stubGlobal('fetch', posted)
  useApp.setState({ conv: convState({ runs: [run('r', 'running')] }) })
  expect(await useApp.getState().send('hi', { now: true })).toBe('the answer was ending')
  expect(posted).toHaveBeenCalledWith(
    '/api/conversations/c/messages',
    expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ content: 'hi', now: true, shown_level: 'full_auto' }),
    }),
  )
})
