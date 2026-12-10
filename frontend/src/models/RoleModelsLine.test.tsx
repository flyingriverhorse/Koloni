import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Provider, RoleModel } from '../api/types'
import { ModelPicker } from './ModelPicker'

const codex: Provider = {
  id: 'cx',
  name: 'Codex',
  kind: 'codex_cli',
  base_url: null,
  default_model: null,
  executable: null,
  mode: 'session',
  options: null,
  for_agents: true,
  note: null,
  models: [{ name: 'gpt-6-luna', note: null, tier: 'fast', agents: true }],
  only_listed: false,
  max_running: null,
  plan: false,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: false,
  position: 0,
  created_at: '2026-12-10T10:00:00Z',
  updated_at: '2026-12-10T10:00:00Z',
}

const row = (role: string, source: RoleModel['source'], model_id: string | null, more: Partial<RoleModel> = {}) =>
  ({
    role,
    provider_name: 'Codex',
    model_id,
    source,
    tier: null,
    pick_from: [],
    cannot_run: null,
    cannot_pick: {},
    run_on: [],
    asks_how_hard: null,
    level_named: false,
    ...more,
  }) as RoleModel

const LINE = 'This model runs the Orchestrator. Agents run on their roles’ models:'

async function opened(rows: RoleModel[] | Error, over: Partial<Parameters<typeof ModelPicker>[0]> = {}) {
  const onRoleModels = vi.fn(() => (rows instanceof Error ? Promise.reject(rows) : Promise.resolve(rows)))
  render(
    <ModelPicker
      providers={[codex]}
      providerId="cx"
      modelId="gpt-6-luna"
      onSave={async () => {}}
      onRoleModels={onRoleModels}
      {...over}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: /^Model:/ }))
  return onRoleModels
}

test('the panel says the pick runs the Orchestrator and each role its own model; “As the chat” follows the pick', async () => {
  const asked = await opened([
    row('Lead', 'conversation', 'gpt-6-luna'),
    row('Coder', 'tier', 'gpt-6.1-sol', { tier: 'balanced' }),
    row('Reviewer', 'role', 'haiku', { provider_name: 'Claude Code' }),
    row('Writer', 'conversation', 'gpt-6-luna'),
  ])
  const line = await screen.findByText(/Agents run on their roles’ models/)
  expect(asked).toHaveBeenCalledTimes(1)
  // Text in the panel, not a tooltip: the Orchestrator is not listed among the agents.
  expect(line).toHaveTextContent(
    `Applies from the next turn. ${LINE} Coder → gpt-6.1-sol · Reviewer → haiku · Writer → gpt-6-luna`,
  )
  const name = screen.getByLabelText('Model name')
  await userEvent.clear(name)
  await userEvent.type(name, 'gpt-7')
  expect(line).toHaveTextContent('Coder → gpt-6.1-sol · Reviewer → haiku · Writer → gpt-7')
  expect(asked).toHaveBeenCalledTimes(1) // (read once as the panel opens, not as you type)
})

test('six roles are named, then “+N more” shows the rest in place', async () => {
  const roles = ['Coder', 'Reviewer', 'Tester', 'Writer', 'Planner', 'Scout', 'Judge', 'Docs']
  await opened([row('Lead', 'conversation', 'gpt-6-luna'), ...roles.map(r => row(r, 'tier', 'gpt-6.1-sol'))])
  const line = await screen.findByText(/Agents run on their roles’ models/)
  expect(line).toHaveTextContent('Scout → gpt-6.1-sol · +2 more')
  expect(line).not.toHaveTextContent('Judge')
  const more = screen.getByRole('button', { name: '+2 more' })
  expect(more).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(more)
  expect(line).toHaveTextContent('Scout → gpt-6.1-sol · Judge → gpt-6.1-sol · Docs → gpt-6.1-sol · fewer')
  // (The same button, still focused: the keyboard's place is kept.)
  expect(more).toHaveFocus()
  expect(more).toHaveAttribute('aria-expanded', 'true')
  await userEvent.click(more)
  expect(line).not.toHaveTextContent('Judge')
})

test('a role on the chat’s model where none is named still says why it cannot run', async () => {
  const why = 'Codex cannot be opened here now'
  // (Codex named no model: its own default, not known here.)
  const own = { ...codex, models: [] }
  await opened([row('Coder', 'default', null, { cannot_run: why })], { providers: [own], modelId: null })
  expect(await screen.findByText(/^Coder → can’t run:/)).toHaveTextContent(`Coder → can’t run: ${why}`)
})

test('a role that cannot run says the short form of why, the whole in its title', async () => {
  const why = 'Only these models on Codex leaves out gpt-6.1-sol: add it to its list or pick another'
  await opened([row('Coder', 'tier', 'gpt-6.1-sol', { cannot_run: why })])
  const coder = await screen.findByText(/^Coder → can’t run:/)
  expect(coder).toHaveTextContent('Coder → can’t run: Only these models on Codex leaves out gp…')
  expect(coder).toHaveAttribute('title', why)
})

test('an Orchestrator on its role’s own model, or chosen per message, is said so; unread, the line stands alone', async () => {
  await opened([row('Lead', 'role', 'opus', { provider_name: 'Claude Code' }), row('Coder', 'tier', 'gpt-6.1-sol')])
  expect(await screen.findByText(/Agents run/)).toHaveTextContent(
    'The Orchestrator runs on its role’s model, opus. Agents run on their roles’ models: Coder → gpt-6.1-sol',
  )
  await userEvent.click(screen.getByLabelText(/Orchestrator model: automatic/))
  expect(screen.getByText(/Agents run/)).toHaveTextContent('The Orchestrator’s model is chosen for each message.')
})

test('who uses what that could not be read leaves the first sentence alone', async () => {
  await opened(new Error('no'))
  expect(await screen.findByText('Applies from the next turn. This model runs the Orchestrator.')).toBeInTheDocument()
  expect(screen.queryByText(/Agents run/)).not.toBeInTheDocument()
})
