import type { Budget } from '../api/types'
import { cents } from '../shell/tokens'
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

/** This month's budget as money left: null where none is set, or its spend is not one amount. */
export function budgetLeft(budget: Budget | null | undefined) {
  if (!budget || budget.budget == null || budget.spent == null) return null
  const left = budget.budget - budget.spent
  const currency = budget.currency ?? ''
  const whole = Number.isInteger(budget.budget) ? budget.budget.toLocaleString('en-US') : cents(budget.budget)
  return { of: budget.budget, whole: `${whole} ${currency}`, left, spent: budget.spent, currency }
}

/** An amount that is the most there is: "≤ 0.0001", not "≤ < 0.0001". */
export const atMost = (amount: string, most: boolean) => (most ? amount.replace('< ', '') : amount)

/** By how much the month is over its budget (`left` below zero). */
export function overBy(budget: Budget, left: number): string {
  const by = cents(-left)
  // (At least next to nothing says nothing: the rest of the spend is not known.)
  if (budget.at_least && by.startsWith('<')) return ', by how much is not known'
  return ` by ${budget.at_least ? 'at least ' : ''}${by.replace('< ', 'less than ')} ${budget.currency ?? ''}`
}

export const capital = (words: string) => words.charAt(0).toUpperCase() + words.slice(1)

/** "5 days to go": the budget counts this calendar month. */
export function toGo(): string {
  const days = daysLeft()
  return days === 0 ? 'the month’s last day' : days === 1 ? '1 day to go' : `${days} days to go`
}
