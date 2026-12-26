import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Project, Provider, Usage } from '../api/types'
import { UsagePage } from './UsagePage'

const project = { id: 'p', name: 'demo' } as Project
const provider = (over: Partial<Provider>): Provider => ({
  id: 'p1',
  name: 'Paid',
  kind: 'anthropic',
  base_url: 'https://api.anthropic.com',
  default_model: 'claude-haiku-5-5',
  executable: null,
  mode: null,
  options: null,
  for_agents: false,
  note: null,
  models: [{ name: 'claude-sonnet-5-5', note: null, agents: true }],
  only_listed: false,
  max_running: null,
  plan: false,
  step_down_at: null,
  day_limit: null,
  month_limit: null,
  has_key: true,
  position: 0,
  created_at: 't',
  updated_at: 't',
  ...over,
})
const cli = provider({
  id: 'p2',
  name: 'Claude Code',
  kind: 'claude_cli',
  base_url: null,
  default_model: 'sonnet',
  models: [{ name: 'opus', note: null, agents: true }],
  position: 1,
})
const ran = (provider_name: string | null, model_id: string | null) => ({
  provider_id: provider_name === 'Claude Code' ? 'p2' : null,
  provider_name,
  model_id,
  runs: 1,
  agents: 1,
  input_tokens: 100,
  output_tokens: 10,
  cache_read_tokens: null,
  cache_write_tokens: null,
  unknown_agents: 0,
  cost: null,
})
const usage: Usage = {
  // A model no provider names, one of a CLI, one of a provider that is gone, and a run whose model is not known.
  by_model: [
    ran('Paid', 'typed-by-hand'),
    ran('Claude Code', 'claude-fable-5'),
    ran('Deleted', 'left-behind'),
    ran('Paid', null),
    ran('Paid', 'claude-haiku-5-5'),
  ],
  by_conversation: [],
  by_start: [],
  by_day: [],
}

const nothing: Usage = { by_model: [], by_conversation: [], by_start: [], by_day: [] }
const show = (props: Partial<Parameters<typeof UsagePage>[0]> = {}) =>
  render(
    <UsagePage
      project={project}
      projects={[project]}
      onLoad={vi.fn().mockResolvedValue(usage)}
      onOpen={vi.fn()}
      providers={[provider({}), cli]}
      onPrice={vi.fn().mockResolvedValue(undefined)}
      onRemovePrice={vi.fn().mockResolvedValue(undefined)}
      {...props}
    />,
  )
const reading = () => within(screen.getByRole('region', { name: 'Reading' }))
const press = (name: string | RegExp) => userEvent.click(reading().getByRole('button', { name }))
/** The prices, from the summary: a model's name opens its own. */
async function openPrice(model: string) {
  if (reading().queryByRole('button', { name: 'All prices' })) await press('All prices')
  else await userEvent.click(await screen.findByRole('button', { name: 'Set prices' }))
  await press(new RegExp(`^${model} `))
}
const field = (name: string) => reading().getByLabelText(name)

