import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Budget, DecisionLog, Limits, Project, Provider, Usage } from '../api/types'
import { DecidedToday } from '../ready/DecidedToday'
import { Days } from './Days'
import { daysLeft } from './budgetText'
import { since } from './period'
import { windowName } from './limitsText'
import { plansOf } from './plans'
import { UsagePage } from './UsagePage'
import { costWords, onCreditsSaid, plansSaid, restOnPlans, short, summarySentence } from './usageText'
import { HOME } from './view'

// Usage's words and lists: the summary in a sentence, the plans' levels, the strip of days, where it went, "plan" for a
// subscription's cost and Copilot's AI credits.

const sums = { cache_read_tokens: null, cache_write_tokens: null, unknown_agents: 0 }
const row = (over: Partial<Usage['by_model'][number]>): Usage['by_model'][number] => ({
  provider_name: 'Paid',
  model_id: 'm',
  runs: 1,
  agents: 1,
  input_tokens: 100,
  output_tokens: 10,
  cost: null,
  ...sums,
  ...over,
})
const usage = (by_model: Usage['by_model']): Usage => ({ by_model, by_conversation: [], by_start: [], by_day: [] })
const budget = (over: Partial<Budget> = {}): Budget => ({
  budget: 50,
  currency: 'USD',
  spent: 23.4,
  share: 0.468,
  warn: false,
  over: false,
  at_least: false,
  unpriced_runs: 0,
  currencies: ['USD'],
  ...over,
})

test('the summary says what the period cost, in words; with nothing priced it says no money was counted', () => {
  const said = (over: Partial<Parameters<typeof summarySentence>[0]>) =>
    summarySentence({
      period: 'month',
      usage: usage([row({})]),
      cost: '≈ 23.4 USD',
      plansOnly: false,
      plans: null,
      ...over,
    })
  expect(said({})).toBe('This month about 23.4 USD was spent.')
  expect(said({ cost: '≥ 1.5 USD', period: '7' })).toBe('In the last 7 days at least 1.5 USD was spent.')
  // amounts in two currencies are never added: each is said
  expect(said({ cost: '≈ 1 USD + ≈ 2 EUR', period: 'all' })).toBe('So far about 1 USD + about 2 EUR was spent.')
  expect(said({ cost: '–', period: 'today' })).toBe(
    'Today no money was counted: what ran was on a plan, had no price or reported nothing.',
  )
  expect(said({ cost: '–', plansOnly: true })).toBe('This month everything ran on your plans, so no money was counted.')
  // nothing ran: what the page said before
  expect(said({ usage: usage([]), period: 'today' })).toBe('No agent reported usage today.')
  expect(said({ usage: usage([]), period: '30' })).toBe('No agent ran in this period.')
})

test('the summary adds that KOLONİ’s month is over its budget, and nothing of it before; then the plans', () => {
  const said = (over: Partial<Parameters<typeof summarySentence>[0]>) =>
    summarySentence({
      period: 'today',
      usage: usage([row({})]),
      cost: '≈ 1 USD',
      plansOnly: false,
      plans: null,
      ...over,
    }).replace('Today about 1 USD was spent.', '')
  expect(said({ budget: budget() })).toBe('')
  const over = { spent: 51, share: 1.02, over: true, warn: true }
  expect(said({ budget: budget(over) })).toBe(' This month’s budget is spent: new work asks you first.')
  expect(said({ budget: budget({ ...over, currency: 'EUR', currencies: ['EUR', 'USD'] }) })).toBe(
    ' This month’s budget is spent in EUR (held for each currency on its own): new work asks you first.',
  )
  expect(said({ plans: 'Codex has the least left: 38% of the week.' })).toBe(
    ' Codex has the least left: 38% of the week.',
  )
})

const cli = (id: string, name: string, over: Partial<Provider> = {}) =>
  ({ id, name, kind: 'codex_cli', enabled: true, ...over }) as Provider
