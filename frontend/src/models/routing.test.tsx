import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Provider } from '../api/types'
import { useApp } from '../state/store'
import { agent, convState, run } from '../test-fixtures'
import { namedOf } from './levels'
import { ModelPicker } from './ModelPicker'
import { ModelsPage } from './ModelsPage'
import { fusionHint, routingChoices, withRouting } from './routing'

const github = (over: Partial<Provider> = {}): Provider => ({
  id: 'gh',
  name: 'Copilot',
  kind: 'copilot_cli',
  base_url: null,
  default_model: null,
  executable: null,
  mode: 'native',
  options: null,
  for_agents: true,
  note: null,
  models: [
    { name: 'auto', note: null, tier: 'fast', agents: true },
    { name: 'fusion', note: null, tier: null, agents: true, routing: 'high' },
    { name: 'gpt-x', note: null, tier: 'strongest', agents: true },
  ],
  only_listed: false,
  max_running: null,
  plan: false,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: false,
  position: 0,
  created_at: '2026-11-21T10:00:00Z',
  updated_at: '2026-11-21T10:00:00Z',
  ...over,
})

const handlers = {
  onCreate: vi.fn(async () => 'made'),
  onDelete: vi.fn(async () => {}),
  onTest: vi.fn(async () => ({ ok: true, model_id: 'x', tools_supported: true, error: null, reply: null })),
}

const options = (select: HTMLElement) =>
  within(select)
    .getAllByRole('option')
    .map(option => option.textContent)

test('Copilot’s fusion on your GitHub account takes a routing on its row, Fast too, saved at once; an auto typed by hand none', async () => {
  const onSave = vi.fn(async () => {})
  render(<ModelsPage providers={[github()]} {...handlers} onSave={onSave} />)
  await userEvent.click(screen.getByRole('button', { name: /^Copilot/ }))
  const dialog = screen.getByRole('dialog', { name: 'Copilot' })
  // (M1: fusion is its one routed row - Fusion Standard is Auto's balance)
  expect(within(dialog).queryByLabelText('Routing of auto')).not.toBeInTheDocument()
  const fusion = within(dialog).getByLabelText('Routing of fusion')
  // (Before its account was asked: every routing the package knows, and Auto's hidden Fast.)
  expect(options(fusion)).toEqual(['Default', 'Standard', 'High', 'Max', 'Fast'])
  expect(fusion).toHaveValue('high')
  expect(fusion).toHaveAttribute('title', expect.stringMatching(/they cost more/))
  expect(within(dialog).queryByLabelText('Routing of gpt-x')).not.toBeInTheDocument()
  await userEvent.selectOptions(fusion, 'fast')
  expect(onSave).toHaveBeenLastCalledWith('gh', {
    models: [
      { name: 'auto', note: null, tier: 'fast', agents: true },
      { name: 'fusion', note: null, tier: null, agents: true, routing: 'fast' },
      { name: 'gpt-x', note: null, tier: 'strongest', agents: true },
    ],
  })
  expect(await within(dialog).findByText('fusion: fast routing.')).toBeInTheDocument()
})

test('a Copilot on a model server of your own has no routing', async () => {
  render(
    <ModelsPage
      providers={[github({ base_url: 'http://localhost:8080/v1' })]}
      {...handlers}
      onSave={vi.fn(async () => {})}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: /^Copilot/ }))
  expect(screen.getByText('auto')).toBeInTheDocument()
  expect(screen.queryByLabelText('Routing of auto')).not.toBeInTheDocument()
})

