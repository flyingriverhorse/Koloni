import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { AllowedCommand } from '../api/types'
import { useApp } from '../state/store'
import { conversation, convState } from '../test-fixtures'
import { OpenedSettings } from '../test-settings'
import { ChatRuns } from './ChatRuns'

const rule = { id: 'r1', conversation_id: 'c', prefix: 'npm test', danger: '', created_at: 't' } as AllowedCommand

afterEach(() => useApp.setState({ conv: null, settingsAsked: null }))

function open(over: Partial<typeof conversation> = {}) {
  useApp.setState({ conv: convState({ conversation: { ...conversation, ...over }, allowedCommands: [rule] }) })
}

test('a chat with no folder: its window holds what runs without asking in it, each removed at once; ✕ and Esc close it (0.1.11)', async () => {
  open({ project_id: null })
  const removeRule = vi.fn().mockResolvedValue(undefined)
  useApp.setState({ removeRule })
  const onClose = vi.fn()
  render(<ChatRuns onClose={onClose} />)
  const window = screen.getByRole('dialog', { name: 'Runs without asking in this chat' })
  expect(window).toHaveAttribute('aria-modal', 'true')
  expect(window).toHaveFocus()
  const list = within(window).getByRole('region', { name: 'Runs without asking' })
  expect(list).toHaveTextContent('npm test')
  await userEvent.click(within(list).getByRole('button', { name: 'Remove rule npm test' }))
  expect(removeRule).toHaveBeenCalledWith('r1')
  // Nothing else of the chat's: no page scripts, no way to Settings - those are over a page's preview and on the rail.
  expect(screen.queryByLabelText('Page scripts')).toBeNull()
  expect(screen.queryByRole('button', { name: 'Settings' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Close' }))
  await userEvent.keyboard('{Escape}')
  expect(onClose).toHaveBeenCalledTimes(2)
})

test('⚙ of a chat with no folder - its ask for the Project page - opens this window; a place of Settings asked over it hides it', () => {
  open({ project_id: null })
  render(<OpenedSettings folder={null} />)
  act(() => useApp.getState().askSettings('project'))
  expect(screen.getByRole('dialog', { name: 'Runs without asking in this chat' })).toBeVisible()
  act(() => useApp.getState().askSettings('limits'))
  expect(screen.queryByRole('dialog', { name: 'Runs without asking in this chat' })).toBeNull()
})

test('Esc from something over the window - Ctrl+K’s box - is that one’s own: the window stays; Tab stays in the window', async () => {
  open({ project_id: null })
  const onClose = vi.fn()
  render(
    <>
      <ChatRuns onClose={onClose} />
      <input aria-label="Over it" />
    </>,
  )
  screen.getByLabelText('Over it').focus()
  await userEvent.keyboard('{Escape}')
  expect(onClose).not.toHaveBeenCalled()
  // (Tab from its last control goes back to its first)
  const window = screen.getByRole('dialog', { name: 'Runs without asking in this chat' })
  const last = Array.from(window.querySelectorAll<HTMLElement>('button:not([disabled]), input, select')).at(-1)!
  last.focus()
  expect(last).toHaveFocus()
  await userEvent.tab()
  expect(window.contains(document.activeElement)).toBe(true)
})

test('a chat with a folder has no such window: its rules are on its Project page', () => {
  open()
  const { container } = render(<ChatRuns onClose={vi.fn()} />)
  expect(container).toBeEmptyDOMElement()
})
