import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { ROLE_TOOLS } from '../agents/roleTools'
import { api } from '../api/client'
import type { McpServer, McpTool } from '../api/types'
import { ToolsPage } from './ToolsPage'

afterEach(() => vi.restoreAllMocks())

const tool = (name: string, over: Partial<McpTool> = {}): McpTool => ({
  name,
  description: `Does ${name}.`,
  input_schema: { type: 'object', properties: {} },
  mark: 'ask',
  unusable: null,
  chars: 300,
  ...over,
})
const server = (over: Partial<McpServer> = {}): McpServer => ({
  id: 's1',
  name: 'rea',
  command: ['my-rea', '--stdio'],
  env_names: ['REA_TOKEN'],
  tools: [
    tool('scan', { chars: 1200 }),
    tool('patch', { mark: 'free' }),
    tool('wipe', { mark: 'off' }),
    tool('bad name!', { unusable: 'its name has characters other than letters, digits, _ and -', chars: null }),
  ],
  read_at: '2026-10-12T10:00:00Z',
  read_error: null,
  trusted: true,
  enabled: true,
  ...over,
})
const handlers = () => ({
  onAgents: vi.fn(),
  onAdd: vi.fn().mockResolvedValue(server({ id: 's2', name: 'new', tools: [], read_at: null })),
  onSave: vi.fn().mockResolvedValue(undefined),
  onDelete: vi.fn().mockResolvedValue(undefined),
  onRead: vi.fn().mockResolvedValue({ server: server(), new: ['scan'], changed: ['patch'], gone: ['old'] }),
  onRoleServers: vi.fn().mockResolvedValue(undefined),
})
/** One of the ways of "Add your own", opened from its button. */
const add = async (way: RegExp) => {
  await userEvent.click(screen.getByRole('button', { name: 'Add your own' }))
  await userEvent.click(screen.getByRole('menuitem', { name: way }))
}
const builtInPage = (tools: Record<string, boolean>, over: Partial<ComponentProps<typeof ToolsPage>> = {}) => (
  <ToolsPage
    servers={[]}
    roles={[]}
    {...handlers()}
    builtin={Object.entries(tools).map(([name, on]) => ({ name, on }))}
    onSwitchTool={vi.fn().mockResolvedValue(undefined)}
    picked="builtin"
    {...over}
  />
)
const ALL = {
  ...Object.fromEntries(ROLE_TOOLS.map(tool => [tool.name, true])),
  read_attachment: true,
  recall_output: true,
  learn_source: true,
  computer: true,
  computer_light: true,
}
const scene = (name: string) => screen.getByRole('tab', { name: new RegExp(`^${name} `) })
const listOf = (name: string) => within(screen.getByRole('tabpanel', { name }))

test('KOLONİ’s tools: a scene for each thing they do, one always open; every tool a role can be given is in one’s list', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ experimental: false, lacks: [], way: 'own' })
  const onAgents = vi.fn()
  render(builtInPage(ALL, { onAgents }))
  expect(scene('Files')).toHaveAttribute('aria-selected', 'true')
  const seen: string[] = []
  const counts = { Files: 9, 'Run commands': 2, 'Look at your app': 8, 'Look things up': 3 }
  const all = { ...counts, 'Use this computer': 9, 'Work together': 16 }
  for (const [name, count] of Object.entries(all)) {
    await userEvent.click(scene(name))
    expect(scene(name)).toHaveAttribute('aria-selected', 'true')
    const items = listOf(name).getAllByRole('listitem')
    expect(items).toHaveLength(count)
    // each with a switch of its own, that takes it from every agent
    for (const item of items) expect(within(item).getByRole('switch')).toBeChecked()
    expect(scene(name)).toHaveTextContent(`${count} tools`)
    seen.push(...items.map(item => item.querySelector('b')!.textContent!))
  }
  expect(seen.sort()).toEqual(
    [
      ...ROLE_TOOLS.map(tool => tool.label),
      'Read attached files',
      'Read earlier output again',
      'Learn a source from the chat',
    ].sort(),
  )
  // the groups of a role's Tools tab are named where a scene holds more than one
  const together = listOf('Work together')
  expect(together.getAllByRole('heading', { level: 4 }).map(h => h.textContent)).toEqual(['Team', 'To-do', 'Memory'])
  await userEvent.click(screen.getByRole('button', { name: 'on the Agents page' }))
  expect(onAgents).toHaveBeenCalledOnce()
  // pressed again it stays open; the arrow keys move along the scenes, one tab stop
  await userEvent.click(scene('Work together'))
  expect(listOf('Work together').getByText('Team')).toBeVisible()
  await userEvent.keyboard('{ArrowRight}')
  expect(scene('Files')).toHaveFocus()
  expect(listOf('Files').getByText('List folders')).toBeVisible()
  await userEvent.keyboard('{End}')
  expect(scene('Work together')).toHaveFocus()
  expect(scene('Files')).toHaveAttribute('tabindex', '-1')
})