test('every model is listed once, priced ones first: those with a price, those that ran and those an API provider names - not a CLI’s', async () => {
  const onPrice = vi.fn().mockResolvedValue(undefined)
  const onRemovePrice = vi.fn().mockResolvedValue(undefined)
  const onLoad = vi.fn().mockResolvedValue(usage)
  const prices = [
    { model_id: 'claude-sonnet-5-5', input: 3, output: 15, currency: 'USD' },
    { model_id: 'named-nowhere', input: 1, output: 2, currency: 'TL' },
  ]
  show({ onLoad, prices, onPrice, onRemovePrice })
  await userEvent.click(await screen.findByRole('button', { name: 'Set prices' }))
  expect(
    reading()
      .getAllByRole('listitem')
      .map(item => item.textContent),
  ).toEqual([
    'claude-sonnet-5-5 3 / 15 USD, yours',
    'named-nowhere 1 / 2 TL, yours',
    'claude-haiku-5-5 no price',
    'left-behind no price',
    'typed-by-hand no price',
  ])
  expect(reading().getByText(/A CLI on a plan has no price for a token and is not listed\./)).toBeInTheDocument()

  // A model without a price has nothing to remove; what is saved is shown, and can be taken away.
  await press(/^claude-haiku-5-5/)
  expect(reading().queryByRole('button', { name: 'Remove' })).not.toBeInTheDocument()
  await openPrice('claude-sonnet-5-5')
  expect(field('Sent')).toHaveValue('3')
  expect(field('Written')).toHaveValue('15')
  expect(field('Currency')).toHaveValue('USD')
  // (Each reading is two: the strip's 30 days, and the period's.)
  expect(onLoad).toHaveBeenCalledTimes(2)
  await press('Remove')
  expect(onRemovePrice).toHaveBeenCalledWith('claude-sonnet-5-5')
  // The usage is read again, for the same project and period: its cost is of the prices as they are now.
  await waitFor(() => expect(onLoad).toHaveBeenCalledTimes(4))

  // A price is two numbers that are not negative and a currency: until then it cannot be saved.
  await openPrice('typed-by-hand')
  const save = reading().getByRole('button', { name: 'Save price' })
  expect(save).toBeDisabled()
  await userEvent.type(field('Sent'), '0.8')
  await userEvent.type(field('Written'), '-4')
  await userEvent.type(field('Currency'), ' TL ')
  expect(save).toBeDisabled()
  await userEvent.clear(field('Written'))
  await userEvent.type(field('Written'), '4')
  await userEvent.click(save)
  expect(onPrice).toHaveBeenCalledWith({ model_id: 'typed-by-hand', input: 0.8, output: 4, currency: 'TL' })
  await waitFor(() => expect(onLoad).toHaveBeenCalledTimes(6))
  expect(onLoad).toHaveBeenLastCalledWith('p', expect.any(String))
})

test('a model’s price is in its own reading: of what ran, a CLI’s model and one whose name is not known have none', async () => {
  show()
  await userEvent.click(await screen.findByRole('tab', { name: 'Models' }))
  const row = (name: RegExp) => userEvent.click(screen.getByRole('button', { name }))
  await row(/^typed-by-hand Paid/)
  expect(reading().getByRole('form', { name: 'Its price' })).toBeInTheDocument()
  await row(/^claude-fable-5 Claude Code/)
  expect(reading().getByText('A plan has no price for a token.')).toBeInTheDocument()
  expect(reading().queryByRole('form')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: /^model unknown Paid/ }))
  expect(reading().queryByRole('form')).toBeNull()
})

test('opened from the prices, a model says what it used: on each provider it ran on', async () => {
  const twice = { ...usage, by_model: [...usage.by_model, ran('Other', 'typed-by-hand')] }
  show({ onLoad: vi.fn().mockResolvedValue(twice) })
  await screen.findByRole('button', { name: 'Set prices' })
  await openPrice('claude-haiku-5-5')
  const sent = () =>
    reading()
      .getAllByRole('term')
      .filter(term => term.textContent === 'Tokens sent')
  expect(sent()).toHaveLength(1)
  expect(reading().queryByText('It did not run in this period.')).toBeNull()
  await openPrice('typed-by-hand')
  expect(sent()).toHaveLength(2)
  expect(reading().getByRole('heading', { name: 'Other' })).toBeInTheDocument()
})

