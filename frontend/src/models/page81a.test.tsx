import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { expect, test, vi } from 'vitest'
import type { CatalogueUpdate, Limits, ModelFacts, Provider, Tiers, Usage } from '../api/types'
import { NO_LIMITS } from '../usage/limitsText'
import { readingOf } from './cards'
import { ModelsPage } from './ModelsPage'
import { ProviderFrame } from './ProviderFrame'

// The Models page: a frame for each provider with its jar and its models' cells, the spare order under them, and what is
// opened read beside.

const provider = (over: Partial<Provider>): Provider => ({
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
  ...over,
})
const claude = provider({ id: 'cc', name: 'Claude Code', kind: 'claude_cli', base_url: null })
const codex = provider({ id: 'cx', name: 'Codex', kind: 'codex_cli', base_url: null })
const deepseek = provider({ id: 'ds', name: 'DeepSeek', base_url: 'https://api.deepseek.com', has_key: true })
const handlers = () => ({
  onCreate: vi.fn().mockResolvedValue(undefined),
  onSave: vi.fn().mockResolvedValue(undefined),
  onModel: vi.fn().mockResolvedValue(undefined),
  onDelete: vi.fn().mockResolvedValue(undefined),
  onTest: vi.fn().mockResolvedValue({ ok: true, model_id: 'qwen', tools_supported: true, error: null }),
})
const window_ = (minutes: number, used: number | null, stale = false): Limits['windows'][number] => ({
  name: null,
  minutes,
  used_percent: used,
  resets_at: null,
  stale,
})
const limits = (windows: Limits['windows'], read_at: string | null = null): Limits => ({
  unknown: null,
  read_at,
  source: null,
  plan: null,
  windows,
  credits: null,
})
const row = (provider_name: string, model_id: string, amount: number | null): Usage['by_model'][number] => ({
  provider_name,
  provider_id: ({ Local: 'p1', DeepSeek: 'ds' } as Record<string, string>)[provider_name] ?? null,
  model_id,
  runs: 2,
  agents: 2,
  input_tokens: 1000,
  output_tokens: 500,
  cache_read_tokens: null,
  cache_write_tokens: null,
  unknown_agents: 0,
  cost: amount === null ? null : { amount, currency: 'USD' },
})

test('a gauge says only what is known: what is left of a plan’s narrowest window, an API key’s spend today, a server’s state', () => {
  // The window with the least left, whatever its length (81c): Claude Code's week, Codex's week here too.
  expect(readingOf(claude, { limits: limits([window_(300, 9), window_(10080, 42)]) })).toEqual({
    share: 0.58,
    value: '58%',
    label: 'left this week',
    more: '5 hours 91% left',
  })
  expect(readingOf(codex, { limits: limits([window_(10080, 70), window_(300, 18)]) })).toMatchObject({
    value: '30%',
    label: 'left this week',
  })
  // A stale one or one not said is never shown as a number.
  expect(readingOf(codex, { limits: limits([window_(300, 18, true), window_(10080, 70)]) })).toMatchObject({
    value: '30%',
    more: '5 hours –',
  })
  expect(readingOf(claude, { limits: limits([window_(10080, null)]) })).toEqual({
    share: null,
    value: '–',
    label: 'plan use not known',
  })
  expect(readingOf(claude, { limits: null })).toEqual({ share: null, value: '–', label: 'plan use not known' })
  expect(readingOf(claude, {}).value).toBe('…')
  // Why it is not known, in short (slice 81a-2).
  const unknown = (why: string): Limits => ({ ...limits([]), unknown: why })
  expect(readingOf(claude, { limits: unknown(NO_LIMITS) }).label).toBe('Claude Code gives no plan limits here')
  expect(readingOf(codex, { limits: unknown('not read yet') }).label).toBe('Not read yet')
  // A reading that failed just now: the last one kept, and why under it; with none kept, why alone.
  expect(readingOf(codex, { limits: { ...limits([window_(300, 18)]), failed: 'Codex did not answer' } })).toMatchObject(
    {
      label: 'left of 5 hours',
      failed: 'not read now: Codex did not answer',
    },
  )
  expect(readingOf(codex, { limits: { ...unknown('not read yet'), failed: 'refused' } }).label).toBe(
    'Could not be read: refused',
  )
  expect(readingOf(codex, { limits: unknown('Codex did not answer within 15 seconds') }).label).toBe(
    'Codex did not answer within 15 seconds',
  )
  // An API key: what it spent today, by the record; nothing on record is none, a cost not known is a dash.
  const today = [
    row('DeepSeek', 'deepseek-chat', 1.25),
    row('DeepSeek', 'deepseek-reasoner', 0.6),
    row('Other', 'x', 9),
  ]
  // (No arc without a daily limit: its amount stands in the gauge's place; with one, the gauge fills to it.)
  expect(readingOf(deepseek, { today })).toEqual({ share: null, value: '$1.85', label: 'today', plain: true })
  expect(readingOf({ ...deepseek, day_limit: 5 }, { today })).toEqual({
    share: 0.37,
    value: '$1.85 / $5',
    label: 'today',
  })
  expect(readingOf(deepseek, { today: [] }).value).toBe('$0')
  expect(readingOf(deepseek, { today: [row('DeepSeek', 'deepseek-chat', null)] }).value).toBe('–')
  expect(readingOf(deepseek, { today: [...today, row('DeepSeek', 'other', null)] }).value).toBe('≥ $1.85')
  // Matched by the provider, not its name: another provider of the same name is not its.
  expect(readingOf(deepseek, { today: [{ ...row('DeepSeek', 'deepseek-chat', 3), provider_id: 'gone' }] }).value).toBe(
    '$0',
  )
  // A key that is a plan counts no money.
  expect(readingOf({ ...deepseek, plan: true }, { today })).toEqual({
    share: null,
    value: 'plan',
    label: 'no money counted',
    plain: true,
  })
  // Its quota last seen used up (its 429): when, here - the time today, else the date too; what is left is never said.
  const usedUp = (read_at: string) => ({ today, limits: { ...limits([]), read_at, used_up: true } })
  const now = new Date().toISOString()
  const clock = new Date(now).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  expect(readingOf({ ...deepseek, plan: true }, usedUp(now))).toEqual({
    share: null,
    value: 'plan',
    label: `quota used up, seen ${clock}`,
    plain: true,
  })
  const before = new Date('2026-09-24T11:02:00Z').toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
  expect(readingOf({ ...deepseek, plan: true }, usedUp('2026-09-24T11:02:00Z')).label).toBe(
    `quota used up, seen ${before}`,
  )
  expect(readingOf({ ...deepseek, plan: true }, { today, limits: limits([]) }).label).toBe('no money counted')
  expect(readingOf(deepseek, { today: null }).value).toBe('–')
  // A server on this machine: running, or not and why.
  const answered = { installed: null, models: [{ name: 'qwen', state: 'usable', why: null }] } as never
  expect(readingOf(provider({}), { avail: answered })).toEqual({ share: 1, value: 'on', label: 'running' })
  const silent = { installed: null, models: [{ name: 'qwen', state: 'unknown', why: 'unreachable' }] } as never
  expect(readingOf(provider({}), { avail: silent })).toEqual({ share: 0, value: 'off', label: 'not answering' })
})

