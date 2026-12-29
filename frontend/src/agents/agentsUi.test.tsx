import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Category, KnowledgeItem, RecordRow, Role, RolesHistory } from '../api/types'
import { recordLine } from './record'
import { answer, cell, open, panel, provider, role, show } from './testPage'

// New role, and the page's History tab: what the roles did, and a role's record by model.

const categories: Category[] = [
  { key: 'build', name: 'Build', colour: 'amber' },
  { key: 'check', name: 'Check', colour: 'green' },
]
const coder = role({
  name: 'Coder',
  description: 'Writes code',
  tools: ['read_file', 'write_file'],
  builtin: false,
})
const tester = role({
  id: 'r2',
  name: 'Tester',
  description: 'Runs the tests',
  kind: 'check',
  tools: ['read_file', 'run_command'],
  builtin: false,
  mcp: ['github'],
  skills: ['tidy'],
  max_tokens: 4000,
  knows: [{ knowledge_id: 'k1', mode: 'map', topic: 'Pay', project_id: 'p1' }] as Role['knows'],
})
const form = () => screen.getByRole('complementary', { name: 'New role' })
const will = () =>
  Array.from(
    within(form())
      .getByText(/^be called/)
      .closest('[aria-live]')!.children,
    line => line.textContent,
  )

test('a new role: its words, what it may do by side or tool by tool, its model; the summary says what it will be, and Create makes it', async () => {
  const { onCreate } = show([coder], {
    categories,
    providers: [provider('p1', 'Local'), provider('p2', 'Claude Code', { kind: 'claude_cli', mode: 'native' })],
  })
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  expect(form()).toHaveFocus()
  const create = within(form()).getByRole('button', { name: 'Create role' })
  expect(create).toBeDisabled()
  expect(will()).toEqual([
    'be called …, in Build',
    'run on the model the Orchestrator picks for each job, fast to strongest',
    'do nothing yet: give it at least one tool',
    'use its tools with no card: Full auto’s judge looks at what leaves the ordinary',
  ])
  const inForm = within(form())
  await userEvent.type(inForm.getByLabelText('Name'), 'Data checker')
  await userEvent.selectOptions(inForm.getByLabelText('Category'), 'check')
  await userEvent.click(inForm.getByRole('button', { name: /^Read files/, description: /^Turns on/ }))
  await userEvent.click(inForm.getByText('Pick tools one by one'))
  await userEvent.click(inForm.getByRole('button', { name: 'Remember' }))
  const mode = (name: string) => userEvent.click(inForm.getByRole('radio', { name }))
  await mode('As the chat')
  expect(will()[1]).toBe('run on the chat’s model')
  await mode('One model')
  expect(will()[1]).toBe('run on Local · its default model')
  await userEvent.type(inForm.getByLabelText('Model name'), 'opus')
  await userEvent.tab()
  expect(will()[1]).toBe('run on Local · opus')
  await userEvent.selectOptions(inForm.getByLabelText('Provider'), 'p2')
  expect(will()[3]).toBe(
    'use its tools with no card: Claude Code’s own check looks at its own tools, Full auto’s judge at KOLONİ’s',
  )
  await mode('One tier')
  await mode('Fast')
  await userEvent.type(inForm.getByLabelText('At most this many tokens'), '40000{Enter}')
  expect(will()).toEqual([
    'be called Data checker, in Check',
    'run on the first fast model of your team guide',
    'read files, and use 1 more tool',
    'use its tools with no card: Full auto’s judge looks at what leaves the ordinary',
    'stop one agent at 40,000 tokens',
  ])
  // nothing is kept before Create
  expect(onCreate).not.toHaveBeenCalled()
  await userEvent.click(create)
  expect(onCreate).toHaveBeenCalledWith({
    name: 'Data checker',
    description: '',
    instructions: '',
    tools: ['list_dir', 'read_file', 'search', 'view_image', 'remember'],
    provider_id: null,
    model_id: null,
    models: null,
    tier: 'fast',
    tier_min: null,
    tier_max: null,
    kind: 'check',
    pick_from: null,
    max_tokens: 40000,
    effort: null,
    max_effort: null,
    skills: [],
    inside_cli: false,
  })
  expect(await screen.findByRole('complementary', { name: 'Role Data checker' })).toHaveFocus()
})

