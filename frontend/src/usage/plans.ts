import type { Limits, Provider } from '../api/types'
import { darkWords, leftNow, limitName, NEAR_AT, NO_PLAN, NONE_ON_PLAN, stepsDown } from './limitsText'

export type Window = Limits['windows'][number]

/** A subscription and what is left of it now: its limits, the main one first (none where its CLI said none). */
export interface Plan {
  provider: Provider
  /** What its CLI last said, or why that could not be read; undefined while it is asked. */
  told: Limits | string | undefined
  levels: { w: Window; left: number | null }[]
  /** Why its main jar has no level: null where it has one, or while it is asked. */
  dark: string | null
  /** Whether nothing is known of it because its reading failed or is missing - not one that was read and names no limit. */
  unread: boolean
  /** Whether one of its limits is nearly used (NEAR_AT), and not all of it. */
  near: boolean
  /** Where its picks go a tier lower, and whether they do now. */
  step: number | null
  past: boolean
}

/** A CLI on a model server of the user's own is on no plan (llm/limits.py `_on_server`). */
export const onServer = (provider: Provider) => provider.kind.endsWith('_cli') && Boolean(provider.base_url)

const NOT_READ = 'Not read'
const NO_LIMIT = 'Its CLI names no limit'
/** What llm/limits.py says of a CLI that answered and named no limit: an unlimited Copilot, an agy too old to say. */
// shortcut: told by the server's words, and one not known here reads "Not read"; a field of `Limits` when a CLI says it anew.
const NAMED_NONE = /says nothing of|does not say|named no limit|gives no plan limits/

function darkOf(told: Limits | string | undefined, main?: Plan['levels'][number]): string | null {
  if (told === undefined || (main && main.left !== null)) return null
  if (typeof told === 'string') return NOT_READ
  if (told.unknown) return NAMED_NONE.test(told.unknown) ? NO_LIMIT : NOT_READ
  if (main) return darkWords(main.w)
  return told.windows.length > 0 ? `${limitName(told.windows[0])}: ${NONE_ON_PLAN}` : NO_LIMIT
}

/** The main limit first: the whole account's before one model's, the longest before a shorter (Week, then 5 hours). */
const mainFirst = (a: Window, b: Window) =>
  Number(stepsDown(b)) - Number(stepsDown(a)) || (b.minutes ?? Infinity) - (a.minutes ?? Infinity) || 0

/** Every subscription as it stands at `at`, of what was last read. */
export function plansOf(providers: Provider[], told: Record<string, Limits | string>, at: number): Plan[] {
  return providers
    .filter(p => p.kind.endsWith('_cli') && !onServer(p))
    .map(provider => {
      const said = told[provider.id]
      const limits = typeof said === 'object' ? said : null
      const levels = [...(limits?.windows ?? [])]
        .filter(w => w.limit !== 0) // (a counter of none is not empty: its reading says "none on your plan")
        .sort(mainFirst)
        .map(w => ({ w, left: leftNow(w, limits!, at) }))
      const known = levels.filter(level => level.left !== null)
      const step = provider.step_down_at ?? null
      const dark = darkOf(said, levels[0])
      return {
        provider,
        told: said,
        levels,
        dark,
        unread: known.length === 0 && (dark === NOT_READ || Boolean(limits?.failed)),
        near: known.some(({ w, left }) => left! > 0 && w.used_percent! >= NEAR_AT),
        step,
        past: step !== null && known.some(({ w }) => stepsDown(w) && w.used_percent! >= step),
      }
    })
}

/** The APIs that said something of themselves (rate limits, a balance), or could not be asked: a model server says nothing. */
export const apisOf = (providers: Provider[], told: Record<string, Limits | string>) =>
  providers.flatMap(provider => {
    const said = told[provider.id]
    const silent = said === undefined || (typeof said === 'object' && said.unknown === NO_PLAN)
    return provider.kind.endsWith('_cli') || silent ? [] : [{ provider, said }]
  })
