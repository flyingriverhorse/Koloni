import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api, ApiError } from '../api/client'
import type { Message } from '../api/types'
import { assistantMessage, convState, run, toolCall, userMessage } from '../test-fixtures'
import { useApp } from '../state/store'
import { MessageList } from './MessageList'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

type Learning = NonNullable<Message['learning']>
const line = (content: string, status: Learning['status'], undo = false) => ({
  ...assistantMessage('l1', 'a', content),
  role: 'koloni' as const,
  learning: { knowledge_id: 'k1', topic: 'Pay', status, undo },
})

/** The line in its chat, its answer over: what else its turn did is folded. */
const shown = (message: Message, onSource = vi.fn()) => {
  const state = convState({
    runs: [run('a', 'completed')],
    messages: [
      userMessage('a', 'learn ornek.com/docs'),
      assistantMessage('m1', 'a', 'Let me start it.'),
      message,
      assistantMessage('m2', 'a', 'I am learning it.'),
    ],
    toolCalls: [toolCall('t1', 'a', 'learn_source', 'succeeded', '{"source":"ornek.com/docs"}', { message_id: 'm1' })],
  })
  render(
    <MessageList
      state={state}
      onRemoveQueued={vi.fn()}
      onOpenChange={vi.fn()}
      onDecide={vi.fn()}
      onSource={onSource}
    />,
  )
  return onSource
}

test('a learning at work stands in sight after its answer, with how far it is and its Stop', async () => {
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined)
  shown(line('Learning Örnek fiyatları · 7 of 24 pages', 'learning'))
  expect(screen.getByText(/Learning Örnek fiyatları · 7 of 24 pages/)).toBeVisible()
  expect(screen.queryByRole('button', { name: /^See/ })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: /^Stop: Learning Örnek fiyatları/ }))
  expect(post).toHaveBeenCalledWith('/learnings/l1/stop')
})

test('learned: See opens its card, Undo takes it out, and a refusal is said', async () => {
  const post = vi.spyOn(api, 'post').mockRejectedValue(new ApiError(409, 'Pay was changed since'))
  vi.spyOn(api, 'get').mockResolvedValue([{ knowledge: { id: 'k1' } }])
  useApp.setState({ projectId: 'p', knowledge: [] })
  const onSource = shown(line('Learned Pay, 24 pages', 'learned', true))
  await userEvent.click(screen.getByRole('button', { name: 'See Pay' }))
  await waitFor(() => expect(onSource).toHaveBeenCalledWith('k1'))
  // (Sources, open since before it was learned, has it too.)
  expect(useApp.getState().knowledge).toHaveLength(1)
  await userEvent.click(screen.getByRole('button', { name: 'Undo learning Pay' }))
  expect(post).toHaveBeenCalledWith('/learnings/l1/undo')
  expect(await screen.findByRole('alert')).toHaveTextContent('Pay was changed since')
})

test('See of a source removed since says so, and opens no other', async () => {
  vi.spyOn(api, 'get').mockRejectedValue(new ApiError(404, 'knowledge not found'))
  const onSource = shown(line('Learned Pay, 24 pages', 'learned'))
  await userEvent.click(screen.getByRole('button', { name: 'See Pay' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Pay was removed from Memory › Sources')
  expect(onSource).not.toHaveBeenCalled()
})

test.each([
  ['learned', 'Learned Pay, 24 pages', ['See']],
  ['failed', 'Not learned: the site did not answer', ['See']],
  ['stopped', 'Pay: stopped by you', ['See']],
  ['undone', 'Learned Pay, 24 pages', []],
] as const)('%s, with no Undo: %s', (status, said, buttons) => {
  shown(line(said, status))
  const drawn = screen
    .getByText(new RegExp(`^${said}${status === 'undone' ? ' · undone' : ''}`))
    .closest('[role=note]')!
  expect(Array.from(drawn.querySelectorAll('button'), one => one.textContent)).toEqual(buttons)
})
