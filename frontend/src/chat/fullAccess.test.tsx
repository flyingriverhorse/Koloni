import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { ListedConversation, Project, Provider } from '../api/types'
import { CommandRow } from '../commands/CommandRow'
import { ModelsPage } from '../models/ModelsPage'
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
  const { unmount } = render(<LevelMenu mode="full_auto" onMode={onMode} planFirst="off" />)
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
  render(<LevelMenu mode="full_auto" onMode={onMode} planFirst="off" />)
  await userEvent.click(within(await menuOf()).getByRole('menuitemradio', { name: 'Full access' }))
  expect(screen.queryByRole('alertdialog')).toBeNull()
  expect(onMode).toHaveBeenCalledTimes(2)
})

test('at Full access the button wears it: two cells, its name, the warning; no judge switch under it', async () => {
  render(<LevelMenu mode="full_access" onMode={vi.fn()} planFirst="off" judge onJudge={vi.fn()} warn />)
  const button = screen.getByRole('button', { name: 'Permission level: Full access' })
  expect(button).toHaveAttribute('data-level', 'full_access')
  expect(button).toHaveTextContent(/^Full access$/)
  expect(button.querySelectorAll('[data-cell="on"]')).toHaveLength(2)
  expect(button.querySelector('.composer-level-warn')).not.toBeNull()
  const menu = await menuOf()
  expect(within(menu).getByRole('menuitemradio', { name: 'Full access' })).toBeChecked()
  expect(within(menu).queryByRole('switch', { name: 'Full auto’s judge' })).toBeNull()
})

test('where KOLONİ runs as administrator Full access is not offered, and says why', async () => {
  act(() => useSettings.setState({ settings: { ...appSettings, elevated: true } }))
  const onMode = vi.fn()
  render(<LevelMenu mode="full_auto" onMode={onMode} planFirst="off" />)
  const access = within(await menuOf()).getByRole('menuitemradio', { name: 'Full access' })
  expect(access).toHaveAttribute('aria-disabled', 'true')
  expect(access).toHaveAccessibleDescription(ELEVATED_SAID)
  await userEvent.click(access)
  expect(onMode).not.toHaveBeenCalled()
})

const provider = (over: Partial<Provider>): Provider =>
  ({ id: 'x', name: 'X', kind: 'openai_compat', options: null, position: 0, ...over }) as Provider

test('a new chat starts at its model’s provider’s own level, else Settings’ - never Full access where elevated', () => {
  const first = provider({ id: 'first', mode: 'native', options: { level: 'full_access' } })
  const other = provider({ id: 'other', position: 1 })
  const providers = [first, other]
  expect(startLevel(appSettings, providers, null)).toBe('full_access') // (the Models page's first)
  expect(startLevel(appSettings, providers, 'other')).toBe('full_auto')
  expect(startLevel({ ...appSettings, new_chat_mode: 'full_access' }, providers, 'other')).toBe('full_access')
  expect(startLevel({ ...appSettings, elevated: true }, providers, 'first')).toBe('full_auto')
  // A level kept on a session's provider, or an API model's, does not count.
  for (const mode of ['session', null] as const)
    expect(startLevel(appSettings, [{ ...first, mode }], 'first')).toBe('full_auto')
  expect(startLevel(null, providers, 'first')).toBeNull() // (Settings not read: not known)
  expect(startOf(undefined, { ...appSettings, new_chat_provider_id: 'first' }, providers).permission_mode).toBe(
    'full_access',
  )
  // Settings' model on a provider switched off, or gone: the chat starts on the first one, at its level.
  for (const rest of [[{ ...other, enabled: false }], []])
    expect(startLevel(appSettings, [first, ...rest], 'other')).toBe('full_access')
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
      chatId="open"
      title="open"
      own={{
        project: projects[0],
        conversation: null,
        onFolders: vi.fn(),
        onDefault: vi.fn(),
        onMove: vi.fn(),
        onPart: vi.fn(),
        onNew: vi.fn(),
      }}
      onOpenChat={vi.fn()}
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
  const claude = provider({ id: 'c', kind: 'claude_cli', mode: 'native', options: { own_setup: true } })
  act(() => useSettings.setState({ settings: appSettings }))
  const { rerender } = render(<ProviderLevel provider={claude} onSave={onSave} />)
  const select = screen.getByLabelText('New chats start at')
  expect(select).toHaveDisplayValue('Same as Settings (Full auto)')
  await userEvent.selectOptions(select, 'full_access')
  await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Use Full access' }))
  expect(onSave).toHaveBeenLastCalledWith('c', { options: { own_setup: true, level: 'full_access' } })
  rerender(<ProviderLevel provider={{ ...claude, options: { level: 'full_access' } }} onSave={onSave} />)
  expect(select).toHaveValue('full_access')
  await userEvent.selectOptions(select, '') // (Same as Settings: the kept level goes)
  expect(onSave).toHaveBeenLastCalledWith('c', { options: { level: null } })
})

test('Same as Settings says Settings’ level, or nothing where they are not read; elevated offers no Full access', () => {
  act(() => useSettings.setState({ settings: null }))
  const { rerender } = render(<ProviderLevel provider={provider({ mode: 'native' })} onSave={vi.fn()} />)
  const select = screen.getByLabelText('New chats start at')
  expect(select).toHaveDisplayValue('Same as Settings')
  act(() => useSettings.setState({ settings: { ...appSettings, new_chat_mode: 'full_access', elevated: true } }))
  rerender(
    <ProviderLevel provider={provider({ mode: 'native', options: { level: 'full_access' } })} onSave={vi.fn()} />,
  )
  expect(select).toHaveValue('full_auto')
  expect(screen.getByRole('option', { name: 'Same as Settings (Full auto)' })).toBeInTheDocument()
  expect(screen.getByRole('option', { name: 'Full access' })).toBeDisabled()
})

test('the level is only a Native provider’s, and goes as soon as another way is picked', async () => {
  const rest = { models: [], base_url: null, default_model: null, enabled: true }
  const claude = provider({ id: 'c', name: 'Claude', kind: 'claude_cli', mode: 'native', ...(rest as object) })
  const handlers = { onSave: vi.fn(), onCreate: vi.fn(), onDelete: vi.fn(), onTest: vi.fn() }
  render(<ModelsPage providers={[claude]} picked="c" {...handlers} />)
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  expect(screen.getByLabelText('New chats start at')).toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('How it runs'), 'session')
  expect(screen.queryByLabelText('New chats start at')).toBeNull()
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
    providers: [provider({ id: 'first', mode: 'native', options: { level: 'full_access' } })],
    openConversation: vi.fn(async () => {}),
  })
  await pick({ plan_first: 'plan' })
  expect(posted).toEqual([{ project_id: 'p', permission_mode: 'full_access', plan_first: 'plan' }])
  forgetFirstChat()
})
