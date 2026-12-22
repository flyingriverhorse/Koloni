import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { ListedConversation, Project, Provider } from '../api/types'
import { CommandRow } from '../commands/CommandRow'
import { ProviderLevel } from '../models/ProviderLevel'
import { renderApp } from '../shell/appHarness'
import { ConversationList } from '../shell/ConversationList'
import { OpenChats } from '../shell/OpenChats'
import { forgetFirstChat, pick } from '../state/firstChat'
import { useSettings } from '../state/settings'
import { useApp } from '../state/store'
import { appSettings, command, convState } from '../test-fixtures'
import { LevelMenu } from './LevelMenu'
import { ELEVATED_SAID, FULL_ACCESS_CONFIRM, NOT_JUDGED, startLevel, startOf } from './levels'

// Full access (0.2.1, k-tam-erisim): the menu's second level, its one-time confirm (per browser), its mark on the
// button, the chat's row and its folder's tab, Settings' new-chat row and a provider's own level.

beforeEach(() => {
  localStorage.clear()
  act(() => useSettings.setState({ settings: appSettings }))
})

const menuOf = async () => {
  await userEvent.click(screen.getByRole('button', { name: /^Permission level:/ }))
  return screen.getByRole('dialog', { name: 'Permission level' })
}

test('Full access is asked once in this browser, with a sentence that promises no wall', async () => {
  const onMode = vi.fn()
  const { unmount } = render(<LevelMenu mode="full_auto" onMode={onMode} planFirst={false} />)
  await userEvent.click(within(await menuOf()).getByRole('menuitemradio', { name: 'Full access' }))
  const asked = screen.getByRole('alertdialog')
  expect(asked).toHaveTextContent(FULL_ACCESS_CONFIRM)
  await userEvent.click(within(asked).getByRole('button', { name: 'Keep Full auto' }))
  expect(onMode).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('menuitemradio', { name: 'Full access' }))
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Use Full access' }))
  expect(onMode).toHaveBeenCalledWith('full_access')
  unmount()
  // (asked once: the next pick goes at once)
  render(<LevelMenu mode="full_auto" onMode={onMode} planFirst={false} />)
  await userEvent.click(within(await menuOf()).getByRole('menuitemradio', { name: 'Full access' }))
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(onMode).toHaveBeenCalledTimes(2)
})

test('at Full access the button wears it: three cells, its name, the warning; no judge switch under it', async () => {
  render(<LevelMenu mode="full_access" onMode={vi.fn()} planFirst={false} judge onJudge={vi.fn()} warn />)
  const button = screen.getByRole('button', { name: 'Permission level: Full access' })
  expect(button).toHaveAttribute('data-level', 'full_access')
  expect(button).toHaveTextContent(/^Full access$/)
  expect(button.querySelectorAll('[data-cell="on"]')).toHaveLength(3)
  expect(button.querySelector('.composer-level-warn')).not.toBeNull()
  const menu = await menuOf()
  expect(within(menu).getByRole('menuitemradio', { name: 'Full access' })).toBeChecked()
  expect(within(menu).queryByRole('switch', { name: 'Full auto’s judge' })).toBeNull()
})

test('where KOLONİ runs as administrator Full access is not offered, and says why', async () => {
  act(() => useSettings.setState({ settings: { ...appSettings, elevated: true } }))
  const onMode = vi.fn()
  render(<LevelMenu mode="full_auto" onMode={onMode} planFirst={false} />)
  const access = within(await menuOf()).getByRole('menuitemradio', { name: 'Full access' })
  expect(access).toHaveAttribute('aria-disabled', 'true')
  expect(access).toHaveAccessibleDescription(ELEVATED_SAID)
  await userEvent.click(access)
  expect(onMode).not.toHaveBeenCalled()
})

const provider = (over: Partial<Provider>): Provider =>
  ({ id: 'x', name: 'X', kind: 'openai_compat', options: null, position: 0, ...over }) as Provider

test('a new chat starts at its model’s provider’s own level, else Settings’ - never Full access where elevated', () => {
  const first = provider({ id: 'first', options: { level: 'full_access' } })
  const other = provider({ id: 'other', position: 1 })
  const providers = [first, other]
  expect(startLevel(appSettings, providers, null)).toBe('full_access') // (the Models page's first)
  expect(startLevel(appSettings, providers, 'other')).toBe('full_auto')
  expect(startLevel({ ...appSettings, new_chat_mode: 'full_access' }, providers, 'other')).toBe('full_access')
  expect(startLevel({ ...appSettings, elevated: true }, providers, 'first')).toBe('full_auto')
  expect(startLevel(null, providers, 'first')).toBeNull() // (Settings not read: not known)
  expect(startOf(undefined, { ...appSettings, new_chat_provider_id: 'first' }, providers).permission_mode).toBe(
    'full_access',
  )
})

const listed = (id: string, project_id: string | null, permission_mode: ListedConversation['permission_mode']) =>
  ({
    ...convState().conversation,
    id,
    title: id,
    project_id,
    permission_mode,
    kept: false,
    reports: 0,
    backlog_task: null,
    wrote: false,
  }) as ListedConversation

