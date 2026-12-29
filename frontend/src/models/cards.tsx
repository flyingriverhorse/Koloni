import { type Availability, type Limits, type Provider, type Usage } from '../api/types'
import { dayAndTime } from '../agents/failure'
import { day, totalCost } from '../usage/cost'
import { amount, balance, NONE_ON_PLAN, onCredits, readAgo, windowName, windowWords } from '../usage/limitsText'
import { isCli, stateOf } from './ModelsPage'

/** What switching a provider off does, on its switch (its card's and its window's). */
export const OFF_MEANS =
  'Off: nothing new starts on it - no chat, no agent, no learning; its key and settings stay. An answer already running goes on until it ends; Stop ends it now.'

/** How a provider is paid for, under its name on its card. */
export type Paid = 'subscription' | 'API key' | 'this machine'

// A server on this machine: its own address, whichever way it is written.
const LOCAL = /^https?:\/\/(localhost|127\.|\[::1\]|0\.0\.0\.0)/i

export function paidOf(provider: Provider): Paid {
  // shortcut: Copilot on a model server of your own counts as a subscription here; give it its own kind if such
  // setups become common.
  if (isCli(provider.kind)) return 'subscription'
  return provider.base_url && LOCAL.test(provider.base_url) ? 'this machine' : 'API key'
}

/** Whether each token of it is paid for: not a CLI, a plan, or a server on this machine. */
export const tokenPaid = (provider: Provider) => paidOf(provider) === 'API key' && !provider.plan

/** What a card's gauge shows: the share filled (null: none known), the value and the words after it. */
export interface Reading {
  share: number | null
  value: string
  label: string
  /** No bar at all: an API key with no daily limit says what it spent, with nothing to fill (79). */
  plain?: boolean
  /** A plan's other windows, its credits (in sight instead where they carry a window used up: `onCredits`) and when
   *  it was read, behind the card's ⓘ; an API key's daily limit that cannot be kept, in sight (81c). */
  more?: string
  /** Why the plan could not be read just now, the last reading kept: in sight. */
  failed?: string
}

const LOOKING: Reading = { share: null, value: '…', label: 'looking…' }

/** An amount in the user's price currency: "$1.85", "$5", "1.85 EUR". */
function cash(amount: number, currency: string): string {
  const cents = Number.isInteger(amount) ? 0 : 2
  const written = amount.toLocaleString('en-US', { minimumFractionDigits: cents, maximumFractionDigits: 2 })
  return currency === 'USD' ? `$${written}` : `${written} ${currency}`
}

/** What an API key spent today by the record, against its daily limit where it has one and can keep it (81c):
 *  "$1.85 / $5 today". */
function spentToday(provider: Provider, today: Usage['by_model'], unkept: string | null): Reading {
  const rows = today.filter(row => row.provider_id === provider.id)
  const costs = rows.flatMap(row => (row.cost ? [row.cost] : []))
  const currencies = new Set(costs.map(cost => cost.currency))
  // Amounts in two currencies are never added; nothing priced of what ran is not known.
  const unkeptHere = provider.day_limit !== null && unkept ? { more: unkept } : {}
  if (currencies.size > 1 || (rows.length && !costs.length))
    return { share: null, value: totalCost(rows, []), label: 'today', plain: true, ...unkeptHere }
  const currency = [...currencies][0] ?? 'USD'
  const spent = costs.reduce((sum, cost) => sum + cost.amount, 0)
  const least = costs.length < rows.length || costs.some(cost => cost.at_least || cost.cache_unpriced) ? '≥ ' : ''
  const value = `${least}${cash(spent, currency)}`
  if (provider.day_limit === null) return { share: null, value, label: 'today', plain: true }
  // Never "$6 / $5" while turns run unasked: a limit that cannot be kept says so instead (as `over_limit` holds back nothing).
  if (unkept) return { share: null, value, label: 'today', plain: true, ...unkeptHere }
  return {
    share: spent / provider.day_limit,
    value: `${value} / ${cash(provider.day_limit, currency)}`,
    label: 'today',
  }
}

/** A reading's `source`, as the card says it after how long ago it was read. */
const SOURCE_WORDS: Record<string, string> = {
  'its last run': 'in its last run here',
  'a short run to read it': 'in a short run to read it',
  'your Claude Code session': 'from your Claude Code session',
}

/**
 * What is known now, and nothing more: what is left of a CLI's plan as it last said it, what an API key
 * spent today by the record, whether a server on this machine answers. Undefined: still read; null:
 * reading it failed.
 */
