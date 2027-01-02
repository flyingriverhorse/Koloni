import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import type { Board, Limits, Provider } from '../api/types'
import { NotificationBell } from '../shell/NotificationBell'
import { leftNow, type Near, nearWords } from './limitsText'
import { PlanUse } from './PlanUse'

const provider = (id: string, name: string, kind: Provider['kind']) => ({ id, name, kind }) as Provider
const reading = (windows: Limits['windows'], read_at = new Date().toISOString()): Limits => ({
  unknown: null,
  read_at,
  source: null,
  plan: null,
  windows,
  credits: null,
})
const claude = reading(
  [
    { name: 'five_hour', minutes: 300, used_percent: 42.4, resets_at: null, stale: false },
    { name: 'seven_day', minutes: 10080, used_percent: 93, resets_at: null, stale: false },
  ],
  new Date(Date.now() - 4 * 3600000).toISOString(),
)
const codex = reading([{ name: null, minutes: 300, used_percent: 8, resets_at: null, stale: false }])
const providers = [
  provider('l', 'Local', 'openai_compat'),
  provider('k', 'Claude Code', 'claude_cli'),
  provider('c', 'Codex', 'codex_cli'),
]

test('each plan with a reading shows what is left of the window with the least left, in one button; its panel says each in words, and opens Usage', async () => {
  const told: Record<string, Limits> = { k: claude, c: codex }
  const onLimits = vi.fn((id: string) => Promise.resolve(told[id]))
  const onOpen = vi.fn()
  render(<PlanUse providers={providers} onLimits={onLimits} every={60000} onOpen={onOpen} />)
  const button = await screen.findByRole('button', {
    name: 'Left on your plans: Claude Code 7% left this week; Codex 92% left of 5 hours',
  })
  expect(button).toHaveTextContent('Claude Code7%Codex92%')
  // Only the CLIs are asked; an API key has no plan to read.
  expect(onLimits.mock.calls.map(([id]) => id).sort()).toEqual(['c', 'k'])
  await userEvent.click(button)
  // How old the reading is goes in the panel, as the Models card says it.
  const panel = screen.getByRole('dialog', { name: 'What is left' })
  expect(
    within(panel)
      .getAllByRole('listitem')
      .map(li => li.textContent),
  ).toEqual(['Claude Code7% left this weekread 4 h ago', 'Codex92% left of 5 hoursread just now'])
  expect(onOpen).not.toHaveBeenCalled()
  await userEvent.click(within(panel).getByRole('button', { name: 'Open Usage' }))
  expect(onOpen).toHaveBeenCalledOnce()
})

test('a plan with no reading, a stale window, one read longer ago than it lasts or a failed read shows nothing - never a made-up 0%', async () => {
  const told: Record<string, Limits> = {
    k: { ...reading([]), unknown: 'not read yet' },
    c: reading([{ name: null, minutes: 300, used_percent: null, resets_at: null, stale: true }]),
    o: reading(
      [{ name: null, minutes: 300, used_percent: 40, resets_at: null, stale: false }],
      new Date(Date.now() - 6 * 3600000).toISOString(),
    ),
  }
  const onLimits = vi.fn((id: string) => (id in told ? Promise.resolve(told[id]) : Promise.reject(new Error('no'))))
  const { container } = render(
    <PlanUse
      providers={[...providers, provider('a', 'agy', 'agy_cli'), provider('o', 'Old', 'codex_cli')]}
      onLimits={onLimits}
      every={60000}
      onOpen={() => {}}
    />,
  )
  expect(onLimits).toHaveBeenCalledTimes(4)
  // Every answer has come and been drawn.
  await act(() => new Promise(done => setTimeout(done, 0)))
  expect(container).toBeEmptyDOMElement()
})

test('a week fuller than its 5 hours is what the bar shows (B-48: "Codex 0%" while 84% of the week was left)', async () => {
  const both = reading([
    { name: null, minutes: 300, used_percent: 0, resets_at: null, stale: false },
    { name: null, minutes: 10080, used_percent: 16, resets_at: null, stale: false },
  ])
  render(
    <PlanUse
      providers={[provider('c', 'Codex', 'codex_cli')]}
      onLimits={() => Promise.resolve(both)}
      every={60000}
      onOpen={() => {}}
    />,
  )
  expect(await screen.findByRole('button', { name: 'Left on your plans: Codex 84% left this week' })).toHaveTextContent(
    'Codex84%',
  )
})