const window = (used: number | null, over: Partial<Limits['windows'][number]> = {}) => ({
  name: null,
  minutes: 10080,
  used_percent: used,
  resets_at: null,
  stale: false,
  ...over,
})
const AT = Date.parse('2026-11-27T12:00:00Z')
const limits = (windows: Limits['windows'], over: Partial<Limits> = {}): Limits => ({
  unknown: null,
  read_at: '2026-11-27T11:00:00Z',
  source: null,
  plan: null,
  windows,
  credits: null,
  ...over,
})

test('the plan with the least left is said of those read, then how many were not; with none read, that alone', () => {
  const three = [cli('a', 'Codex'), cli('b', 'Claude Code'), cli('c', 'agy')]
  const said = (told: Record<string, Limits | string>, providers = three) => plansSaid(plansOf(providers, told, AT))
  const full = { a: limits([window(18)]), b: limits([window(62.4), window(20, { minutes: 300 })]) }
  expect(said({ ...full, c: limits([window(1)]) })).toBe('Claude Code has the least left: 38% of the week.')
  expect(said({ ...full, c: 'could not be read' })).toBe(
    'Claude Code has the least left: 38% of the week. 1 plan was not read.',
  )
  const dark = { a: limits([window(null, { stale: true })]), c: limits([], { unknown: 'no' }) }
  // one that was read and whose main limit is not known now is named
  expect(said({ ...dark, b: full.b })).toBe(
    'Claude Code has 38% of the week left. What is left of the week on Codex is not known. 1 plan was not read.',
  )
  expect(said({ ...dark, b: 'away' })).toBe('What is left of your plans is not known.')
  const half = limits([window(null, { stale: true }), window(20, { minutes: 300 })])
  expect(said({ a: half }, [three[0]])).toBe(
    'Codex has 80% of 5 hours left. What is left of the week on Codex is not known.',
  )
  expect(said({ a: dark.a }, [three[0]])).toBe('What is left of the week on Codex is not known.')
  // one that names no limit has nothing to miss; one whose reading failed with nothing known left was not read
  const free = limits([], { unknown: "Copilot's answer says nothing of a limited plan" })
  expect(said({ ...full, c: free })).toBe('Claude Code has the least left: 38% of the week.')
  expect(said({ a: free }, [three[0]])).toBeNull()
  expect(said({ a: { ...dark.a, failed: 'no answer' } }, [three[0]])).toBe('What is left of your plans is not known.')
  // one switched off runs nothing: it is not missed
  expect(said({ ...full, c: 'away' }, [three[0], three[1], cli('c', 'agy', { enabled: false })])).toBe(
    'Claude Code has the least left: 38% of the week.',
  )
  expect(said(full, [three[0]])).toBe('Codex has 82% of the week left.')
  // not read yet: not a word
  expect(said({})).toBeNull()
  expect(said({}, [])).toBeNull()
})

test('a plan on credits that ran in the period: what it runs on is said with how many are left', () => {
  const credits = { balance: '12', has_credits: true, unlimited: false }
  const plans = plansOf(
    [cli('a', 'Codex'), cli('b', 'Second'), cli('c', 'Idle')],
    {
      a: limits([window(100)], { credits }),
      b: limits([window(99.6)], { credits }),
      c: limits([window(100)], { credits }),
    },
    AT,
  )
  const ran = usage([row({ provider_id: 'a' }), row({ provider_id: 'b' })])
  const said = onCreditsSaid(plans, ran)
  expect(said).toBe('Codex is past its limit and runs on credits: 12 left.')
  expect(summarySentence({ period: 'today', usage: ran, cost: '–', plansOnly: true, credits: said, plans: null })).toBe(
    'Today everything ran on your plans. Codex is past its limit and runs on credits: 12 left.',
  )
  expect(onCreditsSaid(plans, usage([row({ provider_id: 'b' })]))).toBeNull()
  expect(onCreditsSaid(plans, usage([row({ provider_id: 'a' }), row({ provider_id: 'c' })]))).toBe(
    'Codex is past its limit and runs on credits: 12 left. Idle is past its limit and runs on credits: 12 left.',
  )
  const given = (credits: Limits['credits']) =>
    onCreditsSaid(plansOf([cli('a', 'Codex')], { a: limits([window(100)], { credits }) }, AT), ran)
  expect(given({ balance: null, has_credits: null, unlimited: true })).toBe(
    'Codex is past its limit and runs on credits: unlimited.',
  )
  expect(given({ balance: null, has_credits: true, unlimited: false })).toBe(
    'Codex is past its limit and runs on credits.',
  )
  expect(given({ balance: '0', has_credits: false, unlimited: false })).toBeNull()
})