test('a new role whose limit is no whole number is not made: the field is shown', async () => {
  const { onCreate } = show([coder], { categories })
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  await userEvent.type(within(form()).getByLabelText('Name'), 'Translator')
  await userEvent.click(within(form()).getByRole('button', { name: /^Read files/, description: /^Turns on/ }))
  const stop = answer('Safety stop')
  await userEvent.type(stop.getByLabelText('At most this many tokens'), '0')
  stop.box.open = false
  await userEvent.click(within(form()).getByRole('button', { name: 'Create role' }))
  expect(onCreate).not.toHaveBeenCalled()
  expect(stop.box).toHaveAttribute('open')
  expect(stop.getByLabelText('At most this many tokens')).toHaveFocus()
})

test('a new role is put in the frame it was asked for in, Build to begin with; with Build deleted, the first category', async () => {
  const { unmount } = show([coder, tester], { categories })
  await userEvent.click(screen.getByRole('button', { name: 'New role in Check' }))
  expect(within(form()).getByLabelText('Category')).toHaveValue('check')
  // Close and Cancel both give the focus back to New role
  await userEvent.click(screen.getByRole('button', { name: 'Close the new role' }))
  expect(screen.getByRole('button', { name: 'New role' })).toHaveFocus()
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  expect(within(form()).getByLabelText('Category')).toHaveValue('build')
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('complementary', { name: 'New role' })).toBeNull()
  expect(screen.getByRole('button', { name: 'New role' })).toHaveFocus()
  unmount()
  show([coder], { categories: categories.slice(1) })
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  expect(within(form()).getByLabelText('Category')).toHaveValue('check')
})

test('in the form, a tool switched off on the Tools page says so (slice 61)', async () => {
  show([coder], { off: ['web_search'] })
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  const tool = (name: string) => within(form()).getByRole('button', { name })
  expect(tool('Search the web')).toHaveAccessibleDescription(/off on the Tools page/)
  expect(tool('Web requests')).not.toHaveAccessibleDescription(/off on the Tools page/)
})

test('a copy is filled from its role; what was refused of it is said, and the role is made all the same', async () => {
  const pay = { id: 'k1', project_id: 'p1', knowledge: { topic: 'Pay' }, state: {} } as unknown as KnowledgeItem
  const useKnowledge = vi.fn().mockRejectedValue({ detail: 'no such knowledge' })
  const shown = show([coder, tester], { categories, knowledge: [pay], knowledgeActions: { useKnowledge } })
  shown.onPatch.mockImplementation(async (id, change) => {
    if ('skills' in change) throw { detail: 'unknown skill' }
    return shown.write(id, change)
  })
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  await userEvent.click(within(form()).getByRole('button', { name: 'A copy' }))
  expect(within(form()).queryByLabelText('Name')).toBeNull()
  await userEvent.selectOptions(within(form()).getByLabelText('Copy of'), 'Tester')
  expect(within(form()).getByLabelText('Name')).toHaveValue('Tester copy')
  expect(within(form()).getByLabelText('What it does')).toHaveValue('Runs the tests')
  expect(within(form()).getByLabelText('Category')).toHaveValue('check')
  expect(answer('Safety stop').now).toBe('At 4,000 tokens')
  await userEvent.click(within(form()).getByRole('button', { name: 'Create role' }))
  expect(await screen.findByRole('alert')).toHaveTextContent(
    'Made Tester copy; not given: its skills (unknown skill); Pay (no such knowledge)',
  )
  expect(shown.onPatch).toHaveBeenCalledWith('new', { mcp: ['github'] })
  expect(useKnowledge).toHaveBeenCalledWith('k1', 'new', 'map')
  expect(shown.onCreate).toHaveBeenCalledTimes(1)
  expect(panel('Tester copy')).toBeInTheDocument()
})

test('a role the server refuses to make stays typed, with why', async () => {
  show([coder], { onCreate: vi.fn().mockRejectedValue({ detail: 'a role is called that' }) })
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  await userEvent.type(within(form()).getByLabelText('Name'), 'Coder')
  await userEvent.click(within(form()).getByRole('button', { name: /^Read files/, description: /^Turns on/ }))
  await userEvent.click(within(form()).getByRole('button', { name: 'Create role' }))
  expect(await within(form()).findByRole('alert')).toHaveTextContent('a role is called that')
  expect(within(form()).getByLabelText('Name')).toHaveValue('Coder')
  expect(within(form()).getByRole('button', { name: 'Create role' })).toBeEnabled()
})

