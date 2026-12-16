import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Board, Budget } from '../api/types'
import { Composer } from '../chat/Composer'
import { renderApp } from '../shell/appHarness'
import { NotificationBell } from '../shell/NotificationBell'
import { resetStoreForTests } from '../state/store'
import { BudgetPill, BudgetSection } from './Budget'

afterEach(() => resetStoreForTests())

const spend = (over: Partial<Budget> = {}): Budget => ({
  budget: 12,
  currency: 'USD',
  spent: 10.5,
  share: 0.875,
  warn: true,
  over: false,
  at_least: false,
  unpriced_runs: 0,
  currencies: ['USD'],
  ...over,
})
// Prices in two currencies: none is added to another, the budget held for each on its own; the nearest is said.
const two = { currency: 'EUR', currencies: ['EUR', 'USD'] }
const under = spend({ spent: 6, share: 0.5, warn: false })

test('the top bar’s pill shows only near the budget: from 80% on, rounded down - by the currency nearest it; it opens Usage', async () => {
  const onOpen = vi.fn()
  const pill = () => screen.getByRole('button', { name: /^Budget / })
  const { rerender } = render(<BudgetPill budget={under} onOpen={onOpen} />)
  expect(screen.queryByRole('button')).toBeNull()
  rerender(<BudgetPill budget={null} onOpen={onOpen} />)
  expect(screen.queryByRole('button')).toBeNull()
  rerender(<BudgetPill budget={spend()} onOpen={onOpen} />)
  expect(pill()).toHaveAccessibleName('Budget 87%')
  expect(pill()).toHaveTextContent(/^ ?87%$/)
  expect(pill()).toHaveAccessibleDescription('KOLONİ has used 87% of its monthly budget. Opens Usage.')
  await userEvent.click(pill())
  expect(onOpen).toHaveBeenCalledTimes(1)
  rerender(<BudgetPill budget={spend({ spent: 11.99, share: 0.9999 })} onOpen={onOpen} />)
  expect(pill()).toHaveAccessibleName('Budget 99%')
  rerender(<BudgetPill budget={spend({ spent: 13, share: 13 / 12, over: true })} onOpen={onOpen} />)
  // Over it, in sight and in its name alike.
  expect(pill()).toHaveTextContent(/^ ?over · 108%$/)
  expect(pill()).toHaveAccessibleName('Budget over · 108%')
  expect(pill()).toHaveAccessibleDescription(
    /used 108% of its monthly budget: a new message asks before its work starts/,
  )
  // A part of it is only the least it cost; 0.29 is 29%, though 0.29 * 100 is 28.999…
  rerender(<BudgetPill budget={spend({ spent: 3.48, share: 0.29, warn: true, at_least: true })} onOpen={onOpen} />)
  expect(pill()).toHaveAccessibleDescription(/KOLONİ has used at least 29% of its monthly budget/)
  // Prices in two currencies: the share of the one nearest the budget, named; under 80% in each, no pill.
  rerender(<BudgetPill budget={spend({ ...two, spent: 16, share: 16 / 12, over: true })} onOpen={onOpen} />)
  expect(pill()).toHaveAccessibleName('Budget over · 133%')
  expect(pill()).toHaveAccessibleDescription(
    'KOLONİ has used 133% of its monthly budget in EUR (held for each currency on its own): a new message asks before its work starts. Opens Usage.',
  )
  rerender(<BudgetPill budget={spend({ ...two, spent: 6, share: 0.5, warn: false })} onOpen={onOpen} />)
  expect(screen.queryByRole('button')).toBeNull()
})

