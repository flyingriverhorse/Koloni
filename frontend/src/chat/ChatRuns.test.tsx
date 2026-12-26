import { act, render, screen, within } from '@testing-library/react'
import { useState } from 'react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import type { AllowedWeb } from '../api/types'
import { useApp } from '../state/store'
import { conversation, convState } from '../test-fixtures'
import { OpenedSettings } from '../test-settings'
import { ChatRuns } from './ChatRuns'

const rule = {
  id: 'r1',
  conversation_id: 'c',
  project_id: null,
  kind: 'search',
  host: null,
  ask_first: false,
  created_at: 't',
} as AllowedWeb

afterEach(() => useApp.setState({ conv: null, settingsAsked: null }))

function open(over: Partial<typeof conversation> = {}) {
  useApp.setState({ conv: convState({ conversation: { ...conversation, ...over }, allowedWeb: [rule] }) })
}

test('a chat with no folder: its window holds what runs without asking in it, each removed at once; ✕ and Esc close it (0.1.11)', async () => {
  open({ project_id: null })
  const removeWebRule = vi.fn().mockResolvedValue(undefined)
  useApp.setState({ removeWebRule })
  const onClose = vi.fn()
  render(<ChatRuns onClose={onClose} />)
  const window = screen.getByRole('dialog', { name: 'Runs without asking in this chat' })
  expect(window).toHaveAttribute('aria-modal', 'true')
  expect(window).toHaveFocus()
  const list = within(window).getByRole('region', { name: 'Runs without asking' })
  expect(list).toHaveTextContent('search the web')
  await userEvent.click(within(list).getByRole('button', { name: 'Remove rule search the web (covers nothing now)' }))
  expect(removeWebRule).toHaveBeenCalledWith('r1')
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
      <div role="dialog" aria-label="Go to">
        <input aria-label="Over it" />
      </div>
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

// (0.2.1's k-ag-kartsiz: no host to GET is added - a bare GET needs no rule)
test.each([['a site to open', 'Allow a site']])(
  'typed and not added yet - %s - closing the window asks first: ✕, Esc, a click beside it; Keep editing keeps it',
  async (_, label) => {
    open({ project_id: null })
    const onClose = vi.fn()
    render(<ChatRuns onClose={onClose} />)
    await userEvent.type(screen.getByLabelText(label), 'docs.test')
    const asked = () => screen.getByRole('alertdialog', { name: 'Close without saving what you changed?' })
    for (const close of [
      () => userEvent.click(screen.getByRole('button', { name: 'Close' })),
      () => userEvent.keyboard('{Escape}'),
      () => userEvent.pointer({ keys: '[MouseLeft]', target: document.querySelector('.modal-back')! }),
    ]) {
      await close()
      await userEvent.click(within(asked()).getByRole('button', { name: 'Keep editing' }))
      expect(screen.getByLabelText(label)).toHaveValue('docs.test')
    }
    expect(onClose).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Close' }))
    await userEvent.click(within(asked()).getByRole('button', { name: 'Close without saving' }))
    expect(onClose).toHaveBeenCalledOnce()
  },
)

test('a rule removed takes the focus with it: Tab comes back into the window, and one Esc closes the window alone - not a panel behind it that hears Esc with the focus nowhere', async () => {
  open({ project_id: null })
  useApp.setState({
    removeWebRule: vi.fn(async () => useApp.setState(s => ({ conv: { ...s.conv!, allowedWeb: [] } }))),
  })
  const behind = vi.fn((event: KeyboardEvent) => event.key === 'Escape' && document.activeElement === document.body)
  document.addEventListener('keydown', behind)
  try {
    const onClose = vi.fn()
    render(
      <>
        <button type="button">Behind</button>
        <ChatRuns onClose={onClose} />
      </>,
    )
    const window = screen.getByRole('dialog', { name: 'Runs without asking in this chat' })
    await userEvent.click(
      within(window).getByRole('button', { name: 'Remove rule search the web (covers nothing now)' }),
    )
    expect(document.activeElement).toBe(document.body)
    await userEvent.tab()
    expect(window.contains(document.activeElement)).toBe(true)
    await userEvent.tab({ shift: true })
    await userEvent.tab({ shift: true })
    expect(window.contains(document.activeElement)).toBe(true)
    within(window).getByRole('button', { name: 'Close' }).focus()
    ;(document.activeElement as HTMLElement).blur()
    await userEvent.keyboard('{Escape}')
    expect(onClose).toHaveBeenCalledOnce()
    expect(behind.mock.results.filter(result => result.value)).toEqual([])
  } finally {
    document.removeEventListener('keydown', behind)
  }
})

test('another plain chat opened closes the window: a site typed for one is never added to the other', async () => {
  open({ project_id: null })
  render(<OpenedSettings folder={null} />)
  act(() => useApp.getState().askSettings('project'))
  await userEvent.type(screen.getByLabelText('Allow a site'), 'one.test')
  act(() => useApp.setState(s => ({ conv: { ...s.conv!, conversation: { ...s.conv!.conversation, id: 'other' } } })))
  expect(screen.queryByRole('dialog', { name: 'Runs without asking in this chat' })).toBeNull()
  // (asked again there: its own, empty)
  act(() => useApp.getState().askSettings('project'))
  expect(screen.getByLabelText('Allow a site')).toHaveValue('')
})

test('closed, the focus goes back to what opened it - where that is gone (its list regrouped), to the open project’s tab', async () => {
  open({ project_id: null })
  function Opener() {
    const [shown, setShown] = useState(true)
    return shown ? (
      <button
        type="button"
        onClick={() => {
          setShown(false)
          useApp.getState().askSettings('project')
        }}
      >
        Open
      </button>
    ) : null
  }
  render(
    <>
      <div className="open-chat-open">
        <button type="button" role="tab">
          demo
        </button>
      </div>
      <Opener />
      <OpenedSettings folder={null} />
    </>,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Open' }))
  expect(screen.getByRole('dialog', { name: 'Runs without asking in this chat' })).toBeVisible()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(screen.getByRole('tab', { name: 'demo' })).toHaveFocus()
})
