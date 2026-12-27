import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import { dayAndTime, failureText } from '../agents/failure'
import type { Limits, Project, Provider } from '../api/types'
import { day } from '../memory/memoryText'
import { apiLine, asOf, NO_LIMITS, NO_PLAN, readAgo, SAYS_NOTHING } from './limitsText'
import { UsagePage } from './UsagePage'

const provider = (id: string, name: string, kind: Provider['kind']) => ({ id, name, kind }) as Provider
const SOON = '2099-10-13T14:00:00Z'
const codex: Limits = {
  unknown: null,
  read_at: new Date(Date.now() - 3 * 60000).toISOString(),
  source: null,
  plan: 'pro',
  windows: [{ name: null, minutes: 10080, used_percent: 7, resets_at: SOON, stale: false }],
  credits: { balance: '1234.56', has_credits: true, unlimited: false },
}
const claude: Limits = {
  unknown: null,
  read_at: new Date().toISOString(),
  source: 'its last run',
  plan: null,
  windows: [
    { name: 'five_hour', minutes: 300, used_percent: 99, resets_at: SOON, stale: false },
    { name: 'another_window', minutes: null, used_percent: null, resets_at: '2020-01-01T00:00:00Z', stale: true },
  ],
  credits: null,
}
const unknown = (why: string): Limits => ({
  unknown: why,
  read_at: null,
  source: null,
  plan: null,
  windows: [],
  credits: null,
})

const show = (
  providers: Provider[],
  onLimits: (id: string, afresh: boolean) => Promise<Limits>,
  onModels = vi.fn(),
  every?: number,
) =>
  render(
    <UsagePage
      project={{ id: 'p', name: 'demo' } as Project}
      projects={[]}
      onLoad={vi.fn().mockResolvedValue({ by_model: [], by_conversation: [], by_start: [], by_day: [] })}
      onOpen={vi.fn()}
      providers={providers}
      onLimits={onLimits}
      onModels={onModels}
      every={every}
    />,
  )
const jar = (name: string) => screen.findByRole('button', { name: new RegExp(`^${name}\\.`) })
/** Presses a plan's jar and gives its reading. */
async function open(name: string) {
  await userEvent.click(await jar(name))
  return screen.getByRole('region', { name: 'Reading' })
}
const codexCli = provider('c', 'Codex', 'codex_cli')

test('a plan is read here and its own limit set on Models: "Set its limit in Models" opens its provider there', async () => {
  const onModels = vi.fn()
  show([codexCli], async () => codex, onModels)
  const reading = await open('Codex')
  await userEvent.click(within(reading).getByRole('button', { name: 'Set its limit in Models' }))
  expect(onModels).toHaveBeenCalledWith('c')
})

test('a limit used up says so with when it refills, not "near its limit"', async () => {
  const [week, ...rest] = codex.windows
  show([codexCli], async () => ({ ...codex, windows: [{ ...week, used_percent: 100, resets_at: SOON }, ...rest] }))
  await waitFor(async () => expect(await jar('Codex')).toHaveTextContent(`Week used up, refills ${day(SOON)}`))
  expect(await jar('Codex')).not.toHaveTextContent('Near its limit')
  expect(await jar('Codex')).not.toHaveTextContent('Week: refills')
  const reading = await open('Codex')
  expect(reading).toHaveTextContent(`Used up. Refills ${day(SOON)}.`)
})

