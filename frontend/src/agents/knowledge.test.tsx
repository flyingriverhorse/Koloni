import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Knowledge, KnowledgeItem, KnowledgeState, Role } from '../api/types'
import { open, role as aRole, show } from './testPage'

// K-uzman: an expert is made from the Expert template (only what it knows and its sources). K-bilgi (sample E): a role's
// Knowledge tab is the project's knowledge, each switched on or off and, when on, Full or Map - the rest is the Knowledge page's.
const role = (over: Partial<Role>): Role =>
  aRole({
    name: 'Pay expert',
    description: 'Knows Pay.',
    tools: ['list_dir', 'read_file', 'search', 'message_agent'],
    builtin: false,
    kind: 'plan',
    // K-bilgi: the knowledge it uses in full, on the open project's Knowledge page (`items`).
    knows: [{ knowledge_id: 'k1', mode: 'full', topic: 'Pay', project_id: 'p1' }],
    ...over,
  })
const PAY: Knowledge = {
  topic: 'Pay',
  sources: ['https://docs.test/pay'],
  max_pages: 20,
  max_code_files: 100,
  learn_with: null,
  weekly: false,
  search_answering: false,
}
const LEARNED: KnowledgeState = {
  learning: false,
  stale: null,
  failed: null,
  folder: '.koloni/knowledge/pay/',
  guide: '## What it offers\n- pay(amount)',
  learned: {
    learned_at: '2026-10-26T14:02:00+00:00',
    model: 'Claude Code · haiku',
    guide_from: 2,
    unread: 0,
    left: 0,
    cost: null,
    added: [],
    pages: [
      { source: 'https://docs.test/pay/start.md', read: true, why: null, found: false, code: false },
      { source: 'https://docs.test/pay/webhooks', read: true, why: null, found: false, code: false },
    ],
  },
}
const ITEMS: KnowledgeItem[] = [
  { id: 'k1', project_id: 'p1', knowledge: PAY, used_by: [], state: LEARNED },
  {
    id: 'k2',
    project_id: null,
    knowledge: { ...PAY, topic: 'MLflow' },
    used_by: [],
    state: { ...LEARNED, learned: null, guide: null },
  },
]
/** A knowledge given or taken away, as the server answers it: the role as it is after. */
const answers = (one: Role) =>
  vi.fn(async (id: string, _role: string, mode: 'full' | 'map' | null) => ({
    ...one,
    knows: mode ? [{ knowledge_id: id, mode, topic: 'Pay', project_id: 'p1' }] : [],
  }))

async function openTab(one: Role, useKnowledge = answers(one)) {
  const onOpenKnowledge = vi.fn()
  const shown = show([one], {
    projectId: 'p1',
    knowledge: ITEMS,
    knowledgeActions: { useKnowledge },
    onOpenKnowledge,
  })
  await open(one.name, 'Knowledge')
  return { useKnowledge, onOpenKnowledge, ...shown }
}

test('the Expert template asks only what it knows and its sources, and makes a role that reads, asks, looks up and learns', async () => {
  const actions = { createExpert: vi.fn().mockResolvedValue({ id: 'r9' }) }
  const h = show([], { projectId: 'p1', knowledgeActions: actions })
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  await userEvent.click(screen.getByRole('button', { name: 'An expert' }))
  // decision 4: the form's body is the expert's own; what it may do, said once (k-uzman-kutucuk: its tiles)
  expect(screen.getByText('It may:').parentElement).toHaveTextContent(
    /Read files, .*Change that afterwards on its Tools tab\./,
  )
  expect(screen.queryByLabelText('Instructions')).not.toBeInTheDocument()
  await userEvent.type(screen.getByLabelText('Knows'), 'Stripe')
  await userEvent.type(screen.getByLabelText('Sources'), 'https://docs.stripe.com/payments\n\ndocs/stripe.pdf')
  await userEvent.click(screen.getByRole('button', { name: 'Create expert' }))
  // K-bilgi: one request - the role, its knowledge on the project's page, the role using it in full.
  expect(h.onCreate).not.toHaveBeenCalled()
  expect(actions.createExpert).toHaveBeenCalledTimes(1)
  const [sent, knowledge] = actions.createExpert.mock.calls[0]
  expect(sent.name).toBe('Stripe expert')
  expect(sent.tools).not.toContain('write_file')
  expect(sent.tools).not.toContain('run_command')
  expect(sent.tools).toEqual(expect.arrayContaining(['ask_user', 'learn', 'lookup']))
  expect(knowledge).toEqual({
    topic: 'Stripe',
    sources: ['https://docs.stripe.com/payments', 'docs/stripe.pdf'],
    max_pages: 500,
    max_code_files: 100,
    learn_with: null,
    removed: [],
    weekly: false,
    search_answering: false,
  })
})