test('the models can be priced though no agent ran, and a refused price says why and reads nothing again', async () => {
  const onPrice = vi.fn().mockRejectedValue({ detail: 'origin not allowed' })
  const onLoad = vi.fn().mockResolvedValue(nothing)
  show({ onLoad, onPrice })
  expect(await screen.findByText('No agent reported usage today.')).toBeInTheDocument()
  await openPrice('claude-haiku-5-5')
  expect(reading().getByText('It did not run in this period.')).toBeInTheDocument()
  await userEvent.type(field('Sent'), '1')
  await userEvent.type(field('Written'), '5')
  await userEvent.type(field('Currency'), 'USD')
  await press('Save price')
  expect(await reading().findByRole('alert')).toHaveTextContent('origin not allowed')
  // (the strip's reading and the period's, once)
  expect(onLoad).toHaveBeenCalledTimes(2)
})

test('with the usage not read a model can still be priced, and nothing is said of what it ran', async () => {
  show({ onLoad: vi.fn().mockRejectedValue({ detail: 'down' }) })
  expect(await screen.findByText('The usage could not be read.')).toBeInTheDocument()
  await openPrice('claude-haiku-5-5')
  expect(reading().getByRole('form', { name: 'Its price' })).toBeInTheDocument()
  expect(reading().getByText('What ran in this period could not be read.')).toBeInTheDocument()
  expect(reading().queryByText('It did not run in this period.')).toBeNull()
})

test('a plan lists no model that gave no answer; the Models tab keeps it', async () => {
  const refused = { ...ran('Claude Code', 'not-on-account'), answered: false }
  show({ onLoad: vi.fn().mockResolvedValue({ ...usage, by_model: [usage.by_model[1], refused] }) })
  await userEvent.click(await screen.findByRole('tab', { name: 'Models' }))
  expect(screen.getByRole('button', { name: /^not-on-account/ })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: /^claude-fable-5 Claude Code/ }))
  await press('See what is left of Claude Code')
  expect(reading().getByRole('button', { name: /^claude-fable-5/ })).toBeInTheDocument()
  expect(reading().queryByRole('button', { name: /^not-on-account/ })).toBeNull()
})

test('a plan says whose use it lists, and one agent is one', async () => {
  show()
  await userEvent.click(await screen.findByRole('tab', { name: 'Models' }))
  await userEvent.click(screen.getByRole('button', { name: /^claude-fable-5 Claude Code/ }))
  expect(reading().getByText('1 agent or request')).toBeInTheDocument()
  await press('See what is left of Claude Code')
  expect(reading().getByRole('heading', { name: 'What used it in this project, today' })).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'All projects' }))
  expect(await reading().findByRole('heading', { name: 'What used it in KOLONİ, today' })).toBeInTheDocument()
})

test('without the price handlers the page has no way to prices, and with nothing to list it says so', async () => {
  const onLoad = vi.fn().mockResolvedValue(nothing)
  const { unmount } = show({ onLoad, providers: [cli], onPrice: undefined, onRemovePrice: undefined })
  await screen.findByText('No agent reported usage today.')
  expect(screen.queryByRole('button', { name: 'Set prices' })).not.toBeInTheDocument()
  unmount()
  show({ onLoad, providers: [cli] })
  await userEvent.click(await screen.findByRole('button', { name: 'Set prices' }))
  expect(reading().getByText(/^No model has a price/)).toBeInTheDocument()
})