const job = (id: string, over: object) => ({
  id,
  role_name: 'Coder',
  conversation_id: `c-${id}`,
  conversation_title: 'Paginate the notes',
  status: 'completed',
  provider_name: 'Local',
  model_id: 'qwen',
  created_at: '2026-11-03T10:00:00Z',
  ...over,
})
const history = {
  days: 30,
  lead_turns: 9,
  jobs_limit: 200,
  roles: [
    { name: 'Coder', done: 6, failed: 1, running: 1 },
    { name: 'Tester', done: 0, failed: 2, running: 0 },
  ],
  jobs: [
    job('a1', {}),
    job('a2', { role_name: 'Tester', conversation_title: 'Flaky login test', status: 'failed', model_id: null }),
    job('a3', { conversation_title: 'Tags on notes', status: 'running', provider_name: null, model_id: null }),
  ],
} as RolesHistory

test('History: totals, a bar for each role with how its jobs ended, the jobs filtered, each opening its chat', async () => {
  const onHistory = vi.fn().mockResolvedValue(history)
  const onOpenConversation = vi.fn()
  show([coder, tester], { categories, onHistory, onOpenConversation })
  await userEvent.click(screen.getByRole('tab', { name: 'History' }))
  expect(onHistory).toHaveBeenLastCalledWith(30)
  // 10 opened; of the 9 that ended, 6 done
  expect(await screen.findByText('10 agents opened, 67% ended done')).toBeInTheDocument()
  expect(screen.getByText('The Orchestrator gave 9 answers in the same days.')).toBeInTheDocument()
  const bar = (name: string) => screen.getByRole('button', { name: new RegExp(`^${name}: `) })
  expect(bar('Coder')).toHaveAccessibleName('Coder: 8 jobs, 6 done, 1 failed or stopped, 1 in progress')
  expect(bar('Coder')).toHaveTextContent('8 jobs, 86%')
  expect(bar('Tester')).toHaveTextContent('2 jobs, 0%')
  const jobs = screen.getByRole('region', { name: 'Jobs' })
  const titles = () =>
    within(jobs)
      .queryAllByRole('row')
      .slice(1)
      .map(one => within(one).getByRole('button').textContent)
  expect(titles()).toEqual(['Paginate the notes', 'Flaky login test', 'Tags on notes'])
  expect(within(jobs).getAllByRole('row')[3]).toHaveTextContent('unknown')
  await userEvent.click(within(jobs).getByRole('button', { name: 'Paginate the notes' }))
  expect(onOpenConversation).toHaveBeenCalledWith('c-a1')
  await userEvent.click(within(jobs).getByRole('checkbox', { name: 'Failed only' }))
  expect(titles()).toEqual(['Flaky login test'])
  await userEvent.click(bar('Coder'))
  expect(jobs).toHaveTextContent('No job like that in these days.')
  await userEvent.click(within(jobs).getByRole('checkbox', { name: 'Failed only' }))
  expect(titles()).toEqual(['Paginate the notes', 'Tags on notes'])
  await userEvent.click(within(jobs).getByRole('button', { name: 'Every role' }))
  expect(titles()).toHaveLength(3)
  await userEvent.selectOptions(screen.getByLabelText('Period'), '7')
  expect(onHistory).toHaveBeenLastCalledWith(7)
})