test('a frame says it is open, how it is paid and the default; what stands in the way in sight, a plan’s other windows behind ⓘ', () => {
  const reading = { share: 0.5, value: '50%', label: 'left this week', more: 'This week 80% left' }
  const frame = (over: Partial<Parameters<typeof ProviderFrame>[0]>) => (
    <ProviderFrame
      provider={codex}
      isDefault={false}
      jar={{ left: 50, big: '50%', word: 'left', under: 'left this week', credits: '+ 1,200 credits' }}
      reading={reading}
      open={false}
      signedOut={false}
      busy={false}
      onCheck={vi.fn()}
      onOpen={vi.fn()}
      onSwitch={vi.fn()}
      {...over}
    >
      {null}
    </ProviderFrame>
  )
  const { container, rerender } = render(frame({ open: true, isDefault: true }))
  const name = () => screen.getByRole('button', { name: 'Codex' })
  expect(name()).toHaveAttribute('aria-current', 'true')
  expect(container.querySelector('.mp-bar')).toHaveTextContent('Subscription, default')
  expect(
    screen.getByRole('button', { name: 'Limits of Codex: 50% left this week, + 1,200 credits' }),
  ).toBeInTheDocument()
  const check = screen.getByRole('button', { name: 'Check Codex' })
  expect(check).toHaveTextContent('Check')
  expect(check).toHaveAttribute('title', 'Looks again whether it can be used now; no model is run')
  expect(screen.getByText('This week 80% left')).toHaveClass('hint-para')
  rerender(frame({ busy: true }))
  expect(name()).not.toHaveAttribute('aria-current')
  expect(container.querySelector('.mp-bar')).not.toHaveTextContent('default')
  expect(screen.getByRole('button', { name: 'Check Codex' })).toHaveTextContent('Checking…')
  // Not signed in: that is what there is to do.
  const onOpen = vi.fn()
  rerender(frame({ signedOut: true, onOpen }))
  fireEvent.click(screen.getByRole('button', { name: 'Sign in to Codex' }))
  expect(onOpen).toHaveBeenLastCalledWith('setup')
  // An API key's `more` is a limit it cannot keep: in sight.
  rerender(
    frame({
      provider: deepseek,
      reading: { share: null, value: '$1', label: 'today', plain: true, more: 'cannot be kept' },
    }),
  )
  expect(screen.getByText('cannot be kept')).toHaveClass('mp-note')
})

test('a provider beside says how it is paid, the default and its state; the catalogue says what it holds while it updates', async () => {
  let kept: (told: CatalogueUpdate) => void = () => {}
  const onUpdateCatalogue = vi.fn(
    () =>
      new Promise<CatalogueUpdate>(resolve => {
        kept = resolve
      }),
  )
  const onCatalogue = vi
    .fn()
    .mockResolvedValue({ providers: 6, models: 300, updated_at: null, local: null, keep_fresh: false })
  render(
    <ModelsPage
      providers={[provider({}), { ...deepseek, enabled: false }]}
      {...handlers()}
      onUpdateCatalogue={onUpdateCatalogue}
      onCatalogue={onCatalogue}
    />,
  )
  expect(await screen.findByText('Sizes and prices: models.dev · 6 services')).toHaveAttribute('role', 'status')
  await userEvent.click(screen.getByRole('button', { name: 'Update catalogue' }))
  expect(screen.getByRole('button', { name: 'Updating…' })).toBeDisabled()
  kept({ providers: 7, models: 310, updated_at: null, local: null, keep_fresh: false })
  expect(await screen.findByText('Sizes and prices: models.dev · 7 services')).toBeInTheDocument()
  const beside = () => screen.getByRole('complementary')
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  expect(beside()).toHaveTextContent(/^Localthis machine, default · looking…/)
  await userEvent.click(screen.getByRole('button', { name: 'Settings of DeepSeek' }))
  expect(beside()).toHaveTextContent(/^DeepSeekAPI key · switched off/)
  await userEvent.click(screen.getByRole('button', { name: /Add a provider/ }))
  expect(beside()).toHaveTextContent(/^Add a providerWhat do you have\?/)
})

test('a gauge still read says so, a spend not read says why, and a plan’s credits unlimited are said behind ⓘ', () => {
  expect(readingOf(provider({}), {})).toEqual({ share: null, value: '…', label: 'looking…' })
  expect(readingOf(deepseek, {})).toEqual({ share: null, value: '…', label: 'looking…', plain: true })
  expect(readingOf(deepseek, { today: null })).toEqual({
    share: null,
    value: '–',
    label: 'spent today: not known',
    plain: true,
  })
  const unlimited = { ...limits([window_(300, 18)]), credits: { unlimited: true, balance: null, has_credits: true } }
  expect(readingOf(codex, { limits: unlimited })).toEqual({
    share: 0.82,
    value: '82%',
    label: 'left of 5 hours',
    more: 'credits unlimited',
  })
})