test('each plan has jars of what is left, and what is not known now has no honey and says so', async () => {
  const told: Record<string, Limits> = {
    l: unknown(NO_PLAN),
    c: codex,
    k: claude,
    a: unknown('this CLI does not say what is left of its plan'),
  }
  const onLimits = vi.fn((id: string, _afresh: boolean) => Promise.resolve(told[id]))
  show(
    [
      provider('l', 'Local', 'openai_compat'),
      codexCli,
      provider('k', 'Claude Code', 'claude_cli'),
      provider('a', 'agy', 'agy_cli'),
    ],
    onLimits,
  )
  const honey = (button: HTMLElement) =>
    Array.from(button.querySelectorAll('.usage-stand svg'), one => !one.matches('.jar-unread'))
  await waitFor(async () => expect(await jar('Codex')).toHaveAccessibleName(/^Codex\. Week: 93% left\. /))
  expect(await jar('Codex')).toHaveTextContent('93%Week')
  expect(await jar('Codex')).toHaveTextContent('1,234.56 credits beside it')
  expect(honey(await jar('Codex'))).toEqual([true])
  // A window that has reset since has a dashed jar and a dash: not what it was, nor a zero. At 90% and more used it is said
  // to be near its limit.
  expect(await jar('Claude Code')).toHaveAccessibleName(
    `Claude Code. 5 hours: 1% left, The another_window window: not known. Near its limit. 5 hours: refills ${day(SOON)}`,
  )
  expect(await jar('Claude Code')).toHaveTextContent('1%5 hours–Limit')
  expect(honey(await jar('Claude Code'))).toEqual([true, false])
  expect(await jar('agy')).toHaveAccessibleName('agy. Its CLI names no limit, so no level')
  expect(honey(await jar('agy'))).toEqual([false])
  // A model server that says nothing of its limits is not on the shelf. Opening the page asks nobody afresh.
  expect(screen.queryByText('Local')).not.toBeInTheDocument()
  expect(onLimits.mock.calls).toEqual([
    ['l', false],
    ['c', false],
    ['k', false],
    ['a', false],
  ])
  const reading = screen.getByRole('region', { name: 'Reading' })
  expect(reading).toHaveTextContent('Claude Code has the least left: 1% of 5 hours.')
  expect(reading).not.toHaveTextContent('not read')

  // Its reading: a bar for what is known now alone, why the other is not, the time it was read (89l) and from where.
  await open('Claude Code')
  expect(
    within(reading)
      .getAllByRole('meter')
      .map(m => [m.getAttribute('aria-label'), m.getAttribute('aria-valuenow')]),
  ).toEqual([['Claude Code: 5 hours left', '1']])
  expect(reading).toHaveTextContent('Near its limit.')
  expect(reading).toHaveTextContent('Not knownFilled again since it was read.')
  expect(reading).toHaveTextContent(`Read just now (${asOf(claude.read_at!)}), from its last run`)
  await open('Codex')
  expect(reading).toHaveTextContent('Plan: pro. Read 3 min ago')
  expect(reading).toHaveTextContent('Credits: 1,234.56.')
  await open('agy')
  expect(reading).toHaveTextContent('Not known: this CLI does not say what is left of its plan')
  expect(within(reading).queryByRole('meter')).toBeNull()
  // the time of day within a day; past that, the day too
  const at = '2026-10-11T10:05:00Z'
  const clock = new Date(at).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  expect(asOf(at, Date.parse('2026-10-12T10:04:00Z'))).toBe(`as of ${clock}`)
  expect(asOf(at, Date.parse('2026-10-12T10:05:00Z'))).toBe(`as of ${dayAndTime(at)}`)
})

const week = (used: number | null, over: Partial<Limits['windows'][number]> = {}) => ({
  name: null,
  minutes: 10080,
  used_percent: used,
  resets_at: SOON,
  stale: false,
  ...over,
})

test('the honey stands by what is left; a jar used up or not known has none', async () => {
  show([codexCli], async () => ({ ...codex, windows: [week(0), week(58), week(100), week(null)] }))
  await screen.findByText(/^Week: refills/)
  const drawn = Array.from((await jar('Codex')).querySelectorAll('.usage-stand svg'))
  const levels = drawn.map(one => one.querySelector<SVGElement>('.jar-level')?.style.transform.match(/[\d.]+/)?.[0])
  // (Down from the drawing's top: the glass ends at 162.)
  expect(levels.map(level => level && Number(level).toFixed(1))).toEqual(['58.0', '118.3', undefined, undefined])
})