test('a price has two more boxes, for what is read from a cache and written to it: each may be left empty, and an empty one is not sent', async () => {
  const onPrice = vi.fn().mockResolvedValue(undefined)
  show({
    onPrice,
    prices: [
      { model_id: 'claude-sonnet-5-5', input: 3, output: 15, currency: 'USD', cache_read: 0.3, cache_write: 3.75 },
    ],
  })
  // a saved price shows its cache prices; the boxes say what they are for
  await openPrice('claude-sonnet-5-5')
  expect(field('Read from the cache')).toHaveValue('0.3')
  expect(field('Written to the cache')).toHaveValue('3.75')

  // both left empty: not sent at all
  await openPrice('typed-by-hand')
  await userEvent.type(field('Sent'), '4')
  await userEvent.type(field('Written'), '20')
  await userEvent.type(field('Currency'), 'USD')
  await press('Save price')
  expect(onPrice).toHaveBeenLastCalledWith({ model_id: 'typed-by-hand', input: 4, output: 20, currency: 'USD' })
  expect(Object.keys(onPrice.mock.lastCall?.[0])).not.toContain('cache_read')

  // one that holds no price cannot be saved; one that does is sent, the other still left out
  await userEvent.type(field('Read from the cache'), 'cheap')
  expect(reading().getByRole('button', { name: 'Save price' })).toBeDisabled()
  await userEvent.clear(field('Read from the cache'))
  await userEvent.type(field('Read from the cache'), '0.2')
  await press('Save price')
  expect(onPrice).toHaveBeenLastCalledWith({
    model_id: 'typed-by-hand',
    input: 4,
    output: 20,
    currency: 'USD',
    cache_read: 0.2,
  })
  expect(Object.keys(onPrice.mock.lastCall?.[0])).not.toContain('cache_write')
})

const listed = (model_id: string, input: number, output: number, over = {}) => ({
  model_id,
  provider_name: 'Paid',
  input,
  output,
  cache_read: null,
  cache_write: null,
  currency: 'USD',
  read_on: null,
  ...over,
})
const saved = [{ model_id: 'claude-sonnet-5-5', input: 3, output: 15, currency: 'USD' }]

test('models.dev’s price read on no known day says no day, and its cache prices are where the boxes start', async () => {
  show({
    prices: saved,
    cataloguePrices: [listed('claude-haiku-5-5', 0.1, 0.5, { cache_write: 0.125 }), listed('claude-sonnet-5-5', 2, 10)],
  })
  await openPrice('claude-haiku-5-5')
  expect(reading().getByText('models.dev’s price, used until you save your own.')).toBeInTheDocument()
  expect(field('Read from the cache')).toHaveValue('')
  expect(field('Written to the cache')).toHaveValue('0.125')
  expect(reading().getByRole('button', { name: 'Save price' })).toBeEnabled()
  await openPrice('claude-sonnet-5-5')
  expect(reading().getByText('Your price is used. models.dev’s: 2 / 10 USD.')).toBeInTheDocument()
})

test('a model models.dev has a price for is listed at it, can be given the user’s own, and put back', async () => {
  const onPrice = vi.fn().mockResolvedValue(undefined)
  const onRemovePrice = vi.fn().mockResolvedValue(undefined)
  const read_on = '2026-10-21'
  show({
    onPrice,
    onRemovePrice,
    prices: saved,
    cataloguePrices: [
      listed('claude-haiku-5-5', 0.1, 0.5, { cache_read: 0.01, read_on }),
      listed('claude-sonnet-5-5', 2, 10, { read_on }),
    ],
  })
  // the catalogue's, to start from: in use until the user saves their own
  await userEvent.click(await screen.findByRole('button', { name: 'Set prices' }))
  await press('claude-haiku-5-5 0.1 / 0.5 USD, models.dev’s')
  expect(field('Sent')).toHaveValue('0.1')
  expect(field('Currency')).toHaveValue('USD')
  expect(reading().getByText('models.dev’s price (21 Oct), used until you save your own.')).toBeInTheDocument()
  await userEvent.clear(field('Sent'))
  await userEvent.type(field('Sent'), '0.2')
  await press('Save price')
  expect(onPrice).toHaveBeenCalledWith({
    model_id: 'claude-haiku-5-5',
    input: 0.2,
    output: 0.5,
    currency: 'USD',
    cache_read: 0.01,
  })
  // the user's own wins, and the catalogue's is one click away
  await openPrice('claude-sonnet-5-5')
  expect(reading().getByText('Your price is used. models.dev’s (21 Oct): 2 / 10 USD.')).toBeInTheDocument()
  await press('Use models.dev’s')
  expect(onRemovePrice).toHaveBeenCalledWith('claude-sonnet-5-5')
})
