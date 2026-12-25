import type { Price, Usage } from '../api/types'
import { listed, spent } from '../shell/tokens'

type Cost = Usage['by_model'][number]['cost']

/**
 * What a row cost: "≥" where an agent of it is unknown - the amount is then only of
 * what was reported. No cost, or an amount that is no number, is a dash.
 */
export function money(cost: Cost) {
  if (typeof cost?.amount !== 'number') return '–'
  const amount = cost.amount.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 4 })
  return `${cost.at_least ? '≥' : '≈'} ${amount} ${cost.currency}`
}

/**
 * What the priced rows cost, a sum for each currency: an amount in one is never added to another.
 * A model with a price whose cost is not known (nothing it used was reported) makes its
 * currency's sum "≥".
 */
export function totalCost(rows: Usage['by_model'], prices: Price[]) {
  const sums = new Map<string, { amount: number | null; at_least: boolean }>()
  const add = (currency: string, amount: number | null, short: boolean) => {
    const sum = sums.get(currency) ?? { amount: null, at_least: false }
    sums.set(currency, {
      amount: amount === null ? sum.amount : (sum.amount ?? 0) + amount,
      at_least: sum.at_least || short,
    })
  }
  for (const row of rows) {
    const price = prices.find(p => p.model_id === row.model_id)
    if (row.cost) add(row.cost.currency, row.cost.amount, Boolean(row.cost.at_least || row.cost.cache_unpriced))
    else if (price) add(price.currency, null, true)
  }
  // shortcut: a currency with no known amount at all is left out of the line, not said as "–"; say it if prices in several currencies become common.
  const known = [...sums].filter(([, sum]) => sum.amount !== null)
  return known.length === 0
    ? '–'
    : known.map(([currency, sum]) => money({ ...sum, amount: sum.amount!, currency })).join(' + ')
}

/**
 * What the CLIs of these rows say they spent, apart from any price: Copilot's own units and Claude Code's amount at
 * list prices (`spent`); null where none said any.
 */
export function unitsSaid(rows: Usage['by_model']): string | null {
  // shortcut: a sum some of whose agents said no unit of Copilot's is shown as is, not "≥"; say how many said none if
  // those units are compared on the page.
  const sum = (of: 'nano_aiu' | 'premium_requests' | 'list_cost') =>
    rows.reduce<number | null>((all, row) => (row[of] == null ? all : (all ?? 0) + row[of]), null)
  const none = { nano_aiu: null, premium_requests: null, list_cost: null }
  return (
    [
      spent({ ...none, nano_aiu: sum('nano_aiu') }),
      spent({ ...none, premium_requests: sum('premium_requests') }),
      listed(
        sum('list_cost'),
        rows.some(row => row.list_cost_at_least),
      ),
    ]
      .filter(Boolean)
      .join(' · ') || null
  )
}

/**
 * What an answer, or a request, is known to have cost: what is priced (`totalCost`), what its CLIs say, and the models of
 * which nothing is known, never left out as if they were free; a dash where nothing ran.
 */
export function knownCost(rows: Usage['by_model'], prices: Price[]): string {
  const priced = totalCost(rows, prices)
  const missing = rows
    .filter(row => !row.cost && unitsSaid([row]) === null)
    // (The same model may be known on another provider: then this one is named with its own.)
    .map(row =>
      rows.some(one => one !== row && one.model_id === row.model_id)
        ? `${row.model_id ?? 'a model'} (${row.provider_name ?? 'provider not known'})`
        : (row.model_id ?? 'a model'),
    )
  return (
    [priced !== '–' && priced, unitsSaid(rows), missing.length > 0 && `not known: ${missing.join(', ')}`]
      .filter(Boolean)
      .join(' · ') || '–'
  )
}

/**
 * Why no provider's limit of spend can be kept (81c), as the server's `unkept` says it: a limit is in USD, as the
 * page writes it, and spend is at your prices - in another currency the two are never compared. Null: it can be.
 */
export function limitUnkept(prices: Price[]): string | null {
  const own = [...new Set(prices.map(price => price.currency.toUpperCase()))].sort((a, b) => a.localeCompare(b))
  return own.some(currency => currency !== 'USD')
    ? `This limit can't be kept: your prices are in ${own.join(' and ')}`
    : null
}

/** The day a copy of the catalogue was read, as the pages say it: "21 Oct". */
export const day = (date: string) => new Date(date).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