test('another plan with no 5 hours shows the window it has, named in the label', async () => {
  const week = reading([{ name: 'weekly', minutes: 10080, used_percent: 61, resets_at: null, stale: false }])
  render(
    <PlanUse
      providers={[provider('a', 'agy', 'agy_cli')]}
      onLimits={() => Promise.resolve(week)}
      every={60000}
      onOpen={() => {}}
    />,
  )
  expect(await screen.findByRole('button', { name: 'Left on your plans: agy 39% left this week' })).toHaveTextContent(
    'agy39%',
  )
})

test('a plan with 20% left or less is marked to be shown in the warning colour; one with more is not', async () => {
  const told: Record<string, Limits> = {
    k: reading([{ name: null, minutes: 300, used_percent: 79.4, resets_at: null, stale: false }]),
    c: reading([{ name: null, minutes: 300, used_percent: 80, resets_at: null, stale: false }]),
  }
  render(<PlanUse providers={providers} onLimits={id => Promise.resolve(told[id])} every={60000} onOpen={() => {}} />)
  const button = await screen.findByRole('button', { name: /^Left on your plans: Claude Code 21%.*Codex 20%/ })
  expect(Array.from(button.querySelectorAll('.plan-use-hot'), meter => meter.textContent)).toEqual(['Codex20%'])
})

test('a plan used up that its credits carry on says so in the top bar, how many are left in its panel; one without credits does not', async () => {
  const week = (credits: Limits['credits']) => ({
    ...reading([{ name: null, minutes: 10080, used_percent: 100, resets_at: null, stale: false }]),
    credits,
  })
  const told: Record<string, Limits> = {
    c: week({ balance: '15476.37', has_credits: true, unlimited: false }),
    k: week({ balance: '0', has_credits: false, unlimited: false }),
  }
  render(<PlanUse providers={providers} onLimits={id => Promise.resolve(told[id])} every={60000} onOpen={() => {}} />)
  const button = await screen.findByRole('button', {
    name: 'Left on your plans: Claude Code 0% left this week; Codex 0% left this week, on credits: 15,476.37 left',
  })
  // (In sight without its number: the bar keeps to one line.)
  expect(button.textContent).toBe('Claude Code0%Codexon credits')
  await userEvent.click(button)
  expect(screen.getByRole('dialog')).toHaveTextContent('Codex0% left this week, on credits: 15,476.37 left')
})

test('a window at 90% or more is told as near its limit; a stale one, or one of no known share, never is', async () => {
  const told: Record<string, Limits> = {
    k: reading([
      { name: 'five_hour', minutes: 300, used_percent: 91.4, resets_at: '2026-10-25T18:10:00Z', stale: false },
      { name: 'seven_day', minutes: 10080, used_percent: 95, resets_at: null, stale: true },
    ]),
    c: reading([{ name: null, minutes: 300, used_percent: null, resets_at: null, stale: false }]),
  }
  const onNear = vi.fn()
  render(
    <PlanUse
      providers={providers}
      onLimits={id => Promise.resolve(told[id])}
      every={60000}
      onOpen={() => {}}
      onNear={onNear}
    />,
  )
  await screen.findByRole('button', { name: /^Left on your plans: Claude Code 9%/ })
  // (the button shows before the effect that tells onNear has run: wait for the call, not the button)
  await waitFor(() =>
    expect(onNear).toHaveBeenLastCalledWith([
      {
        key: 'k five_hour',
        resets_at: '2026-10-25T18:10:00Z',
        text: expect.stringMatching(/^Claude Code is near its limit: 9% left of 5 hours, resets /),
      },
    ]),
  )
})

test('a window told of near its limit is told of again once it is used up', async () => {
  const five = { name: null, minutes: 300, resets_at: '2026-10-25T18:10:00Z', stale: false }
  const keys = new Set<string>()
  for (const used_percent of [90, 100]) {
    const { unmount } = render(
      <PlanUse
        providers={providers}
        onLimits={() => Promise.resolve(reading([{ ...five, used_percent }]))}
        every={60000}
        onOpen={() => {}}
        onNear={near => near.slice(0, 1).forEach(one => keys.add(one.key))}
      />,
    )
    await waitFor(() => expect(keys.size).toBe(used_percent === 90 ? 1 : 2))
    unmount()
  }
})

