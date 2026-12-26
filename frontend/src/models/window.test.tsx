import { render, screen, waitFor } from '@testing-library/react'
import { expect, test, vi } from 'vitest'
import type { Availability, ModelFacts, Provider } from '../api/types'
import { factsText } from './levels'
import { ModelReading } from './ModelReading'

// A model's context window: Codex's own figure, models.dev's (for a CLI, said to be its provider's API figure), or
// not known with why.

const provider = (kind: Provider['kind']): Provider => ({
  id: 'cx',
  name: 'Codex',
  kind,
  base_url: null,
  default_model: null,
  executable: null,
  mode: null,
  options: null,
  for_agents: false,
  note: null,
  models: [],
  only_listed: false,
  max_running: null,
  plan: true,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: false,
  position: 0,
  created_at: 't',
  updated_at: 't',
})
const facts = (more: Partial<ModelFacts>): ModelFacts => ({
  efforts: null,
  context_window: null,
  max_output: null,
  price: null,
  tier: null,
  deprecated: null,
  sources: {},
  catalogue_date: '2026-11-04',
  failed: false,
  inputs: [],
  ...more,
})
const noop = () => {}
const draw = (
  onFacts: (id: string, model: string) => Promise<ModelFacts>,
  kind: Provider['kind'] = 'codex_cli',
  listed?: Availability['models'][number],
) => (
  <ModelReading
    provider={provider(kind)}
    model={{ name: 'gpt-6.3-astra', note: null, tier: null, agents: true }}
    avail={listed && ({ installed: true, models: [listed] } as unknown as Availability)}
    known={null}
    used={null}
    tiers={null}
    onChange={async () => true}
    onMove={noop}
    onRemove={noop}
    onProvider={noop}
    onFacts={onFacts}
  />
)
/** What More says of the window. */
const windowSaid = () => screen.getByText('Context window').parentElement!

test('Codex’s own window is shown as Codex’s, before models.dev’s', async () => {
  const said = facts({
    own_window: 272000,
    context_window: 1050000,
    sources: { own_window: 'from Codex itself; Codex uses 95 % of it', context_window: 'models.dev' },
  })
  render(draw(vi.fn().mockResolvedValue(said)))
  await waitFor(() =>
    expect(windowSaid()).toHaveTextContent('Context window272,000 tokensfrom Codex itself; Codex uses 95 % of it'),
  )
})

test('models.dev’s window for a CLI’s model is said to be its provider’s API figure', async () => {
  const said = facts({ context_window: 1050000, sources: { context_window: 'models.dev' } })
  render(draw(vi.fn().mockResolvedValue(said), 'copilot_cli'))
  await waitFor(() =>
    expect(windowSaid()).toHaveTextContent(
      '1,050,000 tokensfrom models.dev, 4 Nov - the provider’s API figure; the CLI may use less',
    ),
  )
})

test('a window neither models.dev nor Codex’s catalogue gave is "–" and says so; it is looked up again once Codex’s list is read', async () => {
  const onFacts = vi.fn().mockResolvedValue(facts({}))
  const { rerender } = render(draw(onFacts))
  await waitFor(() =>
    expect(windowSaid()).toHaveTextContent(
      'Context window–Not known: models.dev does not list it, and Codex’s own catalogue did not say',
    ),
  )
  expect(onFacts).toHaveBeenCalledTimes(1)
  const listed: Availability['models'][number] = {
    name: 'gpt-6.3-astra',
    state: 'usable',
    why: '',
    hidden: false,
    retired: false,
  }
  rerender(draw(onFacts, 'codex_cli', listed))
  await waitFor(() => expect(onFacts).toHaveBeenCalledTimes(2))
  expect(windowSaid()).toHaveTextContent('Context window–')
})

test('the line under a provider’s model says Codex’s window as read, never as the most it reads', () => {
  const said = facts({
    own_window: 272000,
    context_window: 1050000,
    max_output: 128000,
    sources: { own_window: 'from Codex itself; Codex uses 95 % of it', context_window: 'models.dev' },
  })
  expect(factsText(said)).toBe(
    'Context window 272,000 tokens, from Codex itself; Codex uses 95 % of it · writes 128,000 at most.',
  )
  expect(factsText(facts({ context_window: 1050000, sources: { context_window: 'models.dev' } }))).toBe(
    'Reads 1,050,000 tokens at most, from models.dev, 4 Nov.',
  )
})