test('the chat’s model panel shows Copilot’s routing and saves it on its Models row; none for another model', async () => {
  const onRouting = vi.fn(async () => {})
  const { unmount } = render(
    <ModelPicker
      providers={[github()]}
      providerId="gh"
      modelId="fusion"
      onSave={async () => {}}
      onRouting={onRouting}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: /^Model:/ }))
  const routing = screen.getByLabelText('Routing')
  expect(
    screen.getByText('Saved on its Models row: every chat and agent on Copilot · fusion uses it.'),
  ).toBeInTheDocument()
  await userEvent.selectOptions(routing, 'standard')
  expect(onRouting).toHaveBeenLastCalledWith('gh', [
    { name: 'auto', note: null, tier: 'fast', agents: true },
    { name: 'fusion', note: null, tier: null, agents: true, routing: 'standard' },
    { name: 'gpt-x', note: null, tier: 'strongest', agents: true },
  ])
  unmount()
  // (another model, and an auto typed by hand: none)
  for (const modelId of ['gpt-x', 'auto']) {
    const { unmount: gone } = render(
      <ModelPicker
        providers={[github()]}
        providerId="gh"
        modelId={modelId}
        onSave={async () => {}}
        onRouting={onRouting}
      />,
    )
    await userEvent.click(screen.getByRole('button', { name: /^Model:/ }))
    expect(screen.queryByLabelText('Routing')).not.toBeInTheDocument()
    gone()
  }
})

// As Copilot 1.0.114's models.list said the user's account on 24 Nov 2026 (app/llm/copilot_offers.py keeps it so).
const NOT_ON_PLAN = "This tier is not available for the user's Copilot plan."
const offers: NonNullable<Provider['offers']> = {
  models: [],
  tiers: [
    { id: 'balance', name: 'Standard', type: 'auto', fusion: 'standard', enabled: true, why: null },
    { id: 'hydrafusion', name: 'High', type: 'fusion', fusion: 'high', enabled: false, why: NOT_ON_PLAN },
    { id: 'hydrafusion-max', name: 'Max', type: 'fusion', fusion: 'max', enabled: false, why: NOT_ON_PLAN },
    { id: 'fast', name: 'Fast', type: 'auto', fusion: null, enabled: true, why: null },
  ],
}

test('once its account was asked, a routing offers only its tiers, by its names; one it lacks is dimmed with why', async () => {
  const onProviders = vi.fn(async () => {})
  const rows: Provider['models'] = [
    { name: 'auto', note: null, tier: 'fast', agents: true, routing: 'efficiency' },
    { name: 'fusion', note: null, tier: null, agents: true, routing: 'high' },
  ]
  render(
    <ModelsPage
      providers={[github({ offers, models: rows })]}
      {...handlers}
      onSave={vi.fn(async () => {})}
      onProviders={onProviders}
    />,
  )
  // As the page opens the providers are read again as kept - what the account offered when last asked: no account is
  // asked (F417), so no row is switched by a look.
  expect(onProviders).toHaveBeenCalledWith()
  await userEvent.click(screen.getByRole('button', { name: /^Copilot/ }))
  const dialog = screen.getByRole('dialog', { name: 'Copilot' })
  expect(within(dialog).queryByLabelText('Routing of auto')).not.toBeInTheDocument()
  const fusion = within(dialog).getByLabelText('Routing of fusion')
  // (Fusion's from every tier with a Fusion routing, as the server reads them: balance's Standard is on; and the
  // account's own `fast`, on though not in Copilot's picker, as its Fast.)
  expect(options(fusion)).toEqual(['Default', 'Standard', 'High — not on your plan', 'Max — not on your plan', 'Fast'])
  expect(within(fusion).getByRole('option', { name: 'Standard' })).toBeEnabled()
  const high = within(fusion).getByRole('option', { name: 'High — not on your plan' })
  expect(high).toBeDisabled()
  expect(high).toHaveAttribute('title', NOT_ON_PLAN)
  expect(fusion).toHaveAttribute('title', expect.stringMatching(/Default: Standard where your plan has it on/))
})