test('a window of whole days is said in days from two on', () => {
  expect([1440, 2880, 43200, 3000].map(minutes => windowName(window(1, { minutes })))).toEqual([
    '24 hours',
    '2 days',
    '30 days',
    '50 hours',
  ])
})

test('a plan’s main limit is the whole account’s longest; one of none has no jar; near and past its line by what is known', () => {
  const plan = (windows: Limits['windows'], step_down_at: number | null = null) =>
    plansOf([cli('a', 'Codex', { step_down_at })], { a: limits(windows) }, AT)[0]
  const three = plan([
    window(97, { name: 'seven_day_fable' }),
    window(40, { name: 'five_hour', minutes: 300 }),
    window(12, { name: 'seven_day' }),
  ])
  expect(three.levels.map(({ w, left }) => [w.name, left])).toEqual([
    ['seven_day', 88],
    ['five_hour', 60],
    ['seven_day_fable', 3],
  ])
  expect([three.near, three.past]).toEqual([true, false])
  // used up is no longer near it; a little left is not used up
  expect([plan([window(100)]).near, plan([window(100), window(95, { minutes: 300 })]).near]).toEqual([false, true])
  expect([99.6, 99.99, 100].map(used => plan([window(used)]).levels[0].left)).toEqual([1, 1, 0])
  // one model's week does not send the plan's picks a tier lower
  expect(plan([window(97, { name: 'seven_day_fable' }), window(79.9)], 80).past).toBe(false)
  expect(plan([window(80)], 80).past).toBe(true)
  expect(plan([window(null, { name: 'premium requests', minutes: null, limit: 0 })]).levels).toEqual([])
  // read longer ago than it lasts: neither
  const old = plansOf(
    [cli('a', 'Codex', { step_down_at: 80 })],
    { a: limits([window(95, { minutes: 300 })], { read_at: '2026-11-27T06:59:00Z' }) },
    AT,
  )[0]
  expect([old.levels[0].left, old.near, old.past]).toEqual([null, false, false])
})

const day = (date: Date) =>
  `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`
const NOW = new Date(2026, 10, 27, 15, 0)
const back = (days: number) => day(new Date(2026, 10, 27 - days))
const dayRow = (on: string, over: Partial<Usage['by_day'][number]> = {}): Usage['by_day'][number] => ({
  day: on,
  runs: 1,
  agents: 1,
  input_tokens: 1000,
  output_tokens: 100,
  cost: null,
  ...sums,
  ...over,
})

const strip = (rows: Usage['by_day'], over: Partial<Parameters<typeof Days>[0]> = {}) => (
  <Days
    read={{ at: NOW, rows }}
    since={new Date(2026, 10, 26).toISOString()}
    by="tokens"
    plansOnly={false}
    view={HOME}
    onOpen={vi.fn()}
    {...over}
  />
)
const bars = () => within(screen.getByRole('group', { name: 'Each day' })).getAllByRole('button')