test('a chat at Full access says so on its row in Chats, and on its folder’s tab', () => {
  const chats = [listed('open', 'p', 'full_access'), listed('calm', 'q', 'full_auto')]
  render(
    <ConversationList
      conversations={chats.map(one => ({ ...one, project_id: null }))}
      currentId="calm"
      onOpen={() => {}}
      onNew={() => {}}
      onArchive={async () => {}}
    />,
  )
  expect(screen.getByRole('button', { name: /^open/ })).toHaveTextContent('Full access')
  expect(screen.getByRole('button', { name: /^calm/ })).not.toHaveTextContent('Full access')
  const projects = [
    { id: 'p', name: 'greeter' },
    { id: 'q', name: 'docs' },
  ] as Project[]
  render(
    <OpenChats
      tabs={['p', 'q']}
      conversations={chats}
      projects={projects}
      board={null}
      openTab="p"
      onOpen={vi.fn()}
      onClose={vi.fn()}
      onOpenFolder={vi.fn()}
      onBrowse={vi.fn()}
    />,
  )
  expect(screen.getByRole('tab', { name: /^greeter/ })).toHaveTextContent('Full access')
  expect(screen.getByRole('tab', { name: /^greeter/ })).toHaveAccessibleName(/a chat at Full access/)
  expect(screen.getByRole('tab', { name: /^docs/ })).not.toHaveTextContent('Full access')
})

test('Settings’ "A new chat starts with" has its level row again; Full access there is confirmed once', async () => {
  useApp.setState({ providers: [] })
  const onSave = vi.fn()
  renderApp(onSave)
  const group = screen.getByRole('group', { name: 'A new chat starts with' })
  const row = within(group).getByLabelText('Permission level')
  await userEvent.selectOptions(row, 'Full access')
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Use Full access' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ new_chat_mode: 'full_access' })
})

test('a provider’s own level: saved at once with its other settings, Full access confirmed once', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const claude = provider({ id: 'c', kind: 'claude_cli', options: { own_setup: true } })
  const { rerender } = render(<ProviderLevel provider={claude} onSave={onSave} />)
  const group = screen.getByRole('group', { name: 'A chat on its models starts at' })
  expect(within(group).getByRole('radio', { name: /^Full auto/ })).toBeChecked()
  await userEvent.click(within(group).getByRole('radio', { name: /^Full access/ }))
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Use Full access' }))
  expect(onSave).toHaveBeenLastCalledWith('c', { options: { own_setup: true, level: 'full_access' } })
  rerender(<ProviderLevel provider={{ ...claude, options: { level: 'full_access' } }} onSave={onSave} />)
  await userEvent.click(within(group).getByRole('radio', { name: /^Full auto/ }))
  expect(onSave).toHaveBeenLastCalledWith('c', { options: { level: 'full_auto' } })
})

test('a provider’s level shown is what a new chat on it gets: its own, else Settings’', () => {
  const checked = (options: Provider['options'], settings: Partial<typeof appSettings>) => {
    act(() => useSettings.setState({ settings: { ...appSettings, ...settings } }))
    const { unmount } = render(<ProviderLevel provider={provider({ options })} onSave={vi.fn()} />)
    const names = screen.getAllByRole<HTMLInputElement>('radio').map(one => one.checked)
    unmount()
    return names // [Full auto, Full access]
  }
  expect(checked(null, { new_chat_mode: 'full_access' })).toEqual([false, true])
  expect(checked(null, { new_chat_mode: 'full_auto' })).toEqual([true, false])
  expect(checked({ level: 'full_auto' }, { new_chat_mode: 'full_access' })).toEqual([true, false])
  expect(checked({ level: 'full_access' }, { new_chat_mode: 'full_auto' })).toEqual([false, true])
  expect(checked(null, { new_chat_mode: 'full_access', elevated: true })).toEqual([true, false])
})

test('a push that went in a Full access chat says it was not judged - no "could not look"', () => {
  const pushed = command('k', 'r', {
    command: 'git push',
    status: 'exited',
    judged: {
      kind: 'risk',
      verdict: 'fine',
      why: '',
      model: '',
      quote: '',
      seen: false,
      source: '',
      unjudged: NOT_JUDGED,
    },
  })
  render(<CommandRow command={pushed} />)
  expect(screen.getByText(NOT_JUDGED)).toHaveClass('tool-row-note')
  expect(screen.queryByText(/could not look/)).toBeNull()
})

test('a chat the box makes starts at its model’s provider’s own level, sent as the box shows it', async () => {
  const posted: unknown[] = []
  vi.spyOn(api, 'post').mockImplementation(async (_path: string, body?: unknown) => {
    posted.push(body)
    return { id: 'made' } as never
  })
  forgetFirstChat()
  useApp.setState({
    conv: null,
    projectId: 'p',
    providers: [provider({ id: 'first', options: { level: 'full_access' } })],
    openConversation: vi.fn(async () => {}),
  })
  await pick({ plan_first: true })
  expect(posted).toEqual([{ project_id: 'p', permission_mode: 'full_access', plan_first: true }])
  forgetFirstChat()
})
