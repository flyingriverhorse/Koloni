import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { ChatRules, Project } from '../api/types'
import { useApp } from '../state/store'
import { OpenedSettings, openSettings, settingsServer } from '../test-settings'
import { Settings } from './Settings'

afterEach(() => {
  vi.restoreAllMocks()
  useApp.setState({ settingsAsked: null })
})

const project: Project = {
  id: 'p',
  name: 'demo',
  root_path: 'C:/demo',
  created_at: 't',
  test_commands: {},
  memory_links: [],
  also_in: [],
  read_in: [],
  pass_env: null,
  held_env: [],
  koloni: { rules_kept: false, rules: null, broken: [] },
}
const base = { desktopAvailable: true, onClose: vi.fn(), onPage: vi.fn() }

/** Settings with the Project page's window, as the app opens them; the folder `project` unless said. */
const Opened = ({ folder = project, ...rest }: Partial<Parameters<typeof OpenedSettings>[0]>) => (
  <OpenedSettings folder={folder} {...rest} />
)

/** The server, with the project's own. */
const server = (rules: ChatRules[] = []) =>
  settingsServer(
    {},
    {
      '/projects/p/allowed': rules,
      '/projects/p/map': { parts: [], git: true, partial: false, not_copied: [], big: false },
      '/projects/p/others-instructions': { paths: [], more: 0, partial: false },
    },
  )

const levels = () => within(screen.getByRole('navigation', { name: 'Settings sections' }))
const named = () =>
  levels()
    .getAllByRole('button')
    .map(b => b.querySelector('b')!.textContent)

const SECTIONS = ['How agents work', 'When you’re asked', 'Limits and money', 'Memory and web', 'Voice', 'Your data']

test('Settings is one list of sections, in their order, each with how it stands; at its end the open project’s own page - none in a chat with no folder', async () => {
  const { unmount } = await openSettings({ monthly_budget: 100, when_away: 'waits' }, { project })
  // (it opens on its first section, How agents work - as ⚙ and Ctrl+K's Settings do)
  expect(levels().getByRole('button', { name: 'How agents work' })).toHaveAttribute('aria-current', 'true')
  expect(screen.queryByRole('form', { name: 'Project settings' })).toBeNull()
  expect(named()).toEqual([...SECTIONS, 'demo'])
  expect(levels().getByRole('button', { name: 'How agents work' })).toHaveAccessibleDescription(
    'Full auto, in your language',
  )
  expect(levels().getByRole('button', { name: 'When you’re asked' })).toHaveAccessibleDescription('Questions wait')
  expect(levels().getByRole('button', { name: 'Limits and money' })).toHaveAccessibleDescription('100 a month')
  expect(levels().getByRole('button', { name: 'Your data' })).toHaveAccessibleDescription('Its size is not known')
  expect(screen.getByText('The same in every project and chat')).toBeVisible()
  await userEvent.click(levels().getByRole('button', { name: 'Project page of demo' }))
  expect(useApp.getState().settingsAsked?.section).toBe('project')
  unmount()
  await openSettings()
  expect(named()).toEqual(SECTIONS)
  await userEvent.click(levels().getByRole('button', { name: 'Your data' }))
  expect(screen.getByRole('region', { name: 'Your data' })).toBeVisible()
})

test('an old link to When the work is done (gone in 0.2.0) opens Settings at its top, How agents work', async () => {
  await openSettings({}, { project, picked: { section: 'checks' as never, n: 1 } })
  expect(levels().getByRole('button', { name: 'How agents work' })).toHaveAttribute('aria-current', 'true')
  expect(levels().queryByRole('button', { name: /^When the work is done/ })).toBeNull()
})

