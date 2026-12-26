import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, expect, test, vi } from 'vitest'
import type { Category, Role, RoleModel, RolesActivity } from '../api/types'
import { ranOn } from '../shell/modelName'
import { AgentsPage } from './AgentsPage'
import { groupsOf, lastLine, mayDo, ruleText } from './chart'
import { ROLE_TOOLS } from './roleTools'

// Slice 81b: a role's lines say its tier rule and where it last ran; a role opens beside. Slice 63b: the roles once, by
// the user's own categories, each a card across the page, under the Orchestrator's strip. (Teams and recipes are gone: 0.2.1.)

const role = (over: Partial<Role>): Role => ({
  id: 'r1',
  name: 'Summarizer',
  description: 'Sums up',
  instructions: '',
  tools: ['read_file', 'run_command'],
  builtin: true,
  created_by_agent: false,
  models: null,
  provider_id: null,
  model_id: null,
  tier: null,
  tier_min: null,
  tier_max: null,
  kind: 'write',
  enabled: true,
  pick_from: null,
  max_tokens: null,
  effort: 'low',
  max_effort: 'high',
  context_window: null,
  mcp: [],
  skills: [],
  inside_cli: false,
  knows: [],
  created_at: 't',
  updated_at: 't',
  ...over,
})
const row = (over: Partial<RoleModel>): RoleModel => ({
  role: 'Summarizer',
  provider_name: 'Claude Code',
  model_id: 'haiku',
  source: 'tier',
  tier: 'balanced',
  pick_from: [],
  cannot_run: null,
  cannot_pick: {},
  run_on: [],
  level_named: false,
  follows_chat: false,
  ...over,
})
const categories: Category[] = [
  { key: 'plan', name: 'Plan', colour: 'violet' },
  { key: 'build', name: 'Build', colour: 'amber' },
  { key: 'check', name: 'Check', colour: 'green' },
  { key: 'write', name: 'Write & keep up', colour: 'blue' },
]
const handlers = () => ({
  onSave: vi.fn().mockResolvedValue(undefined),
  onCreate: vi.fn().mockResolvedValue(undefined),
  onDelete: vi.fn().mockResolvedValue(undefined),
  onReset: vi.fn().mockResolvedValue(undefined),
  onPatch: vi.fn().mockResolvedValue(undefined),
  categories,
  categoryActions: {
    addCategory: vi.fn().mockResolvedValue('k-new'),
    changeCategory: vi.fn().mockResolvedValue(undefined),
    orderCategories: vi.fn().mockResolvedValue(undefined),
    deleteCategory: vi.fn().mockResolvedValue(undefined),
  },
})

const lead = role({ id: 'lead', name: 'Lead', kind: 'plan', description: 'Talks with the user' })
const coder = role({ id: 'c', name: 'Coder', kind: 'build' })
const tester = role({ id: 't', name: 'Tester', kind: 'check', tier: 'fast' })
const devops = role({ id: 'd', name: 'DevOps', kind: 'build', enabled: false, tier_min: 'balanced' })
const mine = role({ id: 'm', name: 'Shipper', kind: 'Ship it', builtin: false })
const activity: RolesActivity = {
  last: {
    Coder: { provider_name: 'Claude Code', model_id: 'sonnet-4-8', tier: 'balanced' },
    Lead: { provider_name: 'Claude Code', model_id: 'opus-4-8', tier: null },
  },
  running: { Lead: 1 },
}
const library = () => screen.getByRole('region', { name: 'Roles' })
const region = (name: string, inside: HTMLElement = document.body) => within(inside).getByRole('region', { name })

beforeEach(() => localStorage.clear())