test('a window open on Copilot shows the rows its account switched once the provider is read again', async () => {
  const props = { ...handlers, onSave: vi.fn(async () => {}), picked: 'gh' }
  const { rerender } = render(<ModelsPage providers={[github()]} {...props} />)
  const dialog = screen.getByRole('dialog', { name: 'Copilot' })
  expect(within(dialog).queryByText('off')).not.toBeInTheDocument()
  // (As GET /providers gives it back after the plan meter's reading: gpt-x switched off with why, the provider marked changed.)
  const why = 'not on your Copilot plan now: Copilot’s own list does not offer it'
  const switched = github({
    offers,
    updated_at: '2026-11-24T20:00:00Z',
    models: github().models.map(m => (m.name === 'gpt-x' ? { ...m, enabled: false, off_why: why } : m)),
  })
  rerender(<ModelsPage providers={[switched]} {...props} />)
  expect(await within(dialog).findByText(why)).toBeInTheDocument()
})

test('the chat’s model panel reads Copilot’s provider again as it opens on it, asking no account, and offers only its tiers', async () => {
  const onProviders = vi.fn(async () => {})
  render(
    <ModelPicker
      providers={[github({ offers })]}
      providerId="gh"
      modelId="fusion"
      onSave={async () => {}}
      onRouting={async () => {}}
      onProviders={onProviders}
    />,
  )
  expect(onProviders).not.toHaveBeenCalled() // (not before it is opened)
  await userEvent.click(screen.getByRole('button', { name: /^Model:/ }))
  expect(onProviders).toHaveBeenCalledWith()
  expect(options(screen.getByLabelText('Routing'))).toEqual([
    'Default',
    'Standard',
    'High — not on your plan',
    'Max — not on your plan',
    'Fast',
  ])
})

test('a fill of a Copilot account that lists no models proposes only what it offers, and says why', async () => {
  const note =
    'Your Copilot account lists no models by name now: only what it offers is proposed, and each other model is ' +
    'switched off until Copilot lists it again.'
  const onFill = vi.fn(async () => ({
    models: [{ name: 'fusion', note: null, tier: 'fast' as const, agents: true }],
    left_out: 0,
    note,
  }))
  render(
    <ModelsPage
      providers={[github({ offers, models: [] })]}
      picked="gh"
      {...handlers}
      onSave={vi.fn(async () => {})}
      onFill={onFill}
    />,
  )
  await userEvent.click(screen.getByRole('button', { name: 'Fill from the catalogue' }))
  expect(onFill).toHaveBeenCalledWith('gh')
  expect(screen.getByText(note)).toHaveAttribute('role', 'note')
  expect(screen.getByText(/not saved yet/)).toBeInTheDocument()
  expect(screen.getByLabelText('Routing of fusion')).toBeInTheDocument()
})

test('fusion picks its own level, as auto does', () => {
  expect(namedOf(true, 'fusion')).toBe('auto')
  expect(namedOf(true, 'auto')).toBe('auto')
  expect(namedOf(true, 'gemini-3-high')).toBe('name')
})

test('a routing saved from the chat sends each row’s agents as the Models tab does', () => {
  // (A provider agents may not choose: its rows say no, as the Models tab's own save says it.)
  const off = github({ for_agents: false })
  expect(withRouting(off, 'auto', 'balance').map(row => [row.name, row.agents, row.routing])).toEqual([
    ['auto', false, 'balance'],
    ['fusion', false, undefined],
    ['gpt-x', false, undefined],
  ])
})