test('a place asked for lands on its section, each time it is asked, the focus on its heading', async () => {
  server()
  const { rerender } = render(<Settings {...base} project={project} picked={{ section: 'data', n: 1 }} />)
  expect(levels().getByRole('button', { name: 'Your data' })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('heading', { name: 'Your data' })).toHaveFocus()
  rerender(<Settings {...base} project={project} picked={{ section: 'limits', n: 2 }} />)
  expect(levels().getByRole('button', { name: 'Limits and money' })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('heading', { name: 'Limits and money' })).toHaveFocus()
  // (what is rarely needed there: open)
  rerender(<Settings {...base} project={project} picked={{ section: 'more-limits', n: 3 }} />)
  expect(screen.getByLabelText('Agents at work, all chats together')).toBeVisible()
  // the same place asked again, after a click elsewhere: it is shown again - a click in the list keeps the focus there
  await userEvent.click(levels().getByRole('button', { name: 'Voice' }))
  expect(levels().getByRole('button', { name: 'Voice' })).toHaveFocus()
  rerender(<Settings {...base} project={project} picked={{ section: 'limits', n: 4 }} />)
  expect(screen.getByLabelText('Monthly budget')).toBeVisible()
  expect(screen.getByRole('heading', { name: 'Limits and money' })).toHaveFocus()
  // Notifications, a section of its own once: its one setting, in sight, the focus on it.
  rerender(<Settings {...base} project={project} picked={{ section: 'set-notify_desktop', n: 5 }} />)
  expect(levels().getByRole('button', { name: 'When you’re asked' })).toHaveAttribute('aria-current', 'true')
  expect(screen.getByRole('switch', { name: 'Show a desktop notification' })).toHaveFocus()
})

test('Your data: what KOLONİ’s data takes on this computer (“–” for a size not counted in time), what an export has in it, and the places its file tools never open', async () => {
  await openSettings(
    {},
    {
      picked: { section: 'data', n: 1 },
      rows: {
        '/storage': { db_mb: 12.3, backups_mb: 535, copies_mb: null, logs_mb: 0.1 },
        '/folders': { never: [{ path: 'C:/Users/me/.ssh', why: 'secrets' }] },
      },
    },
  )
  const picture = screen.getByRole('complementary', { name: 'What it does now' })
  expect(
    within(picture)
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual(['Chats and records12.3 MB', 'Backups535 MB', 'Working copies–', 'Logs0.1 MB'])
  // (not all counted: no total is made up, nor drawn)
  expect(within(picture).queryByText(/on this computer$/)).toBeNull()
  expect(picture.querySelector('.st-store')).toBeNull()
  expect(picture).toHaveTextContent('CLIs’ own folders, API keys and secrets')
  await userEvent.click(screen.getByRole('checkbox', { name: /^Include API keys and secrets/ }))
  expect(picture).toHaveTextContent('attachments, API keys and secrets')
  expect(screen.queryByRole('list', { name: 'Always blocked' })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: /never open \(1\)$/ }))
  expect(screen.getByRole('list', { name: 'Always blocked' })).toHaveTextContent('C:/Users/me/.ssh - secrets')
})

test('Your data: with every size known the total is said, on its section too', async () => {
  await openSettings(
    {},
    {
      picked: { section: 'data', n: 1 },
      rows: { '/storage': { db_mb: 100, backups_mb: 1200, copies_mb: 0, logs_mb: 0.4 } },
    },
  )
  expect(screen.getByRole('heading', { name: '1,300 MB on this computer' })).toBeVisible()
  expect(levels().getByRole('button', { name: 'Your data' })).toHaveAccessibleDescription('1,300 MB here')
  expect(document.querySelectorAll('.st-store path')).toHaveLength(60)
})