test('a line shows where a plan’s picks go a tier lower: past it its jar and its reading say so', async () => {
  const stepped = { ...codexCli, step_down_at: 80 }
  const { unmount } = show([stepped], async () => ({ ...codex, windows: [week(84)] }))
  await waitFor(async () =>
    expect(await jar('Codex')).toHaveAccessibleName(/^Codex\. Week: 16% left\. Picks go one tier lower\./),
  )
  expect((await jar('Codex')).querySelector('.jar-mark')).toBeInTheDocument()
  const reading = await open('Codex')
  const bar = within(reading).getByRole('meter', { name: 'Codex: Week left' })
  expect(bar).toHaveAttribute('aria-valuenow', '16')
  expect(bar).toHaveClass('usage-bar-hot')
  expect(bar.querySelector('.usage-bar-mark')).toHaveStyle({ left: '20%' })
  expect(reading).toHaveTextContent('Under 20% left: a model picked by tier on this plan is one tier lower now.')
  unmount()
  // Above it: the line, and what it is in words. A window no step down reads (one model's week) has no line.
  show([stepped], async () => ({ ...codex, windows: [week(85, { name: 'seven_day_fable' }), week(40)] }))
  await waitFor(async () =>
    expect(await jar('Codex')).toHaveAccessibleName(/^Codex\. Week: 60% left, Fable this week: 15% left\./),
  )
  expect(await jar('Codex')).not.toHaveAccessibleName(/tier lower/)
  const again = await open('Codex')
  const [plain, fable] = within(again).getAllByRole('meter')
  expect(plain).not.toHaveClass('usage-bar-hot')
  expect(plain.querySelector('.usage-bar-mark')).toHaveStyle({ left: '20%' })
  expect(fable.querySelector('.usage-bar-mark')).toBeNull()
  expect(again).toHaveTextContent('Under 20% left, at the line, a model picked by tier on this plan is one tier lower.')
})

test('a jar with no level says the real reason; only a plan whose reading failed or is missing was "not read"', async () => {
  const none = { name: 'premium requests', minutes: null, limit: 0, remaining: 0 }
  const told: Record<string, Limits> = {
    a: unknown("Copilot's answer says nothing of a limited plan"),
    b: { ...codex, credits: null, windows: [week(null, none)] },
    c: { ...codex, credits: null, windows: [week(null, { stale: true })] },
    d: unknown('not read yet'),
    e: unknown('a model server does not say what is left of a plan'),
  }
  const copilot = (id: string, name: string) => provider(id, name, 'copilot_cli')
  show(
    [
      copilot('a', 'Unlimited'),
      copilot('b', 'Free'),
      provider('c', 'Reset', 'codex_cli'),
      provider('d', 'New', 'codex_cli'),
      { ...provider('e', 'Own server', 'codex_cli'), base_url: 'http://localhost:1234/v1' },
    ],
    async id => told[id],
  )
  await waitFor(async () =>
    expect(await jar('Unlimited')).toHaveAccessibleName('Unlimited. Its CLI names no limit, so no level'),
  )
  expect(await jar('Free')).toHaveAccessibleName('Free. Premium requests: none on your plan, so no level')
  expect(await jar('Reset')).toHaveAccessibleName('Reset. Week: not known. Filled again since it was read, so no level')
  expect(await jar('New')).toHaveAccessibleName('New. Not read, so no level')
  // A CLI on a model server of your own is on no plan.
  expect(screen.queryByRole('button', { name: /^Own server/ })).toBeNull()
})

test('two limits of one name used up are each said', async () => {
  const errors = vi.spyOn(console, 'error')
  const group = { name: 'Gemini Models', resets_at: null }
  show([provider('a', 'agy', 'agy_cli')], async () => ({ ...codex, windows: [week(100, group), week(100, group)] }))
  await waitFor(async () => expect((await jar('agy')).textContent!.match(/used up/g)).toHaveLength(2))
  expect(errors).not.toHaveBeenCalled()
  errors.mockRestore()
})

test('a reading older than its window says nothing of now: no honey, no tier line, and why', async () => {
  const read_at = new Date(Date.now() - 8 * 86400000).toISOString()
  show([{ ...codexCli, step_down_at: 80 }], async () => ({ ...codex, read_at, windows: [week(90)] }))
  await waitFor(async () =>
    expect(await jar('Codex')).toHaveAccessibleName(
      'Codex. Week: not known. Read too long ago to say, so no level. 1,234.56 credits beside it',
    ),
  )
  expect((await jar('Codex')).querySelector('.jar-mark')).toBeNull()
  const reading = await open('Codex')
  expect(within(reading).queryByRole('meter')).toBeNull()
  expect(reading).toHaveTextContent('Week Not known')
  expect(reading).toHaveTextContent('Read too long ago to say.')
})