test('the strip has the last 30 days by money: a bar a day said in words, the most of them under it', () => {
  const rows = [
    dayRow(back(29), { cost: { amount: 1, currency: 'USD' } }),
    dayRow(back(2), { cost: { amount: 3.1, currency: 'USD' } }),
    dayRow(back(1)),
    dayRow(back(0), { cost: { amount: 1.62, currency: 'USD', at_least: true } }),
  ]
  const { rerender } = render(strip(rows, { by: 'money' }))
  const days = bars()
  expect(days).toHaveLength(30)
  expect(days[0]).toHaveAccessibleName('29 Oct: ≈ 1.00 USD')
  expect(days[1]).toHaveAccessibleName('30 Oct: nothing ran')
  // ran with no cost, and not only on plans: a stub, not a zero
  expect(days[28]).toHaveAccessibleName('26 Nov: no money counted')
  expect(days[28].querySelector('i')).toHaveClass('usage-strip-unknown')
  expect(days[27].querySelector('i')).toHaveStyle({ height: '100%' })
  expect(days[1].querySelector('i')).toBeNull()
  expect(days[29]).toHaveAccessibleName('27 Nov: ≥ 1.62 USD')
  expect(screen.getByText('Most on 25 Nov: ≈ 3.10 USD')).toBeInTheDocument()
  // the period's days in honey, the others pale
  expect(days.filter(day => day.className === 'usage-in')).toEqual(days.slice(28))
  // where all without a cost is a plan's work, that is known: no money, and no stub
  rerender(strip(rows, { by: 'money', plansOnly: true }))
  expect(bars()[28]).toHaveAccessibleName('26 Nov: only work on plans, no money')
  expect(bars()[28].querySelector('i')).toBeNull()
})

test('by tokens a part is "≥" and what reported nothing a stub; with nothing in 30 days it says so', () => {
  const { rerender } = render(
    strip([
      dayRow(back(1)),
      dayRow(back(0), { input_tokens: null, output_tokens: null }),
      // an agent of it reported nothing: what is said is only the least
      dayRow(back(5), { input_tokens: 2000, output_tokens: 100, unknown_agents: 1 }),
    ]),
  )
  expect(screen.getByText('Most on 22 Nov: ≥ 2k tokens')).toBeInTheDocument()
  expect(bars()[29]).toHaveAccessibleName('27 Nov: nothing reported')
  expect(bars()[29].querySelector('i')).toHaveClass('usage-strip-unknown')
  rerender(strip([]))
  expect(screen.getByText('Nothing ran in these 30 days')).toBeInTheDocument()
})

test('the strip is one stop of the Tab key: the arrows, Home and End move along it, Enter opens a day', async () => {
  const onOpen = vi.fn()
  render(strip([dayRow(back(1))], { onOpen }))
  await userEvent.tab()
  expect(bars()[29]).toHaveFocus()
  await userEvent.keyboard('{ArrowLeft}')
  expect(bars()[28]).toHaveFocus()
  await userEvent.keyboard('{Enter}')
  expect(onOpen).toHaveBeenCalledWith({ of: 'day', id: back(1) }, bars()[28])
  await userEvent.keyboard('{Home}{ArrowLeft}')
  expect(bars()[0]).toHaveFocus()
  await userEvent.keyboard('{End}{ArrowRight}')
  expect(bars()[29]).toHaveFocus()
  await userEvent.tab()
  expect(document.body).toHaveFocus()
})

const talk = (id: string, title: string, over: Partial<Usage['by_conversation'][number]> = {}) => ({
  conversation_id: id,
  project_id: 'p',
  title,
  runs: 1,
  agents: 1,
  input_tokens: 10,
  output_tokens: 1,
  ...sums,
  ...over,
})