test('0.1.11: what a new chat starts with is on the Project page - Ctrl+K’s old name opens its window there, and How agents work has it no more', async () => {
  server()
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<Opened folder={{ ...project, also_in: ['D:/lib'], read_in: ['D:/notes'] }} onSave={onSave} />)
  await userEvent.click(levels().getByRole('button', { name: /^How agents work/ }))
  expect(screen.getByLabelText('Answer in')).toBeVisible()
  expect(screen.queryByRole('list', { name: 'New chats’ other folders' })).toBeNull()
  act(() => useApp.getState().askSettings('new-chats'))
  expect(screen.getByRole('dialog', { name: 'Project · demo' })).toBeVisible()
  expect(
    within(screen.getByRole('list', { name: 'New chats’ other folders' }))
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual(['D:/lib read and write', 'D:/notes read only'])
  await userEvent.click(screen.getByRole('button', { name: 'Remove D:/notes from new chats' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ also_in: ['D:/lib'], read_in: [] })
})

test('the Project page, asked for, opens in a window of its own - modal, titled, the focus in it - and goes with its project', async () => {
  server()
  const { rerender } = render(<Opened />)
  act(() => useApp.getState().askSettings('project'))
  const window = screen.getByRole('dialog', { name: 'Project · demo' })
  expect(window).toHaveAttribute('aria-modal', 'true')
  expect(window).toHaveFocus()
  // Its ✕ closes it, nothing changed: nothing asked.
  await userEvent.click(screen.getByRole('button', { name: 'Close the project page' }))
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  // Esc closes it too; another chat's project, or none (the project deleted): it goes, and is not back with it.
  act(() => useApp.getState().askSettings('project'))
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  act(() => useApp.getState().askSettings('project'))
  rerender(<Opened folder={{ ...project, id: 'o', name: 'other' }} />)
  expect(screen.queryByRole('dialog', { name: /^Project · / })).toBeNull()
  rerender(<Opened />)
  expect(screen.queryByRole('dialog', { name: /^Project · / })).toBeNull()
  expect(screen.getByRole('region', { name: 'Settings' })).toBeVisible()
})

test.each([
  ['a part’s test command on the map', 'Test command for ./', 'project'],
  ['a site to allow', 'Allow a site', 'rules'],
] as const)(
  'typed and not added yet - %s, a field with a button of its own - closing the window asks first too: ✕, Esc, a click beside it; Keep editing keeps it',
  async (_, label, place) => {
    server()
    render(<Opened />)
    act(() => useApp.getState().askSettings(place))
    await userEvent.type(await screen.findByLabelText(label), 'npm test')
    const asked = () => screen.getByRole('alertdialog', { name: 'Close without saving what you changed?' })
    for (const close of [
      () => userEvent.click(screen.getByRole('button', { name: 'Close the project page' })),
      () => userEvent.keyboard('{Escape}'),
      () => userEvent.pointer({ keys: '[MouseLeft]', target: document.querySelector('.modal-back')! }),
    ]) {
      await close()
      await userEvent.click(within(asked()).getByRole('button', { name: 'Keep editing' }))
      expect(screen.getByLabelText(label)).toHaveValue('npm test')
    }
    expect(screen.getByRole('dialog', { name: 'Project · demo' })).toBeVisible()
  },
)

test('closing the Project page’s window with a change not saved asks first - ✕, Esc and a click beside it alike; Keep editing keeps it', async () => {
  server()
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<Opened onSave={onSave} />)
  act(() => useApp.getState().askSettings('project'))
  await userEvent.type(screen.getByLabelText('Secret variables commands may see'), 'NPM_TOKEN')
  const asked = () => screen.getByRole('alertdialog', { name: 'Close without saving what you changed?' })
  await userEvent.click(screen.getByRole('button', { name: 'Close the project page' }))
  await userEvent.click(within(asked()).getByRole('button', { name: 'Keep editing' }))
  await userEvent.keyboard('{Escape}')
  expect(asked()).toBeInTheDocument()
  // (Esc on the question is its no.)
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('alertdialog')).toBeNull()
  await userEvent.pointer({ keys: '[MouseLeft]', target: document.querySelector('.modal-back')! })
  expect(asked()).toBeInTheDocument()
  await userEvent.click(within(asked()).getByRole('button', { name: 'Keep editing' }))
  expect(screen.getByLabelText('Secret variables commands may see')).toHaveValue('NPM_TOKEN')
  await userEvent.click(screen.getByRole('button', { name: 'Close the project page' }))
  await userEvent.click(within(asked()).getByRole('button', { name: 'Close without saving' }))
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  expect(onSave).not.toHaveBeenCalled()
})