test('the chat’s model button says the model fusion picked for the chat’s latest turn, and Copilot’s reason in its tooltip', () => {
  const why = 'Copilot Fusion selected GPT-6 Luna since the task has low complexity.'
  const picker = (modelId: string) => (
    <ModelPicker providers={[github()]} providerId="gh" modelId={modelId} onSave={async () => {}} />
  )
  const { rerender } = render(picker('fusion'))
  const button = screen.getByRole('button', { name: /^Model:/ })
  // Before a turn ran on it: what was chosen.
  expect(button).toHaveTextContent(/^fusion · Copilot$/)
  const lead = (id: string, model_id: string, model_from: string, note: string) =>
    agent(id, 'completed', {
      provider_name: 'Copilot',
      model_id,
      model_from,
      effort_note: `Copilot's ${model_from} picked ${model_id}: “${note}”`,
    })
  const turns = (agents: ReturnType<typeof agent>[]) =>
    act(() => useApp.setState({ conv: convState({ runs: [run('r1', 'completed'), run('r2', 'completed')], agents }) }))
  // (The latest turn's Lead: of its run - a comparison's other side, whose Lead started after it, is not it.)
  turns([lead('r2', 'gpt-6-luna', 'fusion', why), lead('r1', 'gpt-7', 'fusion', 'Hard.')])
  expect(button).toHaveTextContent(/^fusion → gpt-6-luna · Copilot$/)
  // Its name and tooltip say what the chat uses, and what its last turn ran on - not that agents use that.
  expect(button).toHaveAccessibleName('Model: Copilot · fusion, last picked gpt-6-luna')
  expect(button).toHaveAttribute(
    'title',
    `Copilot · fusion: this conversation's model - the Orchestrator runs on it; agents run on their roles’ models. Its last answer ran on gpt-6-luna: ${why}`,
  )
  // (The latest turn's Lead ran elsewhere - its role's own model, say: no pick of an older turn's is shown for it.)
  turns([lead('r1', 'gpt-6-luna', 'fusion', why), agent('r2', 'completed', { provider_name: 'Local' })])
  expect(button).toHaveTextContent(/^fusion · Copilot$/)
  expect(button).toHaveAccessibleName('Model: Copilot · fusion')
  expect(button.title).not.toContain(why)
  // (A later model said with no reason: no reason of the model before under it.)
  turns([{ ...lead('r2', 'gpt-6-luna', 'fusion', why), model_id: 'gpt-7' }])
  expect(button).toHaveTextContent(/^fusion → gpt-7 · Copilot$/)
  expect(button).toHaveAttribute(
    'title',
    "Copilot · fusion: this conversation's model - the Orchestrator runs on it; agents run on their roles’ models. Its last answer ran on gpt-7.",
  )
  // (A pick of auto's is not fusion's: the chat moved on from it.)
  turns([lead('r2', 'gpt-6-luna', 'fusion', why)])
  rerender(picker('auto'))
  expect(button).toHaveTextContent(/^auto · Copilot$/)
  expect(button.title).not.toContain(why)
  act(() => useApp.setState({ conv: null }))
})

test('a fusion tier with no routing KOLONİ can send offers no choice, as the server does not count it', () => {
  const odd = (fusion: string | null) => ({
    id: 'f',
    name: 'Odd',
    type: 'fusion' as const,
    fusion,
    enabled: true,
    why: null,
  })
  for (const fusion of [null, 'ultra'])
    expect(routingChoices(github({ offers: { models: [], tiers: [odd(fusion)] } }), 'fusion')).toEqual([])
})

test('fusion on a plan with Fusion tiers but no Standard, and no tier picked, says to pick one', async () => {
  const noStandard: NonNullable<Provider['offers']> = {
    models: [],
    tiers: [
      { ...offers.tiers[0], enabled: false, why: NOT_ON_PLAN },
      { ...offers.tiers[1], enabled: true, why: null },
    ],
  }
  const rows: Provider['models'] = [{ name: 'fusion', note: null, tier: null, agents: true }]
  const picker = (over: Partial<Provider>) => (
    <ModelPicker
      providers={[github({ offers: noStandard, models: rows, ...over })]}
      providerId="gh"
      modelId="fusion"
      onSave={async () => {}}
      onRouting={async () => {}}
    />
  )
  const { unmount } = render(picker({}))
  await userEvent.click(screen.getByRole('button', { name: /^Model:/ }))
  expect(
    screen.getByText(/^Pick a tier: your plan has no Fusion Standard\. Saved on its Models row/),
  ).toBeInTheDocument()
  unmount()
  // (Standard on: Default sends it - nothing to say.)
  render(picker({ offers }))
  await userEvent.click(screen.getByRole('button', { name: /^Model:/ }))
  expect(screen.queryByText(/Pick a tier/)).not.toBeInTheDocument()
})

