import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'
import { ApiError } from '../api/client'
import type { Board, Budget } from '../api/types'
import { Composer } from '../chat/Composer'
import { renderApp } from '../shell/appHarness'
import { NotificationBell } from '../shell/NotificationBell'
import { resetStoreForTests } from '../state/store'
import { BudgetPill } from './Budget'
import { UsagePage } from './UsagePage'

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
const noWork = () => Promise.resolve({ by_model: [], by_conversation: [], by_start: [], by_day: [] })
const under = spend({ spent: 6, share: 0.5, warn: false })

test('the top bar’s pill shows only near the budget: from 80% on, what is left, never 0% while under it - by the currency nearest it; it opens Usage', async () => {
  const onOpen = vi.fn()
  const pill = () => screen.getByRole('button', { name: /^Budget / })
  const { rerender } = render(<BudgetPill budget={under} onOpen={onOpen} />)
  expect(screen.queryByRole('button')).toBeNull()
  rerender(<BudgetPill budget={null} onOpen={onOpen} />)
  expect(screen.queryByRole('button')).toBeNull()
  rerender(<BudgetPill budget={spend()} onOpen={onOpen} />)
  expect(pill()).toHaveAccessibleName('Budget 13% left')
  expect(pill()).toHaveTextContent(/^ ?13% left$/)
  expect(pill()).toHaveAccessibleDescription('KOLONİ has 13% of its monthly budget left. Opens Usage.')
  await userEvent.click(pill())
  expect(onOpen).toHaveBeenCalledTimes(1)
  rerender(<BudgetPill budget={spend({ spent: 11.99, share: 0.9999 })} onOpen={onOpen} />)
  expect(pill()).toHaveAccessibleName('Budget 1% left')
  rerender(<BudgetPill budget={spend({ spent: 13, share: 13 / 12, over: true })} onOpen={onOpen} />)
  // Over it, in sight and in its name alike.
  expect(pill()).toHaveTextContent(/^ ?8% over$/)
  expect(pill()).toHaveAccessibleName('Budget 8% over')
  expect(pill()).toHaveAccessibleDescription(
    /KOLONİ is 8% over its monthly budget: a new message asks before its work starts/,
  )
  // Spent to the last cent: nothing is left, and it asks.
  rerender(<BudgetPill budget={spend({ spent: 12, share: 1, over: true })} onOpen={onOpen} />)
  expect(pill()).toHaveAccessibleName('Budget 0% left')
  expect(pill()).toHaveAccessibleDescription(/has 0% of its monthly budget left: a new message asks/)
  // A part of it is only the least it cost, so the most that is left; 0.29 leaves 71%, though 0.29 * 100 is 28.999…
  rerender(<BudgetPill budget={spend({ spent: 3.48, share: 0.29, warn: true, at_least: true })} onOpen={onOpen} />)
  expect(pill()).toHaveAccessibleDescription(/KOLONİ has at most 71% of its monthly budget left/)
  // Prices in two currencies: the share of the one nearest the budget, named; under 80% in each, no pill.
  rerender(<BudgetPill budget={spend({ ...two, spent: 16, share: 16 / 12, over: true })} onOpen={onOpen} />)
  expect(pill()).toHaveAccessibleName('Budget 33% over')
  expect(pill()).toHaveAccessibleDescription(
    'KOLONİ is 33% over its monthly budget in EUR (held for each currency on its own): a new message asks before its work starts. Opens Usage.',
  )
  rerender(<BudgetPill budget={spend({ ...two, spent: 6, share: 0.5, warn: false })} onOpen={onOpen} />)
  expect(screen.queryByRole('button')).toBeNull()
})