test('a switch at its own tool takes it from every agent; a scene with all of its tools off says so', async () => {
  const onSwitchTool = vi.fn().mockResolvedValue(undefined)
  const { rerender } = render(
    builtInPage({ web_search: true, http_request: false, git_status: true }, { onSwitchTool }),
  )
  // one the server lists that the page has no words or place for yet: by its name, whichever scene is open
  const others = within(screen.getByRole('region', { name: 'Other tools' }))
  await userEvent.click(others.getByRole('switch', { name: 'git_status' }))
  expect(onSwitchTool).toHaveBeenCalledWith('git_status', false)
  await userEvent.click(scene('Look things up'))
  const web = listOf('Look things up')
  const search = web.getByRole('switch', { name: 'Search the web' })
  expect(search).toBeChecked()
  expect(search).toHaveAccessibleDescription(/^Looks things up on the web/)
  expect(web.getByRole('switch', { name: 'Web requests' })).not.toBeChecked()
  // what web off does to commands (K-web-komut): behind the ⓘ
  expect(
    screen.getByText(
      /While one of the two is off, a command that reaches the internet \(curl, git clone, an https address\) is not run, and its row says why\./,
    ),
  ).toBeInTheDocument()
  await userEvent.click(search)
  expect(onSwitchTool).toHaveBeenCalledWith('web_search', false)
  await userEvent.click(web.getByRole('switch', { name: 'Web requests' }))
  expect(onSwitchTool).toHaveBeenCalledWith('http_request', true)
  expect(scene('Look things up')).toHaveTextContent('Search the web and read pages 3 tools · 1 off')
  rerender(builtInPage({ web_search: false, http_request: false, read_page: false }))
  expect(scene('Look things up')).toHaveTextContent('Switched off for every agent')
})

test('a tool that another switch keeps off says which, and its own switch waits', async () => {
  const onSwitchTool = vi.fn().mockResolvedValue(undefined)
  const builtin = [
    { name: 'run_command', on: false },
    { name: 'http_request', on: false },
    { name: 'read_page', on: false, held_by: 'http_request' },
    { name: 'computer', on: true },
    { name: 'computer_open', on: false, held_by: 'run_command' },
    { name: 'computer_look', on: false, held_by: null },
  ]
  render(<ToolsPage servers={[]} roles={[]} {...handlers()} {...{ builtin, onSwitchTool }} picked="builtin" />)
  await userEvent.click(scene('Look things up'))
  const pages = screen.getByRole('switch', { name: 'Read pages' })
  expect(pages).toHaveAttribute('aria-disabled', 'true')
  expect(pages).toHaveAccessibleDescription('off with Web requests')
  pages.focus() // (the keyboard reaches it, so its reason is read out; a press changes nothing)
  expect(pages).toHaveFocus()
  await userEvent.keyboard(' ')
  expect(pages).not.toBeChecked()
  await userEvent.click(scene('Use this computer'))
  expect(screen.getByRole('switch', { name: 'Open a program' })).toHaveAccessibleDescription('off with Run commands')
  await userEvent.click(screen.getByRole('switch', { name: 'Look at a window' }))
  expect(onSwitchTool).toHaveBeenCalledExactlyOnceWith('computer_look', true)
})

test('the search opens the scene that has the tool, marked; each scene says how many it has; none says where else', async () => {
  render(builtInPage({ ...ALL, git_status: true }))
  const find = screen.getByRole('searchbox', { name: 'Search what agents can do already' })
  const marked = () => Array.from(document.querySelectorAll('.tools-builtin mark'), mark => mark.textContent)
  await userEvent.type(find, 'web requests')
  expect(scene('Look things up')).toHaveAttribute('aria-selected', 'true')
  expect(marked()).toEqual(['Web requests'])
  expect(listOf('Look things up').getAllByRole('listitem')).toHaveLength(3)
  await userEvent.clear(find)
  // a tool's name goes before a line that has the word: the browser's Press keys, and the computer's are said
  await userEvent.type(find, 'press keys')
  expect(scene('Look at your app')).toHaveAttribute('aria-selected', 'true')
  expect(scene('Use this computer')).toHaveTextContent('1 found')
  await userEvent.clear(find)
  await userEvent.type(find, 'light at')
  expect(marked()).toEqual(['Light at the screen’s edges'])
  await userEvent.clear(find)
  await userEvent.type(find, 'git_status')
  expect(marked()).toEqual(['git_status'])
  expect(screen.queryByText(/^None of KOLONİ’s own tools/)).toBeNull()
  await userEvent.clear(find)
  await userEvent.type(find, 'zebra')
  expect(marked()).toEqual([])
  expect(screen.getByText(/^None of KOLONİ’s own tools has these words\./)).toBeInTheDocument()
  expect(scene('Use this computer')).toHaveAttribute('aria-selected', 'true')
})