test('the Models page says it beside fusion’s routing too, until a tier is picked', async () => {
  const noStandard: NonNullable<Provider['offers']> = {
    models: [],
    tiers: [
      { ...offers.tiers[0], enabled: false, why: NOT_ON_PLAN },
      { ...offers.tiers[1], enabled: true, why: null },
    ],
  }
  const page = (routing: 'high' | null) => (
    <ModelsPage
      providers={[
        github({
          offers: noStandard,
          models: [{ name: 'fusion', note: null, tier: null, agents: true, routing }],
          // (As GET /providers gives it back after the save: marked changed.)
          updated_at: routing ? '2026-12-10T21:00:00Z' : '2026-11-21T10:00:00Z',
        }),
      ]}
      picked="gh"
      {...handlers}
      onSave={vi.fn(async () => {})}
    />
  )
  const { rerender } = render(page(null))
  const dialog = screen.getByRole('dialog', { name: 'Copilot' })
  expect(within(dialog).getByText('Pick a tier: your plan has no Fusion Standard.')).toBeInTheDocument()
  rerender(page('high'))
  expect(within(dialog).queryByText(/Pick a tier/)).not.toBeInTheDocument()
})

test('fusion on a plan with Fast on and no Standard starts at Fast: no tier to pick', () => {
  const tiers = (fast: boolean): NonNullable<Provider['offers']> => ({
    models: [],
    tiers: [
      { ...offers.tiers[0], enabled: false, why: NOT_ON_PLAN },
      { ...offers.tiers[1], enabled: true, why: null },
      { ...offers.tiers[3], enabled: fast },
    ],
  })
  expect(fusionHint(github({ offers: tiers(true) }), null)).toBeNull()
  expect(fusionHint(github({ offers: tiers(false) }), null)).toBe('Pick a tier: your plan has no Fusion Standard.')
})

test('an account whose Auto balance has no Fusion routing offers it as fusion’s Standard, as the server sends it', () => {
  const plain = { models: [], tiers: [{ ...offers.tiers[0], fusion: null }] }
  expect(routingChoices(github({ offers: plain }), 'fusion')).toEqual([
    { value: 'standard', label: 'Standard', off: null },
  ])
  expect(fusionHint(github({ offers: plain }), null)).toBeNull()
})

test('fusion’s Default hint says what the server sends on each account shape (`copilot_offers.fusion_routing`)', () => {
  type Tier = NonNullable<Provider['offers']>['tiers'][number]
  const tier = (id: string, type: 'auto' | 'fusion', fusion: string | null): Tier => ({
    id,
    name: id,
    type,
    fusion,
    enabled: true,
    why: null,
  })
  const hint = (...tiers: Tier[]) => fusionHint(github({ offers: { models: [], tiers } }), null)
  const plainAuto = 'Default runs as plain auto (Copilot picks the tier): your plan has no Fusion Standard.'
  // Fusion Standard on: fusion at Standard - what the routing's title says Default is.
  expect(hint(tier('balance', 'auto', 'standard'), tier('hydrafusion', 'fusion', 'high'))).toBeNull()
  // Auto's own balance with no Fusion routing: auto at balance, Fusion Standard itself (measured 10 Dec 2026).
  expect(hint(tier('balance', 'auto', null))).toBeNull()
  // Only Fast: auto at Fast - the title's "else Fast".
  expect(hint(tier('fast', 'auto', null))).toBeNull()
  // Only an Auto tier with no Fusion routing: plain auto.
  expect(hint(tier('efficiency', 'auto', null))).toBe(plainAuto)
  // Fusion High and such an Auto tier: plain auto too, not fusion with no tier.
  expect(hint(tier('hydrafusion', 'fusion', 'high'), tier('efficiency', 'auto', null))).toBe(plainAuto)
  // Only Fusion High: fusion with no tier.
  expect(hint(tier('hydrafusion', 'fusion', 'high'))).toBe('Pick a tier: your plan has no Fusion Standard.')
  // A tier picked: no hint.
  expect(fusionHint(github({ offers: { models: [], tiers: [tier('efficiency', 'auto', null)] } }), 'high')).toBeNull()
})
