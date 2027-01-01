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
    follows_chat: source === 'conversation' || source === 'default',
    ...more,
  }) as RoleModel

test('with no model named on a new install, who runs on the chat’s model is said on its own, not on the Orchestrator’s', async () => {
  const models: Provider['models'] = [
    { name: 'gpt-6.2-sol', note: null, tier: 'balanced', agents: true },
    { name: 'gpt-6.2-astra', note: null, tier: 'strongest', agents: true },
  ]
  await opened([row('Lead', 'default', 'gpt-6.2-astra'), row('Coder', 'default', 'gpt-6.2-sol')], {
    providers: [{ ...codex, models, strong_lead: true }],
    providerId: null,
    modelId: null,
  })
  expect(await screen.findByText('gpt-6.2-sol: Coder')).toBeInTheDocument()
  expect(screen.queryByText(/Agents run on this model too/)).toBeNull()
  // One named: they follow it.
  await userEvent.selectOptions(screen.getByLabelText('Provider'), 'cx')
  await userEvent.type(screen.getByLabelText('Model name'), 'gpt-6-luna')
  expect(screen.getByText(/Agents run on this model too/)).toBeInTheDocument()
})

const LINE =
  'This model runs the Orchestrator and leads the work: a strong one is worth it. Agents run on their roles’ models:'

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

const lead = row('Lead', 'conversation', 'gpt-6-luna')

test('the agents are grouped by model, the chat’s first, and those on it follow the pick', async () => {
  const asked = await opened([
    lead,
    row('Coder', 'tier', 'gpt-6.1-sol', { tier: 'balanced' }),
    row('Reviewer', 'role', 'haiku', { provider_name: 'Claude Code' }),
    row('Writer', 'conversation', 'gpt-6-luna'),
    // On the chat's provider with no model of its own: its role's, on the chat's model (`follows_chat`).
    row('Tester', 'role', 'gpt-6-luna', { follows_chat: true }),
    row('Debugger', 'tier', 'gpt-6.1-sol'),
  ])
  const line = await screen.findByText(/Agents run on their roles’ models/)
  expect(asked).toHaveBeenCalledTimes(1)
  // Text in the panel, not a tooltip: the Orchestrator is not listed among the agents.
  expect(line).toHaveTextContent(
    `Applies from the next answer. ${LINE} gpt-6-luna: Writer, Tester · gpt-6.1-sol: Coder, Debugger · haiku: Reviewer`,
  )
  const name = screen.getByLabelText('Model name')
  await userEvent.clear(name)
  await userEvent.type(name, 'gpt-7')
  expect(line).toHaveTextContent('gpt-7: Writer, Tester · gpt-6.1-sol: Coder, Debugger · haiku: Reviewer')
  expect(asked).toHaveBeenCalledTimes(1) // (read once as the panel opens, not as you type)
})

test('where every agent is on the chat’s model, one sentence says so', async () => {
  await opened([lead, row('Coder', 'conversation', 'gpt-6-luna'), row('Tester', 'role', null, { follows_chat: true })])
  expect(await screen.findByText(/Agents run/)).toHaveTextContent(
    'Applies from the next answer. This model runs the Orchestrator and leads the work: a strong one is worth it. Agents run on this model too.',
  )
})

test('three groups are shown, four names in each; the rest opens in place and folds again', async () => {
  const chat = ['Planner', 'Coder', 'Tester', 'Reviewer', 'Scout', 'Writer'].map(r =>
    row(r, 'conversation', 'gpt-6-luna'),
  )
  const others = [
    row('Debugger', 'tier', 'gpt-6.1-sol'),
    row('Researcher', 'role', 'haiku'),
    row('Judge', 'role', 'opus'),
  ]
  await opened([lead, ...chat, ...others])
  const line = await screen.findByText(/Agents run on their roles’ models/)
  expect(line).toHaveTextContent(
    'gpt-6-luna: Planner, Coder, Tester, Reviewer +2 · gpt-6.1-sol: Debugger · haiku: Researcher · +1 more',
  )
  const more = screen.getByRole('button', { name: '+1 more' })
  expect(more).toHaveAttribute('aria-expanded', 'false')
  await userEvent.click(more)
  expect(line).toHaveTextContent('gpt-6-luna: Planner, Coder, Tester, Reviewer, Scout, Writer ·')
  expect(line).toHaveTextContent('haiku: Researcher · opus: Judge · fewer')
  // (The same button, still focused: the keyboard's place is kept.)
  expect(more).toHaveFocus()
  expect(more).toHaveAttribute('aria-expanded', 'true')
  await userEvent.click(more)
  expect(line).not.toHaveTextContent('Judge')
})

test('a role that cannot run says the short form of why, the whole in its title', async () => {
  const why = 'Only these models on Codex leaves out gpt-6.1-sol: add it to its list or pick another'
  await opened([lead, row('Coder', 'tier', 'gpt-6.1-sol', { cannot_run: why }), row('Tester', 'tier', 'gpt-6.1-sol')])
  const line = await screen.findByText(/Agents run/)
  expect(line).toHaveTextContent(
    `${LINE} gpt-6.1-sol: Tester · Coder can’t run: Only these models on Codex leaves out gp…`,
  )
  expect(screen.getByText(/^Coder can’t run:/)).toHaveAttribute('title', why)
})

test('a role on the chat’s model where none is named still says why it cannot run', async () => {
  const why = 'Codex cannot be opened here now'
  // (Codex named no model: its own default, not known here.)
  const own = { ...codex, models: [] }
  await opened([row('Coder', 'default', null, { cannot_run: why })], { providers: [own], modelId: null })
  expect(await screen.findByText(/^Coder can’t run:/)).toHaveTextContent(`Coder can’t run: ${why}`)
})

test('an Orchestrator on its role’s own model is said so', async () => {
  await opened([row('Lead', 'role', 'opus', { provider_name: 'Claude Code' }), row('Coder', 'tier', 'gpt-6.1-sol')])
  expect(await screen.findByText(/Agents run/)).toHaveTextContent(
    'The Orchestrator runs on its role’s model, opus. Agents run on their roles’ models: gpt-6.1-sol: Coder',
  )
})

test('an Orchestrator on the chat’s provider with no model of its own follows the pick too', async () => {
  await opened([row('Lead', 'role', 'gpt-6-luna', { follows_chat: true }), row('Coder', 'tier', 'gpt-6.1-sol')])
  expect(await screen.findByText(/Agents run/)).toHaveTextContent(`${LINE} gpt-6.1-sol: Coder`)
})

test('who uses what that could not be read leaves the first sentence alone', async () => {
  await opened(new Error('no'))
  expect(
    await screen.findByText(
      'Applies from the next answer. This model runs the Orchestrator and leads the work: a strong one is worth it.',
    ),
  ).toBeInTheDocument()
  expect(screen.queryByText(/Agents run/)).not.toBeInTheDocument()
})
