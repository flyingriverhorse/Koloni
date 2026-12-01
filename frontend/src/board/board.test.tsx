import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Board, Provider } from '../api/types'
import { ModelsPage } from '../models/ModelsPage'
import { renderApp } from '../shell/appHarness'
import { ConflictStrip } from './ConflictStrip'

type BoardAgent = Board['conversations'][number]['agents'][number]

const agent = (over: Partial<BoardAgent> = {}): BoardAgent => ({
  id: over.name ?? 'Lead',
  name: 'Lead',
  status: 'running',
  role: 'Lead',
  provider_name: 'Local',
  model_id: 'qwen',
  holds: [],
  copy: null,
  waiting_for: null,
  sign: null,
  last_event_at: null,
  in_tool: false,
  changes_to_approve: 0,
  questions: 0,
  own_questions: 0,
  ...over,
})

/**
 * Three conversations of one project. In «Docs», which works in docs/, the lead works and holds
 * a.txt, and its Coder waits for a slot; in «Tests» the lead waits for that file; in «Old»
 * nothing goes on.
 */
const board: Board = {
  backlog_waiting: 0,
  limit: 4,
  running: 3,
  conversations: [
    {
      conversation_id: 'a',
      title: 'Docs',
      merges_pending: 0,
      unseen: false,
      turn: null,
      agents: [
        agent({ holds: ['a.txt', 'docs/b.md'] }),
        agent({ name: 'Coder 2', role: 'Coder', status: 'queued', copy: { state: 'own' } }),
      ],
    },
    {
      conversation_id: 'b',
      title: 'Tests',
      merges_pending: 0,
      unseen: false,
      turn: null,
      agents: [agent({ status: 'blocked', waiting_for: { agent_id: 'x', agent_name: 'Lead', path: 'a.txt' } })],
    },
    { conversation_id: 'c', title: 'Old', merges_pending: 0, turn: null, agents: [], unseen: false },
  ],
  conflicts: [
    {
      path: 'a.txt',
      holder: { conversation_id: 'a', agent_name: 'Lead' },
      waiting: [{ conversation_id: 'b', agent_name: 'Lead' }],
    },
  ],
}
const CONFLICT = 'a.txt: held by Orchestrator in «Docs», waited for by Orchestrator in «Tests»'

// --- the strip above a conversation ------------------------------------------------------------

test('both conversations that want one file show it above themselves; another shows nothing', () => {
  for (const id of ['a', 'b']) {
    const { unmount } = render(<ConflictStrip board={board} conversationId={id} />)
    expect(screen.getByRole('status', { name: 'Another conversation wants the same file' })).toHaveTextContent(CONFLICT)
    unmount()
  }
  const { container } = render(<ConflictStrip board={board} conversationId="c" />)
  expect(container).toBeEmptyDOMElement()
  render(<ConflictStrip board={null} conversationId="a" />)
  expect(screen.queryByRole('status')).not.toBeInTheDocument()
})

// --- the limits ----------------------------------------------------------------------------------

test('how many agents may be at work in all of KOLONİ is set in Settings: a whole number, or none (0.1.11)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  // (Its section's Save sends that section alone.)
  const sent = {}
  const { unmount } = renderApp(onSave, {}, { section: 'limits' })
  const field = screen.getByLabelText('At most this many agents at work')
  expect(field).toHaveAccessibleDescription(/Counted over all of KOLONİ’s chats together\./)
  expect(field).toHaveValue('')
  for (const bad of ['0', '-1', '1.5', 'two', '1001']) {
    await userEvent.clear(field)
    await userEvent.type(field, bad)
    expect(field).toBeInvalid()
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  }
  await userEvent.clear(field)
  await userEvent.type(field, '4')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ ...sent, max_agents: 4 })
  unmount()
  // One that is set is shown; left as it is, it is not sent; emptied, it is taken away.
  renderApp(onSave, { max_agents: 4 }, { section: 'limits' })
  expect(screen.getByLabelText('At most this many agents at work')).toHaveValue('4')
  // (left as it is, there is nothing to save: no Save)
  expect(screen.queryByRole('button', { name: 'Save' })).toBeNull()
  expect(onSave).toHaveBeenCalledTimes(1)
  await userEvent.clear(screen.getByLabelText('At most this many agents at work'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ ...sent, max_agents: null })
})