test('each frame says how it is paid and what is left; Add a provider asks what you have', async () => {
  const listed = provider({
    models: [
      { name: 'big', note: null, tier: 'strongest', agents: true },
      { name: 'small', note: null, tier: 'fast', agents: true },
    ],
  })
  const onLimits = vi.fn().mockResolvedValue(limits([window_(10080, 42)], new Date().toISOString()))
  render(
    <ModelsPage
      providers={[listed, claude, deepseek]}
      {...handlers()}
      onLimits={onLimits}
      onUsage={vi.fn().mockResolvedValue({ by_model: [], by_conversation: [], by_start: [], by_day: [] })}
    />,
  )
  expect(screen.getByRole('region', { name: 'Local' })).toHaveTextContent('This computer, 2 models, default')
  expect(screen.getByRole('button', { name: 'Limits of Local: free runs on this computer' })).toBeInTheDocument()
  expect(await screen.findByRole('button', { name: 'Limits of Claude Code: 58% left this week' })).toBeInTheDocument()
  expect(
    await screen.findByRole('button', { name: 'Limits of DeepSeek: $0 spent today, paid per token' }),
  ).toBeInTheDocument()
  // Plans first, then this computer, then the keys.
  expect(Array.from(document.querySelectorAll('.mp-frame'), one => one.getAttribute('aria-label'))).toEqual([
    'Claude Code',
    'Local',
    'DeepSeek',
  ])
  // Never asked afresh: that would start Codex.
  expect(onLimits.mock.calls).toEqual([['cc', false]])
  await userEvent.click(screen.getByRole('button', { name: /Add a provider/ }))
  await userEvent.click(screen.getByRole('button', { name: /^Codex/ }))
  const beside = screen.getByRole('complementary', { name: 'Add a provider' })
  expect(within(beside).getByLabelText('Kind')).toHaveValue('codex_cli')
  expect(within(beside).getByLabelText('Kind')).toBeEnabled()
  expect(within(beside).getByLabelText('Name')).toHaveValue('Codex')
  expect(within(beside).queryByRole('tab')).not.toBeInTheDocument()
})

test('Codex’s card reads its plan afresh on its own button, as the Usage page’s Check now does; only it and Claude Code’s do (87)', async () => {
  const { ApiError } = await import('../api/client')
  let fails = false
  const onLimits = vi.fn(async (_id: string, afresh: boolean) => {
    if (fails) throw new ApiError(500, 'Codex is gone')
    return afresh ? limits([window_(300, 18)], new Date().toISOString()) : { ...limits([]), unknown: 'not read yet' }
  })
  render(<ModelsPage providers={[codex, claude, deepseek]} {...handlers()} onLimits={onLimits} />)
  const jar = () => screen.getByRole('button', { name: /^Limits of Codex/ })
  await waitFor(() => expect(jar()).toHaveAccessibleName('Limits of Codex: ? Not read yet'))
  const read = screen.getByRole('button', { name: 'Read Codex’s plan now' })
  expect(screen.getAllByRole('button', { name: /plan now$/ }).map(button => button.getAttribute('aria-label'))).toEqual(
    ['Read Codex’s plan now', 'Read Claude Code’s plan now'],
  )
  await userEvent.click(read)
  await waitFor(() => expect(jar()).toHaveAccessibleName(/82% left of 5 hours/))
  expect(onLimits.mock.calls.filter(([, afresh]) => afresh)).toEqual([['cx', true, true]])
  // Reading it is not opening it.
  expect(screen.getByRole('complementary')).toHaveAccessibleName('Add a provider')
  // A read that fails keeps the last one, and says why.
  fails = true
  await userEvent.click(read)
  expect(await screen.findByText('not read now: Codex is gone')).toBeInTheDocument()
  expect(jar()).toHaveAccessibleName(/82% left of 5 hours/)
})

test('each card is busy on its own: one Read now ending leaves another’s going, and that one is not started twice', async () => {
  const pending: Record<string, (told: Limits) => void> = {}
  const onLimits = vi.fn((id: string, afresh: boolean) =>
    afresh
      ? new Promise<Limits>(done => (pending[id] = done))
      : Promise.resolve({ ...limits([]), unknown: 'not read yet' }),
  )
  render(<ModelsPage providers={[codex, claude]} {...handlers()} onLimits={onLimits} />)
  const codexRead = await screen.findByRole('button', { name: 'Read Codex’s plan now' })
  const claudeRead = screen.getByRole('button', { name: 'Read Claude Code’s plan now' })
  await userEvent.click(codexRead)
  await userEvent.click(claudeRead)
  expect(codexRead).toBeDisabled()
  expect(claudeRead).toBeDisabled()
  pending.cc(limits([window_(300, 18)]))
  await waitFor(() => expect(claudeRead).toBeEnabled())
  expect(codexRead).toBeDisabled()
  // A second click while it reads starts nothing.
  fireEvent.click(codexRead)
  expect(onLimits.mock.calls.filter(([, afresh]) => afresh)).toEqual([
    ['cx', true, true],
    ['cc', true, true],
  ])
  pending.cx(limits([window_(300, 18)]))
  await waitFor(() => expect(codexRead).toBeEnabled())
})

const tiers = (): Tiers => ({
  strongest: [
    { provider_id: 'p1', provider_name: 'Local', model: 'big', agents: true },
    { provider_id: 'cc', provider_name: 'Claude Code', model: 'opus', agents: true },
    { provider_id: 'ds', provider_name: 'DeepSeek', model: 'deep', agents: true },
  ],
  balanced: [],
  fast: [{ provider_id: 'cc', provider_name: 'Claude Code', model: 'haiku', agents: true }],
})
const names = (tier: string) =>
  within(screen.getByRole('region', { name: tier }))
    .getAllByRole('listitem')
    .map(item => item.textContent)
const chip = (name: string) => screen.getByRole('button', { name: new RegExp(`^\\d+\\. ${name} `) })
/** The spare order, unfolded. */
const unfold = async () => userEvent.click(await screen.findByText('If a model cannot run: who is next'))
const orderPage = (over: Partial<Parameters<typeof ModelsPage>[0]> = {}) => (
  <ModelsPage
    providers={[provider({}), claude, deepseek]}
    {...handlers()}
    onTiers={vi.fn().mockResolvedValue(tiers())}
    onSaveTiers={vi.fn(async (order: Tiers) => order)}
    {...over}
  />
)