test('Usage shows this month’s spend against the budget, a bar and its numbers; unpriced turns said apart', () => {
  const { rerender } = render(<BudgetSection budget={spend({ unpriced_runs: 2 })} />)
  const bar = screen.getByRole('meter', { name: 'Monthly budget used' })
  expect(bar).toHaveAttribute('aria-valuenow', '10.5')
  expect(bar).toHaveAttribute('aria-valuemax', '12')
  // Ten cells, a tenth each: 8.75 of them spent - eight full, one light, one empty; said in words beside them.
  // (its tone and fill: "honey full")
  const cells = () =>
    Array.from(bar.querySelectorAll('.cell'), cell =>
      Array.from(cell.classList)
        .filter(name => name !== 'cell' && name !== 'cell-big')
        .map(name => name.slice('cell-'.length))
        .join(' '),
    )
  // (at 80% and more, what is left has a red-orange rim)
  expect(cells()).toEqual([...Array(8).fill('honey full'), 'honey soft', 'warn none'])
  expect(bar.querySelector('.cell')).toHaveAttribute('title', 'A tenth of the budget, 1.2 USD: spent')
  expect(
    screen.getByText(/Each cell is a tenth of it\. Once all are full, new work waits for your word/),
  ).toBeInTheDocument()
  expect(screen.getByText(/≈ 10\.50 USD of 12 USD/)).toBeInTheDocument()
  expect(screen.getByText(/87% used/)).toBeInTheDocument()
  expect(screen.getByText(/2 messages this month ran on a model with no price/)).toBeInTheDocument()
  expect(screen.queryByText(/a new message asks/)).toBeNull()
  // Over it, what that means is in sight here, where the top bar's pill leads.
  rerender(<BudgetSection budget={spend({ spent: 13, share: 13 / 12, over: true })} />)
  expect(screen.getByText(/used 108% of its monthly budget: a new message asks before its work starts/)).toBeVisible()
  // Over it, every cell is full and red-orange; the meter says its most, the words the rest.
  expect(cells()).toEqual(Array(10).fill('warn full'))
  expect(bar).toHaveAttribute('aria-valuenow', '12')
  rerender(<BudgetSection budget={spend(two)} />)
  expect(screen.getByRole('meter', { name: 'Monthly budget used' })).toHaveAttribute('aria-valuenow', '10.5')
  expect(screen.getByText(/≈ 10\.50 EUR of 12 EUR/)).toBeInTheDocument()
  expect(
    screen.getByText(
      'Your prices are in more than one currency: the budget is held for each on its own - EUR’s spend, the nearest it, is shown.',
    ),
  ).toBeVisible()
  rerender(<BudgetSection budget={spend({ at_least: true })} />)
  expect(screen.getByText(/≥ 10\.50 USD of 12 USD/)).toBeInTheDocument()
  expect(screen.getByRole('meter', { name: 'Monthly budget used' })).toHaveAttribute(
    'aria-valuetext',
    'at least 87% used',
  )
  // Read here, set in the project's settings.
  const onSettings = vi.fn()
  rerender(<BudgetSection budget={spend()} onSettings={onSettings} />)
  screen.getByRole('button', { name: 'Change in Settings →' }).click()
  expect(onSettings).toHaveBeenCalledTimes(1)
  rerender(<BudgetSection budget={spend({ budget: null, share: null, warn: false })} />)
  expect(screen.queryByRole('region', { name: /^This month’s budget/ })).toBeNull()
})

test('the monthly budget is set and taken away in Limits and money, an amount above zero or nothing - KOLONİ’s (0.1.11)', async () => {
  const onSave = vi.fn().mockResolvedValue(undefined)
  const { unmount } = renderApp(onSave, {}, { section: 'limits' })
  const field = screen.getByLabelText('Monthly budget')
  expect(field).toHaveAccessibleDescription(
    /For this calendar month’s messages, in every project and in chats with no folder\. In the currency of your prices .* At 80% you are told\. At 100% a new message asks before its work starts/,
  )
  for (const wrong of ['0', '-5', 'ten']) {
    await userEvent.clear(field)
    await userEvent.type(field, wrong)
    expect(field).toBeInvalid()
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled()
  }
  await userEvent.clear(field)
  await userEvent.type(field, '12,5')
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenCalledWith({ monthly_budget: 12.5 })
  unmount()
  const { unmount: again } = renderApp(onSave, { monthly_budget: 12.5 }, { section: 'limits' })
  expect(screen.getByLabelText('Monthly budget')).toHaveValue('12.5')
  again()
  // With the spend read, its currency is named.
  const { unmount: third } = renderApp(onSave, { monthly_budget: 12.5 }, { section: 'limits', spend: spend() })
  expect(screen.getByLabelText('Monthly budget')).toHaveAccessibleDescription(/ - now USD\./)
  await userEvent.clear(screen.getByLabelText('Monthly budget'))
  await userEvent.click(screen.getByRole('button', { name: 'Save' }))
  expect(onSave).toHaveBeenLastCalledWith({ monthly_budget: null })
  third()
  // With prices in two currencies, where it is set it says each is held on its own.
  renderApp(onSave, { monthly_budget: 12.5 }, { section: 'limits', spend: spend(two) })
  expect(screen.getByLabelText('Monthly budget')).toHaveAccessibleDescription(
    / - now EUR and USD, the budget held for each on its own\. At 80% you are told\./,
  )
})

