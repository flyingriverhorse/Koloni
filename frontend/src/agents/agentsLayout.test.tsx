import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Category, ModelWindow, RoleModel, RolesActivity } from '../api/types'
import { ranOn } from '../shell/modelName'
import { groupsOf, ruleText } from './chart'
import { modelLine } from './modelLine'
import { windowOf, withSaid } from './reads'
import { answer, cell, hive, open, panel, provider, role, show } from './testPage'

// The Agents page: the Orchestrator's row, each role once as a cell in its category's frame, the one read beside them.

const categories: Category[] = [
  { key: 'plan', name: 'Plan', colour: 'violet' },
  { key: 'build', name: 'Build', colour: 'amber' },
  { key: 'check', name: 'Check', colour: 'green' },
  { key: 'write', name: 'Write & keep up', colour: 'blue' },
]
const actions = () => ({
  addCategory: vi.fn().mockResolvedValue('k-new'),
  changeCategory: vi.fn().mockResolvedValue(undefined),
  orderCategories: vi.fn().mockResolvedValue(undefined),
  deleteCategory: vi.fn().mockResolvedValue(undefined),
})
const lead = role({ id: 'lead', name: 'Lead', kind: 'plan', description: 'Talks with the user' })
const coder = role({ id: 'c', name: 'Coder', description: 'Writes code', tools: ['read_file', 'run_command'] })
const tester = role({ id: 't', name: 'Tester', kind: 'check', tier: 'fast' })
const devops = role({ id: 'd', name: 'DevOps', enabled: false, tier_min: 'balanced', builtin: false })
const mine = role({ id: 'm', name: 'Shipper', kind: 'Ship it', builtin: false })
const activity: RolesActivity = {
  last: { Coder: { provider_name: 'Claude Code', model_id: 'sonnet-4-8', tier: 'balanced' } },
  running: {},
}
const frame = (name: string) => within(hive()).getByRole('region', { name })
const frames = () =>
  within(hive())
    .queryAllByRole('region')
    .map(one => one.getAttribute('aria-label'))

test('a cell’s line on its model: at work, what stands in its way, your rule, where it last ran, or not opened yet', () => {
  const providers = [provider('p', 'Claude Code')]
  const runs = { cannot_run: 'no such model' } as RoleModel
  const line = (...one: Parameters<typeof modelLine>) => modelLine(...one)
  expect(line(coder, providers, runs, { ...activity, running: { Coder: 2 } })).toEqual({
    text: '2 at work now',
    how: 'now',
  })
  expect(line(coder, providers, runs, activity)).toEqual({ text: 'Cannot run: no such model', how: 'no' })
  expect(line(coder, providers, undefined, activity)).toEqual({ text: 'last on sonnet-4-8', how: '' })
  expect(line(devops, providers, undefined, activity)).toEqual({ text: 'not opened yet', how: '' })
  // not read: nothing is said of it
  expect(line(coder, providers, undefined, null).text).toBe('')
  expect(line(tester, providers, undefined, activity)).toEqual({ text: 'Always fast', how: 'yours' })
  expect(line({ ...coder, provider_id: 'p', model_id: 'opus' }, providers, undefined, activity).text).toBe(
    'Always opus',
  )
  expect(line({ ...coder, provider_id: 'p' }, providers, undefined, activity).text).toBe('Claude Code · its default')
  expect(line({ ...coder, models: [{ provider_id: 'p', model_id: 'big' }] }, providers, undefined, activity).text).toBe(
    'big first',
  )
  expect(ruleText(coder, providers)).toBe('Orchestrator · fast–strongest')
  expect(ruleText(devops, providers)).toBe('Orchestrator · balanced–strongest')
  expect(ruleText(role({ tier_min: 'strongest' }), providers)).toBe('Always strongest') // a range of one
  expect(ruleText(role({ tier: 'conversation' }), providers)).toBe('As the chat')
  expect(ruleText(role({}), providers, true)).toBe('As the chat') // the Lead's own none
})