const usd = (amount: number) => ({ amount, currency: 'USD' })
const asRead: Usage = {
  by_model: [
    row({ provider_id: 'x', cost: { ...usd(19.57), at_least: true }, unknown_agents: 1 }),
    row({ provider_id: 'cc', provider_name: 'Claude Code', model_id: 'opus', input_tokens: 9000 }),
  ],
  by_conversation: [
    talk('a', 'Login', { cost: usd(6.15) }),
    talk('b', 'Plan only', { input_tokens: 9000 }),
    talk('c', 'Report export', { cost: usd(9.4), cache_read_tokens: 28_082_729 }),
    talk('d', 'Reset', { cost: usd(4.02) }),
    talk('e', 'Silent', { input_tokens: null, output_tokens: null, unknown_agents: 1 }),
    talk('f', 'Last', { input_tokens: 5, project_id: null }),
  ],
  by_start: [],
  by_day: [],
}
test('"plan" is said only of what no priced or unpriced model could have run', () => {
  const providers = [
    { id: 'cc', name: 'Claude Code', kind: 'claude_cli' },
    { id: 'own', name: 'Own', kind: 'codex_cli', base_url: 'http://localhost:1234/v1' },
    { id: 'x', name: 'Paid', kind: 'openai_compat' },
    { id: 'key', name: 'Key', kind: 'openai_compat', plan: true },
  ] as Provider[]
  const on = (provider_id: string | null, over = {}) => row({ provider_id, ...over })
  expect(restOnPlans([on('cc'), on('key'), on('x', { cost: usd(1) })], providers)).toBe(true)
  expect(restOnPlans([on('cc', { unknown_agents: 1 })], providers)).toBe(true)
  expect(restOnPlans([on('x', { cost: usd(1), unknown_agents: 1 })], providers)).toBe(false)
  expect(restOnPlans([on('cc'), on('x')], providers)).toBe(false)
  expect(restOnPlans([on('own')], providers)).toBe(false)
  expect(restOnPlans([on(null)], providers)).toBe(false)
  expect(costWords(on('own'), providers)).toBe('–')
})

const show = (read: Usage, onOpen = vi.fn()) =>
  render(
    <UsagePage
      project={{ id: 'p', name: 'demo' } as Project}
      projects={[{ id: 'p', name: 'demo' } as Project]}
      providers={[{ id: 'cc', name: 'Claude Code', kind: 'claude_cli', plan: false } as Provider]}
      onLoad={vi.fn().mockResolvedValue(read)}
      onOpen={onOpen}
    />,
  )
const listed = () =>
  within(screen.getByRole('region', { name: 'Where it went' }))
    .getAllByRole('listitem')
    .map(item => item.textContent)

test('where it went: the most first by tokens or by money, five of them, then all; a chat opens from its reading', async () => {
  const onOpen = vi.fn()
  show(asRead, onOpen)
  await screen.findByRole('tab', { name: 'Chats' })
  // by tokens; what reported nothing last, with a dash and no bar
  expect(listed()).toEqual([
    // (A chat with no cost may be of the priced model that did not report everything: not "plan".)
    'Plan only 9k tokens –',
    'Login 11 tokens ≈ 6.15 USD',
    'Report export 11 tokens ≈ 9.40 USD',
    'Reset 11 tokens ≈ 4.02 USD',
    'Last 6 tokens –',
  ])
  await userEvent.click(screen.getByRole('button', { name: 'Money' }))
  expect(listed().slice(0, 3)).toEqual([
    'Report export 11 tokens ≈ 9.40 USD',
    'Login 11 tokens ≈ 6.15 USD',
    'Reset 11 tokens ≈ 4.02 USD',
  ])
  await userEvent.click(screen.getByRole('button', { name: 'Show all 6' }))
  expect(listed()).toHaveLength(6)
  const silent = screen.getByRole('button', { name: 'Silent – tokens –' })
  expect(silent.querySelector('.usage-share i')).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Show the first 5' }))
  expect(listed()).toHaveLength(5)

  // One press reads it beside the list, "‹ Summary" goes back to the row; the chat itself opens from there.
  const report = screen.getByRole('button', { name: /^Report export/ })
  await userEvent.click(report)
  const reading = screen.getByRole('region', { name: 'Reading' })
  expect(reading).toHaveFocus()
  expect(report).toHaveAttribute('aria-pressed', 'true')
  expect(reading).toHaveTextContent('Report export')
  expect(reading).toHaveTextContent('demo. Today')
  // a count is short in every reading, as in the summary
  expect(reading).toHaveTextContent('28M of it read again from the cache')
  await userEvent.click(within(reading).getByRole('button', { name: 'Open chat' }))
  expect(onOpen).toHaveBeenCalledWith('c')
  await userEvent.click(within(reading).getByRole('button', { name: '‹ Summary' }))
  expect(report).toHaveFocus()
  // the same row again closes its reading
  await userEvent.click(report)
  await userEvent.click(report)
  expect(within(reading).queryByRole('button', { name: '‹ Summary' })).toBeNull()
  // every project's: whose each chat is
  await userEvent.click(screen.getByRole('button', { name: 'All projects' }))
  expect(await screen.findByRole('button', { name: /^Report export demo/ })).toBeInTheDocument()
})