test('the computer’s scene says that macOS has not given a permission, without being opened', async () => {
  const why = 'it cannot press: macOS has not given Terminal the permission'
  const lacks = [{ permission: 'accessibility', why }]
  vi.spyOn(api, 'get').mockResolvedValue({ experimental: true, lacks })
  const { rerender } = render(builtInPage(ALL))
  await vi.waitFor(() => expect(scene('Use this computer')).toHaveTextContent('Needs a permission from macOS'))
  await userEvent.click(scene('Use this computer'))
  expect(screen.getByText(`On this Mac ${why}.`)).toBeInTheDocument()
  // switched off, it needs none - though its light is a switch of its own
  const none = Object.fromEntries(Object.keys(ALL).map(name => [name, !/^computer(?!_light)/.test(name)]))
  rerender(builtInPage(none))
  expect(scene('Use this computer')).toHaveTextContent('Switched off for every agent')
})

test('a switch that could not be saved says why', async () => {
  const onSwitchTool = vi.fn().mockRejectedValue(new Error('down'))
  render(
    <ToolsPage
      servers={[]}
      roles={[]}
      {...handlers()}
      builtin={[{ name: 'web_search', on: true }]}
      onSwitchTool={onSwitchTool}
      picked="builtin"
    />,
  )
  await userEvent.click(scene('Look things up'))
  await userEvent.click(screen.getByRole('switch', { name: 'Search the web' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('down')
})

const skillActions = () => ({
  onPreviewSkill: vi.fn(),
  onAddSkill: vi.fn(),
  onSkillLeave: vi.fn(),
  onSkillOn: vi.fn(),
  onDeleteSkill: vi.fn(),
  onSkillRecord: vi.fn().mockResolvedValue([]),
})

test('three tabs: a tablist the arrow keys move along, one tab stop; picked opens the right one', async () => {
  const builtin = [
    { name: 'web_search', on: true },
    { name: 'http_request', on: false },
  ]
  const page = (picked?: string) => (
    <ToolsPage
      servers={[server()]}
      roles={[]}
      {...handlers()}
      builtin={builtin}
      onSwitchTool={vi.fn()}
      skillActions={skillActions()}
      picked={picked}
    />
  )
  render(page())
  const tabs = screen.getByRole('tablist', { name: 'Kinds of tools' })
  expect(
    within(tabs)
      .getAllByRole('tab')
      .map(tab => tab.textContent),
  ).toEqual(['KOLONİ’s tools ', 'Servers ', 'Skills '])
  expect(screen.getByRole('tab', { name: /^Servers/ })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getAllByRole('tabpanel')).toEqual([screen.getByRole('tabpanel', { name: /^Servers/ })])
  screen.getByRole('tab', { name: /^Servers/ }).focus()
  await userEvent.keyboard('{ArrowRight}')
  expect(screen.getByRole('tab', { name: /^Skills/ })).toHaveFocus()
  expect(screen.getByRole('tabpanel', { name: /^Skills/ })).toHaveTextContent('The shelf is empty')
  await userEvent.keyboard('{ArrowRight}')
  expect(screen.getByRole('tab', { name: /^KOLONİ’s tools/ })).toHaveFocus()
  expect(screen.getByRole('tabpanel', { name: /^KOLONİ’s tools/ })).toBeVisible()
  expect(
    within(tabs)
      .getAllByRole('tab')
      .map(tab => tab.tabIndex),
  ).toEqual([0, -1, -1])
  await userEvent.keyboard('{End}')
  expect(screen.getByRole('tab', { name: /^Skills/ })).toHaveAttribute('aria-selected', 'true')
  // from Ctrl+K or a role: a skill opens Skills, a server Servers with its panel open; one for a tab not there, Servers
  cleanup()
  render(page('skill:none'))
  expect(screen.getByRole('tab', { name: /^Skills/ })).toHaveAttribute('aria-selected', 'true')
  cleanup()
  render(page('s1'))
  expect(screen.getByRole('tab', { name: /^Servers/ })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByRole('button', { name: /^rea/ })).toHaveAttribute('aria-expanded', 'true')
  cleanup()
  render(<ToolsPage servers={[server()]} roles={[]} {...handlers()} picked="builtin" />)
  expect(screen.getByRole('tab', { name: /^Servers/ })).toHaveAttribute('aria-selected', 'true')
})

test('"Add your own" is a menu button that works from the keyboard', async () => {
  render(<ToolsPage servers={[]} roles={[]} {...handlers()} />)
  // Enter opens the menu on its first way; the arrow keys, Home and End move along it; Esc closes it back on its button
  const button = screen.getByRole('button', { name: 'Add your own' })
  expect(button).toHaveAttribute('aria-haspopup', 'menu')
  expect(button).toHaveAttribute('aria-expanded', 'false')
  button.focus()
  await userEvent.keyboard('{Enter}')
  expect(button).toHaveAttribute('aria-expanded', 'true')
  const items = () => within(screen.getByRole('menu', { name: 'Add your own' })).getAllByRole('menuitem')
  expect(items().map(item => item.textContent)).toEqual([
    'A server, from its page · paste its setup text',
    'A server, by hand',
  ])
  expect(items()[0]).toHaveFocus()
  await userEvent.keyboard('{ArrowUp}')
  expect(items()[1]).toHaveFocus()
  await userEvent.keyboard('{Home}{ArrowDown}')
  expect(items()[1]).toHaveFocus()
  await userEvent.keyboard('{Home}{End}')
  expect(items()[1]).toHaveFocus()
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('menu')).toBeNull()
  expect(button).toHaveFocus()
  // chosen with Enter: that way's form over the meadow, its heading with the focus; ✕ puts it away
  await userEvent.keyboard('{Enter}{Enter}')
  expect(screen.queryByRole('menu')).toBeNull()
  expect(screen.getByRole('heading', { name: 'A server, from its page' })).toHaveFocus()
  expect(screen.getByRole('textbox', { name: '1 · What you pasted' })).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Stop adding a server' }))
  expect(screen.queryByRole('textbox', { name: '1 · What you pasted' })).toBeNull()
  // a click elsewhere, or the focus gone on, closes the menu
  await userEvent.click(button)
  expect(screen.getByRole('menu')).toBeInTheDocument()
  await userEvent.click(document.body)
  expect(screen.queryByRole('menu')).toBeNull()
  await userEvent.click(button)
  await userEvent.tab()
  expect(screen.queryByRole('menu')).toBeNull()
})

test('the computer is there only where KOLONİ can use one, with its switch and the light’s (0.2.2)', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ experimental: false, lacks: [], way: 'own' })
  const onSwitchTool = vi.fn().mockResolvedValue(undefined)
  render(builtInPage({ web_search: true }))
  expect(screen.queryByText('Use this computer')).toBeNull()
  expect(get).not.toHaveBeenCalled()
  cleanup()
  render(builtInPage(ALL, { onSwitchTool }))
  await userEvent.click(scene('Use this computer'))
  expect(screen.getByText('Look at a window')).toBeInTheDocument()
  expect(await screen.findByRole('radio', { name: 'Its choice' })).toBeChecked()
  await userEvent.click(screen.getByRole('switch', { name: 'Use this computer' }))
  await userEvent.click(screen.getByRole('switch', { name: 'Light at the screen’s edges' }))
  expect(onSwitchTool.mock.calls).toEqual([
    ['computer', false],
    ['computer_light', false],
  ])
})

test('K-skill-uyum: "A skill" in the Add menu opens Skills with its add form', async () => {
  render(<ToolsPage servers={[server()]} roles={[]} skillActions={skillActions()} {...handlers()} />)
  expect(screen.queryByRole('button', { name: 'Add a skill' })).toBeNull()
  expect(screen.queryByLabelText('Skill folder')).toBeNull()
  await add(/^A skill/)
  const skills = screen.getByRole('tabpanel', { name: /^Skills/ })
  expect(within(skills).getByText('The shelf is empty')).toBeVisible()
  expect(within(skills).getByLabelText('Skill folder')).toBeVisible()
  expect(within(skills).getByLabelText('Skill folder')).toHaveFocus()
  // its heading is no fold that put it away when clicked (the user's, 6 Nov); Cancel does
  await userEvent.click(within(skills).getByText('Add a skill'))
  expect(within(skills).getByLabelText('Skill folder')).toBeVisible()
  await userEvent.click(within(skills).getByRole('button', { name: 'Cancel' }))
  expect(within(skills).queryByLabelText('Skill folder')).toBeNull()
  expect(within(skills).getByText('The shelf is empty')).toBeVisible()
})