// (K-devam-butce's Continue steps: the Project page's since 0.1.11, ProjectPage.test.tsx.)

test('a provider’s own limit is set on the Models page and sent only when it was changed', async () => {
  const local: Provider = {
    id: 'p1',
    name: 'Local',
    kind: 'openai_compat',
    base_url: 'http://127.0.0.1:8080/v1',
    default_model: null,
    executable: null,
    mode: null,
    options: null,
    for_agents: false,
    note: null,
    models: [],
    only_listed: false,
    max_running: null,
    plan: false,
    step_down_at: null,
    day_limit: null,
    month_limit: null,
    has_key: false,
    position: 0,
    created_at: 't',
    updated_at: 't',
  }
  const handlers = {
    onCreate: vi.fn().mockResolvedValue(undefined),
    onSave: vi.fn().mockResolvedValue(undefined),
    onDelete: vi.fn().mockResolvedValue(undefined),
    onTest: vi.fn().mockResolvedValue({ ok: true, model_id: 'qwen', tools_supported: true, error: null }),
  }
  // A llama-server on this machine whose /props said 4 slots: what an empty field holds is the server's word.
  const { unmount } = render(<ModelsPage providers={[{ ...local, most_at_once: 4 }]} picked="p1" {...handlers} />)
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  const field = screen.getByLabelText('At most this many agents at once')
  expect(field).toHaveValue('')
  expect(field).toHaveAttribute('placeholder', 'Default: 4')
  expect(field).toHaveAccessibleDescription(/Empty: a llama-server’s slots, read from its \/props .* 8 until then\./)
  // What is not a number above zero is said to be none, and is not sent.
  await userEvent.type(field, '0')
  expect(field).toBeInvalid()
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(handlers.onSave.mock.lastCall?.[1]).not.toHaveProperty('max_running')
  await userEvent.clear(field)
  await userEvent.type(field, '2')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(handlers.onSave).toHaveBeenLastCalledWith('p1', expect.objectContaining({ max_running: 2 }))
  unmount()
  render(<ModelsPage providers={[{ ...local, max_running: 2, most_at_once: 2 }]} picked="p1" {...handlers} />)
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  expect(screen.getByLabelText('At most this many agents at once')).toHaveValue('2')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(handlers.onSave.mock.lastCall?.[1]).not.toHaveProperty('max_running')
  await userEvent.clear(screen.getByLabelText('At most this many agents at once'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(handlers.onSave).toHaveBeenLastCalledWith('p1', expect.objectContaining({ max_running: null }))
})

test('an empty provider limit says what it is by kind: a CLI 3, a service out there 8', async () => {
  const base: Provider = {
    id: 'p1',
    name: 'X',
    kind: 'codex_cli',
    base_url: null,
    default_model: null,
    executable: null,
    mode: 'native',
    options: null,
    for_agents: false,
    note: null,
    models: [],
    only_listed: false,
    max_running: null,
    most_at_once: 3,
    plan: false,
    step_down_at: null,
    day_limit: null,
    month_limit: null,
    has_key: false,
    position: 0,
    created_at: 't',
    updated_at: 't',
  }
  const handlers = { onCreate: vi.fn(), onSave: vi.fn(), onDelete: vi.fn(), onTest: vi.fn() }
  const field = async (provider: Provider) => {
    const shown = render(<ModelsPage providers={[provider]} picked="p1" {...handlers} />)
    await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
    return [screen.getByLabelText('At most this many agents at once'), shown.unmount] as const
  }
  const [cli, gone] = await field(base)
  expect(cli).toHaveAttribute('placeholder', 'Default: 3')
  expect(cli).toHaveAccessibleDescription(/Empty: 3, the default for a CLI/)
  gone()
  const [cloud] = await field({
    ...base,
    kind: 'openai_compat',
    mode: null,
    base_url: 'https://openrouter.ai/api/v1',
    most_at_once: 8,
  })
  expect(cloud).toHaveAttribute('placeholder', 'Default: 8')
  expect(cloud).toHaveAccessibleDescription(/Empty: 8, the default for a service\./)
})