test('over the budget a message waits for the user’s word: Go on sends it over, Cancel keeps it', async () => {
  const onSend = vi
    .fn()
    .mockRejectedValueOnce(new ApiError(409, "KOLONİ is over this month's budget (13 of 12 USD): say to go on over it"))
  const props = {
    running: false,
    permissionMode: 'auto_edit' as const,
    onSend,
    onStop: vi.fn(),
    onPermissionMode: vi.fn(),
  }
  render(<Composer {...props} />)
  const box = screen.getByLabelText('Message')
  await userEvent.type(box, 'more{Enter}')
  const card = screen.getByRole('group', { name: 'Over this month’s budget' })
  expect(card).toHaveTextContent('Over this month’s budget. Send it anyway?')
  expect(screen.getByRole('button', { name: 'Go on anyway' })).toHaveFocus()
  expect(screen.queryByText(/say to go on over it/)).toBeNull()
  await userEvent.click(screen.getByRole('button', { name: 'Cancel' }))
  expect(screen.queryByRole('group', { name: 'Over this month’s budget' })).toBeNull()
  expect(box).toHaveFocus()
  expect(box).toHaveValue('more')
  onSend.mockRejectedValueOnce(new ApiError(409, "KOLONİ is over this month's budget"))
  await userEvent.type(box, '{Enter}')
  onSend.mockResolvedValueOnce(undefined)
  await userEvent.click(screen.getByRole('button', { name: 'Go on anyway' }))
  expect(onSend).toHaveBeenLastCalledWith('more', false, true)
  expect(box).toHaveValue('')
  expect(screen.queryByRole('group', { name: 'Over this month’s budget' })).toBeNull()
})

test('reaching 80% is said once on the bell, whose Open goes to Usage', async () => {
  const board: Board = { backlog_waiting: 0, limit: null, running: 0, conversations: [], conflicts: [] }
  const onUsage = vi.fn()
  const bellIn = document.body.appendChild(document.createElement('span'))
  const bell = (budget: Budget | null) => (
    <NotificationBell board={board} budget={budget} shownId={null} onOpen={vi.fn()} onUsage={onUsage} bellIn={bellIn} />
  )
  const { rerender, container } = render(bell(null))
  const live = container.querySelector('[aria-live="polite"]') as HTMLElement
  // The first reading is how things stand, not news.
  rerender(bell(under))
  expect(live).toBeEmptyDOMElement()
  expect(bellIn).toBeEmptyDOMElement()
  rerender(bell(spend()))
  expect(live).toHaveTextContent('KOLONİ has used 87% of its monthly budget')
  rerender(bell(spend({ spent: 11, share: 11 / 12 })))
  await userEvent.click(screen.getByRole('button', { name: 'Notifications, 1 new' }))
  const list = screen.getByRole('dialog', { name: 'Recent notifications' })
  expect(within(list).getAllByRole('listitem')).toHaveLength(1)
  expect(list).toHaveTextContent('KOLONİ has used 87% of its monthly budget')
  await userEvent.click(within(list).getByRole('button', { name: 'Open' }))
  expect(onUsage).toHaveBeenCalled()
  expect(document.querySelector('.toast')).toBeNull()
})
