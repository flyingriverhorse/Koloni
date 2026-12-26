import { useEffect, useState } from 'react'
import type { Limits, Provider } from '../api/types'
import { paidOf } from '../models/cards'
import { leftNow, type Near, nearOf, nearWords, onCredits, readAgo, windowName } from './limitsText'

type Window = Limits['windows'][number]

interface Props {
  providers: Provider[]
  /** What a CLI last said of its plan; never read afresh from here (Claude Code's Read now runs a turn). */
  onLimits: (providerId: string) => Promise<Limits>
  /** How often it is asked again. */
  every: number
  onOpen: () => void
  /** The windows near their limit in what was read (the bell says each once): told after every reading. */
  onNear?: (near: Near[]) => void
}

/** The window the bar shows: the one with the least left of those known now - a week running out is not hidden behind a
 *  quiet 5 hours (B-48, the user's decision of 25 Oct); on a tie the first the plan names. */
function shownWindow(limits: Limits, at: number): { w: Window; left: number } | null {
  return limits.windows.reduce<{ w: Window; left: number } | null>((least, w) => {
    const left = leftNow(w, limits, at)
    return left === null || (least && least.left <= left) ? least : { w, left }
  }, null)
}

/**
 * In the top bar: how much of each subscription's window is left, as its CLI last said it. A plan with no
 * reading shows nothing; with none at all, nothing is there. One button, to the Usage page.
 */
export function PlanUse({ providers, onLimits, every, onOpen, onNear }: Props) {
  const clis = providers.filter(p => paidOf(p) === 'subscription')
  const ids = clis.map(p => p.id).join(' ')
  const [read, setRead] = useState<Record<string, { limits: Limits; at: number } | null>>({})
  useEffect(() => {
    let live = true
    const ask = () => {
      for (const id of ids.split(' ').filter(Boolean))
        onLimits(id).then(
          limits => live && setRead(was => ({ ...was, [id]: limits.unknown ? null : { limits, at: Date.now() } })),
          () => live && setRead(was => ({ ...was, [id]: null })),
        )
    }
    ask()
    // Asked as often as the Board: the last reading is looked up. Only agy and Copilot, which need no turn for it,
    // are read afresh by the server meanwhile, at most once in 10 minutes.
    const timer = setInterval(() => document.hidden || ask(), every)
    return () => {
      live = false
      clearInterval(timer)
    }
  }, [ids, onLimits, every])

  useEffect(() => {
    onNear?.(
      providers.flatMap(provider => {
        const told = read[provider.id]
        return told
          ? nearOf(told.limits, told.at).map(w => ({
              key: `${provider.id} ${w.name ?? w.minutes}`,
              resets_at: w.resets_at,
              text: nearWords(provider.name, w),
            }))
          : []
      }),
    )
  }, [read, providers, onNear])

  const plans = clis.flatMap(provider => {
    const told = read[provider.id]
    const shown = told && shownWindow(told.limits, told.at)
    return shown ? [{ provider, limits: told.limits, ...shown, on: onCredits(told.limits) }] : []
  })
  if (plans.length === 0) return null
  const label = `Left on your plans: ${plans.map(({ provider, w, left, on }) => `${provider.name} ${left}% of ${windowName(w)}${on ? `, ${on}` : ''}`).join(', ')}; open Usage`
  // How old each reading is, and why the last read failed, as its Models card says it.
  const title = plans
    .map(({ provider, limits, w, left, on }) =>
      [
        `${provider.name}: ${left}% left of ${windowName(w)}`,
        on,
        limits.read_at && readAgo(limits.read_at),
        limits.failed && `not read now: ${limits.failed}`,
      ]
        .filter(Boolean)
        .join(', '),
    )
    .join('\n')
  return (
    <button type="button" className="btn plan-use" aria-label={label} title={title} onClick={onOpen}>
      {plans.map(({ provider, left, on }) => (
        <span key={provider.id} className={left <= 20 ? 'plan-use-meter plan-use-hot' : 'plan-use-meter'}>
          {/* Its own name (K-claude-hesap: two Claude Code accounts side by side), cut short where long. */}
          <span className="plan-use-name" title={provider.name}>
            {provider.name}
          </span>
          <span className="plan-use-bar" aria-hidden="true">
            <span style={{ width: `${left}%` }} />
          </span>
          {left}% left
          {/* A plan used up that its credits carry on: said, how many left on hover - the number would take the
              bar's one line from 1800 px up (B-174, B-195); the Models card and Usage show it. */}
          {on && ' · on credits'}
        </span>
      ))}
    </button>
  )
}
