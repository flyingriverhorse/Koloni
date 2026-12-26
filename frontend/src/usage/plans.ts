import type { Limits, Provider } from '../api/types'
import { leftNow, NEAR_AT, NO_PLAN, stepsDown } from './limitsText'

export type Window = Limits['windows'][number]

/** A subscription and what is left of it now: its limits, the main one first (none where its CLI said none). */
export interface Plan {
  provider: Provider
  /** What its CLI last said, or why that could not be read; undefined while it is asked. */
  told: Limits | string | undefined
  levels: { w: Window; left: number | null }[]
  /** Whether one of its limits is nearly used (NEAR_AT), and not all of it. */
  near: boolean
  /** Where its picks go a tier lower, and whether they do now. */
  step: number | null
  past: boolean
}

/** The main limit first: the whole account's before one model's, the longest before a shorter (Week, then 5 hours). */
const mainFirst = (a: Window, b: Window) =>
  Number(stepsDown(b)) - Number(stepsDown(a)) || (b.minutes ?? Infinity) - (a.minutes ?? Infinity) || 0

/** Every subscription as it stands at `at`, of what was last read. */
export function plansOf(providers: Provider[], told: Record<string, Limits | string>, at: number): Plan[] {
  return providers
    .filter(p => p.kind.endsWith('_cli'))
    .map(provider => {
      const said = told[provider.id]
      const limits = typeof said === 'object' ? said : null
      const levels = [...(limits?.windows ?? [])]
        .filter(w => w.limit !== 0) // (a counter of none is not empty: its reading says "none on your plan")
        .sort(mainFirst)
        .map(w => ({ w, left: leftNow(w, limits!, at) }))
      const known = levels.filter(level => level.left !== null)
      const step = provider.step_down_at ?? null
      return {
        provider,
        told: said,
        levels,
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