test('a list’s models are moved with Alt and an arrow and by dragging, and each order is saved at once', async () => {
  const onSaveTiers = vi.fn(async (order: Tiers) => order)
  render(orderPage({ onSaveTiers }))
  await unfold()
  expect(names('Strongest')).toEqual(['1. big Local', '2. opus Claude Code', '3. deep DeepSeek'])
  chip('big').focus()
  await userEvent.keyboard('{Alt>}{ArrowLeft}{/Alt}') // it is the first: nothing to move
  expect(onSaveTiers).not.toHaveBeenCalled()
  await userEvent.keyboard('{Alt>}{ArrowRight}{/Alt}')
  expect(names('Strongest')).toEqual(['1. opus Claude Code', '2. big Local', '3. deep DeepSeek'])
  expect(onSaveTiers).toHaveBeenLastCalledWith({
    ...tiers(),
    strongest: [tiers().strongest[1], tiers().strongest[0], tiers().strongest[2]],
  })
  // The keyboard stays on the model that moved; with no Alt the arrows walk the list.
  await waitFor(() => expect(chip('big')).toHaveFocus())
  await userEvent.keyboard('{ArrowLeft}')
  expect(chip('opus')).toHaveFocus()
  // opus dragged to the end (jsdom gives no place: past every model)
  fireEvent.dragStart(chip('opus'))
  fireEvent.dragOver(screen.getByRole('region', { name: 'Strongest' }))
  fireEvent.drop(screen.getByRole('region', { name: 'Strongest' }))
  await waitFor(() => expect(names('Strongest')).toEqual(['1. big Local', '2. deep DeepSeek', '3. opus Claude Code']))
  expect(onSaveTiers).toHaveBeenCalledTimes(2)
})

test('a model moved into another list takes its tier first, then its place there', async () => {
  const asked: string[] = []
  const onModel = vi.fn(async () => void asked.push('tier'))
  const onSaveTiers = vi.fn(async (order: Tiers) => {
    asked.push('order')
    return order
  })
  const cli = { ...claude, models: [{ name: 'haiku', note: null, tier: 'fast' as const, agents: true }] }
  render(orderPage({ providers: [provider({}), cli, deepseek], onModel, onSaveTiers }))
  await unfold()
  fireEvent.dragStart(chip('haiku'))
  fireEvent.drop(screen.getByRole('region', { name: 'Balanced' }))
  await waitFor(() => expect(asked).toEqual(['tier', 'order']))
  expect(onModel).toHaveBeenCalledWith('cc', { name: 'haiku', tier: 'balanced' })
  expect(onSaveTiers.mock.lastCall![0]).toMatchObject({ balanced: tiers().fast, fast: [] })
  // With the keyboard too: up is the stronger list.
  chip('haiku').focus()
  await userEvent.keyboard('{Alt>}{ArrowUp}{/Alt}')
  await waitFor(() => expect(names('Strongest').at(-1)).toMatch(/^4\. haiku Claude Code/))
  await waitFor(() => expect(chip('haiku')).toHaveFocus())
})

test('an order that is refused goes back as it was and says why', async () => {
  const { ApiError } = await import('../api/client')
  const onSaveTiers = vi
    .fn()
    .mockRejectedValue(
      new ApiError(422, 'the strongest list has to be exactly the models whose tier is strongest, each once'),
    )
  const onTiers = vi.fn().mockResolvedValue(tiers())
  render(orderPage({ onTiers, onSaveTiers }))
  await unfold()
  chip('opus').focus()
  await userEvent.keyboard('{Alt>}{ArrowLeft}{/Alt}')
  expect(await screen.findByRole('alert')).toHaveTextContent(/exactly the models whose tier is strongest/)
  expect(names('Strongest')[0]).toBe('1. big Local')
  // and the tiers are read again, as they are now
  await waitFor(() => expect(onTiers).toHaveBeenCalledTimes(2))
})

test('an order that cannot be read says so in a line', async () => {
  const { ApiError } = await import('../api/client')
  render(orderPage({ onTiers: vi.fn().mockRejectedValue(new ApiError(500, 'the server broke')) }))
  expect(await screen.findByRole('alert')).toHaveTextContent('The tiers could not be read: the server broke')
})

test('a model moves a step at a time beside too: Earlier and Later in its tier', async () => {
  const onSaveTiers = vi.fn(async (order: Tiers) => order)
  const cli = { ...claude, models: [{ name: 'opus', note: null, tier: 'strongest' as const, agents: true }] }
  render(orderPage({ providers: [provider({}), cli, deepseek], picked: 'model:cc:opus', onSaveTiers }))
  await userEvent.click(screen.getByText(/^More: sizes/))
  expect(await screen.findByText('Place 2 of 3')).toBeInTheDocument()
  const later = screen.getByRole('button', { name: 'Later' })
  await userEvent.click(later)
  expect(await screen.findByText('Place 3 of 3')).toBeInTheDocument()
  // At the end it does nothing more, and the keyboard is still on it.
  expect(later).toHaveAttribute('aria-disabled', 'true')
  expect(later).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(onSaveTiers).toHaveBeenCalledTimes(1)
  expect(onSaveTiers.mock.lastCall![0].strongest.map(one => one.model)).toEqual(['big', 'deep', 'opus'])
})

test('a model whose provider does not run now is said so in its list; a list of none that can run says who picks', async () => {
  const onAvailability = vi.fn(async (id: string) =>
    id === 'p1'
      ? { installed: null, models: [{ name: 'big', state: 'unusable', why: 'unreachable' }] }
      : { installed: true, signed_in: id !== 'cc', models: [] },
  ) as never
  render(orderPage({ onAvailability }))
  await unfold()
  await waitFor(() => expect(chip('big')).toHaveTextContent('Local · not answering'))
  expect(chip('big')).toHaveClass('mp-chip-off')
  expect(chip('deep')).not.toHaveClass('mp-chip-off')
  expect(screen.getByRole('region', { name: 'Fast' })).toHaveTextContent(
    'None of these can run now. The Orchestrator is told, and picks another.',
  )
})