export function readingOf(
  provider: Provider,
  {
    limits,
    today,
    avail,
    unkept = null,
  }: { limits?: Limits | null; today?: Usage['by_model'] | null; avail?: Availability | null; unkept?: string | null },
): Reading {
  const paid = paidOf(provider)
  if (paid === 'this machine') {
    if (avail === undefined) return LOOKING
    const [look, said] = stateOf(provider, avail)
    return look === 'ok' ? { share: 1, value: 'on', label: 'running' } : { share: 0, value: 'off', label: said }
  }
  if (paid === 'API key') {
    // shortcut: no balance here - that is slice 73's, said only where the service says it.
    if (provider.plan) return quotaReading(limits)
    if (today === undefined) return { ...LOOKING, plain: true }
    if (today === null) return { share: null, value: '–', label: 'spent today: not known', plain: true }
    return spentToday(provider, today, unkept)
  }
  if (limits === undefined) return LOOKING
  return planReading(limits)
}

/** An API key that is a plan: no money counted, or when its quota was last seen used up. */
function quotaReading(limits: Limits | null | undefined): Reading {
  // Its quota last seen used up (its 429): when - the time today, else the date too (a monthly quota: a weekday
  // alone could be any week). What is left no API says.
  const seen = limits?.used_up && limits.read_at
  const today = seen && new Date(seen).toDateString() === new Date().toDateString()
  const at =
    seen &&
    new Date(seen).toLocaleString(undefined, {
      ...(today ? {} : { month: 'short', day: 'numeric' }),
      hour: '2-digit',
      minute: '2-digit',
    })
  return { share: null, value: 'plan', label: at ? `quota used up, seen ${at}` : 'no money counted', plain: true }
}

/** What is left of a CLI's plan as it last said it; null: reading it failed. */
function planReading(limits: Limits | null): Reading {
  const windows = limits?.windows ?? []
  const known = windows.filter(w => w.used_percent !== null && !w.stale)
  // The narrowest window: the one with the least left, whatever its length - what a step down reads too (81c).
  const narrowest = known.reduce<(typeof known)[number] | null>(
    (least, w) => (least && least.used_percent! >= w.used_percent! ? least : w),
    null,
  )
  if (!narrowest)
    return {
      share: null,
      value: '–',
      label: limits?.failed ? `Could not be read: ${limits.failed}` : unknownOf(limits),
    }
  const left = (w: (typeof windows)[number]) => 100 - Math.round(w.used_percent!)
  const others = windows
    .filter(w => w !== narrowest)
    .map(w => {
      const name = windowWords(w)[1]
      if (w.limit === 0) return `${name}: ${NONE_ON_PLAN}`
      if (w.used_percent === null || w.stale) return `${name} –`
      // (One the last reading did not name says when it was read itself: B-74.)
      return `${name} ${left(w)}% left${w.resets_at ? ` · resets ${dayAndTime(w.resets_at)}` : ''}${w.read_at ? ` · ${readAgo(w.read_at)}` : ''}`
    })
  const on = limits && onCredits(limits)
  const credits = on ? null : creditsAside(limits)
  // Where Claude Code said it: a reading from a run here leaves out what was used elsewhere since.
  const from = SOURCE_WORDS[limits?.source ?? '']
  const read = limits?.read_at ? `${readAgo(limits.read_at)}${from ? `, ${from}` : ''}` : null
  return {
    share: left(narrowest) / 100,
    ...leftOf(narrowest, `${left(narrowest)}%`, on),
    more: [...others, credits, read].filter(Boolean).join(' · ') || undefined,
    // A reading that failed just now leaves the last one, and says why under it.
    ...(limits?.failed && { failed: `not read now: ${limits.failed}` }),
  }
}

/** What is left of a window, on the card's face: how many of how many and when they reset, where its CLI says that
 *  (Copilot: "1,398 of 1,500 AI credits left · resets 1 Jan"); else its share. */
function leftOf(w: Limits['windows'][number], share: string, on: string | null): Pick<Reading, 'value' | 'label'> {
  const more = on ? ` · ${on}` : ''
  if (typeof w.remaining !== 'number' || typeof w.limit !== 'number')
    return { value: share, label: `left ${windowWords(w)[0]}${more}` }
  const resets = w.resets_at ? ` · resets ${day(w.resets_at)}` : ''
  return { value: amount(w.remaining), label: `of ${amount(w.limit)} ${windowName(w)} left${resets}${more}` }
}

/** A plan's credits, behind ⓘ - where they carry a window used up, on its face instead (`onCredits`). */
function creditsAside(limits: Limits | null): string | null {
  if (limits?.credits?.unlimited) return 'credits unlimited'
  return limits?.credits?.balance ? `${balance(limits.credits.balance)} credits` : null
}

/** Why a CLI's plan use is not known, in short. */
function unknownOf(limits: Limits | null): string {
  const why = limits?.unknown
  if (!why) return 'plan use not known'
  const short = why.split(':')[0]
  return short[0].toUpperCase() + short.slice(1)
}
