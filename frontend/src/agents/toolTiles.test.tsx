import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { KnowledgeItem, Provider, Role, RoleModel, Skill } from '../api/types'
import type { Props } from './AgentsPage'
import { groupsHere, ROLE_TOOLS, switchedOff } from './roleTools'
import { provider, role, show } from './testPage'

// Slice 81d: a role's Tools tab is a tile for each tool, grouped; a click turns one on or off and saves at once.
const coder = role({
  name: 'Coder',
  description: 'Writes code',
  instructions: '',
  tools: ['list_dir', 'read_file', 'search', 'run_command', 'assess_task'],
  mcp: ['github'],
  skills: ['ponytail'],
})
async function open(one: Role, props: Partial<Props> = {}) {
  const { onPatch } = show([one], { picked: one.id, ...props })
  await userEvent.click(screen.getByRole('tab', { name: 'Tools' }))
  return (props.onPatch as typeof onPatch) ?? onPatch
}
const tile = (name: string) => screen.getByRole('button', { name })

test('the tiles show what the role may use, and the summary and each group count it', async () => {
  await open(coder)
  // (assess_task is the role's, but no tile's: it is not counted)
  expect(screen.getByText(/^May use/)).toHaveTextContent('May use 4 of 44 tools · 1 MCP server · 1 skill')
  expect(screen.getByRole('heading', { name: /^To-do/ })).toHaveTextContent('To-do0 of 3')
  expect(screen.getByRole('heading', { name: /^Files/ })).toHaveTextContent('Files3 of 8')
  expect(screen.getByRole('heading', { name: /^Commands/ })).toHaveTextContent('Commands1 of 1')
  expect(screen.getByRole('heading', { name: /^Web/ })).toHaveTextContent('Web0 of 3')
  expect(tile('Read files')).toHaveAttribute('aria-pressed', 'true')
  expect(tile('Read files')).toHaveAccessibleDescription('open and read')
  expect(tile('Write files')).toHaveAttribute('aria-pressed', 'false')
  expect(screen.getAllByRole('button', { pressed: true }).filter(b => b.classList.contains('tool-tile'))).toHaveLength(
    4,
  )
  expect(screen.getAllByRole('button').filter(b => b.classList.contains('tool-tile'))).toHaveLength(ROLE_TOOLS.length)
  expect(screen.getByText('github')).toHaveClass('chip')
})

test('no tile asks: Full auto’s judge looks at what leaves the ordinary; that is said once, behind the "?"', async () => {
  // (0.2.1: a command, a write, a web send, a site's Ask first and add_skill wait on no card)
  await open({ ...coder, tools: ['read_file', 'write_file', 'run_command', 'http_request'] })
  for (const name of ['Web requests', 'Write files', 'Run commands', 'Read files'])
    expect(tile(name)).not.toHaveTextContent('asks')
  expect(screen.getByRole('button', { name: 'About this' })).toHaveAccessibleDescription(
    /^No tool here waits for your yes: Full auto’s judge looks first/,
  )
  expect(screen.getAllByText(/waits for your yes/)).toHaveLength(1)
})

const READS = ['list_dir', 'read_file', 'search', 'view_image']
const on = (kind: Provider['kind'], mode: Provider['mode'], tools: string[], off: string[] = []) =>
  open(role({ name: 'Coder', tools }), {
    providers: [provider('p1', 'My CLI', { kind, mode })],
    onRoleModels: vi.fn().mockResolvedValue([{ role: 'Coder', provider_name: 'My CLI' } as RoleModel]),
    off,
  })

test.each([
  ['claude_cli', ['run_command'], 'read files'],
  ['claude_cli', [...READS, 'edit_file'], 'both write and edit files'],
  ['agy_cli', ['read_file', 'write_file'], 'read files and both write and edit files'],
  ['copilot_cli', ['read_file'], 'read files'],
  ['copilot_cli', [...READS, 'edit_file', 'run_command'], 'both write and edit files'],
  ['codex_cli', ['run_command'], 'read files'],
  ['codex_cli', [...READS, 'web_search'], 'open web pages'],
] as const)('on %s run Native, %j: what no empty tile holds is said in a line: %s', async (kind, tools, can) => {
  await on(kind, 'native', [...tools])
  expect(await screen.findByText(/^On My CLI \(Native\)/)).toHaveTextContent(
    `On My CLI (Native) this role can still ${can}: the CLI does that with its own tools, though a tile for it is empty.`,
  )
})