test('a role’s Knowledge tab switches each knowledge of the project on, as a map, and to Full; the rest is on the Knowledge page', async () => {
  const { useKnowledge, onOpenKnowledge } = await openTab(role({ knows: [] }))
  // Only the switches: no sources, limits, Learn or pages here.
  expect(screen.queryByLabelText('Sources')).not.toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /Learn/ })).not.toBeInTheDocument()
  expect(screen.queryByText(/^Pages:/)).not.toBeInTheDocument()
  expect(screen.getByText(/2 pages read/)).toBeInTheDocument()
  expect(screen.getByText(/not learned · every project/)).toBeInTheDocument()
  const pay = screen.getByRole('switch', { name: 'Knowledge Pay' })
  expect(pay).not.toBeChecked()
  expect(screen.queryByRole('group', { name: 'Pay: how' })).not.toBeInTheDocument()
  await userEvent.click(pay)
  expect(useKnowledge).toHaveBeenCalledWith('k1', 'r1', 'map', expect.anything())
  expect((await screen.findByText('Pay: Map, saved.')).parentElement).toHaveAttribute('role', 'status')
  await userEvent.click(screen.getByRole('button', { name: 'Memory › Sources →' }))
  expect(onOpenKnowledge).toHaveBeenCalled()
})

test('Map says what the role gets that no other agent does', async () => {
  // Every agent is told of the guide and reads it: that is no longer what Map gives.
  await openTab(role({ knows: [{ knowledge_id: 'k1', project_id: 'p1', topic: 'Pay', mode: 'map' }] }))
  expect(screen.getByText(/Map: it also looks questions up in its pages/)).toBeInTheDocument()
})

test('a knowledge on: Full or Map, and off; an expert says what it knows', async () => {
  const { useKnowledge } = await openTab(role({}))
  expect(screen.getByText('knows: Pay')).toBeInTheDocument()
  const how = screen.getByRole('group', { name: 'Pay: how' })
  expect(within(how).getByRole('button', { name: 'Full' })).toHaveAttribute('aria-pressed', 'true')
  await userEvent.click(within(how).getByRole('button', { name: 'Map' }))
  expect(useKnowledge).toHaveBeenLastCalledWith('k1', 'r1', 'map', expect.anything())
  await userEvent.click(screen.getByRole('switch', { name: 'Knowledge Pay' }))
  expect(useKnowledge).toHaveBeenLastCalledWith('k1', 'r1', null, expect.anything())
})

test('k-uzman-kutucuk: Full is open to a role that writes and to a built-in one; the server’s refusal is shown as it is', async () => {
  const writer = role({
    id: 'r2',
    name: 'Coder',
    tools: ['read_file', 'write_file'],
    knows: [{ knowledge_id: 'k1', mode: 'map', topic: 'Pay', project_id: 'p1' }],
  })
  const { unmount } = await openTab(writer)
  const full = within(screen.getByRole('group', { name: 'Pay: how' })).getByRole('button', { name: 'Full' })
  expect(full).toBeEnabled()
  expect(full).toHaveAttribute(
    'title',
    'An expert in it: its guide at each step (a CLI: once, as it starts), up to 12,000 characters',
  )
  unmount()
  const builtin = role({
    id: 'r3',
    name: 'Reviewer',
    builtin: true,
    knows: [{ knowledge_id: 'k1', mode: 'map', topic: 'Pay', project_id: 'p1' }],
  })
  const refused = vi.fn().mockRejectedValue(new ApiError(409, 'it is learning: try again once it is done'))
  await openTab(builtin, refused)
  expect(within(screen.getByRole('group', { name: 'Pay: how' })).getByRole('button', { name: 'Full' })).toBeEnabled()
  await userEvent.click(screen.getByRole('switch', { name: 'Knowledge MLflow' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('it is learning: try again once it is done')
})

test('every role has the Knowledge tab; with no folder open it says knowledge is a project’s', async () => {
  show([role({})], { projectId: null })
  await open('Pay expert', 'Knowledge')
  expect(screen.getByText('Open a folder: knowledge is a project’s, added in Memory › Sources.')).toBeInTheDocument()
})

test('a new expert of a topic to research may search while answering, unless unticked', async () => {
  const actions = { createExpert: vi.fn().mockResolvedValue({ id: 'r9' }) }
  show([], { projectId: 'p1', knowledgeActions: actions })
  await userEvent.click(screen.getByRole('button', { name: 'New role' }))
  await userEvent.click(screen.getByRole('button', { name: 'An expert' }))
  expect(screen.getByLabelText(/Agents may search the web/)).not.toBeChecked()
  await userEvent.type(screen.getByLabelText('Knows'), 'tomli')
  await userEvent.type(screen.getByLabelText('Sources'), 'research: tomli toml')
  expect(screen.getByLabelText(/Agents may search the web/)).toBeChecked()
  await userEvent.click(screen.getByRole('button', { name: 'Create expert' }))
  expect(actions.createExpert.mock.calls[0][1].search_answering).toBe(true)
})