test('Usage has the month’s budget as a jar of what is left, and all of it in its reading; unpriced messages said apart', async () => {
  const onSettings = vi.fn()
  const page = (budget: Budget) => (
    <UsagePage project={null} projects={[]} onLoad={noWork} onOpen={vi.fn()} budget={budget} onSettings={onSettings} />
  )
  const { rerender } = render(page(spend({ unpriced_runs: 2 })))
  const jar = () => screen.getByRole('button', { name: /budget/i })
  const reading = () => screen.getByRole('region', { name: 'Reading' })
  expect(jar()).toHaveAccessibleName(/^Monthly budget\. 1\.50 of 12 USD left\. Near its limit\. of 12 USD, .+$/)
  expect(jar()).toHaveTextContent('1.50USD left')
  await userEvent.click(jar())
  expect(reading()).toHaveTextContent('1.50 USD left this month')
  expect(reading()).toHaveTextContent('≈ 10.50 USD spent of 12 USD')
  expect(reading()).toHaveTextContent('Once the jar is empty, new work waits for your word.')
  expect(reading()).toHaveTextContent('2 messages this month ran on a model with no price')
  expect(screen.getByRole('meter', { name: 'Monthly budget left' })).toHaveAttribute('aria-valuenow', '12.5')
  // Read here, set in the project's settings.
  await userEvent.click(screen.getByRole('button', { name: 'Change in Settings' }))
  expect(onSettings).toHaveBeenCalledTimes(1)
  // Over it: an empty jar, by how much, and what that means - here, and in the page's sentence.
  rerender(page(spend({ spent: 13, share: 13 / 12, over: true })))
  expect(jar()).toHaveAccessibleName('Monthly budget. 0.00 of 12 USD left. Over by 1.00 USD. New work asks you first')
  expect(jar()).toHaveTextContent('0USD left')
  expect(reading()).toHaveTextContent('Over this month’s budget by 1.00 USD')
  expect(reading()).toHaveTextContent('The budget is spent: a new message asks before its work starts.')
  expect(screen.getByRole('meter', { name: 'Monthly budget left' })).toHaveAttribute('aria-valuenow', '0')
  await userEvent.click(screen.getByRole('button', { name: '‹ Summary' }))
  expect(reading()).toHaveTextContent('This month’s budget is spent: new work asks you first.')
  // By next to nothing, or by nobody knows how much: never "0.00".
  rerender(page(spend({ spent: 12.00001, share: 1.000001, over: true })))
  expect(jar()).toHaveTextContent('Over by less than 0.0001 USD')
  rerender(page(spend({ spent: 12.00001, share: 1.000001, over: true, at_least: true })))
  expect(jar()).toHaveTextContent('Over, by how much is not known')
  rerender(page(spend({ spent: 11.99999, share: 0.999999, at_least: true })))
  expect(jar()).toHaveTextContent('≤ 0.0001USD left')
  // A spend known only in part is the least it was: what is left is the most.
  rerender(page(spend({ at_least: true })))
  expect(jar()).toHaveAccessibleName(/^Monthly budget\. at most 1\.50 of 12 USD left/)
  expect(jar()).toHaveTextContent('≤ 1.50USD left')
  // Prices in two currencies: the budget is held for each, the nearest it shown.
  rerender(page(spend(two)))
  await userEvent.click(jar())
  expect(reading()).toHaveTextContent('1.50 EUR left this month')
  expect(reading()).toHaveTextContent('the budget is held for each on its own. EUR’s spend, the nearest it, is shown.')
})

test('without a budget there is a dashed jar to set one, where work has a price; with no price there is none', async () => {
  const none = spend({ budget: null, share: null, warn: false })
  const onSettings = vi.fn()
  const page = (budget: Budget) => (
    <UsagePage project={null} projects={[]} onLoad={noWork} onOpen={vi.fn()} budget={budget} onSettings={onSettings} />
  )
  const { rerender } = render(page(none))
  await userEvent.click(screen.getByRole('button', { name: /^No monthly budget\. set one/ }))
  expect(screen.getByText('No monthly budget is set')).toBeVisible()
  await userEvent.click(screen.getByRole('button', { name: 'Set one in Settings' }))
  expect(onSettings).toHaveBeenCalled()
  rerender(page({ ...none, spent: 0, currencies: [] }))
  expect(screen.queryByRole('region', { name: 'What is left' })).toBeNull()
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
    permissionMode: 'full_auto' as const,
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
  expect(live).toHaveTextContent('KOLONİ has 13% of its monthly budget left')
  rerender(bell(spend({ spent: 11, share: 11 / 12 })))
  await userEvent.click(screen.getByRole('button', { name: 'Notifications, 1 new' }))
  const list = screen.getByRole('dialog', { name: 'Recent notifications' })
  expect(within(list).getAllByRole('listitem')).toHaveLength(1)
  expect(list).toHaveTextContent('KOLONİ has 13% of its monthly budget left')
  await userEvent.click(within(list).getByRole('button', { name: 'Open' }))
  expect(onUsage).toHaveBeenCalled()
  expect(document.querySelector('.toast')).toBeNull()
})
