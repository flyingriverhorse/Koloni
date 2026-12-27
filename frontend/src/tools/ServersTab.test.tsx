import { act, cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { api } from '../api/client'
import type { McpRead, McpServer, McpTool, Role } from '../api/types'
import { READY, readyOf } from './ready'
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
const role = (id: string, name: string, mcp: string[] = []) => ({ id, name, mcp, updated_at: 't0' }) as Role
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
/** A server's flower. */
const plant = (name: string) => screen.getByRole('button', { name: new RegExp(`^${name} `) })
/** The two folds of its panel. */
const edit = () => userEvent.click(screen.getByRole('button', { name: 'Its setup' }))
const pick = () => userEvent.click(screen.getByRole('button', { name: 'Choose which tools' }))
/** A tool's three marks, and the one it has. */
const marks = (name: string) => screen.getByRole('group', { name: `When an agent calls ${name}` })
const marked = (name: string) =>
  within(marks(name))
    .getAllByRole('button')
    .find(button => button.getAttribute('aria-pressed') === 'true')
    ?.getAttribute('value')

afterEach(() => {
  vi.restoreAllMocks()
})

/** What the page asks of who works with a server, and who last did. */
function use(now: { server_id: string; agents: string[] }[], last: { agent: string; at: string } | null = null) {
  return vi.spyOn(api, 'get').mockImplementation(async (path: string) => (path.endsWith('/in-use') ? now : last))
}

test('each flower says how its server stands, in words: on, turned off, not read, not started, changed, in use', async () => {
  const roles = [role('r1', 'Lead', ['aa', 'bb', 'cc', 'dd', 'ee', 'gg', 'hh'])]
  const stale = [tool('scan', { unusable: 'its command changed' })]
  const servers = [
    server({ id: 'a', name: 'aa' }),
    server({ id: 'b', name: 'bb', trusted: false }),
    server({ id: 'c', name: 'cc', enabled: false }),
    server({ id: 'd', name: 'dd', read_error: 'It ended at once.' }),
    server({ id: 'e', name: 'ee', read_at: null, tools: [] }),
    server({ id: 'f', name: 'ff' }),
    server({ id: 'g', name: 'gg', tools: stale }),
    server({ id: 'h', name: 'hh', tools: [tool('scan', { mark: 'off' })] }),
  ]
  use([{ server_id: 'a', agents: ['Lead', 'Coder'] }])
  render(<ToolsPage servers={servers} roles={roles} {...handlers()} />)
  const flowers = () => within(screen.getByRole('list', { name: 'Servers' })).getAllByRole('button')
  // the bee is with the one an agent has a call open to, and only there
  await vi.waitFor(() => expect(flowers()[0]).toHaveAccessibleName('aa Orchestrator and Coder are using it'))
  expect(document.querySelectorAll('.bee')).toHaveLength(1)
  expect(flowers()[0].querySelector('.bee')).not.toBeNull()
  expect(flowers().map(flower => flower.textContent)).toEqual([
    'aa Orchestrator and Coder are using it',
    'bb 2 tools, watched',
    'cc Turned off',
    'dd Could not be read',
    'ee Not started yet',
    'ff No agent has it yet',
    'gg Read its tools again',
    'hh No tool is on',
  ])
  // and by its shape, not its colour alone
  expect(flowers().map(flower => flower.querySelector('.flower')!.getAttribute('class'))).toEqual([
    'flower flower-open',
    'flower flower-open',
    'flower flower-off',
    'flower flower-bad',
    'flower flower-bud',
    'flower flower-open',
    'flower flower-bud',
    'flower flower-off',
  ])
  // no panel is open until a flower is pressed; pressed again it closes
  expect(document.querySelector('.open-panel')).toBeNull()
  await userEvent.click(flowers()[2])
  expect(flowers()[2]).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByRole('region', { name: 'cc' })).toHaveTextContent('It is turned off: no agent is given it.')
  await userEvent.click(flowers()[2])
  expect(document.querySelector('.open-panel')).toBeNull()
})

test('a ready server with no key: Add adds it and starts nothing; its panel says what would be started, and asks', async () => {
  const h = handlers()
  const made = server({
    id: 'n',
    name: 'context7',
    command: ['npx', '-y', '@upstash/context7-mcp@4.9.19'],
    env_names: [],
    tools: [],
    read_at: null,
    trusted: false,
  })
  h.onAdd.mockResolvedValueOnce(made)
  const { rerender } = render(<ToolsPage servers={[]} roles={[role('r2', 'Coder')]} {...h} />)
  expect(screen.getByText('Nothing planted yet')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Add Context7' }))
  expect(h.onAdd).toHaveBeenCalledExactlyOnceWith({ name: 'context7', command: made.command, env: {} })
  rerender(<ToolsPage servers={[made]} roles={[role('r2', 'Coder')]} {...h} />)
  expect(plant('Context7')).toHaveAccessibleName('Context7 Not started yet')
  const ask = screen.getByRole('region', { name: 'Read its tools?' })
  expect(ask).toHaveTextContent(
    'It may download @upstash/context7-mcp@4.9.19 from the internet before it starts. The server runs on this machine with your rights.',
  )
  expect(ask).toHaveTextContent('npx -y @upstash/context7-mcp@4.9.19')
  expect(ask).toHaveTextContent('Licence MIT.')
  expect(within(ask).getByRole('link')).toHaveAttribute('href', 'https://github.com/upstash/context7')
  expect(within(ask).getByRole('checkbox', { name: /osv\.dev/ })).toBeChecked()
  expect(screen.getByRole('region', { name: 'What does it do?' })).toBeInTheDocument()
  // the question has the focus, not its yes: a second Enter starts nothing
  expect(ask).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(h.onRead).not.toHaveBeenCalled()
  await userEvent.click(within(ask).getByRole('button', { name: 'Download and read' }))
  expect(h.onRead).toHaveBeenCalledExactlyOnceWith('n', true)
  // read since: opened again, it does not ask again by itself
  const readNow = { ...made, read_at: '2026-12-25T10:00:00Z', tools: [tool('scan')] }
  rerender(<ToolsPage servers={[readNow]} roles={[role('r2', 'Coder')]} {...h} />)
  await userEvent.click(plant('Context7'))
  await userEvent.click(plant('Context7'))
  expect(screen.queryByRole('region', { name: 'Read its tools?' })).toBeNull()
  // no role was given it by adding it; it is no longer offered below
  expect(h.onRoleServers).not.toHaveBeenCalled()
  expect(screen.getByText('No agent may use it yet.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Choose which agents' }))
  expect(screen.getByRole('checkbox', { name: 'Coder' })).not.toBeChecked()
  expect(screen.queryByRole('button', { name: 'Add Context7' })).toBeNull()
})

