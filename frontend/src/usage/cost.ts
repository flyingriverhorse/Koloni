import type { Price, Usage } from '../api/types'
import { cents, listed, spent } from '../shell/tokens'

type Cost = Usage['by_model'][number]['cost']

/**
 * What a row cost: "≥" where an agent of it is unknown - the amount is then only of
 * what was reported. No cost, or an amount that is no number, is a dash.
 */
export function money(cost: Cost) {
  if (typeof cost?.amount !== 'number') return '–'
  const amount = cents(cost.amount)
  // (Next to nothing, where a part is not known, is at least nothing.)
  if (amount.startsWith('<')) return `${cost.at_least ? '≥ 0.00' : amount} ${cost.currency}`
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

/** A row's model by name - with its provider where the same model is in another row: that one may be known. */
const modelIn = (rows: Usage['by_model'], row: Usage['by_model'][number]) =>
  rows.some(one => one !== row && one.model_id === row.model_id)
    ? `${row.model_id ?? 'a model'} (${row.provider_name ?? 'provider not known'})`
    : (row.model_id ?? 'a model')

/** Whether nothing is known of what a row cost. */
const costUnknown = (row: Usage['by_model'][number]) => !row.cost && unitsSaid([row]) === null

/**
 * What an answer, or a request, is known to have cost: what is priced (`totalCost`), what its CLIs say, and the models of
 * which nothing is known, never left out as if they were free; a dash where nothing ran.
 */
export function knownCost(rows: Usage['by_model'], prices: Price[]): string {
  const priced = totalCost(rows, prices)
  const missing = rows.filter(costUnknown).map(row => modelIn(rows, row))
  return (
    [priced !== '–' && priced, unitsSaid(rows), missing.length > 0 && `not known: ${missing.join(', ')}`]
      .filter(Boolean)
      .join(' · ') || '–'
  )
}

/** "$0.042", "0.42 EUR": an amount in as few digits as tell it. */
function shortMoney(amount: number, currency: string): string {
  const dollars = currency.toUpperCase() === 'USD'
  const least = amount > 0 && amount < 0.0001
  const digits = least
    ? '0.0001'
    : amount >= 0.1 || amount === 0
      ? amount.toFixed(2)
      : `${Number(amount.toPrecision(2))}`
  return `${least ? '<' : '≈'} ${dollars ? '$' : ''}${digits}${dollars ? '' : ` ${currency}`}`
}

/**
 * What an answer, or a request, is known to have cost, in one short cell: what your prices make, and apart from it what
 * its CLIs say (their list prices are no money billed: never added to yours); a "+" where a part of the cost is not known (`unknownOf` names it). A dash: nothing is known.
 */
export function costShort(rows: Usage['by_model']): string {
  const sums = new Map<string, number>()
  for (const row of rows) {
    if (typeof row.cost?.amount === 'number')
      sums.set(row.cost.currency, (sums.get(row.cost.currency) ?? 0) + row.cost.amount)
  }
  const listed = rows.reduce<number | null>(
    (all, row) => (row.list_cost == null ? all : (all ?? 0) + row.list_cost),
    null,
  )
  const worth = listed !== null && `${sums.size > 0 ? 'worth ' : ''}${shortMoney(listed, 'USD')}`
  const units = unitsSaid(rows.map(row => ({ ...row, list_cost: null, list_cost_at_least: false })))
  const said = [...[...sums].map(([currency, amount]) => shortMoney(amount, currency)), units, worth].filter(Boolean)
  const part = rows.some(
    row =>
      costUnknown(row) ||
      row.cost?.at_least ||
      row.cost?.cache_unpriced ||
      (row.list_cost != null && row.list_cost_at_least),
  )
  return said.length === 0 ? '–' : said.join(' · ') + (part ? '+' : '')
}

/** What is not known of a model's use, as `unknownOf` says it ([]: all is). */
function lacks(row: Usage['by_model'][number]): string[] {
  const none = row.input_tokens === null && row.output_tokens === null
  return [
    none && 'tokens',
    !none && row.unknown_agents > 0 && 'other tokens',
    costUnknown(row) && 'cost',
    row.cost?.cache_unpriced && 'price of the cache',
    row.list_cost != null && row.list_cost_at_least && 'whole cost',
  ].filter(Boolean) as string[]
}

/** The models a "+" stands for, by what of each is not known: "what gpt-6-sol used: its cost is not known". */
export function unknownOf(rows: Usage['by_model']): string[] {
  const names = new Map<string, string[]>()
  for (const row of rows) {
    const what = lacks(row).join(' and ')
    if (what) names.set(what, [...(names.get(what) ?? []), modelIn(rows, row)])
  }
  return [...names].map(([what, models]) => {
    const [whose, are] = [models.length > 1 ? 'their' : 'its', /tokens| and /.test(what) ? 'are' : 'is']
    return `what ${models.join(' and ')} used: ${whose} ${what} ${are} not known`
  })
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