test('History says when it could not be read, shows no number, and is read again when asked', async () => {
  const onHistory = vi
    .fn()
    .mockRejectedValueOnce({ detail: 'down' })
    .mockResolvedValue({ ...history, jobs_limit: 3 })
  show([coder], { onHistory })
  await userEvent.click(screen.getByRole('tab', { name: 'History' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('The history could not be read: down')
  expect(screen.queryByText(/agents opened/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Read again' }))
  expect(await screen.findByText(/^10 agents opened/)).toBeInTheDocument()
  expect(screen.getByText('The newest 3 jobs are listed; the bars count them all.')).toBeInTheDocument()
})

test('History with nothing in it says so, and draws no bar', async () => {
  show([coder], { onHistory: vi.fn().mockResolvedValue({ ...history, lead_turns: 0, roles: [], jobs: [] }) })
  await userEvent.click(screen.getByRole('tab', { name: 'History' }))
  expect(await screen.findByText('No agent was opened in these days')).toBeInTheDocument()
  expect(screen.queryByRole('group', { name: 'Roles by their jobs' })).toBeNull()
  expect(screen.queryByRole('region', { name: 'Jobs' })).toBeNull()
})

const ran: RecordRow = {
  role_name: 'Coder',
  provider_name: 'Local',
  model_id: 'qwen',
  agents: 7,
  ended: { done: 3, failed: 1, stopped_by_koloni: 1, stopped_by_user: 2, interrupted: 1 },
  steps: 4.5,
  seconds: 130,
  input_tokens: 1200,
  output_tokens: 36,
  changes: { taken: 2, rejected: 1 },
  compared: { chosen: 1, not_chosen: 2 },
  rediscovery: { mean: 6.2, agents: 4 },
  taken_in: 2,
  turned_down: 1,
  cost: { amount: 0.0375, currency: 'USD' },
}
/** Coder's record beside History, each line of its first model by its name. */
async function recordOf(onRecord: () => Promise<RecordRow[]>) {
  show([coder], { onRecord, onHistory: vi.fn().mockResolvedValue(history) })
  await waitFor(() => expect(onRecord).toHaveBeenCalled())
  await userEvent.click(screen.getByRole('tab', { name: 'History' }))
  await userEvent.click(await screen.findByRole('button', { name: /^Coder: / }))
  const read = screen.getByRole('complementary', { name: 'A role’s record' })
  const lines = Object.fromEntries(
    Array.from(read.querySelectorAll('section:first-of-type dt'), one => [
      one.textContent,
      one.nextElementSibling!.textContent,
    ]),
  )
  return { read, lines }
}

test('a role’s record by model: counts and middle values as measured, the same as the record’s line', async () => {
  const other = {
    ...ran,
    model_id: 'other',
    agents: 2,
    ended: { done: 2, failed: 0, stopped_by_koloni: 0, stopped_by_user: 0, interrupted: 0 },
  }
  const { read, lines } = await recordOf(vi.fn().mockResolvedValue([ran, other]))
  expect(
    within(read)
      .getAllByRole('heading', { level: 3 })
      .map(one => one.textContent),
  ).toEqual(['Local · qwen', 'Local · other'])
  expect(lines).toEqual({
    Ran: '7',
    Done: '3',
    Failed: '1',
    'Stopped, by KOLONİ / by you': '1 / 2',
    Interrupted: '1',
    Steps: '4.5',
    Time: '2 min',
    Sent: '1200',
    Written: '36',
    'Changes taken / rejected': '2 / 1',
    'Chosen in comparisons': '1 of 3',
    'Taken in': '2',
    'Turned down': '1',
    Cost: '≈ 0.04 USD',
  })
  for (const said of ['7 ran', '3 done', '4.5 steps', '2 min', 'sent 1200', 'written 36', 'chosen 1 of 3'])
    expect(recordLine(ran)).toContain(said)
  expect(read).toHaveTextContent(
    '9 ran on 2 models · 5 done · 1 failed · 1 stopped by KOLONİ · 2 stopped by you · 1 interrupted',
  )
  expect(read).toHaveTextContent('Middle values: half the agents took more, half less.')
  await userEvent.click(within(read).getByRole('button', { name: 'Open the role' }))
  expect(panel('Coder')).toBeInTheDocument()
  expect(cell('Coder')).toHaveAttribute('aria-current', 'true')
})

test('a middle value not every agent reported is "–", said so in words, never a zero; one that is zero is a zero', async () => {
  const { lines } = await recordOf(
    vi.fn().mockResolvedValue([{ ...ran, steps: 0, seconds: null, output_tokens: null, cost: null }]),
  )
  expect(lines.Steps).toBe('0')
  expect(lines.Time).toBe('–not every agent reported it')
  expect(lines.Written).toBe('–not every agent reported it')
  expect(lines.Cost).toBe('–not priced, or not every agent’s cost is whole')
})

test('a role with no record says so, and one that could not be read says why', async () => {
  const { read } = await recordOf(vi.fn().mockResolvedValue([]))
  expect(read).toHaveTextContent('No agent of this role ended in the last 30 days.')
})
test('a record that could not be read says why', async () => {
  const { read } = await recordOf(vi.fn().mockRejectedValue({ detail: 'down' }))
  expect(within(read).getByRole('alert')).toHaveTextContent('The record could not be read: down')
})

test('a role open beside stays on Roles only; another tab comes back to it', async () => {
  show([coder, tester], { onHistory: vi.fn().mockResolvedValue(history) })
  await open('Tester')
  await userEvent.click(screen.getByRole('tab', { name: 'History' }))
  expect(screen.queryByRole('complementary', { name: 'Role Tester' })).toBeNull()
  await userEvent.click(screen.getByRole('tab', { name: 'Roles' }))
  expect(panel('Tester')).toBeInTheDocument()
})