test('opening the page reads nothing afresh; "Check now" does, and a reading that fails says why', async () => {
  const onLimits = vi
    .fn()
    .mockResolvedValueOnce(unknown('not read yet'))
    .mockResolvedValueOnce(unknown('Codex did not answer within 15 seconds'))
    .mockRejectedValueOnce({ detail: 'the server is away' })
    .mockResolvedValueOnce({ ...codex, windows: [week(null, { stale: true })] })
    .mockResolvedValueOnce({ ...codex, failed: 'Codex did not answer within 15 seconds' })
  show([codexCli], onLimits)
  const reading = await open('Codex')
  // A plan never read says so, and how to have it read: the page does not start Codex by itself.
  await waitFor(() => expect(reading).toHaveTextContent('Not read yet. Check now asks it.'))
  expect(onLimits.mock.calls).toEqual([['c', false]])
  const check = () => userEvent.click(within(reading).getByRole('button', { name: 'Check now' }))
  await check()
  await waitFor(() => expect(reading).toHaveTextContent('Not known: Codex did not answer within 15 seconds'))
  await check()
  await waitFor(() => expect(reading).toHaveTextContent('Could not be read: the server is away'))
  await check()
  await waitFor(() => expect(reading).toHaveTextContent('Filled again since it was read.'))
  // A reading that fails after a good one leaves the good one, with its time, and says so beside it.
  await check()
  await waitFor(() => expect(reading).toHaveTextContent('93% left'))
  expect(reading).toHaveTextContent(
    'Could not be read just now: Codex did not answer within 15 seconds. Last read 3 min ago',
  )
  expect(await jar('Codex')).toHaveTextContent('Not read just now, last read 3 min ago')
  expect(onLimits.mock.calls.map(([, afresh]) => afresh)).toEqual([false, true, true, true, true])
})

test('"Check now" asks Claude Code too, with no short run; its own reading has the button', async () => {
  const old = 'Claude Code would not say what is left of its plan'
  const onLimits = vi.fn((id: string, afresh: boolean) =>
    Promise.resolve(id === 'k' && afresh ? { ...codex, failed: old } : unknown('not read yet')),
  )
  show([codexCli, provider('k', 'Claude Code', 'claude_cli')], onLimits)
  const reading = await open('Claude Code')
  await waitFor(() => expect(reading).toHaveTextContent('Not read yet. Check now asks it.'))
  const instead = 'a Claude Code that does not answer takes one short request on your plan'
  expect(reading).not.toHaveTextContent(instead)
  await userEvent.click(within(reading).getByRole('button', { name: 'Check now' }))
  await waitFor(() => expect(onLimits).toHaveBeenCalledTimes(4))
  expect(onLimits.mock.calls.slice(2)).toEqual([
    ['c', true],
    ['k', true],
  ])
  // One that did not say it can still be read, and what that takes is said.
  await waitFor(() => expect(reading).toHaveTextContent(`Could not be read just now: ${old}`))
  expect(reading).toHaveTextContent(instead)
})

test('one signed out or on an API key is no failure: its jar and its reading say so, and what was read before stays', async () => {
  const before = { ...claude, failed: NO_LIMITS }
  show([provider('k', 'Claude Code', 'claude_cli'), provider('b', 'Before', 'claude_cli')], id =>
    Promise.resolve(id === 'k' ? unknown(NO_LIMITS) : before),
  )
  expect(await jar('Claude Code')).toHaveAccessibleName('Claude Code. Its CLI names no limit, so no level')
  const reading = await open('Claude Code')
  expect(reading).toHaveTextContent(NO_LIMITS)
  expect(reading).not.toHaveTextContent(/Not known|Could not be read|one short request/)
  await open('Before')
  expect(reading).toHaveTextContent(`${NO_LIMITS}. Last read just now`)
  expect(reading).toHaveTextContent('1% left')
  expect(reading).not.toHaveTextContent(/Could not be read|one short request/)
})