test('what is typed in Settings is saved as it is left for the Project page’s window; what is typed there stays, still not saved, as Settings is shown and back', async () => {
  const { sent } = server()
  const onSave = vi.fn().mockResolvedValue(undefined)
  render(<Opened onSave={onSave} />)
  await userEvent.click(levels().getByRole('button', { name: /^Limits and money/ }))
  await userEvent.type(screen.getByLabelText('Tokens one message’s work may take'), '5000')
  act(() => useApp.getState().askSettings('project'))
  await userEvent.type(screen.getByLabelText('Secret variables commands may see'), 'NPM_TOKEN')
  // Back to Settings, as Ctrl+K or a link asks for a section of it: the window is kept, hidden; Settings as it was.
  act(() => useApp.getState().askSettings('limits'))
  expect(screen.queryByRole('dialog', { name: 'Project · demo' })).toBeNull()
  expect(screen.getByLabelText('Tokens one message’s work may take')).toHaveValue('5,000')
  expect(sent).toEqual([['/settings', { turn_token_limit: 5000 }]])
  // And the window again: its own, there too, and its one Save sends it alone.
  act(() => useApp.getState().askSettings('project'))
  expect(screen.getByLabelText('Secret variables commands may see')).toHaveValue('NPM_TOKEN')
  expect(screen.getAllByRole('status').at(-1)).toHaveTextContent(
    '1 change not saved: Secret variables commands may see',
  )
  await userEvent.click(
    within(screen.getByRole('dialog', { name: 'Project · demo' })).getByRole('button', { name: 'Save' }),
  )
  expect(onSave).toHaveBeenCalledExactlyOnceWith({ pass_env: 'NPM_TOKEN' })
})

test('Project › Runs without asking: the project’s sites first, then each chat’s requests by its title, each removed here; the open chat is there even with none', async () => {
  const rules: ChatRules[] = [
    {
      conversation_id: 'c1',
      title: 'Fix the login',
      web: [
        {
          id: 'w1',
          conversation_id: 'c1',
          project_id: null,
          kind: 'host',
          host: 'example.com',
          ask_first: false,
          created_at: 't',
        },
      ],
    },
  ]
  server(rules)
  const remove = vi.spyOn(api, 'delete').mockResolvedValue(undefined as never)
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined as never)
  render(<Opened chat={{ id: 'c9', title: 'Open one' }} />)
  act(() => useApp.getState().askSettings('rules'))
  const sites = screen.getByRole('region', { name: 'Sites agents open' })
  const chats = screen.getByRole('region', { name: 'Requests by chat' })
  expect(sites.compareDocumentPosition(chats) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  const login = await within(chats).findByRole('group', { name: 'Fix the login' })
  // (counted with the project's sites - none here)
  expect(login).toHaveTextContent('Fix the login · 1 run without asking')
  expect(within(chats).getByRole('group', { name: 'Open one' })).toBeInTheDocument()
  expect(within(login).queryByText('npm test')).toBeNull()
  // (0.2.1's k-ag-kartsiz: a GET needs no rule - one from before covers nothing, is removed, and none is added here)
  await userEvent.click(within(login).getByRole('button', { name: 'Remove rule GET example.com (covers nothing now)' }))
  expect(remove).toHaveBeenCalledExactlyOnceWith('/allowed-web/w1')
  expect(screen.queryByLabelText('Allow GET to a host in Open one')).toBeNull()
  expect(post).not.toHaveBeenCalledWith('/conversations/c9/allowed-web', expect.anything())
  // (no Save in its window: each is saved as it is done)
  expect(
    within(screen.getByRole('dialog', { name: 'Project · demo' })).queryByRole('button', { name: 'Save' }),
  ).toBeNull()
})