test.each([
  ['claude_cli', 'native', [...READS, 'write_file', 'edit_file'], []], // (the web and sub-agent tiles hold)
  ['claude_cli', 'native', READS.slice(1), ['list_dir']], // (switched off on the Tools page: said on the tile)
  ['claude_cli', 'session', ['edit_file'], []],
  ['copilot_cli', 'native', [...READS, 'edit_file'], []],
  ['codex_cli', 'native', ['edit_file'], []],
  ['codex_cli', 'native', [...READS, 'web_search', 'read_page'], []],
  ['openai_compat', null, ['edit_file'], []],
] as const)('on %s run %s, %j: every empty tile holds, and no line is there', async (kind, mode, tools, off) => {
  await on(kind, mode, [...tools], [...off])
  // (what it runs on is read by now: the "?" says who looks at a CLI's own tools)
  const says = screen.getByRole('button', { name: 'About this' })
  await waitFor(() =>
    mode === 'native'
      ? expect(says).toHaveAccessibleDescription(/On My CLI, run Native, its own check looks at its own tools\./)
      : expect(says).not.toHaveAccessibleDescription(/run Native/),
  )
  expect(screen.queryByText(/this role can still/)).toBeNull()
})

test('a click saves the role’s tools at once, with the one changed, and says so', async () => {
  const onPatch = await open(coder)
  await userEvent.click(tile('Write files'))
  expect(onPatch).toHaveBeenCalledWith('r1', { tools: [...coder.tools, 'write_file'] })
  expect(tile('Write files')).toHaveAttribute('aria-pressed', 'true')
  expect((await screen.findByText('Write files: on, saved.')).parentElement).toHaveAttribute('role', 'status')
  await userEvent.click(tile('Run commands'))
  expect(onPatch).toHaveBeenLastCalledWith('r1', {
    tools: ['list_dir', 'read_file', 'search', 'assess_task', 'write_file'],
  })
  expect(await screen.findByText('Run commands: off, saved.')).toBeInTheDocument()
})

test('a save that fails puts the tile back as saved and says why', async () => {
  await open(coder, { onPatch: vi.fn().mockRejectedValue({ detail: 'unknown tool: write_file' }) })
  await userEvent.click(tile('Write files'))
  expect(await screen.findByRole('alert')).toHaveTextContent('unknown tool: write_file')
  expect(tile('Write files')).toHaveAttribute('aria-pressed', 'false')
  expect(screen.getByText(/^May use/)).toHaveTextContent('May use 4 of 44')
})

test('a tile is toggled from the keyboard', async () => {
  const onPatch = await open(coder)
  tile('Search the web').focus()
  await userEvent.keyboard('{Enter}')
  expect(onPatch).toHaveBeenLastCalledWith('r1', { tools: [...coder.tools, 'web_search'] })
  await userEvent.tab()
  expect(tile('Web requests')).toHaveFocus()
  await userEvent.keyboard(' ')
  expect(onPatch).toHaveBeenLastCalledWith('r1', { tools: [...coder.tools, 'web_search', 'http_request'] })
  expect(tile('Web requests')).toHaveAttribute('aria-pressed', 'true')
})

test('the last tool stays on: a role needs one', async () => {
  const onPatch = await open({ ...coder, tools: ['read_file'] })
  expect(tile('Read files')).toBeDisabled()
  expect(tile('Read files')).toHaveAttribute('title', 'A role needs at least one tool: turn another on first')
  expect(tile('List folders')).toBeEnabled()
  await userEvent.click(tile('Read files'))
  expect(onPatch).not.toHaveBeenCalled()
})

// 0.2.1: what a role can do is its tiles alone - a built-in Coder's Run commands is the user's to untick, and it has a switch.
test("a built-in Coder's Run commands tile is the user's to untick", async () => {
  const onPatch = await open(coder)
  expect(tile('Run commands')).toHaveAttribute('aria-pressed', 'true')
  expect(tile('Run commands')).toBeEnabled()
  expect(tile('Run commands')).toHaveAttribute('title', expect.stringMatching(/^run_command: /))
  await userEvent.click(tile('Run commands'))
  expect(onPatch).toHaveBeenCalledWith('r1', { tools: coder.tools.filter(one => one !== 'run_command') })
})

test('a built-in Coder has an off switch', async () => {
  show([coder], { picked: coder.id })
  expect(screen.getAllByRole('switch', { name: 'Coder on' }).length).toBeGreaterThan(0)
})

