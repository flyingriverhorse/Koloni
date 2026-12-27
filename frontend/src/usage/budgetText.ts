import type { Budget } from '../api/types'

/** How much of the budget is left, in whole percents rounded up: never "0%" while still under it. Below zero once over. */
// (+1e-9: 0.29 * 100 is 28.999999999999996, and 71% is what is left.)
export const leftPercent = (budget: Budget) => 100 - Math.floor((budget.share ?? 0) * 100 + 1e-9)

/** "13% left"; over it, "8% over". */
export function leftSaid(budget: Budget): string {
  const left = leftPercent(budget)
  return left < 0 ? `${-left}% over` : `${left}% left`
}

/**
 * With this month's spend in more than one currency none is added to another (no rate is known): the budget is held
 * for each currency on its own, and `currency`, `spent` and `share` are those of the one nearest it.
 */
// (`?.`: where a page's fetch was stood in for with [] - Settings reads it as it is given.)
export const several = (budget: Budget) => (budget.currencies?.length ?? 0) > 1
export const SEVERAL = 'Your prices are in more than one currency: the budget is held for each on its own'
/** " in EUR (held for each currency on its own)" where prices are in several; "" in one. */
export const inNearest = (budget: Budget) =>
  several(budget) ? ` in ${budget.currency} (held for each currency on its own)` : ''

/** Where the budget is set, the currency it is in now: " - now USD"; with several, each named. */
export const nowIn = (spend: Budget | null) =>
  spend && several(spend)
    ? ` - now ${spend.currencies.join(' and ')}, the budget held for each on its own`
    : spend?.currency
      ? ` - now ${spend.currency}`
      : ''

/** What the budget's meter in the top bar and the bell's note say at 80%: and, over it, what that means for the next message.
 *  A spend known only in part is the least it was: what is left is then the most. */
export function budgetWarning(budget: Budget) {
  const left = leftPercent(budget)
  const where = inNearest(budget)
  if (left < 0)
    return `KOLONİ is ${budget.at_least ? 'at least ' : ''}${-left}% over its monthly budget${where}: a new message asks before its work starts`
  const said = `KOLONİ has ${budget.at_least ? 'at most ' : ''}${left}% of its monthly budget left${where}`
  return budget.over ? `${said}: a new message asks before its work starts` : said
}

/** The days of this month after today: the budget counts this calendar month. */
export const daysLeft = (now = new Date()) =>
  new Date(now.getFullYear(), now.getMonth() + 1, 0).getDate() - now.getDate()