test('one that needs a key asks for it in place, says where to get it, and is not added without it', async () => {
  const h = handlers()
  const { container } = render(<ToolsPage servers={[server({ name: 'supabase' })]} roles={[]} {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Add Supabase' }))
  const field = screen.getByLabelText('Supabase access token')
  expect(field).toHaveFocus()
  expect(field).toHaveAttribute('type', 'password')
  expect(field).toHaveAccessibleDescription(/kept in plain text in KOLONİ’s database on this computer/)
  expect(screen.getByRole('link', { name: /^Get one on Supabase/ })).toHaveAttribute(
    'href',
    'https://supabase.com/dashboard/account/tokens',
  )
  const add = screen.getByRole('button', { name: 'Add' })
  expect(add).toBeDisabled()
  await userEvent.type(field, ' sbp_abc ')
  expect(container.innerHTML).not.toContain('sbp_abc')
  // refused: said there, and what was typed stays
  h.onAdd.mockRejectedValueOnce(new Error('down'))
  await userEvent.click(add)
  expect(await screen.findByRole('alert')).toHaveTextContent('Supabase was not added: down')
  expect(field).toHaveValue(' sbp_abc ')
  await userEvent.click(add)
  // (its name is another server's here: a free one is taken)
  expect(h.onAdd).toHaveBeenLastCalledWith({
    name: 'supabase-2',
    command: ['npx', '-y', '@supabase/mcp-server-supabase@0.23.0', '--read-only'],
    env: { SUPABASE_ACCESS_TOKEN: 'sbp_abc' },
  })
  expect(screen.queryByLabelText('Supabase access token')).toBeNull()
})

test('the ready servers: the eight, each pinned to a version and a name the server may have', () => {
  expect(READY.map(ready => ready.title)).toEqual([
    'Context7',
    'DBHub',
    'Supabase',
    'Figma (Framelink)',
    'Sentry',
    'Mobile MCP',
    'shadcn/ui',
    'REA',
  ])
  for (const ready of READY) {
    expect(ready.command.join(' ')).toMatch(new RegExp(`^npx -y ${ready.package}@\\d+\\.\\d+\\.\\d+( |$)`))
    expect(ready.name).toMatch(/^[a-z][a-z0-9-]{0,13}$/)
  }
})

test('a server is a ready one by the package it starts, not by a word of its command', () => {
  const is = (...command: string[]) => readyOf({ command })?.title
  expect(is('npx', '-y', 'other-pkg', 'shadcn')).toBeUndefined()
  expect(is('npx', '-y', 'shadcn-extra@1.0.0')).toBeUndefined()
  expect(is('npx', 'shadcn')).toBe('shadcn/ui')
  expect(is('cmd', '/c', 'npx', '-y', '@bytebase/dbhub@latest', '--readonly')).toBe('DBHub')
  for (const ready of READY) expect(is(...ready.command)).toBe(ready.title)
})

test('a search shows what there is over what can be added; Cancel of a key’s form goes back to its Add', async () => {
  const own = server({ id: 's9', name: 'phone-farm' })
  render(<ToolsPage servers={[own]} roles={[]} {...handlers()} />)
  await userEvent.type(screen.getByRole('searchbox', { name: 'Search what your agents could do' }), 'phone')
  const show = screen.getByRole('button', { name: 'Show phone-farm' })
  const offer = screen.getByRole('button', { name: 'Add Mobile MCP' })
  expect(show.compareDocumentPosition(offer)).toBe(Node.DOCUMENT_POSITION_FOLLOWING)
  await userEvent.clear(screen.getByRole('searchbox'))
  await userEvent.click(screen.getByRole('button', { name: 'Add Supabase' }))
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.getByRole('button', { name: 'Add Supabase' })).toHaveFocus()
})

test('the search is by what a server does; one that is there already is shown, one not there says how to add it', async () => {
  const dbhub = server({ id: 'db', name: 'dbhub', command: ['npx', '-y', '@bytebase/dbhub@2.0.0'] })
  render(<ToolsPage servers={[dbhub, server({ name: 'our-tickets' })]} roles={[]} {...handlers()} />)
  const find = screen.getByRole('searchbox', { name: 'Search what your agents could do' })
  const offered = () =>
    screen.queryAllByRole('button', { name: /^Add (?!your own)/ }).map(b => b.getAttribute('aria-label'))
  expect(offered()).toHaveLength(8)
  await userEvent.type(find, 'PHONE')
  expect(offered()).toEqual(['Add Mobile MCP'])
  await userEvent.clear(find)
  await userEvent.type(find, 'postgres')
  // one that asks for something is offered again, under the one there is: another database
  expect(offered()).toEqual(['Add DBHub'])
  expect(screen.getByText(/^DBHub\. You have one: this adds another\./)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Show DBHub' }))
  expect(plant('DBHub')).toHaveAttribute('aria-expanded', 'true')
  await userEvent.clear(find)
  await userEvent.type(find, 'tickets')
  expect(screen.getByRole('button', { name: 'Show our-tickets' })).toBeInTheDocument()
  await userEvent.clear(find)
  await userEvent.type(find, 'coffee')
  expect(screen.getByText('None of these does that')).toBeInTheDocument()
})

test('Turn off and Turn on; a refused one says why', async () => {
  const h = handlers()
  use([], { agent: 'Lead', at: new Date(Date.now() - 2 * 3600_000).toISOString() })
  const { rerender } = render(<ToolsPage servers={[server()]} roles={[]} picked="s1" {...h} />)
  // who last called it, from the record
  expect(await screen.findByText(/Last called by Orchestrator, 2 h ago\./)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Turn off' }))
  expect(h.onSave).toHaveBeenCalledExactlyOnceWith('s1', { enabled: false })
  rerender(<ToolsPage servers={[server({ enabled: false })]} roles={[]} picked="s1" {...h} />)
  expect(plant('rea')).toHaveAccessibleName('rea Turned off')
  await pick()
  expect(marked('patch')).toBe('free')
  h.onSave.mockRejectedValueOnce(new Error('refused'))
  await userEvent.click(screen.getByRole('button', { name: 'Turn on' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('refused')
})

test('Remove asks first and says what goes with it; then the flower beside has the focus, or the button that adds', async () => {
  const h = handlers()
  const two = [server(), server({ id: 's2', name: 'fetch', env_names: [] })]
  const roles = [role('r1', 'Lead', ['rea'])]
  const { rerender } = render(<ToolsPage servers={two} roles={roles} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Remove' }))
  expect(
    screen.getByText(
      'Remove rea? What was typed for REA_TOKEN is deleted. What you chose for each of its tools is lost. Orchestrator can no longer use it. It cannot be undone.',
    ),
  ).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Keep it' }))
  expect(h.onDelete).not.toHaveBeenCalled()
  await userEvent.click(screen.getByRole('button', { name: 'Remove' }))
  await userEvent.click(screen.getByRole('button', { name: 'Remove it' }))
  expect(h.onDelete).toHaveBeenCalledExactlyOnceWith('s1')
  rerender(<ToolsPage servers={[two[1]]} roles={roles} {...h} />)
  expect(plant('fetch')).toHaveFocus()
  expect(document.querySelector('.open-panel')).toBeNull()
  await userEvent.click(plant('fetch'))
  await userEvent.click(screen.getByRole('button', { name: 'Remove' }))
  await userEvent.click(screen.getByRole('button', { name: 'Remove it' }))
  rerender(<ToolsPage servers={[]} roles={roles} {...h} />)
  expect(screen.getByRole('button', { name: 'Add your own' })).toHaveFocus()
  // none is left: the ready ones are the page
  expect(screen.getAllByRole('button', { name: /^Add (?!your own)/ })).toHaveLength(READY.length)
})

test('a server not trusted yet says that every use is looked at first, and is trusted by its button', async () => {
  const h = handlers()
  const { unmount } = render(<ToolsPage servers={[server({ trusted: false })]} roles={[]} picked="s1" {...h} />)
  expect(screen.getByRole('tab', { name: 'Servers 1 watching' })).toBeInTheDocument()
  expect(
    screen.getByText(/You have not trusted it yet: a second model looks at each use first, also of a tool that/),
  ).toBeInTheDocument()
  // the rest behind the ⓘ
  const why = screen.getByText(/told that you have not trusted the server, and “Runs without asking” waits/)
  expect(why).not.toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Trust this server' }))
  expect(h.onSave).toHaveBeenCalledExactlyOnceWith('s1', { trusted: true })
  h.onSave.mockRejectedValueOnce(new Error('refused'))
  await userEvent.click(screen.getByRole('button', { name: 'Trust this server' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('refused')
  unmount()
  // a package that updates itself says what trust covers; one pinned does not
  const of = (spec: string) => server({ trusted: false, command: ['npx', '-y', spec] })
  const latest = render(<ToolsPage servers={[of('@scope/srv')]} roles={[]} picked="s1" {...h} />)
  expect(screen.getByRole('button', { name: 'Trust this server' })).toHaveAccessibleDescription(
    '@scope/srv updates itself: trust covers future versions',
  )
  latest.unmount()
  render(<ToolsPage servers={[of('@scope/srv@1.2.0')]} roles={[]} picked="s1" {...h} />)
  expect(screen.queryByText(/updates itself/)).toBeNull()
})

test('a trusted one says how many of its tools run without asking, and that kept ones may where none can be shown', () => {
  const said = (over: Partial<McpServer>, words: string) => {
    render(<ToolsPage servers={[server(over)]} roles={[]} picked="s1" {...handlers()} />)
    expect(screen.getByText(words, { exact: false })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Trust this server' })).toBeNull()
    cleanup()
  }
  said({}, 'You trust it. 1 tool runs without asking; at each use of the other 1 a second model looks first.')
  said({ tools: [tool('a', { mark: 'free' })] }, 'You trust it. Its tools run without asking.')
  said(
    { tools: [tool('a')] },
    'You trust it. A second model still looks at each use first, until you mark a tool “Runs without asking”.',
  )
  said({ tools: [], read_error: 'x' }, 'Its tools cannot be shown: one kept from before may run without asking.')
})

test('a reading that takes a trusted server’s trust back: its flower says it changed, the difference by name, Trust it again', async () => {
  const h = handlers()
  const after = server({ trusted: false })
  h.onRead.mockResolvedValueOnce({ server: after, new: ['scan'], changed: ['patch'], gone: [] })
  const { rerender } = render(<ToolsPage servers={[server()]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  // (the store puts the server read in place of the one before)
  rerender(<ToolsPage servers={[after]} roles={[]} {...h} />)
  expect(plant('rea')).toHaveAccessibleName('rea Changed: look again')
  expect(plant('rea').querySelector('.flower-changed')).not.toBeNull()
  expect(screen.getByText(/so that trust was taken back\. A second model looks at each use first\./)).toBeVisible()
  const see = screen.getByRole('button', { name: 'See the difference' })
  const found = document.getElementById(see.getAttribute('aria-controls')!)!
  expect(found).not.toBeVisible()
  await userEvent.click(see)
  expect(see).toHaveAttribute('aria-expanded', 'true')
  expect(found).toBeVisible()
  expect(found).toHaveTextContent('New: scan. Changed: patch - one that ran without asking is judged first again.')
  // closed and opened again, the page still knows
  await userEvent.click(plant('rea'))
  await userEvent.click(plant('rea'))
  await userEvent.click(screen.getByRole('button', { name: 'Trust it again' }))
  expect(h.onSave).toHaveBeenLastCalledWith('s1', { trusted: true })
  // trusted again: no longer changed, and that reading is spent
  rerender(<ToolsPage servers={[server()]} roles={[]} {...h} />)
  expect(screen.queryByRole('button', { name: 'See the difference' })).toBeNull()
  rerender(<ToolsPage servers={[server({ trusted: false, command: ['my-rea', '--other'] })]} roles={[]} {...h} />)
  expect(plant('rea')).toHaveAccessibleName('rea No agent has it yet, watched')
  expect(screen.getByRole('button', { name: 'Trust this server' })).toBeEnabled()
})

test('a server shows its command, its variables by name only and what each tool costs a step', async () => {
  render(<ToolsPage servers={[server()]} roles={[]} picked="s1" {...handlers()} />)
  // its setup and its tools are folded
  expect(screen.queryByLabelText('Name')).not.toBeInTheDocument()
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  await edit()
  expect(screen.getByRole('button', { name: 'Its setup' })).toHaveAttribute('aria-expanded', 'true')
  expect(screen.getByTitle('my-rea --stdio')).toHaveTextContent('my-rea --stdio')
  expect(screen.getByLabelText('Name')).toHaveValue('rea')
  expect(screen.getByLabelText('Name')).toHaveAttribute('readonly')
  expect(screen.getByLabelText('Command')).toHaveValue('my-rea\n--stdio')
  // the value of a saved variable is not here to show: an empty field, written as a password
  expect(screen.getByText('REA_TOKEN')).toBeInTheDocument()
  expect(screen.getByLabelText('New value of REA_TOKEN')).toHaveValue('')
  expect(screen.getByLabelText('New value of REA_TOKEN')).toHaveAttribute('type', 'password')
  await pick()
  const row = (name: string) => within(screen.getByRole('row', { name: new RegExp(`^${name}`) }))
  // the description is the server's, and said to be - and so are a tool's inputs, which can be opened
  expect(screen.getByRole('columnheader', { name: 'The server’s own description and inputs' })).toBeInTheDocument()
  expect(row('scan').getByText('“Does scan.”')).toBeInTheDocument()
  expect(row('scan').getByText('Its inputs, as an agent is given them').closest('details')).toHaveTextContent(
    '"type": "object"',
  )
  expect(row('bad name!').queryByText(/Its inputs/)).not.toBeInTheDocument()
  expect(row('scan').getByText('about 1,200 characters')).toBeInTheDocument()
  // its three marks side by side, in the card's words, the one it has pressed - with a check, not by its ground alone
  expect(
    within(marks('patch'))
      .getAllByRole('button')
      .map(button => button.getAttribute('value')),
  ).toEqual(['free', 'ask', 'off'])
  const free = within(marks('patch')).getByRole('button', { name: 'Runs without asking' })
  expect(free).toHaveAttribute('aria-pressed', 'true')
  expect(free.querySelector('svg')).not.toBeNull()
  expect(within(marks('patch')).getByRole('button', { name: 'Ask' }).querySelector('svg')).toBeNull()
  // green only on a trusted server, where it does run without asking
  expect(free).toHaveClass('tools-mark-free')
  expect(marked('scan')).toBe('ask')
  // one that cannot be offered says why, and has no mark to set
  expect(row('bad name!').getByText(/Not offered: its name has characters other than/)).toBeInTheDocument()
  expect(row('bad name!').queryByRole('group', { name: /When an agent calls/ })).not.toBeInTheDocument()
  // the sum counts what is on: not the one switched off, not the one that cannot be offered
  expect(screen.getByText(/2 tools on: about 1,500 characters added to every model step/)).toBeInTheDocument()
  // and it is said above the table too, in sight before the table is read to its end
  const above = screen.getByText(/^2 of 4 tools on · about 1,500 characters added to every model step$/)
  expect(above.compareDocumentPosition(screen.getByRole('table')) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
})

const names = () => screen.queryAllByRole('rowheader').map(th => th.textContent)

test('a search box lists the tools whose name or description has what is typed, as it is typed', async () => {
  const tools = [
    tool('scan', { chars: 1200 }),
    tool('patch', { description: 'Changes a file in place.' }),
    tool('wipe', { mark: 'off' }),
    tool('listing', { description: 'Scans a folder.' }),
  ]
  render(<ToolsPage servers={[server({ tools })]} roles={[]} picked="s1" {...handlers()} />)
  await pick()
  const find = screen.getByRole('searchbox', { name: 'Find a tool' })
  expect(names()).toEqual(['scan', 'patch', 'wipe', 'listing'])
  // by name, whatever the case
  await userEvent.type(find, 'PAT')
  expect(names()).toEqual(['patch'])
  expect(screen.getByText(/· 1 shown$/)).toBeInTheDocument()
  // by description: "scan" is one tool's name and in another's description
  await userEvent.clear(find)
  await userEvent.type(find, 'scan')
  expect(names()).toEqual(['scan', 'listing'])
  // a mark is still set from a row that was found
  expect(marked('listing')).toBe('ask')
  // what is on is counted over all of the server's tools, not over the ones shown
  expect(
    screen.getByText(/^3 of 4 tools on · about 1,800 characters added to every model step · 2 shown$/),
  ).toBeInTheDocument()
  expect(screen.getByText(/3 tools on: about 1,800 characters added to every model step/)).toBeInTheDocument()
  // nothing found is said, in place of an empty table
  await userEvent.type(find, 'zzz')
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  expect(screen.getByText('No tool has “scanzzz” in its name or description.')).toBeInTheDocument()
  // emptied, every tool is listed again
  await userEvent.clear(find)
  expect(names()).toEqual(['scan', 'patch', 'wipe', 'listing'])
})

test('all of a server’s tools that can be offered are set to Ask or to Off in one request - never to "Runs without asking"', async () => {
  const h = handlers()
  render(<ToolsPage servers={[server()]} roles={[]} picked="s1" {...h} />)
  await pick()
  await userEvent.click(screen.getByRole('button', { name: 'Set all to Off' }))
  // one request, with every tool that has a mark: not the one that cannot be offered
  expect(h.onSave).toHaveBeenCalledExactlyOnceWith('s1', { marks: { scan: 'off', patch: 'off', wipe: 'off' } })
  await userEvent.click(screen.getByRole('button', { name: 'Set all to Ask' }))
  expect(h.onSave).toHaveBeenLastCalledWith('s1', { marks: { scan: 'ask', patch: 'ask', wipe: 'ask' } })
  // all is all: a search narrows what is listed, not what "all" means
  await userEvent.type(screen.getByRole('searchbox', { name: 'Find a tool' }), 'scan')
  expect(names()).toEqual(['scan'])
  await userEvent.click(screen.getByRole('button', { name: 'Set all to Off' }))
  expect(h.onSave).toHaveBeenLastCalledWith('s1', { marks: { scan: 'off', patch: 'off', wipe: 'off' } })
  expect(h.onSave).toHaveBeenCalledTimes(3)
  // leave to run without asking is given tool by tool, never to all at once
  expect(screen.getAllByRole('button', { name: /^Set all to / }).map(button => button.textContent)).toEqual([
    'Set all to Ask',
    'Set all to Off',
  ])
  // (each tool's own "Runs without asking" is in its own row's group, and only there)
  expect(
    screen
      .getAllByRole('button', { name: /without asking/i })
      .every(button => button.closest('[role="group"]')?.getAttribute('aria-label')?.startsWith('When an agent calls')),
  ).toBe(true)
  // what "all" means is behind the ⓘ beside them, and describes it
  const why = screen.getByText(/^Each sets every one of this server’s 3 tools that can be offered/)
  expect(why).not.toBeVisible()
  expect(why).toHaveTextContent('and not only the 1 shown. It cannot be undone.')
})

test('a refused "set all" says why, and a server none of whose tools can be offered has nothing to set', async () => {
  const h = handlers()
  h.onSave.mockRejectedValueOnce({ detail: 'the server was removed' })
  const { unmount } = render(<ToolsPage servers={[server()]} roles={[]} picked="s1" {...h} />)
  await pick()
  await userEvent.click(screen.getByRole('button', { name: 'Set all to Ask' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('the server was removed')
  unmount()
  render(
    <ToolsPage
      servers={[
        server({ tools: [tool('bad name!', { unusable: 'its name has characters other than letters', chars: null })] }),
      ]}
      roles={[]}
      picked="s1"
      {...h}
    />,
  )
  await pick()
  expect(screen.getByRole('button', { name: 'Set all to Ask' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Set all to Off' })).toBeDisabled()
})

test('a server whose tools fill what KOLONİ keeps of one says on its card that it may have more', async () => {
  const many = Array.from({ length: 200 }, (_, n) => tool(`tool_${n + 1}`))
  const said = 'KOLONİ offers the first 200 tools of a server: this one may have more.'
  const { rerender } = render(<ToolsPage servers={[server({ tools: many })]} roles={[]} picked="s1" {...handlers()} />)
  expect(await screen.findByText(said)).toBeInTheDocument()
  rerender(<ToolsPage servers={[server({ tools: many.slice(1) })]} roles={[]} picked="s1" {...handlers()} />)
  expect(screen.queryByText(said)).not.toBeInTheDocument()
})

test('a server with 170 tools: the first 8 and "+ 162 more", none of their inputs open; a search lists every one it finds', async () => {
  const many = Array.from({ length: 170 }, (_, n) =>
    tool(`tool_${n + 1}`, { description: n % 10 === 0 ? 'Reads a listing.' : 'Writes a contract.' }),
  )
  render(<ToolsPage servers={[server({ tools: many })]} roles={[]} picked="s1" {...handlers()} />)
  await pick()
  expect(names()).toEqual(['tool_1', 'tool_2', 'tool_3', 'tool_4', 'tool_5', 'tool_6', 'tool_7', 'tool_8'])
  expect(document.querySelectorAll('details[open]')).toHaveLength(0)
  expect(
    screen.getByText(/^170 of 170 tools on · about 51,000 characters added to every model step$/),
  ).toBeInTheDocument()
  // typed: every one found, past the first 8
  await userEvent.type(screen.getByRole('searchbox', { name: 'Find a tool' }), 'listing')
  expect(names()).toHaveLength(17)
  expect(screen.queryByRole('button', { name: /more$/ })).not.toBeInTheDocument()
  await userEvent.clear(screen.getByRole('searchbox', { name: 'Find a tool' }))
  expect(names()).toHaveLength(8)
  // "+ N more" lists them all, every column and mark with them
  await userEvent.click(screen.getByRole('button', { name: '+ 162 more' }))
  expect(names()).toHaveLength(170)
  expect(marked('tool_170')).toBe('ask')
  expect(screen.queryByRole('button', { name: /more$/ })).not.toBeInTheDocument()
})

test('the Servers tab says in one line what a server is; that it runs with your rights and what it is not held to are behind its ⓘ', async () => {
  render(<ToolsPage servers={[]} roles={[]} {...handlers()} />)
  const panel = screen.getByRole('tabpanel', { name: /^Servers/ })
  const lead = panel.querySelector('.tools-lead')!
  expect(lead).toHaveTextContent(
    /^Each is a program that runs on this computer with your rights\. Until you trust it, a second model looks at each use first\./,
  )
  // the rest, all of it there, behind a button that can be focused and is described by it, closed
  const about = within(panel).getAllByRole('button', { name: 'About this' })[0]
  const more = document.getElementById(about.getAttribute('aria-describedby')!)!
  expect(more).not.toBeVisible()
  expect(about).toHaveAccessibleDescription(/A server runs with your rights on this machine\./)
  about.focus()
  expect(about).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(more).toBeVisible()
  expect(more).toHaveTextContent('Programs that give agents more tools (MCP).')
  expect(more).toHaveTextContent('A server you add is watched: the judge looks at every call until you trust it.')
  expect(more).toHaveTextContent('A judge is a second model’s reading, not a wall.')
  expect(more).toHaveTextContent('It is not held to the project folder, to working copies or to the permission level')
  expect(more).toHaveTextContent('“Runs without asking” is your word: KOLONİ cannot check that a tool only reads.')
  expect(more).toHaveTextContent('is not put on record as a change')
  expect(more).toHaveTextContent('put a secret in a variable')
  expect(more).toHaveTextContent(
    'It is started in an empty folder of KOLONİ’s own, never in a project or a working copy',
  )
  expect(more).toHaveTextContent('Its tools are given full paths')
  expect(more).toHaveTextContent(
    'an agy older than 1.4.9, or when an agent works only to answer another agent’s message or to speak in a discussion',
  )
  // what "How this works" said, and nothing else says, is in the fold
  expect(more).toHaveTextContent(
    'Only the servers added here are started by KOLONİ: a project’s .mcp.json is not read.',
  )
  expect(screen.queryByText('How this works')).not.toBeInTheDocument()
  expect(screen.queryByRole('note')).not.toBeInTheDocument()
})

test('the form says what is true of the command line and of the name', async () => {
  render(<ToolsPage servers={[]} roles={[]} {...handlers()} />)
  await add(/^A server, by hand/)
  // what is true of the command line: a launcher is read by the command interpreter
  // what saving refuses is in sight; why is behind ⓘ, closed, and still describes the field
  const note = screen.getByText(/^The program, then each argument on a line of its own \(at most 20\)\./)
  expect(note).toHaveTextContent(
    'For a .cmd or .bat program (npx on Windows is one), saving refuses % ! ^ & | < > in its path and its arguments.',
  )
  expect(note.closest('.hint')).toBeNull()
  const why = screen.getByText(/^A bare name is looked for on PATH/)
  expect(why).not.toBeVisible()
  expect(why).toHaveTextContent(
    'A .cmd or .bat file is the exception: the Windows command interpreter runs it and would act on those characters.',
  )
  expect(screen.getByLabelText('Command')).toHaveAccessibleDescription(
    /at most 20\)\. For a \.cmd or \.bat program .* A bare name is looked for on PATH/,
  )
  expect(
    screen.getByText(/1 to 16 of a-z, 0-9 and -, starting with a letter\. It cannot be changed later/),
  ).toBeInTheDocument()
})

test('a new server is sent with one argument a line and its variables', async () => {
  const h = handlers()
  render(<ToolsPage servers={[]} roles={[]} {...h} />)
  await add(/^A server, by hand/)
  await userEvent.type(screen.getByLabelText('Name'), 'new')
  await userEvent.type(screen.getByLabelText('Command'), 'python{Enter}  server.py  {Enter}{Enter}--stdio')
  await userEvent.click(screen.getByRole('button', { name: 'Add a variable' }))
  await userEvent.type(screen.getByLabelText('Variable 1'), 'TOKEN')
  await userEvent.type(screen.getByLabelText('Value 1'), 'secret-value')
  expect(screen.getByLabelText('Value 1')).toHaveAttribute('type', 'password')
  await userEvent.click(screen.getByRole('button', { name: 'Add server' }))
  expect(h.onAdd).toHaveBeenCalledWith({
    name: 'new',
    command: ['python', 'server.py', '--stdio'],
    env: { TOKEN: 'secret-value' },
  })
})

test('saving sends only what changed: a new value, a variable taken away, another command', async () => {
  const h = handlers()
  render(<ToolsPage servers={[server({ env_names: ['KEEP', 'REA_TOKEN', 'OLD'] })]} roles={[]} picked="s1" {...h} />)
  await edit()
  await userEvent.type(screen.getByLabelText('New value of REA_TOKEN'), 'another')
  await userEvent.click(screen.getByRole('button', { name: 'Remove OLD' }))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  // the variable that was not touched is not named, and the command that did not change is not sent
  expect(h.onSave).toHaveBeenCalledWith('s1', { env: { REA_TOKEN: 'another', OLD: null } })
  expect(await screen.findByLabelText('New value of REA_TOKEN')).toHaveValue('')
  await userEvent.type(screen.getByLabelText('Command'), '{Enter}--verbose')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(h.onSave).toHaveBeenLastCalledWith('s1', { command: ['my-rea', '--stdio', '--verbose'] })
})

test('a mark is saved as it is chosen, and a role is given the server by its box', async () => {
  const h = handlers()
  const roles = [role('r1', 'Lead', ['rea', 'other']), role('r2', 'Coder', ['other'])]
  render(<ToolsPage servers={[server()]} roles={roles} picked="s1" {...h} />)
  await pick()
  await userEvent.click(within(marks('scan')).getByRole('button', { name: 'Runs without asking' }))
  expect(h.onSave).toHaveBeenCalledWith('s1', { marks: { scan: 'free' } })
  await userEvent.click(within(marks('patch')).getByRole('button', { name: 'Off' }))
  expect(h.onSave).toHaveBeenLastCalledWith('s1', { marks: { patch: 'off' } })
  // the one it has, pressed again, saves nothing
  await userEvent.click(within(marks('wipe')).getByRole('button', { name: 'Off' }))
  expect(h.onSave).toHaveBeenCalledTimes(2)
  h.onSave.mockClear()
  // no arrow key, Home or End changes a mark (the review's K1, K2): only a press does
  within(marks('scan')).getByRole('button', { name: 'Ask' }).focus()
  await userEvent.keyboard('{ArrowUp}{ArrowLeft}{ArrowDown}{ArrowRight}{Home}{End}')
  within(marks('wipe')).getByRole('button', { name: 'Off' }).focus()
  await userEvent.keyboard('{ArrowDown}{ArrowRight}')
  expect(h.onSave).not.toHaveBeenCalled()
  // The Lead is shown as the Orchestrator; what is saved is its role's own (r1).
  expect(screen.getByText('Orchestrator may use it.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Choose which agents' }))
  expect(screen.getByLabelText('Orchestrator')).toBeChecked()
  expect(screen.getByLabelText('Coder')).not.toBeChecked()
  await userEvent.click(screen.getByLabelText('Coder'))
  expect(h.onRoleServers).toHaveBeenCalledWith('r2', ['other', 'rea'], 't0')
  await userEvent.click(screen.getByLabelText('Orchestrator'))
  expect(h.onRoleServers).toHaveBeenLastCalledWith('r1', ['other'], 't0')
})

test('reading its tools says what that reading found', async () => {
  const h = handlers()
  render(<ToolsPage servers={[server()]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  // (not a package of npm's or PyPI's: osv.dev is not asked)
  expect(h.onRead).toHaveBeenCalledWith('s1', false)
  expect(await screen.findByRole('status')).toHaveTextContent(
    '4 tools read. New: scan. Changed: patch - one that ran without asking is judged first again. Gone: old.',
  )
})

test('a server that runs a file from a project is started only once the user says so (97)', async () => {
  const h = handlers()
  // (a name that turns the text around: written out, and sent back as it is)
  const files = { 'C:\\proj\\tools\\server\u202eyp.py': 'a'.repeat(64) }
  h.onRead.mockResolvedValueOnce({ server: server(), new: [], changed: [], gone: [], in_project: files })
  render(<ToolsPage servers={[server()]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  const card = await screen.findByRole('region', { name: 'Start it anyway?' })
  expect(card).toHaveTextContent(
    'This server runs C:\\proj\\tools\\server\\u202eyp.py from your project, which agents can change.',
  )
  expect(screen.queryByRole('status')).not.toBeInTheDocument() // nothing was read
  await userEvent.click(within(card).getByRole('button', { name: 'Cancel' }))
  expect(h.onRead).toHaveBeenCalledTimes(1)
  h.onRead.mockResolvedValueOnce({ server: server(), new: [], changed: [], gone: [], in_project: files })
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  await userEvent.click(await screen.findByRole('button', { name: 'Start it anyway' }))
  // the files as the user was told them go back: changed since, they are asked about again
  expect(h.onRead).toHaveBeenLastCalledWith('s1', false, files)
  expect(await screen.findByRole('status')).toHaveTextContent('4 tools read.')
  expect(screen.queryByRole('region', { name: 'Start it anyway?' })).not.toBeInTheDocument()
})

test('the start card names a few files and says when it is asked every time', async () => {
  const h = handlers()
  const files = { 'C:\\p\\a': 'h', 'C:\\p\\b': 'h', 'C:\\p\\c': 'h', 'C:\\p\\d': null, 'C:\\p\\e': 'h' }
  h.onRead.mockResolvedValueOnce({ server: server(), new: [], changed: [], gone: [], in_project: files })
  render(<ToolsPage servers={[server()]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  const card = await screen.findByRole('region', { name: 'Start it anyway?' })
  expect(card).toHaveTextContent(
    'runs C:\\p\\a, C:\\p\\b, C:\\p\\c and 2 more (a folder of it holds more than 2000 files',
  )
  expect(card).toHaveTextContent('you are asked each time you start it here')
})

test('a server that could not be read says why, and one never read says no agent is offered any', () => {
  const failed = server({
    id: 's3',
    name: 'broken',
    tools: [],
    read_error: 'The server could not be started: the program nope was not found.',
  })
  const { unmount } = render(<ToolsPage servers={[failed]} roles={[]} picked="s3" {...handlers()} />)
  expect(screen.getByRole('alert')).toHaveTextContent(
    'Its tools could not be read. The server could not be started: the program nope was not found.',
  )
  expect(screen.queryByRole('table')).not.toBeInTheDocument()
  unmount()
  render(<ToolsPage servers={[server({ tools: [], read_at: null })]} roles={[]} picked="s1" {...handlers()} />)
  expect(screen.getByText(/Its tools have not been read yet: no agent is offered any\./)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^rea/ })).toHaveAccessibleName('rea Not started yet')
  // nothing is there to trust before its first reading
  expect(screen.queryByRole('button', { name: 'Trust this server' })).toBeNull()
})

test('a watched server’s Trust waits while its tools are being read: no tool not seen yet is trusted', async () => {
  const h = handlers()
  let done: (read: unknown) => void = () => {}
  h.onRead.mockReturnValueOnce(new Promise(resolve => (done = resolve)))
  render(<ToolsPage servers={[server({ trusted: false })]} roles={[]} picked="s1" {...h} />)
  expect(screen.getByRole('button', { name: 'Trust this server' })).toBeEnabled()
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  expect(screen.getByRole('button', { name: 'Trust this server' })).toBeDisabled()
  done({ server: server({ trusted: false }), new: [], changed: [], gone: [] })
  expect(await screen.findByRole('status')).toHaveTextContent('4 tools read.')
  expect(screen.getByRole('button', { name: 'Trust this server' })).toBeEnabled()
  // and while a change of it is saved from its editor (a mark, another command)
  let saved: (value?: unknown) => void = () => {}
  h.onSave.mockReturnValueOnce(new Promise(resolve => (saved = resolve)))
  await pick()
  await userEvent.click(within(marks('scan')).getByRole('button', { name: 'Off' }))
  expect(screen.getByRole('button', { name: 'Trust this server' })).toBeDisabled()
  saved()
  await vi.waitFor(() => expect(screen.getByRole('button', { name: 'Trust this server' })).toBeEnabled())
  // on a server not trusted, "Runs without asking" is not green: every call asks there
  expect(within(marks('patch')).getByRole('button', { name: 'Runs without asking' })).not.toHaveClass('tools-mark-free')
})

test('two servers read at once: each one’s Trust waits for its own reading (the review’s probes 2, 2b)', async () => {
  const h = handlers()
  const a = server({ id: 'a', name: 'aaa', trusted: false })
  const b = server({ id: 'b', name: 'bbb', trusted: false })
  let doneA: (read: unknown) => void = () => {}
  h.onRead.mockReturnValueOnce(new Promise(resolve => (doneA = resolve)))
  h.onRead.mockReturnValueOnce(new Promise(() => {}))
  render(<ToolsPage servers={[a, b]} roles={[]} {...h} />)
  const trust = () => screen.getByRole('button', { name: 'Trust this server' })
  const read = () => userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  await userEvent.click(plant('aaa'))
  await read()
  await userEvent.click(plant('bbb'))
  // another flower opened: its own Trust is free until its own reading starts
  expect(trust()).toBeEnabled()
  await read()
  expect(trust()).toBeDisabled()
  // b's reading starting does not free a's Trust, and a's ending frees a's, not b's
  await userEvent.click(plant('aaa'))
  expect(trust()).toBeDisabled()
  doneA({ server: a, new: [], changed: [], gone: [] })
  await vi.waitFor(() => expect(trust()).toBeEnabled())
  await userEvent.click(plant('bbb'))
  expect(trust()).toBeDisabled()
})

test('trust taken back stays said through a later clean reading, which adds what it found (the review’s probe 1)', async () => {
  const h = handlers()
  const after1 = server({ trusted: false })
  const after2 = server({ trusted: false })
  h.onRead.mockResolvedValueOnce({ server: after1, new: ['x1'], changed: ['patch'], gone: [] })
  h.onRead.mockResolvedValueOnce({ server: after2, new: ['y2'], changed: [], gone: ['old'] })
  h.onRead.mockResolvedValueOnce({ server: after2, new: [], changed: [], gone: [] })
  const { rerender } = render(<ToolsPage servers={[server()]} roles={[]} picked="s1" {...h} />)
  const readIt = () => userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  await readIt()
  rerender(<ToolsPage servers={[after1]} roles={[]} {...h} />)
  await readIt()
  rerender(<ToolsPage servers={[after2]} roles={[]} {...h} />)
  await readIt() // (clean: nothing new since the one before)
  const see = screen.getByRole('button', { name: 'See the difference' })
  expect(plant('rea')).toHaveAccessibleName('rea Changed: look again')
  await userEvent.click(see)
  expect(document.getElementById(see.getAttribute('aria-controls')!)).toHaveTextContent(
    'New: x1, y2. Changed: patch - one that ran without asking is judged first again. Gone: old.',
  )
})

test('trust taken back, then another command saved: watched for itself, not red-orange (the review’s T3)', async () => {
  const h = handlers()
  const after = server({ trusted: false })
  h.onRead.mockResolvedValueOnce({ server: after, new: ['scan'], changed: [], gone: [] })
  const { rerender } = render(<ToolsPage servers={[server()]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  rerender(<ToolsPage servers={[after]} roles={[]} {...h} />)
  expect(screen.getByRole('button', { name: 'See the difference' })).toBeInTheDocument()
  const stale = 'its server’s command or variables changed since it was read: read its tools again'
  const edited = server({ trusted: false, command: ['other-program'], tools: [tool('scan', { unusable: stale })] })
  rerender(<ToolsPage servers={[edited]} roles={[]} {...h} />)
  expect(screen.queryByRole('button', { name: 'See the difference' })).toBeNull()
  // nothing of it is offered until its tools are read again
  expect(plant('rea')).toHaveAccessibleName('rea Read its tools again')
  expect(screen.getByRole('button', { name: 'Trust this server' })).toBeInTheDocument()
})

test('a server only watched - never trusted on this page - is not said to have changed', async () => {
  const h = handlers()
  const watched = server({ trusted: false })
  h.onRead.mockResolvedValueOnce({ server: watched, new: ['scan'], changed: [], gone: [] })
  render(<ToolsPage servers={[watched]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  expect(await screen.findByRole('status')).toHaveTextContent('4 tools read. New: scan.')
  expect(plant('rea')).toHaveAccessibleName('rea No agent has it yet, watched')
  expect(screen.queryByRole('button', { name: 'See the difference' })).toBeNull()
})

test('a server whose command may download what it runs asks before each reading of its tools; one that downloads nothing does not', async () => {
  const h = handlers()
  const fetch = server({ name: 'fetch', command: ['uvx', 'mcp-server-fetch'], env_names: [], tools: [], read_at: null })
  const { unmount } = render(<ToolsPage servers={[fetch]} roles={[]} picked="s1" {...h} />)
  const read = screen.getByRole('button', { name: 'Read its tools' })
  await userEvent.click(read)
  const ask = screen.getByRole('region', { name: 'Read its tools?' })
  expect(ask).toHaveTextContent(
    'It may download mcp-server-fetch from the internet before it starts. The server runs on this machine with your rights.',
  )
  expect(within(ask).getByRole('button', { name: 'Download and read' })).toHaveFocus()
  expect(h.onRead).not.toHaveBeenCalled()
  // answered either way, the focus is back on the button that asked
  await userEvent.click(within(ask).getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('region', { name: 'Read its tools?' })).not.toBeInTheDocument()
  expect(read).toHaveFocus()
  expect(h.onRead).not.toHaveBeenCalled()
  await userEvent.click(read)
  // osv.dev is asked first, unless taken off: the name it is sent is said
  const osv = screen.getByRole('checkbox', { name: 'First look for it in osv.dev’s known-malware records' })
  expect(osv).toBeChecked()
  expect(osv).toHaveAccessibleDescription(expect.stringContaining('Sends the name mcp-server-fetch to osv.dev.'))
  await userEvent.click(screen.getByRole('button', { name: 'Download and read' }))
  expect(h.onRead).toHaveBeenCalledExactlyOnceWith('s1', true)
  await userEvent.click(read)
  await userEvent.click(screen.getByRole('checkbox', { name: /osv\.dev/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Download and read' }))
  expect(h.onRead).toHaveBeenLastCalledWith('s1', false)
  unmount()
  // read before, and its command since changed to another package: asked again, whatever was read
  const asks = async (command: string[], what: string) => {
    render(<ToolsPage servers={[server({ command })]} roles={[]} picked="s1" {...h} />)
    await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
    expect(screen.getByRole('region', { name: 'Read its tools?' })).toHaveTextContent(
      `It may download ${what} from the internet`,
    )
    cleanup()
  }
  await asks(['npx', '-y', '@scope/other-server'], '@scope/other-server')
  // a launcher by its full path (a .cmd on Windows), behind cmd /c, or a container runner
  await asks(['C:\\Program Files\\nodejs\\npx.cmd', '-y', 'x'], 'x')
  await asks(['cmd', '/c', 'npx', '-y', 'y'], 'y')
  await asks(['podman', 'run', '-i', 'quay.io/some/server'], 'the image it names')
  // a program that downloads nothing: nothing is asked
  h.onRead.mockClear()
  render(<ToolsPage servers={[server({ command: ['python', 'server.py'] })]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  expect(h.onRead).toHaveBeenCalledOnce()
  expect(screen.queryByRole('region', { name: 'Read its tools?' })).not.toBeInTheDocument()
})

test('what osv.dev said of the package is said beside what the reading found', async () => {
  const h = handlers()
  const fetch = server({ name: 'fetch', command: ['uvx', 'mcp-server-fetch'], env_names: [] })
  h.onRead.mockResolvedValueOnce({
    server: fetch,
    new: [],
    changed: [],
    gone: [],
    malware: { package: 'mcp-server-fetch', records: [], error: null },
  })
  render(<ToolsPage servers={[fetch]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  await userEvent.click(screen.getByRole('button', { name: 'Download and read' }))
  expect(await screen.findByRole('status')).toHaveTextContent(
    'osv.dev lists no known-malware record for mcp-server-fetch.',
  )
  h.onRead.mockResolvedValueOnce({
    server: fetch,
    new: [],
    changed: [],
    gone: [],
    malware: { package: 'mcp-server-fetch', records: [], error: 'api.osv.dev could not be reached' },
  })
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  await userEvent.click(screen.getByRole('button', { name: 'Download and read' }))
  expect(
    await screen.findByText(
      /osv\.dev could not be asked \(api\.osv\.dev could not be reached\): it was started without that check\./,
    ),
  ).toBeInTheDocument()
})

test('while a server that may download is started the page says that it can take minutes; of another it does not', async () => {
  const h = handlers()
  let done = (_read: McpRead) => {}
  h.onRead.mockImplementation(() => new Promise<McpRead>(resolve => (done = resolve)))
  const saying = 'It may be downloading mcp-server-fetch. The first start can take a few minutes.'
  const fetch = server({ name: 'fetch', command: ['uvx', 'mcp-server-fetch'], env_names: [], read_error: 'It ended.' })
  const { unmount } = render(<ToolsPage servers={[fetch]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }))
  expect(screen.queryByText(saying)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Download and read' }))
  expect(screen.getByRole('status')).toHaveTextContent(saying)
  expect(screen.queryByText(/It ended\./)).toBeNull()
  await act(async () => done({ server: { ...fetch, read_error: null }, new: [], changed: [], gone: [] } as McpRead))
  expect(screen.queryByText(saying)).toBeNull()
  unmount()
  render(<ToolsPage servers={[server({ tools: [], read_at: null })]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  expect(screen.getByRole('button', { name: 'Starting it…' })).toBeInTheDocument()
  expect(screen.queryByText(/downloading/)).toBeNull()
})

test('osv.dev is offered only for a package it would be asked about', async () => {
  const h = handlers()
  render(<ToolsPage servers={[server({ command: ['npx', '-y', './local-folder'] })]} roles={[]} picked="s1" {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Read its tools' }))
  // still asked, as it may download: but no name would be sent, so none is offered
  expect(screen.getByRole('region', { name: 'Read its tools?' })).toBeInTheDocument()
  expect(screen.queryByRole('checkbox', { name: /osv\.dev/ })).not.toBeInTheDocument()
  expect(screen.queryByRole('region', { name: 'What does it do?' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Download and read' }))
  expect(h.onRead).toHaveBeenCalledWith('s1', false)
})