test('a window used up is at its limit, no longer near it', () => {
  const week = { name: null, minutes: 10080, used_percent: 100, resets_at: null, stale: false }
  expect(nearWords('Codex', week)).toBe('Codex is at its limit: 0% left of the week')
})

test('near its limit is said on the bell once for each time its window resets, and Open goes to Usage', async () => {
  const board: Board = { backlog_waiting: 0, limit: null, running: 0, conversations: [], conflicts: [] }
  const onUsage = vi.fn()
  const near = (resets_at: string | null): Near[] => [
    { key: 'k five_hour', resets_at, text: `Claude Code is near its limit (${resets_at})` },
  ]
  const bellIn = document.body.appendChild(document.createElement('span'))
  const bell = (shown: Near[]) => (
    <NotificationBell board={board} near={shown} shownId={null} onOpen={vi.fn()} onUsage={onUsage} bellIn={bellIn} />
  )
  const { rerender, container } = render(bell([]))
  rerender(bell(near('2026-10-25T18:10:00Z')))
  expect(container.querySelector('[aria-live="polite"]')).toHaveTextContent(
    'Claude Code is near its limit (2026-10-25T18:10:00Z)',
  )
  const button = screen.getByRole('button', { name: 'Notifications, 1 new' })
  await userEvent.click(button)
  await userEvent.click(screen.getByRole('button', { name: 'Open' }))
  expect(onUsage).toHaveBeenCalled()
  // read again, the same window - or its reset said a few minutes apart - is not said again
  rerender(bell(near('2026-10-25T18:10:00Z')))
  rerender(bell(near('2026-10-25T18:14:00Z')))
  expect(button).toHaveAccessibleName('Notifications')
  // the next window, near again, is
  rerender(bell(near('2026-10-25T23:10:00Z')))
  expect(button).toHaveAccessibleName('Notifications, 1 new')
  await userEvent.click(button)
  expect(
    within(screen.getByRole('dialog', { name: 'Recent notifications' })).getAllByRole('listitem')[0],
  ).toHaveTextContent('Claude Code is near its limit (2026-10-25T23:10:00Z)')
})

test('K-claude-hesap: two Claude Code accounts side by side each say their own name', async () => {
  const long = 'Claude Code - the work account of the team'
  render(
    <PlanUse
      providers={[provider('a', long, 'claude_cli'), provider('b', 'Home', 'claude_cli')]}
      onLimits={() => Promise.resolve(codex)}
      every={60000}
      onOpen={() => {}}
    />,
  )
  const button = await screen.findByRole('button', {
    name: `Left on your plans: ${long} 92% left of 5 hours; Home 92% left of 5 hours`,
  })
  expect(button).toHaveTextContent(`${long}92%Home92%`)
  expect(screen.getByText(long)).toHaveClass('plan-use-name') // (cut with an ellipsis by the theme where long)
})

test('what is left is known only while its reading holds: not one that reset, said nothing, or is older than its window', () => {
  const at = Date.parse('2026-12-26T12:00:00Z')
  const ago = (hours: number) => new Date(at - hours * 3600000).toISOString()
  const window = { name: null, minutes: 300, used_percent: 41.6, resets_at: null, stale: false }
  const left = (over: Partial<Limits['windows'][number]>, read_at: string | null = ago(1)) => {
    const w = { ...window, ...over }
    return leftNow(w, { ...reading([w]), read_at }, at)
  }
  expect(left({})).toBe(58)
  expect(left({ used_percent: 130 })).toBe(0)
  expect(left({ stale: true })).toBeNull()
  expect(left({ used_percent: null })).toBeNull()
  expect(left({}, null)).toBeNull()
  expect(left({}, ago(4.9))).toBe(58)
  expect(left({}, ago(5))).toBeNull()
  // one whose length was not said holds for a day; one read by itself, by its own time (B-74)
  expect(left({ minutes: null }, ago(23))).toBe(58)
  expect(left({ minutes: null }, ago(24))).toBeNull()
  expect(left({ read_at: ago(1) }, ago(9))).toBe(58)
  expect(leftNow(window, { ...reading([window], ago(1)), unknown: 'not read yet' }, at)).toBeNull()
})
