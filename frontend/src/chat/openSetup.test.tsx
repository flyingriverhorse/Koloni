import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Agent, Provider } from '../api/types'
import { agent, convState, run, userMessage } from '../test-fixtures'
import { MessageList } from './MessageList'

test('an answer that failed as its CLI is not signed in, or not installed, opens that CLI’s Setup; another failure, or a key refused, does not', async () => {
  const onSetup = vi.fn()
  const failed = (failure: Agent['failure'], over: Partial<Provider>) =>
    render(
      <MessageList
        onRemoveQueued={vi.fn()}
        onOpenChange={vi.fn()}
        onDecide={vi.fn()}
        onSetup={onSetup}
        providers={[{ id: 'p7', name: 'Local', kind: 'claude_cli', base_url: null, ...over } as Provider]}
        state={convState({
          runs: [run('r', 'failed', { error: 'Claude Code reported an error: Not logged in' })],
          messages: [userMessage('r', 'do it')],
          agents: [agent('r', 'failed', { failure })],
        })}
      />,
    )
  failed('signed_out', {})
  await userEvent.click(within(screen.getByRole('alert')).getByRole('button', { name: 'Open Setup' }))
  expect(onSetup).toHaveBeenCalledExactlyOnceWith('p7')
  // One not installed opens it too, also on a model server of the user's own: the command is needed there as well.
  for (const over of [{}, { base_url: 'http://127.0.0.1:8080/v1' }]) {
    cleanup()
    failed('not_installed', over)
    expect(screen.getByText('Install it, or check its path in the provider.')).toBeInTheDocument()
    await userEvent.click(within(screen.getByRole('alert')).getByRole('button', { name: 'Open Setup' }))
  }
  expect(onSetup).toHaveBeenCalledTimes(3)
  for (const [failure, over] of [
    ['other', {}],
    ['signed_out', { kind: 'anthropic' }],
    ['signed_out', { base_url: 'http://127.0.0.1:8080/v1' }],
    // (One KOLONİ no longer runs: its window has no Setup.)
    ['signed_out', { off_why: 'Qoder is no longer supported' }],
  ] as const) {
    cleanup()
    failed(failure, over)
    expect(screen.getByRole('alert')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Open Setup' })).toBeNull()
  }
})
