import { cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { McpServer, McpTool, Skill } from '../api/types'
import { ToolsPage } from './ToolsPage'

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
test('KOLONİ’s tools: grouped as a role’s Tools tab, each with its cell; the switchable ones with what they do and a named switch (slice 61)', async () => {
  const onSwitchTool = vi.fn().mockResolvedValue(undefined)
  const builtin = [
    { name: 'web_search', on: true },
    { name: 'http_request', on: false },
    { name: 'read_attachment', on: true },
    { name: 'git_status', on: true },
  ]
  render(<ToolsPage servers={[]} roles={[]} {...handlers()} builtin={builtin} onSwitchTool={onSwitchTool} />)
  await userEvent.click(screen.getByRole('tab', { name: /^KOLONİ’s tools/ }))
  const group = within(screen.getByRole('region', { name: 'KOLONİ’s tools' }))
  expect(group.getByRole('switch', { name: 'Search the web' })).toBeChecked()
  expect(group.getByRole('switch', { name: 'Search the web' })).toHaveAccessibleDescription(
    /^Looks things up on the web/,
  )
  expect(group.getByRole('switch', { name: 'Web requests' })).not.toBeChecked()
  // one the server lists that the page has no words for yet: by its name, in Other
  expect(group.getByRole('switch', { name: 'git_status' })).toBeChecked()
  // the groups in a role's Tools tab's order, the switchable ones no tile lists among them, and Other last
  // (each heading's text after its mark's letter)
  expect(group.getAllByRole('heading').map(h => h.textContent!.slice(1))).toEqual([
    'Files',
    'Commands',
    'Web',
    'Browser',
    'Team',
    'To-do',
    'Memory',
    'Other',
  ])
  const row = (name: string) => group.getByText(name, { selector: 'label, span' }).closest('.tools-tool')!
  // each tool's cell says how it runs: asks first (by the permission level), without asking, or off
  expect(within(row('Search the web') as HTMLElement).getByRole('img')).toHaveAccessibleName('runs without asking')
  expect(within(row('Web requests') as HTMLElement).getByRole('img')).toHaveAccessibleName('off: given to no agent')
  expect(within(row('Read files') as HTMLElement).getByRole('img')).toHaveAccessibleName('runs without asking')
  // (0.2.1: agents' Ask for a folder went; a new skill and an Ask-first site's page go to Full auto's judge - no card)
  expect(group.queryByText('Ask for a folder')).toBeNull()
  for (const name of ['New skills', 'Open a page'])
    expect(within(row(name) as HTMLElement).getByRole('img')).toHaveAccessibleName('runs without asking')
  expect(row('Read attached files').closest('.tools-group')).toHaveTextContent(/^FFiles/)
  // one given by a role, not switched here: no switch, said so
  expect(within(row('Run commands') as HTMLElement).queryByRole('switch')).toBeNull()
  expect(row('Run commands')).toHaveTextContent('by role')
  // what web off does to commands (K-web-komut): behind the tab's ⓘ
  expect(screen.getByRole('tabpanel', { name: /^KOLONİ’s tools/ })).toHaveTextContent(
    /grouped as a role’s Tools tab has them: one “by role” is given there; one with a switch, switched off here, is given to no agent\. One you switch off/,
  )
  expect(
    within(screen.getByRole('tabpanel', { name: /^KOLONİ’s tools/ })).getByText(
      /While Search the web or Web requests is off, a command that reaches the internet \(curl,\s+git clone, an https address\) is not run, and its row says why\./,
    ),
  ).toBeInTheDocument()
  await userEvent.click(group.getByRole('switch', { name: 'Search the web' }))
  expect(onSwitchTool).toHaveBeenCalledWith('web_search', false)
  await userEvent.click(group.getByRole('switch', { name: 'Web requests' }))
  expect(onSwitchTool).toHaveBeenCalledWith('http_request', true)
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
  expect(screen.getByRole('tabpanel', { name: /^Skills/ })).toHaveTextContent('No skill yet.')
  await userEvent.keyboard('{ArrowRight}')
  expect(screen.getByRole('tab', { name: /^KOLONİ’s tools/ })).toHaveFocus()
  expect(screen.getByRole('tabpanel', { name: /^KOLONİ’s tools/ })).toBeVisible()
  expect(screen.getAllByRole('tab').map(tab => tab.tabIndex)).toEqual([0, -1, -1])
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

test('the Computer group is there only where KOLONİ can use the computer, with its switch and the light’s (0.2.2)', async () => {
  const onSwitchTool = vi.fn().mockResolvedValue(undefined)
  const page = (names: string[]) => (
    <ToolsPage
      servers={[]}
      roles={[]}
      {...handlers()}
      builtin={names.map(name => ({ name, on: true }))}
      onSwitchTool={onSwitchTool}
      picked="builtin"
    />
  )
  render(page(['web_search']))
  expect(screen.queryByText('Use this computer')).toBeNull()
  expect(screen.queryByText('Look at a window')).toBeNull()
  cleanup()
  render(page(['web_search', 'computer', 'computer_light']))
  expect(screen.getByText('Look at a window')).toBeInTheDocument()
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
  expect(
    within(skills).getByText(
      'No skill yet. A skill is a folder of instructions (a SKILL.md) that a role’s agents read when they need it: add one with Add › A skill, at the top.',
    ),
  ).toBeVisible()
  expect(within(skills).getByLabelText('Skill folder')).toBeVisible()
  expect(within(skills).getByLabelText('Skill folder')).toHaveFocus()
  // its heading is no fold that put it away when clicked (the user's, 6 Nov); Cancel does
  await userEvent.click(within(skills).getByText('Add a skill'))
  expect(within(skills).getByLabelText('Skill folder')).toBeVisible()
  await userEvent.click(within(skills).getByRole('button', { name: 'Cancel' }))
  expect(within(skills).queryByLabelText('Skill folder')).toBeNull()
  expect(
    within(skills).getByText(
      'No skill yet. A skill is a folder of instructions (a SKILL.md) that a role’s agents read when they need it: add one with Add › A skill, at the top.',
    ),
  ).toBeVisible()
})

test('a skill’s card says nothing of the last 30 days while its record cannot be read', async () => {
  const a = { ...skillActions(), onSkillRecord: vi.fn().mockRejectedValue(new Error('down')) }
  const tidy = {
    id: 'k1',
    name: 'tidy',
    description: 'Keep it plain.',
    source: 'github.com/a/tidy',
    files: ['SKILL.md'],
    enabled: true,
    needs: { groups: [], mcp: [], unknown: [], tools: {} },
  } as unknown as Skill
  render(<ToolsPage servers={[]} roles={[]} {...handlers()} skills={[tidy]} skillActions={a} picked="skills" />)
  expect(screen.getByRole('button', { name: /^tidy/ })).toHaveTextContent('from github.com/a/tidy · 1 file')
  await vi.waitFor(() => expect(a.onSkillRecord).toHaveBeenCalled())
  expect(screen.queryByText('No agent had it in the last 30 days.')).toBeNull()
  expect(screen.queryByRole('group', { name: 'tidy in the last 30 days' })).toBeNull()
})