test('with no model listed, a CLI that is installed is said to be usable; with none signed in there is no model yet', async () => {
  // (null: as the page opens, no CLI is asked for its sign-in)
  const signedIn = (...ids: string[]) =>
    vi.fn(async (id: string) => ({ installed: true, signed_in: ids.includes(id) ? null : false, models: [] })) as never
  const page = (onAvailability: never) => (
    <ModelsPage providers={[codex, claude]} {...handlers()} onAvailability={onAvailability} />
  )
  const { unmount } = render(page(signedIn('cx', 'cc')))
  expect(await screen.findByRole('heading', { name: 'No model listed yet' })).toBeInTheDocument()
  expect(screen.getByText(/^Once you are signed in, these work without one: Codex, Claude Code\. /)).toBeInTheDocument()
  unmount()
  render(page(signedIn()))
  expect(await screen.findAllByRole('button', { name: /^Sign in to/ })).toHaveLength(2)
  expect(screen.getByRole('heading', { name: 'No model yet' })).toBeInTheDocument()
})

test('past "Step down a tier at" the list says what runs in the first one’s place', async () => {
  const cli = { ...claude, step_down_at: 80 }
  const mine = { ...tiers(), strongest: [tiers().strongest[1]], balanced: tiers().fast, fast: [] }
  render(
    orderPage({
      providers: [cli],
      onTiers: vi.fn().mockResolvedValue(mine),
      onLimits: vi.fn().mockResolvedValue(limits([window_(10080, 85)], new Date().toISOString())),
    }),
  )
  await unfold()
  expect(
    await screen.findByText('85% of Claude Code’s plan is used, so haiku runs in the place of opus.'),
  ).toBeInTheDocument()
})

test('with no model in any list the order says so in one calm line', async () => {
  const empty = { strongest: [], balanced: [], fast: [] }
  render(orderPage({ onTiers: vi.fn().mockResolvedValue(empty), onFillAll: vi.fn(), onSaveFillAll: vi.fn() }))
  await unfold()
  expect(screen.getByText('No model has a tier yet. Fill the tiers from the catalogue.')).toBeInTheDocument()
  expect(screen.queryByText(/so the Orchestrator cannot pick one/)).not.toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Fill tiers from the catalogue' })).toBeInTheDocument()
})

test('Fill tiers opens its preview beside, also once models have tiers; Cancel leaves it, Save says what it did', async () => {
  const onFillAll = vi.fn().mockResolvedValue({
    providers: [{ id: 'p1', name: 'Local', kind: 'openai_compat', catalogued: false, for_agents: true, models: [] }],
    notes: {},
  })
  const onSaveFillAll = vi.fn().mockResolvedValue(undefined)
  render(orderPage({ onFillAll, onSaveFillAll }))
  await unfold()
  const fill = screen.getByRole('button', { name: 'Fill tiers from the catalogue' })
  await userEvent.click(fill)
  const beside = screen.getByRole('complementary', { name: 'Fill tiers' })
  await waitFor(() => expect(within(beside).getByRole('heading', { name: 'Tiers from the catalogue' })).toHaveFocus())
  await userEvent.click(within(beside).getByRole('button', { name: 'Cancel' }))
  expect(screen.getByRole('complementary')).toHaveAccessibleName('Add a provider')
  expect(onSaveFillAll).not.toHaveBeenCalled()
  await userEvent.click(fill)
  await userEvent.click(await screen.findByRole('button', { name: 'Save these tiers' }))
  expect(await screen.findByText(/^The tiers are saved: each role now runs/)).toHaveAttribute('role', 'status')
})

const facts = (more: Partial<ModelFacts>): ModelFacts => ({
  efforts: null,
  context_window: null,
  max_output: null,
  price: null,
  tier: null,
  deprecated: null,
  sources: {},
  catalogue_date: null,
  failed: false,
  inputs: [],
  ...more,
})

test('a provider opens beside with its Models, Connection and Limits', async () => {
  const listed = provider({ models: [{ name: 'big', note: null, tier: 'strongest', agents: true }] })
  render(<ModelsPage providers={[listed]} {...handlers()} />)
  // (Before anything is chosen, the first model stands there.)
  expect(screen.getByRole('complementary')).toHaveAccessibleName('big')
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  const beside = screen.getByRole('complementary', { name: 'Local' })
  expect(within(beside).getByRole('heading', { name: 'Local' })).toHaveFocus()
  expect(within(beside).getByRole('tab', { name: 'Models' })).toHaveAttribute('aria-selected', 'true')
  expect(within(beside).getByRole('list', { name: 'Models agents and you can pick' })).toBeVisible()
  expect(within(beside).getByLabelText('Address')).not.toBeVisible()
  await userEvent.click(within(beside).getByRole('tab', { name: 'Connection' }))
  expect(within(beside).getByLabelText('Address')).toBeVisible()
  expect(within(beside).queryByRole('list', { name: 'Models agents and you can pick' })).not.toBeInTheDocument()
  // The arrows move along the tabs.
  await userEvent.keyboard('{ArrowRight}')
  expect(within(beside).getByRole('tab', { name: 'Limits' })).toHaveFocus()
  expect(within(beside).getByText(/spends no money and has no plan: there is nothing to limit/)).toBeVisible()
  // A model of its list opens in its place, and says whose it is.
  await userEvent.click(within(beside).getByRole('tab', { name: 'Models' }))
  await userEvent.click(within(beside).getByRole('button', { name: 'big' }))
  expect(screen.getByRole('complementary', { name: 'big' })).toBe(beside)
  await userEvent.click(within(beside).getByRole('button', { name: 'Local' }))
  expect(beside).toHaveAccessibleName('Local')
})