test('costs in two currencies are never compared or added: no Money to choose, the order by tokens, and why', async () => {
  show({
    ...asRead,
    by_model: [...asRead.by_model, row({ model_id: 'euro', cost: { amount: 2, currency: 'EUR' } })],
  })
  expect(await screen.findByText('by tokens: costs are in more than one currency')).toBeInTheDocument()
  expect(screen.queryByRole('group', { name: 'Count by' })).toBeNull()
  expect(listed()[0]).toMatch(/^Plan only/)
  // what has no cost is then not known to be a plan's
  expect(listed()[0]).toMatch(/–$/)
  expect(screen.getByText('≥ 19.57 USD + ≈ 2.00 EUR')).toBeInTheDocument()
})

test('with no cost at all there is no Money to choose; work on plans alone says so', async () => {
  show({ ...asRead, by_model: [asRead.by_model[1]], by_conversation: [talk('b', 'Plan only')] })
  expect(await screen.findByText('Today everything ran on your plans, so no money was counted.')).toBeInTheDocument()
  expect(screen.queryByRole('group', { name: 'Count by' })).toBeNull()
  expect(screen.getByText('On your plans')).toBeInTheDocument()
})

test('the tabs of where it went are one stop: the arrows choose, and round', async () => {
  show(asRead)
  await userEvent.click(await screen.findByRole('tab', { name: 'Chats' }))
  await userEvent.keyboard('{ArrowRight}')
  expect(screen.getByRole('tab', { name: 'Models' })).toHaveFocus()
  expect(listed()[0]).toBe('opus Claude Code 9k tokens plan')
  await userEvent.keyboard('{ArrowLeft}{ArrowLeft}')
  expect(screen.getByRole('tab', { name: 'Who started it' })).toHaveAttribute('aria-selected', 'true')
})

test('a day opens its numbers; one of plans alone says no money', async () => {
  const today = new Date()
  show({ ...asRead, by_model: [asRead.by_model[1]], by_day: [dayRow(day(today), { input_tokens: 9000 })] })
  await userEvent.click(await screen.findByRole('button', { name: /: 9k tokens$/ }))
  const reading = screen.getByRole('region', { name: 'Reading' })
  expect(reading).toHaveTextContent(
    today.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' }),
  )
  expect(reading).toHaveTextContent('Tokens sent9k')
  expect(reading).toHaveTextContent('On a plan')
  await userEvent.click(bars()[0])
  expect(reading).toHaveTextContent('Nothing ran on this day.')
})

