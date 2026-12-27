import { dayAndTime } from '../agents/failure'
import { day } from '../memory/memoryText'
import type { Limits } from '../api/types'

type Window = Limits['windows'][number]

/** Near a plan's limit from this share of a window used (slice 37: said, nothing waits).
 *  shortcut: fixed at 90%, no setting; add one on the Usage page if a user asks for another. */
export const NEAR_AT = 90

/** A plan's window at NEAR_AT% or more as last read: one to say so of, once for each time it resets. */
export interface Near {
  /** The provider and the window, the same across readings. */
  key: string
  resets_at: string | null
  text: string
}

/** What is left of a share used, in whole percents: 0 only once all of it is used - 6 of 1,500 left are 1%. */
export const leftOf = (used: number) => (used >= 100 ? 0 : Math.max(1, 100 - Math.round(used)))

/**
 * What is left of a window at `at`, in whole percents (`leftOf`); null where that is not
 * known: not said, reset since it was read, or read longer ago than the window lasts - a day, where its length is not
 * known (as llm/limits.py `plan_used`).
 */
export function leftNow(w: Window, limits: Limits, at: number): number | null {
  const read = w.read_at ?? limits.read_at
  if (limits.unknown || w.stale || w.used_percent === null || !read) return null
  if (at - Date.parse(read) >= (w.minutes ?? 1440) * 60000) return null
  return leftOf(w.used_percent)
}

/** Why nothing is known now of a window that was read (`leftNow` null). */
export const darkWords = (w: Window) =>
  w.stale
    ? 'Filled again since it was read'
    : w.used_percent === null
      ? 'How much is left was not said'
      : 'Read too long ago to say'

/** The windows used to NEAR_AT% or more now; one of which nothing is known now never is. */
export const nearOf = (limits: Limits, at = Date.now()): Window[] =>
  limits.windows.filter(w => leftNow(w, limits, at) !== null && w.used_percent! >= NEAR_AT)

/** A window a plan's step down reads (llm/limits.py `plan_used`): the whole account's - Codex's unnamed ones, Claude
 *  Code's 5 hours and week, Copilot's premium requests or AI credits - not one model's week, agy's groups or Copilot's chat. */
export const stepsDown = (w: Window) =>
  w.name === null || ['five_hour', 'seven_day', 'premium requests', 'AI credits'].includes(w.name)

/** What the bell's note says of a window near its limit, or at it. */
export function nearWords(provider: string, w: Window): string {
  const left = leftOf(w.used_percent!)
  return `${provider} is ${left ? 'near' : 'at'} its limit: ${left}% left of ${windowName(w)}${w.resets_at ? `, resets ${dayAndTime(w.resets_at)}` : ''}`
}

/** A plan's window as Usage names it: "Week", "5 hours", "Fable this week", "AI credits". */
export function limitName(w: Window): string {
  const line = windowWords(w)[1]
  return line === 'This week' ? 'Week' : line === 'Session' ? '5 hours' : line
}

/** Its name on a jar's label, which holds one short word: "Week", "5 hours", "Credits", "Gemini". */
export function limitWord(w: Window): string {
  const name = limitName(w)
  if (name === 'AI credits') return 'Credits'
  if (/^(The|Its) /.test(name)) return 'Limit' // (an id's own name, or none)
  return /^\d/.test(name) ? name : name.split(' ')[0].slice(0, 9)
}

/** When a window is full again: a day and a time within the week, else its date. */
export const refills = (iso: string, at: number) => (Date.parse(iso) - at < 6 * 86400000 ? dayAndTime(iso) : day(iso))

// A name in words, as agy names its groups and Copilot its premium requests; not an id like Claude Code's `five_hour`.
const worded = (name: string | null) => (name && !/^[a-z0-9_]+$/.test(name) ? name : null)

/** A window by its length, where that is known; else by the name its CLI gives it. A name in words is said too. */
export function windowName({ minutes, name }: Window): string {
  if (minutes === 10080) return worded(name) ? `${name} this week` : 'the week'
  if (minutes && minutes >= 2880 && minutes % 1440 === 0) return `${minutes / 1440} days`
  if (minutes && minutes % 60 === 0) return `${minutes / 60} hours`
  if (minutes) return `${minutes} minutes`
  return worded(name) ?? (name ? `the ${name} window` : 'its window')
}

/**
 * A window as a plan's gauge says what is left of it - "this week", "this session", "of 5 hours" - and as the line
 * under it names it ("This week", "Session"): Claude Code calls its 5 hours `five_hour`, Codex names none.
 */