test('a role’s lines: the tier rule, then whose rule it is, where it last ran, or that it has not', () => {
  const providers = [{ id: 'p', name: 'Claude Code' }]
  expect(ruleText(coder, providers)).toBe('Orchestrator · fast–strongest')
  expect(ruleText(devops, providers)).toBe('Orchestrator · balanced–strongest')
  expect(ruleText(tester, providers)).toBe('Always fast')
  expect(ruleText(role({ tier_min: 'strongest' }), providers)).toBe('Always strongest') // a range of one
  expect(ruleText(role({ provider_id: 'p' }), providers)).toBe('Claude Code · its default')
  expect(ruleText(role({ provider_id: 'p', model_id: 'opus' }), providers)).toBe('Claude Code · opus')
  expect(ruleText(role({ tier: 'conversation' }), providers)).toBe('As the chat')
  expect(ruleText(role({}), providers, true)).toBe('As the chat') // the Lead's own none
  expect(lastLine(role({ tier: 'conversation' }), undefined)).toBe('your rule')
  expect(lastLine(coder, activity.last.Coder)).toBe('Last: sonnet-4-8, balanced')
  expect(lastLine(coder, { provider_name: 'Local', model_id: null, tier: null })).toBe('Last: Local')
  expect(lastLine(coder, undefined)).toBe('Not used yet')
  expect(lastLine(tester, activity.last.Coder)).toBe('your rule')
  expect(mayDo(['read_file', 'write_file', 'run_command'])).toBe('read and search · write files · run commands')
})

test('the library’s groups: the categories in their order, an empty one too, then a kind no category has', () => {
  expect(
    groupsOf([coder, tester, devops, mine], categories).map(g => [g.name, g.roles.map(r => r.name), g.listed]),
  ).toEqual([
    ['Plan', [], true],
    ['Build', ['Coder', 'DevOps'], true],
    ['Check', ['Tester'], true],
    ['Write & keep up', [], true],
    ['Ship it', ['Shipper'], false],
  ])
})

test('the library: every role once by category, a card with what it does, on / off; found by name, off - no team column, no “In no team”', async () => {
  const h = handlers()
  render(<AgentsPage roles={[lead, coder, tester, devops, mine]} {...h} />)
  const lib = library()
  expect(
    within(lib)
      .getAllByRole('region')
      .map(r => r.getAttribute('aria-label')),
  ).toEqual(['Plan', 'Build', 'Check', 'Write & keep up', 'Ship it'])
  const build = region('Build', lib)
  expect(within(build).getByRole('button', { name: /^Build/, expanded: true })).toHaveTextContent('Build2 · 1 off')
  // a card's button is named by the role alone, and described by what it does; nothing it holds is a control
  const open = within(build).getByRole('button', { name: 'Coder' })
  expect(open).toHaveAccessibleDescription('Sums up')
  expect(open.querySelector('input, button')).toBeNull()
  expect(within(lib).queryByText(/no team|teams?$/)).not.toBeInTheDocument()
  expect(
    within(build)
      .getByRole('button', { name: /^DevOps/ })
      .closest('.lib-card'),
  ).toHaveClass('lib-card-off')
  // the Lead is on its strip, not in the library; its switch is none
  expect(within(lib).queryByRole('button', { name: /^Lead/ })).not.toBeInTheDocument()
  expect(screen.queryByRole('switch', { name: 'Lead on' })).not.toBeInTheDocument()
  // a switch saves at once
  await userEvent.click(within(lib).getByRole('switch', { name: 'DevOps on' }))
  expect(h.onPatch).toHaveBeenCalledWith('d', { enabled: true })
  // a group folds
  await userEvent.click(within(build).getByRole('button', { name: /^Build/, expanded: true }))
  expect(within(build).queryByRole('button', { name: /^Coder/ })).not.toBeInTheDocument()
  // the filters, with their counts; looking for some leaves out the categories with none
  expect(
    within(within(lib).getByRole('group', { name: 'Show' }))
      .getAllByRole('button')
      .map(b => b.textContent),
  ).toEqual(['All · 4', 'Off · 1'])
  await userEvent.click(within(lib).getByRole('button', { name: 'Off · 1' }))
  expect(
    within(lib)
      .getAllByRole('region')
      .map(r => r.getAttribute('aria-label')),
  ).toEqual(['Build'])
  expect(within(lib).getByRole('button', { name: /^DevOps/ })).toBeInTheDocument()
  expect(within(lib).queryByRole('button', { name: /^Coder/ })).not.toBeInTheDocument()
  await userEvent.click(within(lib).getByRole('button', { name: 'All · 4' }))
  await userEvent.type(within(lib).getByLabelText('Search roles'), 'test')
  expect(
    within(lib)
      .getAllByRole('region')
      .map(r => r.getAttribute('aria-label')),
  ).toEqual(['Check'])
})