test('a subscription’s model costs "plan", not a dash; Copilot’s AI credits are beside its cost', async () => {
  const claude = { id: 'cc', name: 'Claude Code', kind: 'claude_cli', plan: false } as Provider
  const copilot = { id: 'gh', name: 'Copilot', kind: 'copilot_cli', plan: false } as Provider
  const keyAPlan = { id: 'k', name: 'Key', kind: 'anthropic', plan: true } as Provider
  const read = usage([
    row({ provider_name: 'Claude Code', provider_id: 'cc', model_id: 'sonnet' }),
    row({
      provider_name: 'Claude Code',
      provider_id: 'cc',
      model_id: 'haiku',
      list_cost: 0.5,
      list_cost_at_least: true,
    }),
    row({
      provider_name: 'Copilot',
      provider_id: 'gh',
      model_id: 'auto',
      nano_aiu: 41_000_000_000,
      premium_requests: 2, // (of its agents that said no credits: the server counts no spend in both)
    }),
    row({ provider_name: 'Key', provider_id: 'k', model_id: 'opus' }),
    row({ provider_name: 'Gone', provider_id: null, model_id: 'x' }),
  ])
  render(
    <UsagePage
      project={{ id: 'p', name: 'demo' } as Project}
      projects={[]}
      providers={[claude, copilot, keyAPlan]}
      onLoad={vi.fn().mockResolvedValue(read)}
      onOpen={vi.fn()}
    />,
  )
  await userEvent.click(await screen.findByRole('tab', { name: 'Models' }))
  await userEvent.click(screen.getByRole('button', { name: 'As a table' }))
  const models = within(screen.getByRole('table', { name: 'Usage by provider and model' }))
  const cost = (name: RegExp) => within(models.getByRole('row', { name })).getAllByRole('cell').at(-1)!.textContent
  expect(cost(/^sonnet · Claude Code/)).toBe('plan')
  // what Claude Code says it is worth at list prices, some of its agents not saying: beside "plan", in no money box
  expect(cost(/^haiku · Claude Code/)).toBe('plan · worth ≥ 0.50 USD at list prices')
  expect(screen.getByText('no price set', { exact: false }).previousElementSibling).toHaveTextContent('–')
  expect(cost(/· Copilot/)).toBe('plan · 41 AI credits · 2 premium requests')
  expect(cost(/· Key/)).toBe('plan')
  // a provider deleted since, or one with no price: not known
  expect(cost(/· Gone/)).toBe('–')
})

test('the decisions line follows the period: this month’s from its first day, all of them from the first', async () => {
  const log = (rows: number, unseen: number) =>
    ({
      rows: Array.from({ length: rows }, (_, at) => ({ seen: at >= unseen })),
      judge_fine: 0,
      more: false,
    }) as DecisionLog
  const onLoad = vi.fn().mockResolvedValue(log(41, 2))
  const { rerender } = render(<DecidedToday onLoad={onLoad} period="month" />)
  expect(
    await screen.findByText("41 decisions were made for you this month, 2 of them you haven't seen."),
  ).toBeVisible()
  expect(onLoad).toHaveBeenLastCalledWith(since('month'))
  onLoad.mockResolvedValue(log(1, 0))
  rerender(<DecidedToday onLoad={onLoad} period="all" />)
  expect(await screen.findByText('1 decision was made for you so far.')).toBeVisible()
  expect(onLoad).toHaveBeenLastCalledWith(new Date(0).toISOString())
  // (read once for a period: "7 days" back is another moment each render); the last period's line is gone meanwhile
  onLoad.mockClear()
  let answer: (log: DecisionLog) => void = () => {}
  onLoad.mockReturnValue(new Promise<DecisionLog>(resolve => (answer = resolve)))
  rerender(<DecidedToday onLoad={onLoad} period="7" />)
  expect(screen.queryByText('1 decision was made for you so far.')).toBeNull()
  rerender(<DecidedToday onLoad={onLoad} period="7" />)
  answer(log(1, 0))
  await screen.findByText('1 decision was made for you in the last 7 days.')
  expect(onLoad).toHaveBeenCalledTimes(1)
})

test('the days left of the month do not count today; on its last day none are left', () => {
  expect(daysLeft(new Date(2026, 10, 27, 15))).toBe(3)
  expect(daysLeft(new Date(2026, 10, 30, 23))).toBe(0)
  expect(daysLeft(new Date(2026, 1, 1))).toBe(27)
})

test('a count in short rounds to its thousands and millions, one decimal under ten', () => {
  expect([0, 999, 1000, 675_400, 999_499, 999_500, 1_249_000, 9_949_999, 9_950_000, 1_234_000_000].map(short)).toEqual([
    '0',
    '999',
    '1k',
    '675k',
    '999k',
    '1.0M',
    '1.2M',
    '9.9M',
    '10M',
    '1,234M',
  ])
})