test('a Save stays on the tab it was on', async () => {
  const h = handlers()
  const { rerender } = render(<ModelsPage providers={[provider({})]} {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  await userEvent.clear(screen.getByLabelText('Address'))
  await userEvent.type(screen.getByLabelText('Address'), 'http://127.0.0.1:8081/v1')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(h.onSave).toHaveBeenCalledWith('p1', expect.objectContaining({ base_url: 'http://127.0.0.1:8081/v1' }))
  rerender(<ModelsPage providers={[provider({ base_url: 'http://127.0.0.1:8081/v1', updated_at: 't2' })]} {...h} />)
  expect(screen.getByRole('tab', { name: 'Connection' })).toHaveAttribute('aria-selected', 'true')
  expect(screen.getByLabelText('Address')).toBeVisible()
})

/** A model's More, unfolded. */
const more = async (picked: string, page: (picked: string) => ReactElement) => {
  const view = render(page(picked))
  await userEvent.click(screen.getByText(/^More: sizes/))
  return view
}

test('a model’s More has every fact known of it, each with where it came from, and its use; what is not known is a dash', async () => {
  const listed = provider({
    models: [
      { name: 'big', note: 'mine', tier: 'strongest', agents: true },
      { name: 'old', note: null, tier: null, agents: true },
    ],
  })
  const onFacts = vi.fn(async (_id: string, model: string) =>
    model === 'big'
      ? facts({
          efforts: ['low', 'medium', 'high'],
          context_window: 1000000,
          max_output: 64000,
          price: { input: 3, output: 15, currency: 'USD', cache_read: 0.3, cache_write: null },
          sources: { efforts: 'server', context_window: 'models.dev', max_output: 'models.dev', price: 'you' },
          catalogue_date: '2026-10-21',
        })
      : facts({}),
  )
  const month = { by_model: [row('Local', 'big', null)], by_conversation: [], by_start: [], by_day: [] }
  await more('model:p1:big', picked => (
    <ModelsPage
      providers={[listed]}
      picked={picked}
      {...handlers()}
      onFacts={onFacts}
      onUsage={vi.fn().mockResolvedValue(month)}
    />
  ))
  const known = () => document.querySelector('.mp-facts')!
  await waitFor(() => expect(known()).toHaveTextContent('Context window1,000,000 tokensfrom models.dev, 21 Oct'))
  expect(known()).toHaveTextContent('Max output64,000 tokensfrom models.dev, 21 Oct')
  expect(known()).toHaveTextContent('Thinking levelsLow, Medium, Highfrom the server')
  expect(known()).toHaveTextContent('Price in / out (1M)3 / 15 USD, cache read 0.3set by you')
  expect(known()).toHaveTextContent('Known tier–')
  expect(known()).toHaveTextContent('Used in 30 days2 answers, 1,500 tokens')
  expect(screen.getByLabelText('Your word on big')).toHaveValue('mine')
  // On the cell: the window its own server said, or "?" - never a guess.
  const cell = (name: string) => screen.getByRole('button', { name }).closest('li')!
  expect(cell('big')).toHaveTextContent('1M context')
  expect(cell('old')).toHaveTextContent('? context')
  await userEvent.click(screen.getByRole('button', { name: 'old' }))
  await waitFor(() => expect(known()).toHaveTextContent('Used in 30 daysnot used'))
  expect(known()).toHaveTextContent('Context window–')
  expect(known()).toHaveTextContent('Price in / out (1M)–')
})

test('Find again has the server asked again and the facts read again; a CLI’s model has none (77)', async () => {
  const { api } = await import('../api/client')
  const post = vi.spyOn(api, 'post').mockResolvedValue(undefined as never)
  let window = 32768
  const onFacts = vi.fn(async () => facts({ context_window: window, sources: { context_window: 'server' } }))
  const listed = provider({ models: [{ name: 'qwen', note: null, tier: 'fast', agents: true }] })
  const cli = provider({ ...claude, models: [{ name: 'sonnet', note: null, tier: 'fast', agents: true }] })
  await more('model:p1:qwen', picked => (
    <ModelsPage providers={[listed, cli]} picked={picked} {...handlers()} onFacts={onFacts} />
  ))
  const known = () => document.querySelector('.mp-facts')!
  await waitFor(() => expect(known()).toHaveTextContent('Context window32,768 tokens'))
  window = 80128 // llama-server restarted with another -c
  await userEvent.click(screen.getByRole('button', { name: 'Find again' }))
  expect(post).toHaveBeenCalledWith('/providers/p1/find-again')
  await waitFor(() => expect(known()).toHaveTextContent('Context window80,128 tokens'))
  await userEvent.click(screen.getByRole('button', { name: 'sonnet' }))
  expect(screen.getByRole('complementary')).toHaveAccessibleName('sonnet')
  expect(screen.queryByRole('button', { name: 'Find again', hidden: true })).not.toBeInTheDocument()
  post.mockRestore()
})

test('a tier that is not the catalogue’s is marked “you”; the catalogue’s, as a fill saved it, is not', async () => {
  const listed = (tier: 'fast' | 'balanced') =>
    provider({
      models: [
        { name: 'mine', note: null, tier: 'strongest', agents: true },
        { name: 'filled', note: null, tier, agents: true },
      ],
    })
  const onFacts = vi.fn(async (_id: string, model: string) =>
    model === 'mine'
      ? facts({ tier: 'strongest', sources: { tier: 'you' } })
      : facts({ tier: 'fast', sources: { tier: 'catalog' } }),
  )
  const page = (tier: 'fast' | 'balanced') => (
    <ModelsPage providers={[listed(tier)]} picked="model:p1:mine" {...handlers()} onFacts={onFacts} />
  )
  const { rerender } = render(page('fast'))
  expect(await screen.findByTitle('Set by you, not the catalogue’s')).toHaveTextContent('you')
  await userEvent.click(screen.getByRole('button', { name: 'filled' }))
  await waitFor(() => expect(document.querySelector('.mp-facts')).toHaveTextContent('Known tierfast'))
  expect(screen.queryByTitle('Set by you, not the catalogue’s')).toBeNull()
  // Changed here: yours too, while the facts are still of the row before.
  rerender(page('balanced'))
  expect(screen.getByTitle('Set by you, not the catalogue’s')).toBeInTheDocument()
})

test('a CLI’s model says its price is if paid per token, one that takes no levels says none, and what was tried can be forgotten', async () => {
  const { api } = await import('../api/client')
  const forget = vi.spyOn(api, 'delete').mockResolvedValue(undefined)
  const onFacts = vi.fn(async () =>
    facts({
      efforts: [],
      context_window: 200000,
      price: { input: 3, output: 15, currency: 'USD' },
      inputs: [{ kind: 'image', takes: false, source: 'tried' }],
    }),
  )
  const cli = { ...claude, models: [{ name: 'sonnet', note: null, tier: 'fast' as const, agents: true }] }
  await more('model:cc:sonnet', picked => (
    <ModelsPage providers={[cli]} picked={picked} {...handlers()} onFacts={onFacts} />
  ))
  const known = document.querySelector('.mp-facts')!
  await waitFor(() => expect(known).toHaveTextContent('Thinking levelsnone'))
  expect(known).toHaveTextContent('Price if paid per token (1M)3 / 15 USD')
  const asked = onFacts.mock.calls.length
  await userEvent.click(screen.getByRole('button', { name: 'Forget what was tried' }))
  expect(forget).toHaveBeenCalledWith('/providers/cc/tried-inputs?model=sonnet')
  await waitFor(() => expect(onFacts).toHaveBeenCalledTimes(asked + 1))
  forget.mockRestore()
})

test('a tier or agents switched in a cell is saved at once, alone, the model not opened by it; a model is named only when added', async () => {
  const h = handlers()
  const listed = provider({
    for_agents: true,
    models: [
      { name: 'big', note: 'mine', tier: 'strongest', agents: true },
      { name: 'old', note: null, tier: null, agents: false },
    ],
  })
  render(<ModelsPage providers={[listed]} {...h} />)
  const cells = within(screen.getByRole('region', { name: 'Local' }))
  const beside = screen.getByRole('complementary')
  expect(cells.queryByRole('textbox')).not.toBeInTheDocument()
  expect(cells.getByRole('switch', { name: 'Agents may use big' })).toBeChecked()
  expect(cells.getByRole('switch', { name: 'Agents may use old' })).not.toBeChecked()
  const tier = cells.getByLabelText('Tier of old')
  await userEvent.selectOptions(tier, 'fast')
  expect(h.onModel).toHaveBeenLastCalledWith('p1', { name: 'old', tier: 'fast' })
  expect(tier).toHaveFocus()
  const agents = cells.getByRole('switch', { name: 'Agents may use old' })
  await userEvent.click(agents)
  expect(h.onModel).toHaveBeenLastCalledWith('p1', { name: 'old', agents: true })
  expect(agents).toHaveFocus()
  expect(beside).toHaveAccessibleName('big')
  expect(h.onSave).not.toHaveBeenCalled()
  // Added by name, inline: Enter adds and saves; a name already there is refused, nothing saved.
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  await userEvent.click(within(beside).getByRole('button', { name: 'Add a model' }))
  await userEvent.type(within(beside).getByLabelText('New model’s name'), 'big{Enter}')
  expect(within(beside).getByRole('alert')).toHaveTextContent('big is on the list already.')
  expect(h.onSave).not.toHaveBeenCalled()
  await userEvent.clear(within(beside).getByLabelText('New model’s name'))
  await userEvent.type(within(beside).getByLabelText('New model’s name'), 'fresh{Enter}')
  expect(h.onSave).toHaveBeenCalledTimes(1)
  // (nothing of big is sent: the chat, or another window, may have changed it since)
  expect(h.onSave).toHaveBeenLastCalledWith('p1', { changed: [{ name: 'fresh' }] })
  expect(within(beside).queryByLabelText('New model’s name')).not.toBeInTheDocument()
  // The provider's own settings are on Connection, saved there without the models.
  expect(within(beside).getByLabelText('Never run a model that is not on this list')).not.toBeVisible()
  expect(within(beside).queryByLabelText('Agents may use this provider')).not.toBeInTheDocument()
  await userEvent.click(within(beside).getByRole('tab', { name: 'Connection' }))
  await userEvent.type(within(beside).getByLabelText('Your word on all its models together'), 'Local work.')
  await userEvent.click(within(beside).getByRole('button', { name: 'Save' }))
  expect(h.onSave.mock.lastCall![1]).toEqual(expect.objectContaining({ note: 'Local work.' }))
  expect(h.onSave.mock.lastCall![1]).not.toHaveProperty('models')
  expect(within(beside).getByRole('button', { name: 'Delete provider' })).toBeVisible()
})

test('a word typed and then a click on another cell: the word is kept, and that cell opens', async () => {
  let done = () => {}
  const onModel = vi.fn(() => new Promise<void>(resolve => (done = resolve)))
  const listed = provider({
    models: [
      { name: 'big', note: null, tier: 'strongest', agents: true },
      { name: 'small', note: null, tier: 'fast', agents: true },
    ],
  })
  render(<ModelsPage providers={[listed]} {...handlers()} onModel={onModel} />)
  const other = screen.getByRole('button', { name: 'small' })
  await userEvent.type(screen.getByLabelText('Your word on big'), 'for hard jobs')
  await userEvent.click(other)
  expect(onModel).toHaveBeenCalledWith('p1', { name: 'big', note: 'for hard jobs' })
  expect(screen.getByRole('complementary')).toHaveAccessibleName('small')
  // (the cells were not drawn anew under the pointer; the word stands on its cell before the server answered)
  expect(screen.getByRole('button', { name: 'small' })).toBe(other)
  expect(screen.getByText('You: for hard jobs')).toBeInTheDocument()
  done()
})

test('a word that could not be saved stays in its box with why, also after a look at another model, and goes on one line', async () => {
  const listed = provider({
    models: [
      { name: 'big', note: 'old word', tier: 'strongest', agents: true },
      { name: 'small', note: null, tier: 'fast', agents: true },
    ],
  })
  const onModel = vi.fn().mockRejectedValueOnce(new Error('the note is refused')).mockResolvedValue(undefined)
  render(<ModelsPage providers={[listed]} {...handlers()} onModel={onModel} />)
  const box = () => screen.getByLabelText('Your word on big')
  await userEvent.clear(box())
  await userEvent.type(box(), ' hard jobs,{Enter}  slow ')
  await userEvent.tab()
  // (a line break is no part of it: agents read it on one line)
  expect(onModel).toHaveBeenLastCalledWith('p1', { name: 'big', note: 'hard jobs, slow' })
  const beside = within(screen.getByRole('complementary'))
  expect(await beside.findByRole('alert')).toHaveTextContent('Not saved: the note is refused')
  expect(box()).toHaveValue('hard jobs, slow')
  expect(beside.queryByText('Saved.')).not.toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'small' }))
  await userEvent.click(screen.getByRole('button', { name: 'big' }))
  expect(box()).toHaveValue('hard jobs, slow')
  expect(beside.getByRole('alert')).toHaveTextContent('Not saved')
  // Left again, it is sent again.
  await userEvent.click(box())
  await userEvent.tab()
  expect(onModel).toHaveBeenCalledTimes(2)
  await waitFor(() => expect(beside.queryByRole('alert')).not.toBeInTheDocument())
})

