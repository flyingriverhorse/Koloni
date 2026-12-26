import { Wallet } from '@phosphor-icons/react'
import type { Budget } from '../api/types'
import { budgetWarning, leftSaid } from './budgetText'

/**
 * In the top bar (tek-ev §3): a pill from 80% of the month's budget on - of the currency nearest it, where prices are in
 * several - until the month or the budget changes: what is left of it; it opens Usage, where the budget is read.
 */
export function BudgetPill({ budget, onOpen }: { budget: Budget | null; onOpen: () => void }) {
  if (!budget?.warn) return null
  const said = leftSaid(budget)
  // shortcut: near the budget the bar takes two lines just over 1250 and 1100 px with a turn that waits and a
  // on (measured: 1283, 1171), as theme/base.css's B-174 steps already allow for longer states; the strip it replaced
  // was a line of its own. Step the bar by its own width there if that is met.
  // (Short, so that the bar keeps to one line - B-174; its whole warning in its title, its description: a name with
  // "message" in it would be the message box's label too.)
  return (
    <button
      type="button"
      className="budget-pill"
      aria-label={`Budget ${said}`}
      title={`${budgetWarning(budget)}. Opens Usage.`}
      onClick={onOpen}
    >
      <Wallet size={14} weight="bold" aria-hidden /> {said}
    </button>
  )
}