test('the frames: the categories in their order, an empty one too, then a kind no category has', () => {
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

test('every role once by category, its cell named by what it can do in words; the Orchestrator apart, with no switch', async () => {
  const more: Category[] = [
    { key: 'ml', name: 'ML', colour: 'rose' },
    { key: 'k1', name: 'Research', colour: 'rose' },
  ]
  show([lead, coder, tester, devops, mine], {
    categories: [...categories, ...more],
    onActivity: vi.fn().mockResolvedValue(activity),
  })
  // (KOLONİ's own with no role in it is left out: Plan, Write & keep up, ML; an empty one of yours stands)
  expect(frames()).toEqual(['Build', 'Check', 'Research', 'Ship it'])
  expect(frame('Build')).toHaveTextContent('2 roles, 1 off')
  expect(frame('Research')).toHaveTextContent('No role here yet.')
  await waitFor(() =>
    expect(cell('Coder')).toHaveAccessibleName(
      'Coder, on. Writes code Can read files (in part), run commands. last on sonnet-4-8.',
    ),
  )
  expect(cell('DevOps')).toHaveAccessibleName(/^DevOps, off\./)
  expect(within(hive()).queryByRole('button', { name: /^Lead/ })).toBeNull()
  expect(screen.queryByRole('switch', { name: 'Lead on' })).toBeNull()
  // a frame folds
  await userEvent.click(within(frame('Build')).getByRole('button', { name: 'Build', expanded: true }))
  expect(within(frame('Build')).queryByRole('button', { name: /^Coder/ })).toBeNull()
})

test('a cell’s switch switches at once, opens nothing and keeps the focus', async () => {
  const { onPatch } = show([lead, coder, devops], { categories })
  const it = () => within(hive()).getByRole('switch', { name: 'DevOps on' })
  await userEvent.click(it())
  expect(onPatch).toHaveBeenCalledWith('d', { enabled: true })
  expect(it()).toBeChecked()
  expect(it()).toHaveFocus()
  expect(screen.queryByRole('complementary', { name: 'Role DevOps' })).toBeNull()
  await userEvent.keyboard(' ')
  expect(onPatch).toHaveBeenLastCalledWith('d', { enabled: false })
  expect(it()).toHaveFocus()
})

test('a switch the server refuses goes back, and says why', async () => {
  show([lead, coder], { categories, onPatch: vi.fn().mockRejectedValue({ detail: 'down' }) })
  await userEvent.click(within(hive()).getByRole('switch', { name: 'Coder on' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('down')
  expect(within(hive()).getByRole('switch', { name: 'Coder on' })).toBeChecked()
})

test('roles are found by name or words, those that are off, and by what they can do; the search keeps its cursor', async () => {
  show([lead, coder, tester, devops, mine], { categories })
  const all = within(hive()).getByRole('button', { name: 'All 4' })
  expect(all).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(within(hive()).getByRole('button', { name: 'Off 1' }))
  expect(frames()).toEqual(['Build'])
  expect(cell('DevOps')).toBeInTheDocument()
  await userEvent.click(all)
  // who can run commands: the Coder alone; pressed again, all of them
  await userEvent.click(within(hive()).getByRole('button', { name: 'run commands 1' }))
  expect(frames()).toEqual(['Build'])
  expect(within(hive()).queryByRole('button', { name: /^DevOps/ })).toBeNull()
  await userEvent.click(within(hive()).getByRole('button', { name: 'run commands 1' }))
  const search = screen.getByRole('searchbox', { name: 'Find a role' })
  await userEvent.type(search, 'tst')
  expect(within(hive()).getByText(/No role is like that\./)).toBeInTheDocument()
  // typed into the middle, letter by letter, over cells drawn again each time
  await userEvent.type(search, 'e', { initialSelectionStart: 1, initialSelectionEnd: 1 })
  expect(search).toHaveValue('test')
  expect(search).toHaveFocus()
  expect((search as HTMLInputElement).selectionStart).toBe(2)
  expect(frames()).toEqual(['Check'])
  await userEvent.clear(search)
  await userEvent.type(search, 'zzz')
  await userEvent.click(screen.getByRole('button', { name: 'Show all' }))
  expect(frames()).toEqual(['Build', 'Check', 'Ship it'])
})

test('a role switched on under Off leaves the list, and the focus goes to the next cell, then to the search', async () => {
  show([lead, coder, devops, role({ id: 'o', name: 'Security', kind: 'check', enabled: false })], { categories })
  await userEvent.click(screen.getByRole('button', { name: 'Off 2' }))
  await userEvent.click(within(hive()).getByRole('switch', { name: 'DevOps on' }))
  await waitFor(() => expect(within(hive()).queryByRole('switch', { name: 'DevOps on' })).toBeNull())
  expect(cell('Security')).toHaveFocus()
  await userEvent.click(within(hive()).getByRole('switch', { name: 'Security on' }))
  await waitFor(() => expect(screen.getByRole('searchbox', { name: 'Find a role' })).toHaveFocus())
})

test('the tabs: Roles and History, with the arrows, Home and End', async () => {
  show([lead, coder, tester], { categories })
  const tab = (name: string) => screen.getByRole('tab', { name })
  tab('Roles').focus()
  await userEvent.keyboard('{End}')
  expect(tab('History')).toHaveFocus()
  expect(tab('History')).toHaveAttribute('tabindex', '0')
  expect(tab('Roles')).toHaveAttribute('tabindex', '-1')
  expect(screen.queryByRole('button', { name: 'New role' })).toBeNull()
  await userEvent.keyboard('{ArrowRight}')
  expect(tab('Roles')).toHaveFocus()
  await userEvent.keyboard('{ArrowLeft}')
  expect(tab('History')).toHaveFocus()
  await userEvent.keyboard('{Home}')
  expect(tab('Roles')).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByRole('button', { name: 'New role' })).toBeInTheDocument()
})

test('the Orchestrator’s row: what it does and how many are at work, in every chat; it is read as the page opens', async () => {
  const { unmount } = show([lead, coder], {
    categories,
    onActivity: vi.fn().mockResolvedValue({ last: {}, running: { Coder: 2, Tester: 1 } }),
  })
  expect(screen.getByRole('heading', { name: 'You talk to the Orchestrator' })).toBeInTheDocument()
  expect(await screen.findByText('3 at work now')).toBeInTheDocument()
  expect(panel('Orchestrator')).toHaveTextContent('Talks with the user')
  await open('Coder')
  await userEvent.click(screen.getByRole('button', { name: 'Open the Orchestrator' }))
  expect(panel('Orchestrator')).toHaveFocus()
  unmount()
  // not read: no number is said
  show([lead, coder], { categories, onActivity: vi.fn().mockRejectedValue(new Error('down')) })
  expect(screen.queryByText(/at work now/)).toBeNull()
})

test('a role whose kind no category has is in a frame of that name, with no menu and nothing dropped on it', async () => {
  show([lead, role({ id: 'k', name: 'Captain', kind: 'lead', builtin: false })], { categories })
  expect(within(frame('lead')).queryByRole('button', { name: 'lead: more' })).toBeNull()
  expect(within(frame('lead')).getByRole('switch', { name: 'Captain on' })).toBeInTheDocument()
  const read = await open('Captain')
  expect(within(read).getByLabelText("Captain's category")).toHaveDisplayValue('lead')
  expect(within(read).getByRole('button', { name: 'Delete role' })).toBeInTheDocument()
})

test('categories: renamed and recoloured, put in order, a new one added; KOLONİ’s four and one with roles are not deleted, an empty one is', async () => {
  const h = actions()
  const forager = role({ id: 'x', name: 'Forager', kind: 'k1', builtin: false })
  show([lead, coder, tester, forager], {
    categoryActions: h,
    categories: [
      ...categories,
      { key: 'k1', name: 'Research', colour: 'rose' },
      { key: 'k2', name: 'Ops', colour: 'teal' },
    ],
  })
  const lib = within(hive())
  const press = (name: string) => userEvent.click(lib.getByRole('button', { name }))
  // Check says what its key does beyond a label
  expect(frame('Check')).toHaveTextContent('Roles here report findings')
  await press('Check: more')
  expect(lib.getByRole('button', { name: 'Delete: one of KOLONİ’s four, rename it instead' })).toBeDisabled()
  await press('Rename or recolour')
  await userEvent.clear(lib.getByLabelText('Category’s name'))
  await userEvent.type(lib.getByLabelText('Category’s name'), 'Review')
  await userEvent.click(lib.getByRole('radio', { name: 'teal' }))
  await press('Save')
  expect(h.changeCategory).toHaveBeenCalledWith('check', { name: 'Review', colour: 'teal' })
  await press('Check: more')
  await press('Move up')
  expect(h.orderCategories).toHaveBeenCalledWith(['plan', 'check', 'build', 'write', 'k1', 'k2'])
  // (Build is the first shown, and one moved goes past what is not: Write & keep up)
  await press('Build: more')
  expect(lib.getByRole('button', { name: 'Move up' })).toBeDisabled()
  await press('Check: more')
  await press('Move down')
  expect(h.orderCategories).toHaveBeenLastCalledWith(['plan', 'build', 'k1', 'write', 'check', 'k2'])
  await press('Research: more')
  expect(lib.getByRole('button', { name: 'Delete: move its role first' })).toBeDisabled()
  // Esc puts the menu away, and the focus goes back to its button
  await userEvent.keyboard('{Tab}{Escape}')
  expect(lib.getByRole('button', { name: 'Research: more' })).toHaveFocus()
  await press('Ops: more')
  expect(lib.getByRole('button', { name: 'Move down' })).toBeDisabled()
  await press('Delete')
  expect(h.deleteCategory).toHaveBeenCalledWith('k2')
  await press('New category')
  await userEvent.type(lib.getByLabelText('Category’s name'), 'Docs{Enter}')
  expect(h.addCategory).toHaveBeenCalledWith('Docs', 'rose')
  await press('Build: more')
  await press('Fold all others')
  expect(lib.getAllByRole('button', { expanded: true }).map(one => one.textContent)).toEqual(['Build'])
  // the server's refusal is said
  h.deleteCategory.mockRejectedValue({ detail: 'Ops holds 1 role: move them to another category first' })
  await press('Ops: more')
  await press('Delete')
  expect(await screen.findByRole('alert')).toHaveTextContent('Ops holds 1 role: move them to another category first')
})

test('a category deleted from the keyboard gives the focus to the one before it, else to New role; one not deleted keeps it', async () => {
  const h = actions()
  const own: Category = { key: 'k1', name: 'Research', colour: 'rose' }
  const page = show([lead, coder], { categoryActions: h, categories: [...categories, own] })
  const button = (name: string) => within(hive()).getByRole('button', { name })
  const remove = async () => {
    await userEvent.click(button('Research: more'))
    button('Delete').focus()
    await userEvent.keyboard('{Enter}')
  }
  h.deleteCategory.mockRejectedValueOnce(new Error('Research holds 1 role'))
  await remove()
  expect(await screen.findByRole('alert')).toHaveTextContent('Research holds 1 role')
  expect(button('Research: more')).toHaveFocus()
  h.deleteCategory.mockImplementation(async () => page.categories.put(categories))
  await remove()
  await waitFor(() => expect(button('Build')).toHaveFocus())
  // the first of the list
  act(() => page.categories.put([own, ...categories]))
  await remove()
  await waitFor(() => expect(screen.getByRole('button', { name: 'New role' })).toHaveFocus())
})

test('a role dropped on a category’s frame is put in it, and that is said; a kind no category has takes none', async () => {
  const { onPatch } = show([lead, coder, tester, mine], { categories })
  fireEvent.drop(frame('Ship it'), { dataTransfer: { getData: () => 'library c' } })
  expect(onPatch).not.toHaveBeenCalled()
  fireEvent.drop(frame('Check'), { dataTransfer: { getData: () => 'library c' } })
  expect(onPatch).toHaveBeenCalledWith('c', { kind: 'check' })
  expect((await screen.findByText('Coder is in Check now, saved.')).closest('[role=status]')).not.toBeNull()
})

test('a role opened takes the focus; Esc or Back gives it back to its cell', async () => {
  show([lead, coder, tester], { categories })
  await userEvent.click(cell('Coder'))
  expect(panel('Coder')).toHaveFocus()
  expect(cell('Coder')).toHaveAttribute('aria-current', 'true')
  await userEvent.keyboard('{Escape}')
  expect(cell('Coder')).toHaveFocus()
  await userEvent.click(cell('Tester'))
  await userEvent.click(within(panel('Tester')).getByRole('button', { name: 'Back to the roles' }))
  expect(cell('Tester')).toHaveFocus()
})

test('the panel’s tabs go with the arrow keys, the chosen one alone in the Tab order; another role opens on the same tab', async () => {
  show([lead, coder, tester], { categories })
  await userEvent.click(cell('Coder'))
  const tab = (name: string) => screen.getByRole('tab', { name })
  expect(
    within(panel('Coder'))
      .getAllByRole('tab')
      .map(one => one.textContent),
  ).toEqual(['Overview', 'Instructions', 'Tools', 'Knowledge', 'Lately'])
  expect(tab('Lately')).toHaveAttribute('tabindex', '-1')
  tab('Overview').focus()
  await userEvent.keyboard('{ArrowRight}')
  expect(tab('Instructions')).toHaveFocus()
  expect(tab('Instructions')).toHaveAttribute('aria-selected', 'true')
  await userEvent.keyboard('{ArrowLeft}{ArrowLeft}')
  expect(tab('Lately')).toHaveFocus()
  await userEvent.click(cell('Tester'))
  expect(tab('Lately')).toHaveAttribute('aria-selected', 'true')
})

test('Ctrl+K opens the page on a role; each answer of its model is closed on what it is now', () => {
  show([lead, coder], { categories, picked: 'c' })
  expect(panel('Coder')).toBeInTheDocument()
  expect(panel('Coder').querySelectorAll('details.ag-answer[open]')).toHaveLength(0)
  expect(answer('Which model').now).toBe('Orchestrator · fast–strongest')
  expect(answer('How much it reads').now).toBe('As its model')
})

const windows = (...rows: [string, number | null, number | null][]) =>
  vi.fn().mockResolvedValue(
    rows.map(([model_id, context_window, said_by_you]) => ({
      provider_id: 'p1',
      model_id,
      context_window,
      source: context_window ? 'server' : null,
      said_by_you,
    })),
  )

test('how much it reads is its model’s: a number not known is set there for the model', async () => {
  const own = role({ id: 'c', name: 'Coder', provider_id: 'p1', model_id: 'small' })
  const onSayWindow = vi.fn().mockResolvedValue(undefined)
  const onWindows = windows(['small', null, null], ['big', 200000, null])
  const { onPatch } = show([lead, { ...own, models: [{ provider_id: 'p1', model_id: 'big' }] }], {
    categories,
    providers: [provider('p1', 'Local')],
    onWindows,
    onSayWindow,
  })
  await open('Coder')
  const reads = answer('How much it reads')
  const list = await reads.findByRole('list', { name: 'How much each model reads, in tokens' })
  expect(within(list).getByText('200,000')).toBeInTheDocument()
  expect(within(list).getByText('Local · from the server')).toBeInTheDocument()
  // (where the % is set, by the names the Settings page has)
  expect(
    reads.getByText(/Settings › How agents work \(“Summarise a long context at”, under Rarely needed\)/),
  ).toBeInTheDocument()
  await userEvent.click(within(list).getByRole('button', { name: 'Not known, set how much small on Local reads' }))
  await userEvent.type(within(list).getByLabelText('At most this many tokens small reads'), '32000{Enter}')
  expect(onSayWindow).toHaveBeenCalledWith('p1', 'small', 32000)
  // read again, and the role itself was not written
  await waitFor(() => expect(onWindows.mock.calls.length).toBeGreaterThan(1))
  expect(onPatch).not.toHaveBeenCalled()
})

test('your number goes before the one found, is said and taken back, and gives way to the automatic one again', async () => {
  const own = role({ id: 'c', name: 'Coder', provider_id: 'p1', model_id: 'big' })
  let yours: number | null = null
  const onWindows = vi.fn(async () => [
    { provider_id: 'p1', model_id: 'big', context_window: 1050000, source: 'server', said_by_you: yours },
  ])
  const onSayWindow = vi.fn(async (_p: string, _m: string, tokens: number | null) => void (yours = tokens))
  show([own], { categories, providers: [provider('p1', 'Local')], onWindows, onSayWindow })
  await open('Coder')
  const reads = answer('How much it reads')
  const change = () => reads.findByRole('button', { name: 'Change how much big on Local reads' })
  const field = () => reads.getByLabelText('At most this many tokens big reads')
  // Esc, and Close: nothing is saved, and the role stays open
  await userEvent.click(await change())
  expect(field()).toHaveAttribute('placeholder', '1,050,000')
  await userEvent.type(field(), '9{Escape}')
  expect(await change()).toHaveFocus()
  await userEvent.click(await change())
  expect(field()).toHaveValue('')
  await userEvent.type(field(), '9')
  await userEvent.click(reads.getByRole('button', { name: 'Close' }))
  // from the keyboard too
  await userEvent.click(await change())
  await userEvent.type(field(), '9{Tab}{Enter}')
  expect(reads.queryByRole('textbox')).toBeNull()
  expect(onSayWindow).not.toHaveBeenCalled()

  await userEvent.click(await change())
  await userEvent.type(field(), '272000{Enter}')
  expect(await reads.findByText('big reads at most 272,000 tokens, saved.')).toBeInTheDocument()
  expect(await reads.findByText('272,000')).toBeInTheDocument()
  expect(reads.getByText('Local · set by you')).toBeInTheDocument()
  await userEvent.click(await reads.findByRole('button', { name: 'Undo' }))
  expect(onSayWindow).toHaveBeenLastCalledWith('p1', 'big', null)
  expect(await reads.findByText('1,050,000')).toBeInTheDocument()

  await userEvent.click(await change())
  await userEvent.type(field(), '8000{Enter}')
  await userEvent.click(await reads.findByRole('button', { name: /^Back to automatic \(1,050,000\)/ }))
  expect(onSayWindow).toHaveBeenLastCalledWith('p1', 'big', null)
  expect(await reads.findByText('big: the automatic number again, saved.')).toBeInTheDocument()
  await userEvent.click(await reads.findByRole('button', { name: 'Undo' }))
  expect(onSayWindow).toHaveBeenLastCalledWith('p1', 'big', 8000)
})

test('a number saved stands as soon as the server kept it, whatever list is still being read; one refused never does', async () => {
  const own = role({ id: 'c', name: 'Coder', provider_id: 'p1' })
  const answers: ((yours: number | null) => Promise<void>)[] = []
  const onWindows = vi.fn(
    () =>
      new Promise<ModelWindow[]>(done =>
        answers.push(said_by_you =>
          // (its provider's own model, and its default by name: one number for both)
          act(async () =>
            done(
              ['', 'big'].map(model_id => ({
                provider_id: 'p1',
                model_id,
                context_window: 1050000,
                source: 'server',
                said_by_you,
              })),
            ),
          ),
        ),
      ),
  )
  let kept = () => {}
  const onSayWindow = vi.fn(() => new Promise<void>(done => (kept = done)))
  const local = provider('p1', 'Local', { default_model: 'big' })
  const other = role({ id: 'o', name: 'Other', provider_id: 'p1', model_id: 'big' })
  show([own, other], { categories, providers: [local], onWindows, onSayWindow })
  await answers[0](null)
  await open('Coder')
  const reads = () => answer('How much it reads')
  const set = async (tokens: string) => {
    await userEvent.click(reads().getByRole('button', { name: 'Change how much big on Local reads' }))
    const field = reads().getByLabelText('At most this many tokens big reads')
    await userEvent.clear(field)
    await userEvent.type(field, `${tokens}{Enter}`)
  }
  await set('8000')
  // not before the server kept it
  expect(reads().now).toBe('1,050,000 tokens, as big')
  expect(reads().queryByText(/saved\./)).toBeNull()
  await act(async () => kept())
  expect(reads().getByText('big reads at most 8,000 tokens, saved.')).toBeInTheDocument()
  expect(reads().now).toBe('8,000 tokens, as big')
  expect(reads().getByRole('button', { name: 'Undo' })).toBeInTheDocument()
  // a second one, and the list read after the first comes late: it does not put the first back
  await set('9000')
  await act(async () => kept())
  expect(answers).toHaveLength(3) // (still being read again)
  await answers[1](8000)
  expect(reads().now).toBe('9,000 tokens, as big')
  // every role on that model
  await open('Other')
  expect(reads().now).toBe('9,000 tokens, as big')
  await userEvent.click(reads().getByRole('button', { name: /^Back to automatic \(1,050,000\)/ }))
  await act(async () => kept())
  expect(reads().now).toBe('1,050,000 tokens, as big')
  await userEvent.click(reads().getByRole('button', { name: 'Undo' }))
  await act(async () => kept())
  expect(reads().now).toBe('9,000 tokens, as big')
  // read since, the list is what counts again
  await answers.at(-1)!(7000)
  expect(reads().now).toBe('7,000 tokens, as big')
  onSayWindow.mockRejectedValueOnce(new Error('The model says 8192 itself'))
  await set('6000')
  expect(await reads().findByRole('alert')).toHaveTextContent('The model says 8192 itself')
  expect(reads().now).toBe('7,000 tokens, as big')
})

test('a number taken away where none is found is not known again', () => {
  const row = { provider_id: 'p1', model_id: 'big', context_window: null, said_by_you: 8000 }
  const taken = withSaid([row], [{ provider_id: 'p1', model_id: 'big', tokens: null }], [])
  expect(windowOf(taken, row)).toBeUndefined()
  // one that is in no list yet has its number too
  const named = { provider_id: 'p1', model_id: 'new' }
  expect(windowOf(withSaid([row], [{ ...named, tokens: 9000 }], []), named)?.tokens).toBe(9000)
})

test('where what the models read could not be looked up, that is said, and a number refused says why', async () => {
  const own = role({ id: 'c', name: 'Coder', provider_id: 'p1', model_id: 'small' })
  const providers = [provider('p1', 'Local')]
  const { unmount } = show([own], { categories, providers, onWindows: vi.fn().mockRejectedValue(new Error('x')) })
  await open('Coder')
  expect(await screen.findByText('Could not look up what the models read.')).toBeInTheDocument()
  unmount()
  const onSayWindow = vi.fn().mockRejectedValue(new Error('The model says 8192 itself'))
  show([own], { categories, providers, onWindows: windows(['small', null, 4096]), onSayWindow })
  await open('Coder')
  const reads = answer('How much it reads')
  expect(await reads.findByText(/set by you/)).toBeInTheDocument()
  await userEvent.click(reads.getByRole('button', { name: 'Change how much small on Local reads' }))
  const field = reads.getByLabelText('At most this many tokens small reads')
  expect(field).toHaveValue('4096')
  await userEvent.clear(field)
  await userEvent.keyboard('{Enter}')
  expect(onSayWindow).toHaveBeenCalledWith('p1', 'small', null)
  expect(await reads.findByRole('alert')).toHaveTextContent('The model says 8192 itself')
})

test('where an agent ran says its tier between its model and its level; with none known, none', () => {
  expect(ranOn('Claude Code', 'Opus 4.8', null, 'high', 'strongest')).toBe('Claude Code · Opus 4.8 · strongest · High')
  expect(ranOn('Claude Code', 'Opus 4.8', null, 'high', null)).toBe('Claude Code · Opus 4.8 · High')
})