test('one that answered and named no window is not said to be read by a request', async () => {
  show([provider('k', 'Claude Code', 'claude_cli'), provider('b', 'Before', 'claude_cli')], id =>
    Promise.resolve(id === 'k' ? unknown(SAYS_NOTHING) : { ...claude, failed: SAYS_NOTHING }),
  )
  const reading = await open('Claude Code')
  expect(reading).toHaveTextContent(`Not known: ${SAYS_NOTHING}`)
  expect(reading).not.toHaveTextContent('one short request')
  await open('Before')
  expect(reading).toHaveTextContent(`Could not be read just now: ${SAYS_NOTHING}`)
  expect(reading).not.toHaveTextContent('one short request')
})

test('a page left open shows a reading that came in the background; Check now asks only what is switched on', async () => {
  let landed = false
  const onLimits = vi.fn((_id: string, _afresh: boolean) => Promise.resolve(landed ? codex : unknown('not read yet')))
  const off = { ...provider('o', 'Off', 'agy_cli'), enabled: false }
  show([codexCli, off], onLimits, vi.fn(), 20)
  expect(await jar('Codex')).toHaveAccessibleName(/Not read/)
  landed = true
  await waitFor(async () => expect(await jar('Codex')).toHaveAccessibleName(/Week: 93% left/))
  expect(onLimits).not.toHaveBeenCalledWith(expect.anything(), true)
  await userEvent.click(screen.getByRole('button', { name: 'Check now' }))
  await waitFor(() => expect(onLimits).toHaveBeenCalledWith('c', true))
  expect(onLimits).not.toHaveBeenCalledWith('o', true)
})

test('a plan being read and a check under way say so', async () => {
  let answer = (_limits: Limits) => {}
  show([codexCli], () => new Promise<Limits>(resolve => (answer = resolve)))
  expect(await jar('Codex')).toHaveAccessibleName('Codex. Reading…')
  expect(screen.getByRole('button', { name: 'Checking…' })).toBeDisabled()
  answer(unknown('not read yet'))
  expect(await screen.findByRole('button', { name: 'Check now' })).toBeEnabled()
})

test('without a plan, or an API that says anything, there is no shelf', async () => {
  const onLimits = vi.fn(() => Promise.resolve(unknown(NO_PLAN)))
  show([provider('l', 'Local', 'openai_compat')], onLimits)
  await screen.findByText('No agent reported usage today.')
  await waitFor(() => expect(onLimits).toHaveBeenCalledWith('l', false))
  expect(screen.queryByRole('region', { name: 'What is left' })).toBeNull()
})

test('an API says its rate limits in its answers, and DeepSeek its balance when checked (73)', async () => {
  const window = {
    name: 'requests',
    minutes: 1,
    used_percent: null,
    resets_at: SOON,
    stale: false,
    limit: 50,
    remaining: 48,
  }
  const api: Limits = {
    ...unknown(''),
    unknown: null,
    read_at: new Date().toISOString(),
    source: 'its last answer',
    windows: [window, { ...window, name: 'tokens', limit: 8000, stale: true }],
  }
  const balance: Limits = {
    ...unknown(''),
    unknown: null,
    read_at: new Date().toISOString(),
    credits: { balance: '110.00 CNY', has_credits: true, unlimited: null },
  }
  const told: Record<string, Limits> = { a: api, d: balance, l: unknown(NO_PLAN) }
  const onLimits = vi.fn((id: string, _afresh: boolean) => Promise.resolve(told[id]))
  const onModels = vi.fn()
  show(
    [
      provider('a', 'Claude API', 'anthropic'),
      provider('d', 'DeepSeek', 'openai_compat'),
      provider('l', 'Local', 'openai_compat'),
    ],
    onLimits,
    onModels,
  )
  const at = new Date(SOON).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
  const list = await screen.findByRole('list', { name: 'What the APIs say' })
  // a model server that says nothing of itself has no line
  const [first, second, ...more] = within(list).getAllByRole('listitem')
  expect(more).toEqual([])
  expect(first).toHaveTextContent(
    `Claude API requests 48/50 left this minute, resets ${at} · tokens: 8000 a minute, stale — it says again in its next run, read just now`,
  )
  expect(second).toHaveTextContent('DeepSeek 110.00 CNY of balance left, read just now')
  await userEvent.click(within(second).getByRole('button', { name: 'Set the limit of DeepSeek in Models' }))
  expect(onModels).toHaveBeenCalledWith('d')
  // "Check now" asks the server for each: it asks DeepSeek, and no API a turn
  await userEvent.click(screen.getByRole('button', { name: 'Check now' }))
  await waitFor(() => expect(onLimits).toHaveBeenCalledTimes(6))
  expect(onLimits.mock.calls.slice(3).map(([, afresh]) => afresh)).toEqual([true, true, true])
  // only what was said: no limit said, no "of"
  expect(apiLine({ ...api, windows: [{ ...window, limit: null, minutes: null }] })).toBe(
    `requests 48 left now, resets ${at}`,
  )
  expect(apiLine({ ...api, windows: [] })).toBe('not known')
})