test('a role switched on under Off leaves the list, and the focus goes to the next card, then to the search', async () => {
  const h = handlers()
  const off = role({ id: 'o', name: 'Security', kind: 'check', enabled: false })
  const page = (roles: Role[]) => <AgentsPage roles={[lead, coder, ...roles]} {...h} />
  const { rerender } = render(page([devops, off]))
  await userEvent.click(screen.getByRole('button', { name: 'Off · 2' }))
  await userEvent.click(screen.getByRole('switch', { name: 'DevOps on' }))
  rerender(page([{ ...devops, enabled: true }, off]))
  expect(screen.queryByRole('switch', { name: 'DevOps on' })).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: /^Security/ })).toHaveFocus()
  // open beside the cards: closed, with no card to go back to, the page's own button
  await userEvent.keyboard('{Enter}')
  await userEvent.click(screen.getAllByRole('switch', { name: 'Security on' })[0])
  rerender(page([devops, off].map(one => ({ ...one, enabled: true }))))
  expect(screen.getByRole('searchbox', { name: 'Search roles' })).toHaveFocus()
  await userEvent.click(screen.getByRole('button', { name: 'Close the role' }))
  expect(screen.getByRole('button', { name: 'New role' })).toHaveFocus()
})

test('the tabs: Roles and History, with the arrows, Home and End; the head makes a role, and no team', async () => {
  const h = handlers()
  render(<AgentsPage roles={[lead, coder, tester]} {...h} />)
  expect(screen.getAllByRole('tab').map(t => t.textContent)).toEqual(['Roles', 'History'])
  expect(screen.getByRole('tab', { name: 'Roles' })).toHaveAttribute('aria-selected', 'true')
  screen.getByRole('tab', { name: 'Roles' }).focus()
  await userEvent.keyboard('{End}')
  expect(screen.getByRole('tab', { name: 'History' })).toHaveFocus()
  expect(screen.getByRole('tab', { name: 'History' })).toHaveAttribute('tabindex', '0')
  expect(screen.getByRole('tab', { name: 'Roles' })).toHaveAttribute('tabindex', '-1')
  expect(screen.queryByRole('button', { name: 'New role' })).not.toBeInTheDocument()
  await userEvent.keyboard('{ArrowRight}')
  expect(screen.getByRole('tab', { name: 'Roles' })).toHaveFocus()
  await userEvent.keyboard('{ArrowLeft}')
  expect(screen.getByRole('tab', { name: 'History' })).toHaveFocus()
  await userEvent.keyboard('{Home}')
  expect(screen.getByRole('tab', { name: 'Roles' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.queryByRole('button', { name: 'New team' })).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  expect(screen.getByRole('complementary', { name: 'New role' })).toBeInTheDocument()
  expect(screen.getByLabelText('Category')).toHaveDisplayValue('Build')
})
test('the Orchestrator’s strip: what it does, that it is at work, where it last ran; it opens the Lead - and no team is drawn', async () => {
  const h = handlers()
  render(<AgentsPage roles={[lead, coder, tester]} {...h} onActivity={() => Promise.resolve(activity)} />)
  expect(await screen.findByText(/· Talks with the user · Last: opus-4-8/)).toBeInTheDocument()
  expect(screen.getByText('now')).toBeInTheDocument()
  expect(screen.queryByText(/team/i)).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Open the Orchestrator' }))
  expect(screen.getByRole('complementary', { name: 'Role Orchestrator' })).toBeInTheDocument()
})
test('a role whose kind no category has is in a group of that name, and a role as any other - one of kind “lead” too', async () => {
  const captain = role({ id: 'k', name: 'Captain', kind: 'lead', builtin: false })
  render(<AgentsPage roles={[lead, captain]} {...handlers()} />)
  const own = region('lead', library())
  expect(within(own).queryByRole('button', { name: 'lead: more' })).not.toBeInTheDocument()
  expect(within(own).getByRole('switch', { name: 'Captain on' })).toBeInTheDocument()
  await userEvent.click(within(own).getByRole('button', { name: /^Captain/ }))
  const panel = screen.getByRole('complementary', { name: 'Role Captain' })
  expect(within(panel).getByLabelText("Captain's category")).toHaveDisplayValue('lead')
  expect(within(panel).getByRole('switch', { name: 'Captain on' })).toBeInTheDocument()
  await userEvent.click(within(panel).getByRole('tab', { name: 'Instructions' }))
  await userEvent.click(within(panel).getByRole('button', { name: 'Edit' }))
  expect(within(panel).getByLabelText('Name')).not.toHaveAttribute('readonly')
  expect(within(panel).getByRole('button', { name: 'Delete role' })).toBeInTheDocument()
})

test('categories: renamed and recoloured, put in order, a new one added; KOLONİ’s four and one with roles are not deleted, an empty one is', async () => {
  const h = handlers()
  const scout = role({ id: 'x', name: 'Forager', kind: 'k1', builtin: false })
  const mineToo = [
    ...categories,
    { key: 'k1', name: 'Research', colour: 'rose' as const },
    { key: 'k2', name: 'Ops', colour: 'teal' as const },
  ]
  render(<AgentsPage roles={[lead, coder, tester, scout]} {...h} categories={mineToo} />)
  const lib = library()
  // Check says what its key does beyond a label
  expect(region('Check', lib)).toHaveTextContent('Roles here report findings')
  await userEvent.click(within(lib).getByRole('button', { name: 'Check: more' }))
  expect(within(lib).getByRole('button', { name: 'Delete — one of KOLONİ’s four: rename it instead' })).toBeDisabled()
  await userEvent.click(within(lib).getByRole('button', { name: 'Rename…' }))
  await userEvent.clear(within(lib).getByLabelText('Category’s name'))
  await userEvent.type(within(lib).getByLabelText('Category’s name'), 'Review')
  await userEvent.click(within(lib).getByRole('radio', { name: 'teal' }))
  await userEvent.click(within(lib).getByRole('button', { name: 'Save' }))
  expect(h.categoryActions.changeCategory).toHaveBeenCalledWith('check', { name: 'Review', colour: 'teal' })
  await userEvent.click(within(lib).getByRole('button', { name: 'Check: more' }))
  await userEvent.click(within(lib).getByRole('button', { name: 'Move up' }))
  expect(h.categoryActions.orderCategories).toHaveBeenCalledWith(['plan', 'check', 'build', 'write', 'k1', 'k2'])
  await userEvent.click(within(lib).getByRole('button', { name: 'Research: more' }))
  expect(within(lib).getByRole('button', { name: 'Delete — move its role first' })).toBeDisabled()
  await userEvent.click(within(lib).getByRole('button', { name: 'Research: more' }))
  await userEvent.click(within(lib).getByRole('button', { name: 'Ops: more' }))
  expect(within(lib).getByRole('button', { name: 'Move down' })).toBeDisabled()
  await userEvent.click(within(lib).getByRole('button', { name: 'Delete' }))
  expect(h.categoryActions.deleteCategory).toHaveBeenCalledWith('k2')
  await userEvent.click(within(lib).getByRole('button', { name: '+ New category' }))
  await userEvent.type(within(lib).getByLabelText('Category’s name'), 'Docs{Enter}')
  expect(h.categoryActions.addCategory).toHaveBeenCalledWith('Docs', 'rose')
  // the server's refusal is said
  h.categoryActions.deleteCategory.mockRejectedValue({
    detail: 'Ops holds 1 role: move them to another category first',
  })
  await userEvent.click(within(lib).getByRole('button', { name: 'Ops: more' }))
  await userEvent.click(within(lib).getByRole('button', { name: 'Delete' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Ops holds 1 role: move them to another category first')
})

test('a role dropped on a category’s heading is put in it, and that is said; a kind no category has takes none', async () => {
  const h = handlers()
  render(<AgentsPage roles={[lead, coder, tester, mine]} {...h} />)
  fireEvent.drop(region('Ship it', library()), { dataTransfer: { getData: () => 'library c' } })
  expect(h.onPatch).not.toHaveBeenCalled()
  fireEvent.drop(region('Check', library()), { dataTransfer: { getData: () => 'library c' } })
  expect(h.onPatch).toHaveBeenCalledWith('c', { kind: 'check' })
  expect(await screen.findByText('Coder is in Check now.')).toHaveAttribute('role', 'status')
})

test('a role opened takes the focus; its × or Esc gives it back to its card, to Open for the Orchestrator - a form’s Esc closes nothing', async () => {
  render(<AgentsPage roles={[lead, coder, tester]} {...handlers()} />)
  const card = () => within(library()).getByRole('button', { name: 'Coder' })
  await userEvent.click(card())
  expect(screen.getByRole('complementary', { name: 'Role Coder' })).toHaveFocus()
  expect(card()).toHaveAttribute('aria-current', 'true')
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('complementary', { name: 'Role Coder' })).toBeNull()
  expect(card()).toHaveFocus()
  expect(card()).not.toHaveAttribute('aria-current')
  await userEvent.click(screen.getByRole('button', { name: 'Open the Orchestrator' }))
  await userEvent.click(screen.getByRole('button', { name: 'Close the role' }))
  expect(screen.getByRole('button', { name: 'Open the Orchestrator' })).toHaveFocus()
  // what is typed in its form is not lost to an Esc
  await userEvent.click(card())
  await userEvent.click(screen.getByRole('tab', { name: 'Instructions' }))
  await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
  await userEvent.type(screen.getByLabelText('What it does'), ' more{Escape}')
  expect(screen.getByLabelText('What it does')).toHaveValue('Sums up more')
})

test('a new role’s form opens where a role does, with the focus; its × or Cancel gives it back to New role', async () => {
  render(<AgentsPage roles={[lead, coder]} {...handlers()} />)
  const button = screen.getByRole('button', { name: 'New role' })
  await userEvent.click(button)
  expect(screen.getByRole('complementary', { name: 'New role' })).toHaveFocus()
  // (A copy with none picked has no form yet, so no Cancel.)
  await userEvent.click(screen.getByRole('button', { name: 'A copy' }))
  await userEvent.click(screen.getByRole('button', { name: 'Close the new role' }))
  expect(screen.queryByRole('complementary', { name: 'New role' })).toBeNull()
  expect(button).toHaveFocus()
  await userEvent.click(button)
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('complementary', { name: 'New role' })).toBeNull()
  expect(button).toHaveFocus()
})

test('the panel’s tabs go with the arrow keys, the chosen one alone in the Tab order', async () => {
  render(<AgentsPage roles={[lead, coder]} {...handlers()} />)
  await userEvent.click(screen.getByRole('button', { name: /^Coder/ }))
  const overview = screen.getByRole('tab', { name: 'Overview' })
  expect(screen.getByRole('tab', { name: 'Knowledge' })).toHaveAttribute('tabindex', '-1')
  overview.focus()
  await userEvent.keyboard('{ArrowRight}')
  expect(screen.getByRole('tab', { name: 'Instructions' })).toHaveFocus()
  expect(screen.getByRole('tab', { name: 'Instructions' })).toHaveAttribute('aria-selected', 'true')
  await userEvent.keyboard('{ArrowLeft}{ArrowLeft}')
  expect(screen.getByRole('tab', { name: 'Knowledge' })).toHaveFocus()
})

test('the Lead has no range to be picked in: always a tier, a model, or the conversation’s (its own default)', async () => {
  render(<AgentsPage roles={[lead, coder]} {...handlers()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Open the Orchestrator' }))
  await userEvent.click(screen.getByRole('button', { name: 'Edit model' }))
  const uses = screen.getByRole('radiogroup', { name: 'Who picks it?' })
  expect(within(uses).getByRole('radio', { name: 'As the chat' })).toBeChecked()
  expect(
    within(uses)
      .getAllByRole('radio')
      .map(o => o.closest('label')?.textContent),
  ).toEqual(['As the chat', 'One tier', 'One model'])
  expect(screen.queryByLabelText('From')).not.toBeInTheDocument()
})

test('k-uzman-kutucuk: the Planner has the switch every role has; the Lead has none', () => {
  render(<AgentsPage roles={[lead, role({ id: 'p', name: 'Planner', kind: 'plan' }), coder]} {...handlers()} />)
  expect(screen.getByRole('button', { name: /^Planner/ })).toBeInTheDocument()
  expect(screen.getByRole('switch', { name: 'Planner on' })).toBeChecked()
  expect(screen.queryByRole('switch', { name: 'Lead on' })).not.toBeInTheDocument()
  expect(screen.getByRole('switch', { name: 'Coder on' })).toBeChecked()
})

test('the role panel: its category, tiers, thinking and what it may do - no teams', async () => {
  const h = handlers()
  render(<AgentsPage roles={[lead, coder]} {...h} />)
  await userEvent.click(screen.getByRole('button', { name: /^Coder/ }))
  const panel = screen.getByRole('complementary', { name: 'Role Coder' })
  // 0.1.0-ui: its history is the page's History tab; no "Last picks" or "30 days" here
  expect(
    within(panel)
      .getAllByRole('tab')
      .map(t => t.textContent),
  ).toEqual(['Overview', 'Instructions', 'Tools', 'Knowledge'])
  expect(panel).not.toHaveTextContent('Last picks')
  expect(panel).not.toHaveTextContent('30 days')
  expect(within(panel).getByLabelText("Coder's category")).toHaveDisplayValue('Build')
  expect(panel).not.toHaveTextContent(/In teams|No team yet/)
  expect(panel).toHaveTextContent('Which modelOrchestrator · fast–strongest')
  expect(panel).toHaveTextContent('How hard it thinksLow, up to HighHow much')
  expect(panel).toHaveTextContent('Mayread and search · run commands')
  // its category: another, or a new one it is put in
  await userEvent.selectOptions(within(panel).getByLabelText("Coder's category"), 'check')
  expect(h.onPatch).toHaveBeenLastCalledWith('c', { kind: 'check' })
  await userEvent.selectOptions(within(panel).getByLabelText("Coder's category"), '+ New category…')
  await userEvent.type(within(panel).getByLabelText('Category’s name'), 'Research')
  await userEvent.click(within(panel).getByRole('button', { name: 'Add' }))
  expect(h.categoryActions.addCategory).toHaveBeenCalledWith('Research', 'rose')
  await vi.waitFor(() => expect(h.onPatch).toHaveBeenLastCalledWith('c', { kind: 'k-new' }))
})

test('a role’s model part says where it runs now, then its sections; a new role’s every tool is one switch', async () => {
  const onRoleModels = vi
    .fn()
    .mockResolvedValue([row({ cannot_run: 'Claude Code does not run with the model "haiku" here' })])
  render(<AgentsPage roles={[role({})]} {...handlers()} onRoleModels={onRoleModels} />)
  await userEvent.click(screen.getByRole('button', { name: /^Summarizer/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Edit model' }))
  expect(await screen.findByText(/^Runs on/)).toHaveTextContent(
    'Runs on Claude Code · haiku, thinking Low, up to High — the first balanced model of your team guide, where the Orchestrator names no model. It would not run there now: Claude Code does not run with the model "haiku" here',
  )
  // 0.1.0-ui: the whole form, the same as a new role's, opened at its model
  expect(
    screen
      .getAllByRole('region')
      .filter(r => r.classList.contains('role-section'))
      .map(s => document.getElementById(s.getAttribute('aria-labelledby')!)?.textContent),
  ).toEqual(['Model', 'It may', 'This role will'])
  // the safety stops after them, folded and closed: they are no money limit
  const stops = screen.getByText('Safety stops for one agent').closest('details')!
  expect(stops).not.toHaveAttribute('open')
  expect(
    screen.getByRole('region', { name: 'It may' }).compareDocumentPosition(stops) & Node.DOCUMENT_POSITION_FOLLOWING,
  ).toBeTruthy()
  // a new role's tools: packs, and every tool one switch behind "Pick tools one by one"
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  const tools = screen.getByRole('region', { name: 'It may' })
  expect(
    within(tools)
      .getAllByRole('heading')
      .map(h => h.textContent),
  ).toEqual(['It may', 'Files', 'Commands', 'Web', 'Browser', 'Computer', 'Team', 'To-do', 'Memory'])
  const switches = within(tools).getAllByRole('switch')
  expect(switches.map(s => s.getAttribute('aria-label')).sort()).toEqual(ROLE_TOOLS.map(t => t.name).sort())
  expect(within(tools).getByRole('switch', { name: 'run_command' })).not.toBeChecked()
})

test('why a role runs where it does, where its tier did not give its first model, is said as its agent’s card says it (B-314)', async () => {
  const moved = 'Copilot cannot be chosen now: the conversation’s model'
  const onRoleModels = vi.fn().mockResolvedValue([row({ source: 'conversation', moved })])
  render(<AgentsPage roles={[role({})]} {...handlers()} onRoleModels={onRoleModels} />)
  await userEvent.click(screen.getByRole('button', { name: /^Summarizer/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Edit model' }))
  expect(await screen.findByText(/^Runs on/)).toHaveTextContent(
    `Runs on the conversation’s model, thinking Low, up to High — ${moved}.`,
  )
})

test('where the gate took a provider’s first model allowed for agents, the role says that model and why, not the conversation’s', async () => {
  const moved =
    "the first model allowed for agents on Local: no model is named for it, and none of Local's models for agents has the balanced tier"
  const taken = row({ source: 'default', provider_name: 'Local', model_id: 'fake-quick', moved })
  const onRoleModels = vi.fn().mockResolvedValue([taken])
  render(<AgentsPage roles={[role({})]} {...handlers()} onRoleModels={onRoleModels} />)
  await userEvent.click(screen.getByRole('button', { name: /^Summarizer/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Edit model' }))
  expect(await screen.findByText(/^Runs on/)).toHaveTextContent(
    `Runs on Local · fake-quick, thinking Low, up to High — ${moved}.`,
  )
})

test('what stands in a role’s way where it runs is said before any run, on its panel (B-89)', async () => {
  const tools = 'The Tester role cannot work on Codex: write files and run commands'
  const onRoleModels = vi.fn().mockResolvedValue([row({ role: 'Tester', cannot_run: tools })])
  render(<AgentsPage roles={[lead, coder, tester]} {...handlers()} onRoleModels={onRoleModels} />)
  await userEvent.click(within(library()).getByRole('button', { name: /^Tester/ }))
  await vi.waitFor(() =>
    expect(
      within(screen.getByRole('list', { name: 'Will not run' }))
        .getAllByRole('listitem')
        .map(item => item.textContent),
    ).toEqual([`⚠ It would not run there now: ${tools}`]),
  )
})
test('where an agent ran says its tier between its model and its level; with none known, none', () => {
  expect(ranOn('Claude Code', 'Opus 4.8', null, 'high', 'strongest')).toBe('Claude Code · Opus 4.8 · strongest · High')
  expect(ranOn('Claude Code', 'Opus 4.8', null, 'high', null)).toBe('Claude Code · Opus 4.8 · High')
})

test('a role panel’s head: on or off, made by an agent; nothing of teams', async () => {
  const scout = role({
    id: 'x',
    name: 'Forager',
    kind: 'build',
    builtin: false,
    enabled: false,
    created_by_agent: true,
  })
  const { unmount } = render(<AgentsPage roles={[lead, scout]} {...handlers()} />)
  await userEvent.click(within(library()).getByRole('button', { name: /^Forager/ }))
  let panel = screen.getByRole('complementary', { name: 'Role Forager' })
  expect(panel.querySelector('h2 .tag')).toHaveTextContent(/^off$/)
  expect(panel.querySelector('h2 .tag')?.className).toBe('tag')
  expect(panel.querySelector('.role-panel-head .tag-accent')).toHaveTextContent('Created by an agent')
  expect(panel).not.toHaveTextContent('— shown as')
  expect(panel).not.toHaveTextContent(/In teams|No team yet|— shown as/)
  unmount()
  // The Lead is called the Orchestrator on its own panel.
  render(<AgentsPage roles={[lead, coder]} {...handlers()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Open the Orchestrator' }))
  panel = screen.getByRole('complementary', { name: 'Role Orchestrator' })
  expect(panel.querySelector('h2')).toHaveTextContent('Orchestrator')
})

test('History says a record not read; a role open beside stays on Roles only', async () => {
  const history = {
    days: 30,
    lead_turns: 0,
    jobs_limit: 200,
    roles: [{ name: 'Coder', done: 1, failed: 0, running: 0 }],
    jobs: [],
  }
  render(
    <AgentsPage
      roles={[lead, coder]}
      picked="c"
      projectId="p"
      onRecord={vi.fn().mockRejectedValue({ detail: 'down' })}
      onHistory={vi.fn().mockResolvedValue(history)}
      {...handlers()}
    />,
  )
  expect(screen.getByRole('complementary', { name: 'Role Coder' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('tab', { name: 'History' }))
  expect(screen.queryByRole('complementary', { name: 'Role Coder' })).toBeNull()
  expect(screen.queryByRole('button', { name: 'New role' })).toBeNull()
  expect(screen.queryByRole('region', { name: 'Teams' })).toBeNull()
  expect(screen.queryByRole('region', { name: 'Recipes' })).toBeNull()
  await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'Role' }), 'Coder')
  expect(await screen.findByRole('alert')).toHaveTextContent('The record could not be read: down')
})
test('a category with two roles says to move both before it is deleted', async () => {
  const scouts = [
    role({ id: 'x', name: 'Forager', kind: 'k1', builtin: false }),
    role({ id: 'y', name: 'Ranger', kind: 'k1', builtin: false }),
  ]
  render(
    <AgentsPage
      roles={[lead, coder, tester, ...scouts]}

      {...handlers()}
      categories={[...categories, { key: 'k1', name: 'Research', colour: 'rose' as const }]}
    />,
  )
  const lib = library()
  await userEvent.click(within(lib).getByRole('button', { name: 'Research: more' }))
  expect(within(lib).getByRole('button', { name: 'Delete — move its 2 roles first' })).toBeDisabled()
  expect(within(lib).getByRole('button', { name: 'Move down' })).toBeDisabled()
  expect(within(lib).getByRole('button', { name: 'Move up' })).toBeEnabled()
})

test('the built-in Scout’s card says what an opened Scout does, and nothing of a request after each turn (gone in 0.2.0)', async () => {
  const scout = role({
    id: 'sc',
    name: 'Scout (built-in)',
    kind: 'plan',
    builtin: true,
    description: 'Keeps watch on the To-do list.',
  })
  const mine = role({ id: 'fo', name: 'Forager', kind: 'plan', builtin: false })
  render(<AgentsPage roles={[lead, scout, mine]} {...handlers()} />)
  await userEvent.click(within(library()).getByRole('button', { name: /^Scout \(built-in\)/ }))
  const card = screen.getByRole('complementary', { name: 'Role Scout (built-in)' })
  expect(card).toHaveTextContent('Keeps watch on the To-do list.')
  expect(card).not.toHaveTextContent(/After each turn KOLONİ also asks/)
})