export function windowWords(w: Window): [gauge: string, line: string] {
  // shortcut: a window of one model's week is read from a name like `seven_day_fable`, not seen from the real CLI
  // yet; another name is shown as it is written.
  const up = (words: string) => words[0].toUpperCase() + words.slice(1)
  const model = /^seven_day_([a-z]+)$/.exec(w.name ?? '')?.[1]
  if (w.name === 'five_hour') return ['this session', 'Session']
  if (model) return [`of ${up(model)} this week`, `${up(model)} this week`]
  if (w.minutes === 10080 && !worded(w.name)) return ['this week', 'This week']
  return [`of ${windowName(w)}`, up(windowName(w))]
}

/** A balance as the CLI wrote it, with thousands set apart and two decimals where it is a plain number. */
export function balance(written: string): string {
  if (!/^\d+(\.\d+)?$/.test(written)) return written
  const [whole, rest] = written.split('.')
  return whole.replace(/\B(?=(\d{3})+$)/g, ',') + (rest ? `.${rest.slice(0, 2)}` : '')
}

/** A plan with a window used up that its account's credits carry on (Codex's `has_credits` or `unlimited`), as each
 *  face of its fill says it (the top bar's meter "on credits" alone, this on hover): "on credits: 15,476.37 left",
 *  "on credits: unlimited"; null where no window is used up or no credits to run on are known (the credits a woken
 *  answer runs on too: agent/living_mixin.py `_lead_wakes`). */
export function onCredits({ windows, credits }: Limits): string | null {
  const full = windows.some(w => !w.stale && w.used_percent !== null && w.used_percent >= 100)
  if (!full || !(credits?.has_credits === true || credits?.unlimited === true)) return null
  if (!credits.unlimited && credits.balance && Number(credits.balance) === 0) return null // (said to have some: 0 left)
  const left = credits.unlimited ? 'unlimited' : credits.balance ? `${balance(credits.balance)} left` : null
  return left ? `on credits: ${left}` : 'on credits'
}

/** What an OpenAI-compatible server says of itself where it says nothing of its limits (llm/limits.py NO_PLAN): no row. */
export const NO_PLAN = 'a model server does not say what is left of a plan'

/** What Claude Code's answer means signed out or on an API key: it is the same for both (llm/claude_usage.py NO_LIMITS). */
export const NO_LIMITS = 'Claude Code gives no plan limits here: it is signed out, or it runs on an API key'
/** What it says of one that answered and named no window (SAYS_NOTHING there): a request would not say more. */
export const SAYS_NOTHING = "Claude Code's answer says nothing of its plan"

const clock = (iso: string) => new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })

/** How many of a window, with thousands set apart: "1,398". */
export const amount = (many: number) => many.toLocaleString('en-US')

/** What a counter of none says: Copilot's premium requests on a plan with none (0 of 0, 24 Nov 2026). */
export const NONE_ON_PLAN = 'none on your plan'

/** An API's window as its last answer's headers said it (slice 73): "requests 48/50 left this minute, resets 12:03". */
function apiWindow(w: Window, again: string): string {
  const minute = w.minutes === 1
  if (w.stale || typeof w.remaining !== 'number')
    return `${w.name}: ${typeof w.limit === 'number' ? `${w.limit}${minute ? ' a minute' : ''}` : 'how many are left was not said'}${w.stale ? `, stale — ${again}` : ''}`
  return `${w.name} ${w.remaining}${typeof w.limit === 'number' ? `/${w.limit}` : ''} left ${minute ? 'this minute' : 'now'}${w.resets_at ? `, resets ${clock(w.resets_at)}` : ''}`
}

/** What an API last said of itself, in one line: its rate limits, DeepSeek's balance. What is not known says so. */
export function apiLine(limits: Limits): string {
  if (limits.unknown) return `not known, ${limits.unknown}`
  const again = limits.source ? 'it says again in its next run' : 'check again'
  const balanced = limits.credits?.balance ? [`${balance(limits.credits.balance)} of balance left`] : []
  return [...limits.windows.map(w => apiWindow(w, again)), ...balanced].join(' · ') || 'not known'
}

/** How long ago a reading was made; past a week, the day it was. */
export function readAgo(iso: string, now = Date.now()): string {
  const minutes = Math.floor((now - new Date(iso).getTime()) / 60000)
  const days = Math.floor(minutes / 1440)
  if (minutes < 1) return 'read just now'
  if (minutes < 60) return `read ${minutes} min ago`
  if (days < 1) return `read ${Math.floor(minutes / 60)} h ago`
  return days < 7 ? `read ${days === 1 ? '1 day' : `${days} days`} ago` : `read on ${day(iso)}`
}

/** When a reading was made, as the clock says it here: "as of 14:05" within a day, else with its day too. */
export const asOf = (iso: string, now = Date.now()) =>
  `as of ${now - new Date(iso).getTime() < 86400000 ? new Date(iso).toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' }) : dayAndTime(iso)}`
