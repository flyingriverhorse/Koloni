import type { Budget } from '../api/types'
import { daysLeft } from './budgetText'

/** What the page's reading place shows: one thing at a time. `id` tells two of a kind apart; the rest is what names it
 *  also where the period read next has no row of it. */
export type View = { id?: string; name?: string; where?: string } & (
  | { of: 'home' | 'how' | 'prices' | 'budget' | 'plan' | 'day' | 'chat' | 'who' }
  | { of: 'model'; provider?: string | null; model: string | null }
)

export const HOME: View = { of: 'home' }
export const same = (a: View, b: View) => a.of === b.of && a.id === b.id

/** Opens a view: `from` is what was pressed, which "‹ Summary" gives the focus back to. */
export type Open = (view: View, from: HTMLElement) => void

/** An amount as a sentence says it: two decimals, thousands set apart. */
export const plain = (amount: number) =>
  amount.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })

/** This month's budget as money left: null where none is set, or its spend is not one amount. */
export function budgetLeft(budget: Budget | null | undefined) {
  if (!budget || budget.budget == null || budget.spent == null) return null
  const left = budget.budget - budget.spent
  return { of: budget.budget, left, spent: budget.spent, currency: budget.currency ?? '' }
}

export const capital = (words: string) => words.charAt(0).toUpperCase() + words.slice(1)

/** "5 days to go": the budget counts this calendar month. */
export function toGo(): string {
  const days = daysLeft()
  return days === 0 ? 'the month’s last day' : days === 1 ? '1 day to go' : `${days} days to go`
}