test('what a plan’s credits do is said: beside it, unlimited, or in use since a limit was used up; none of none', async () => {
  const at = async (used: number, credits: Limits['credits']) => {
    const { unmount } = show([codexCli], async () => ({ ...codex, windows: [week(used)], credits }))
    await screen.findByText(/^Week(:| used up,) refills/)
    const name = (await jar('Codex')).getAttribute('aria-label')!
    const reading = (await open('Codex')).textContent!
    unmount()
    return [name, reading]
  }
  const [free, freely] = await at(40, { balance: null, has_credits: null, unlimited: true })
  expect(free).toContain('Unlimited credits beside it')
  expect(freely).toContain('Its credits are unlimited.')
  const [on, using] = await at(100, { balance: '15476.37', has_credits: true, unlimited: false })
  expect(on).toContain('On credits: 15,476.37 left')
  expect(using).toContain('It runs on credits: 15,476.37 left. A limit is used up, and what runs now spends them.')
  const [none] = await at(100, { balance: '0', has_credits: false, unlimited: false })
  expect(none).not.toMatch(/credits/i)
  // said to have some, with none left: nothing goes on with them
  const [spent] = await at(100, { balance: '0', has_credits: true, unlimited: false })
  expect(spent).not.toMatch(/on credits/i)
})

test('how long ago a reading was made is said in minutes, hours, days, then its date', () => {
  expect(readAgo('2026-10-11T10:00:00Z', Date.parse('2026-10-11T12:30:00Z'))).toBe('read 2 h ago')
  // A reading kept across restarts can be old: days, and past a week the day it was.
  expect(readAgo('2026-10-11T10:00:00Z', Date.parse('2026-10-12T09:59:00Z'))).toBe('read 23 h ago')
  expect(readAgo('2026-10-11T10:00:00Z', Date.parse('2026-10-12T10:00:00Z'))).toBe('read 1 day ago')
  expect(readAgo('2026-10-11T10:00:00Z', Date.parse('2026-10-17T12:00:00Z'))).toBe('read 6 days ago')
  expect(readAgo('2026-10-11T10:00:00Z', Date.parse('2026-10-18T10:00:00Z'))).toBe(
    `read on ${day('2026-10-11T10:00:00Z')}`,
  )
})

test('why an agent failed is said in plain words only where its provider said why', () => {
  const failed = { provider_name: 'Codex', failure: 'rate_limited', failure_resets_at: SOON } as const
  expect(failureText(failed)).toBe(`Codex: limit reached, resets ${dayAndTime(SOON)}`)
  expect(failureText({ ...failed, failure_resets_at: null })).toBe('Codex: limit reached')
  expect(failureText({ provider_name: 'Paid', failure: 'credits_exhausted', failure_resets_at: null })).toBe(
    'Paid: out of credits',
  )
  expect(failureText({ provider_name: null, failure: 'cli_crashed', failure_resets_at: null })).toBe(
    'Its provider: the CLI stopped without finishing',
  )
  expect(failureText({ provider_name: 'Codex', failure: 'empty_output', failure_resets_at: null })).toBe(
    'Codex: it ended without an answer',
  )
  expect(failureText({ provider_name: 'Codex', failure: 'other', failure_resets_at: null })).toBeNull()
  expect(failureText({ provider_name: 'Codex', failure: null, failure_resets_at: null })).toBeNull()
})