test("0.1.0-ui: the role's MCP servers and skills are a list, each opening the Tools page on it; nothing is given here", async () => {
  const onOpenTools = vi.fn()
  const onOpenSkills = vi.fn()
  const onPatch = await open(coder, { onOpenTools, onOpenSkills })
  // no box, no ✕, no "+ add" to give or take one here
  expect(screen.queryByRole('combobox', { name: /MCP server/ })).toBeNull()
  expect(screen.queryByRole('button', { name: /^Take / })).toBeNull()
  expect(screen.queryByRole('checkbox', { name: /^Skill / })).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'github, on the Tools page' }))
  expect(onOpenTools).toHaveBeenLastCalledWith('github')
  await userEvent.click(screen.getByRole('button', { name: 'ponytail, on the Tools page' }))
  expect(onOpenSkills).toHaveBeenLastCalledWith('ponytail')
  // one heading for both, and one small way to the Tools page
  expect(screen.getByRole('heading', { name: /^Servers and skills/ })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'on Tools →' }))
  expect(onOpenTools).toHaveBeenLastCalledWith()
  expect(onPatch).not.toHaveBeenCalled()
})

test('a server switched off on the Tools page says off on the role, and a skill that asks for it cannot run there', async () => {
  const ponytail = {
    id: 'k1',
    name: 'ponytail',
    description: '',
    enabled: true,
    needs: { groups: [], mcp: ['github'], unknown: [], tools: {} },
  } as unknown as Skill
  await open(coder, { serversOff: ['github'], skills: [ponytail], onOpenTools: vi.fn(), onOpenSkills: vi.fn() })
  expect(screen.getByRole('button', { name: 'github, off, on the Tools page' })).toHaveTextContent('github · off')
  expect(
    screen.getByRole('button', { name: 'ponytail, cannot run here: no MCP server github, on the Tools page' }),
  ).toHaveTextContent('⚠ ponytail')
})

test('a role with no server and no skill says none', async () => {
  await open({ ...coder, mcp: [], skills: [] })
  expect(screen.getAllByText('none')).toHaveLength(1)
  // with nowhere to open, no way to the Tools page
  expect(screen.queryByRole('button', { name: 'on Tools →' })).toBeNull()
})

test('0.1.0-ui: the texts the user named are gone from the Tools and Knowledge tabs', async () => {
  const knowledge = [
    { id: 'k1', project_id: 'p1', knowledge: { topic: 'Stripe' }, state: { learned: null } },
  ] as unknown as KnowledgeItem[]
  await open(coder, {
    onOpenTools: vi.fn(),
    onOpenSkills: vi.fn(),
    projectId: 'p1',
    knowledge,
    onOpenKnowledge: vi.fn(),
  })
  const panel = screen.getByRole('complementary', { name: 'Role Coder' })
  for (const gone of ['+ add a server on Tools', 'A click turns a tool or skill on or off', 'says why'])
    expect(panel).not.toHaveTextContent(gone)
  for (const gone of ['MCP servers', 'Skills', '+ add'])
    expect(within(panel).queryByText(gone, { exact: true })).toBeNull()
  await userEvent.click(screen.getByRole('tab', { name: 'Knowledge' }))
  expect(panel).not.toHaveTextContent('+ Add knowledge on the Knowledge page')
  expect(panel).not.toHaveTextContent('A switch turns it on (as a map) or off and saves at once.')
  expect(within(panel).getByRole('button', { name: 'Memory › Sources →' })).toBeInTheDocument()
})

test('a tool switched off on the Tools page is said to be, and the role keeps it (slice 61)', async () => {
  await open({ ...coder, tools: [...coder.tools, 'web_search'] }, { off: ['web_search', 'http_request'] })
  expect(tile('Search the web')).toHaveAttribute('aria-pressed', 'true')
  expect(tile('Search the web')).toHaveAccessibleDescription(/off on the Tools page/)
  expect(tile('Search the web')).not.toHaveTextContent('asks you')
  expect(tile('Web requests')).toHaveTextContent('off on the Tools page')
  expect(tile('Read files')).not.toHaveTextContent('off on the Tools page')
})

test('the Computer tools have tiles only where KOLONİ can use the computer; what is off is as the server says it', async () => {
  const none = groupsHere([{ name: 'web_search', on: true }])
  expect(none).not.toContain('Computer')
  expect(groupsHere([{ name: 'computer', on: false }])).toContain('Computer')
  const off = switchedOff([
    { name: 'computer_look', on: false, held_by: 'computer' },
    { name: 'web_search', on: false },
    { name: 'computer_light', on: true },
  ])
  expect(off).toEqual(['computer_look', 'web_search'])

  await open(coder, { groups: none })
  expect(screen.queryByRole('button', { name: 'Look at a window' })).toBeNull()
  expect(tile('Read files')).toBeInTheDocument()
})
