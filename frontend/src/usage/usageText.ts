import type { Budget, Provider, Usage } from '../api/types'
import { paidOf } from '../models/cards'
import { inNearest } from './budgetText'
import { money, unitsSaid } from './cost'
import { windowName } from './limitsText'
import { type Period, WHEN } from './period'
import type { Plan } from './plans'
import { capital } from './view'

export type ModelRow = Usage['by_model'][number]
type Cost = ModelRow['cost']
type Start = Usage['by_start'][number]

/** A number a model reported, or "–" (its row says why) - never a made-up zero. */
export const count = (n: number | null) => (n === null ? '–' : n.toLocaleString('en-US'))

/** The same in short: "675k", "1.2M", "20M"; the whole number is in the table. */
export function short(n: number): string {
  if (n < 1000) return `${n}`
  if (n < 999_500) return `${Math.round(n / 1000)}k`
  return n < 9_950_000 ? `${(n / 1e6).toFixed(1)}M` : `${count(Math.round(n / 1e6))}M`
}

/** Who started it, as its row says: KOLONİ's own requests with no message are "KOLONİ itself" (K-56). */
export const STARTERS: Record<Start['started_by'], string> = {
  user: 'You',
  trigger: 'A trigger, with nobody watching',
  koloni: 'KOLONİ itself',
}

/** A starter in a line: "3 answers to your messages", "2 requests by KOLONİ itself" (these are in no message). */
export const started = (row: Start) =>
  row.started_by === 'koloni'
    ? `${count(row.agents)} ${row.agents === 1 ? 'request' : 'requests'} by KOLONİ itself`
    : `${count(row.runs)} ${row.runs === 1 ? 'answer' : 'answers'} ${row.started_by === 'trigger' ? 'a trigger started' : 'to your messages'}`

/** A row's tokens, sent and written; null where neither was reported. */
export const tokensOf = (row: { input_tokens: number | null; output_tokens: number | null }) =>
  row.input_tokens === null && row.output_tokens === null ? null : (row.input_tokens ?? 0) + (row.output_tokens ?? 0)

type Measured = {
  cost?: Cost
  input_tokens: number | null
  output_tokens: number | null
  unknown_agents: number
}

/** What days and rows are compared by: the page's Tokens / Money. */
export type By = 'tokens' | 'money'

/** The currencies these models' costs are in. In more than one, a day's or a chat's money cannot be compared (no rate is
 *  known), and the server gives it none: Money is then not offered. */
export const currenciesOf = (rows: ModelRow[]) =>
  new Set(rows.flatMap(row => (typeof row.cost?.amount === 'number' ? [row.cost.currency.toUpperCase()] : [])))

/** What a row counts for; null where that is not known - never a zero. */
export const valueOf = (row: Measured, by: By): number | null =>
  by === 'money' ? (row.cost?.amount ?? null) : tokensOf(row)

/** Whether a row's tokens are only a part of what was sent and written. */
const partly = (row: Measured) => row.unknown_agents > 0 || row.input_tokens === null || row.output_tokens === null

/** A row's tokens in short: "≥ 9.7M", "–". */
export function tokensShortly(row: Measured): string {
  const tokens = tokensOf(row)
  return tokens === null ? '–' : `${partly(row) ? '≥ ' : ''}${short(tokens)}`
}

/** The row that counts for more first; one of which nothing is known last. */
export const mostFirst = <T extends Measured>(rows: T[], by: By): T[] =>
  [...rows].sort((a, b) => (valueOf(b, by) ?? -1) - (valueOf(a, by) ?? -1))

/** Whether a model's work is on a plan: a subscription's, or an API key that is one. */
export function onPlan(row: ModelRow, providers: Provider[]): boolean {
  const provider = providers.find(p => p.id === row.provider_id)
  return Boolean(provider && (paidOf(provider) === 'subscription' || provider.plan))
}

/** Whether all that has no cost in these rows is a plan's work: a day or a chat with no cost then ran on plans alone. */
export const restOnPlans = (rows: ModelRow[], providers: Provider[]) =>
  currenciesOf(rows).size < 2 && rows.every(row => row.cost || onPlan(row, providers))

/** What a model's row says in its Cost cell where it has no cost: "plan" for a subscription's, "–" else; what its CLI
 *  says it spent beside either (`unitsSaid`). */
export function costWords(row: ModelRow, providers: Provider[]): string {
  const units = unitsSaid([row])
  return [row.cost ? money(row.cost) : onPlan(row, providers) ? 'plan' : '–', units].filter(Boolean).join(' · ')
}

/** A day in words, on its bar: "18 Dec: 9.9M tokens". */
export function dayWords(row: Usage['by_day'][number] | undefined, by: By, plansOnly: boolean): string {
  if (!row) return 'nothing ran'
  if (by === 'money')
    return row.cost ? money(row.cost) : plansOnly ? 'only work on plans, no money' : 'no money counted'
  return tokensOf(row) === null ? 'nothing reported' : `${tokensShortly(row)} tokens`
}

/** The plan with the least left of those read, for the page's sentence, and how many were not read: they could have less.
 *  Null: no plan, or none asked yet. */
export function plansSaid(plans: Plan[]): string | null {
  // (A provider switched off runs nothing: what is left there is on the shelf alone.)
  const asked = plans.filter(plan => plan.told !== undefined && plan.provider.enabled !== false)
  if (!asked.length) return null
  const read = asked.filter(plan => plan.levels.some(level => level.left !== null))
  const least = read
    .flatMap(({ provider, levels }) => levels.map(level => ({ provider, ...level })))
    .filter(level => level.left !== null)
    .sort((a, b) => a.left! - b.left!)[0]
  if (!least) return 'What is left of your plans is not known.'
  const what = `${least.left}% of ${windowName(least.w)}`
  const said =
    read.length === 1
      ? `${least.provider.name} has ${what} left.`
      : `${least.provider.name} has the least left: ${what}.`
  const unread = asked.length - read.length
  return unread ? `${said} ${unread === 1 ? '1 plan was' : `${unread} plans were`} not read.` : said
}

/**
 * The page's summary, in a sentence or three: what the period cost (its signs said in words), that KOLONİ's month is over
 * its budget (with All projects), and the plan with the least left. Only what is known: with nothing priced no money is said.
 */
export function summarySentence({
  period,
  usage,
  cost,
  plansOnly,
  budget,
  plans,
}: {
  period: Period
  usage: Usage
  /** The period's cost as its Cost says it (`totalCost`): "–" where nothing is priced. */
  cost: string
  /** Whether all of it ran on plans (`restOnPlans`). */
  plansOnly: boolean
  /** KOLONİ's month against its budget: given with All projects (and in a chat with no folder), none with This project. */
  budget?: Budget | null
  plans: string | null
}): string {
  const when = capital(WHEN[period])
  const spent =
    usage.by_model.length === 0
      ? period === 'today'
        ? 'No agent reported usage today.'
        : 'No agent ran in this period.'
      : cost !== '–'
        ? `${when} ${cost.replace(/≥ /g, 'at least ').replace(/≈ /g, 'about ')} was spent.`
        : plansOnly
          ? `${when} everything ran on your plans, so no money was counted.`
          : `${when} no money was counted: what ran was on a plan, had no price or reported nothing.`
  const over = budget?.over && `This month’s budget is spent${inNearest(budget)}: new work asks you first.`
  return [spent, over, plans].filter(Boolean).join(' ')
}