test('a model agents may not use keeps its place in its list, and is said so', async () => {
  const off = tiers()
  off.strongest[1] = { ...off.strongest[1], agents: false }
  render(orderPage({ onTiers: vi.fn().mockResolvedValue(off) }))
  await unfold()
  expect(chip('opus')).toHaveClass('mp-chip-off')
  expect(names('Strongest')[1]).toBe('2. opus Claude Code · off for agents')
})

test('a provider’s models from before 81a, its agents off, read off in its cells and in the order alike', async () => {
  // (The rows as the API gives them after migration 0064: each says what its provider said.)
  const old = provider({ for_agents: false, models: [{ name: 'big', note: null, tier: 'strongest', agents: false }] })
  const off = { ...tiers(), strongest: [{ provider_id: 'p1', provider_name: 'Local', model: 'big', agents: false }] }
  render(
    <ModelsPage providers={[old]} {...handlers()} onTiers={vi.fn().mockResolvedValue(off)} onSaveTiers={vi.fn()} />,
  )
  await unfold()
  expect(chip('big')).toHaveTextContent('Local · off for agents')
  expect(screen.getByRole('switch', { name: 'Agents may use big' })).not.toBeChecked()
})

test('a change of one model keeps what is typed on Connection and not saved yet', async () => {
  const h = handlers()
  const listed = (updated_at: string) =>
    provider({ for_agents: true, updated_at, models: [{ name: 'big', note: null, tier: null, agents: true }] })
  const { rerender } = render(<ModelsPage providers={[listed('t')]} {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  await userEvent.type(screen.getByLabelText('Your word on all its models together'), 'not saved yet')
  await userEvent.selectOptions(screen.getByLabelText('Tier of big'), 'fast')
  rerender(
    <ModelsPage
      providers={[{ ...listed('t2'), models: [{ name: 'big', note: null, tier: 'fast', agents: true }] }]}
      {...h}
    />,
  )
  expect(screen.getByLabelText('Your word on all its models together')).toHaveValue('not saved yet')
})

test('a provider with no list says itself whether agents may use it, on Connection', async () => {
  const h = handlers()
  render(<ModelsPage providers={[provider({ for_agents: false })]} {...h} />)
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  const mayUse = screen.getByRole('switch', { name: 'Agents may use this provider' })
  expect(mayUse.closest('label')).toHaveTextContent('default model without asking you first')
  expect(mayUse.closest('label')).toHaveTextContent('pay per token')
  await userEvent.click(mayUse)
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(h.onSave).toHaveBeenLastCalledWith('p1', expect.objectContaining({ for_agents: true }))
  // with a list, each model says it in its row instead
  const listed = provider({ id: 'p2', name: 'Listed', models: [{ name: 'big', note: null, tier: null, agents: true }] })
  render(<ModelsPage providers={[listed]} {...handlers()} picked="p2" />)
  expect(screen.getAllByRole('switch', { name: 'Agents may use this provider', hidden: true })).toHaveLength(1)
})

test('opening something else asks before what is typed and not saved is thrown away', async () => {
  const ask = vi.spyOn(window, 'confirm')
  const asked = () => screen.queryByRole('alertdialog', { name: 'Leave without saving what you typed?' })
  const listed = provider({ models: [{ name: 'big', note: null, tier: null, agents: true }] })
  render(<ModelsPage providers={[listed]} {...handlers()} />)
  await userEvent.click(screen.getByRole('button', { name: 'Settings of Local' }))
  await userEvent.click(screen.getByRole('tab', { name: 'Connection' }))
  await userEvent.type(screen.getByLabelText('Your word on all its models together'), 'typed')
  const cell = within(screen.getByRole('region', { name: 'Local' })).getByRole('button', { name: 'big' })
  await userEvent.click(cell)
  expect(asked()).toBeInTheDocument()
  await userEvent.keyboard('{Escape}')
  expect(asked()).toBeNull()
  expect(screen.getByLabelText('Your word on all its models together')).toHaveValue('typed')
  await userEvent.click(cell)
  await userEvent.click(screen.getByRole('button', { name: 'Leave without saving' }))
  expect(screen.getByRole('complementary')).toHaveAccessibleName('big')
  expect(ask).not.toHaveBeenCalled()
  ask.mockRestore()
})

test('a model change that fails shows the model as last saved, and why', async () => {
  const { ApiError } = await import('../api/client')
  const h = { ...handlers(), onModel: vi.fn().mockRejectedValue(new ApiError(422, 'refused')) }
  render(
    <ModelsPage
      providers={[provider({ for_agents: true, models: [{ name: 'big', note: null, tier: null, agents: true }] })]}
      {...h}
    />,
  )
  await userEvent.selectOptions(screen.getByLabelText('Tier of big'), 'fast')
  expect(await screen.findByRole('alert')).toHaveTextContent('big could not be changed: refused')
  expect(screen.getByLabelText('Tier of big')).toHaveValue('')
})

test("a plan key's jar says when its quota was last seen used up, read as it is", async () => {
  const plan = { ...deepseek, id: 'ab', name: 'Alibaba', plan: true }
  const seen = new Date().toISOString()
  const onLimits = vi.fn().mockResolvedValue({ ...limits([]), read_at: seen, used_up: true })
  render(<ModelsPage providers={[plan, deepseek]} {...handlers()} onLimits={onLimits} />)
  expect(
    await screen.findByRole('button', { name: /^Limits of Alibaba: plan quota used up, seen/ }),
  ).toBeInTheDocument()
  // Only the plan key's last reading is looked up: a key that pays is asked nothing.
  expect(onLimits.mock.calls).toEqual([['ab', false]])
})
