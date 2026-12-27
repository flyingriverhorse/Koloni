import { useEffect, useState } from 'react'
import { errorText } from '../api/client'
import type { Limits, Provider } from '../api/types'

/**
 * What is left of each plan, as its CLI itself says when it is asked (no model is called), and Claude Code in its own
 * runs and the user's own sessions too. And an API's rate limits, as its last answer said them, and DeepSeek's balance
 * (slice 73). Opening the page shows the last readings; `check` has them asked afresh.
 */
export function useLimits(
  providers: Provider[],
  onLimits?: (providerId: string, afresh: boolean) => Promise<Limits>,
  /** How often the last readings are looked up again: one read in the background lands by itself. */
  every?: number,
): {
  /** Provider id -> what it said, or why it could not be read. */
  told: Record<string, Limits | string>
  /** When that came: how old each reading was then, not a clock read as the page draws. */
  at: number
  checking: boolean
  /** Asks those switched on; none where nobody says what is left. */
  check?: () => void
} {
  const asked = onLimits
    ? providers.filter(p => p.kind.endsWith('_cli') || p.kind === 'anthropic' || p.kind === 'openai_compat')
    : []
  const ids = asked.map(p => p.id).join(' ')
  const on = asked
    .filter(p => p.enabled !== false)
    .map(p => p.id)
    .join(' ')
  // Which reading is wanted, and the last one that came.
  const [round, setRound] = useState(0)
  const [read, setRead] = useState<{ round: number; told: Record<string, Limits | string>; at: number }>({
    round: -1,
    told: {},
    at: 0,
  })
  useEffect(() => {
    if (!onLimits) return
    let latest = true
    let timer: ReturnType<typeof setTimeout>
    const ask = async (afresh: boolean) => {
      const told = await Promise.all(
        ids
          .split(' ')
          .filter(Boolean)
          .map(async id => [id, await onLimits(id, afresh && on.split(' ').includes(id)).catch(errorText)] as const),
      )
      if (!latest) return
      setRead({ round, told: Object.fromEntries(told), at: Date.now() })
      if (every) timer = setTimeout(again, every)
    }
    // (Not while Check now asks: its answer is waited for.)
    const again = () => (document.hidden ? (timer = setTimeout(again, every)) : void ask(false))
    void ask(round > 0)
    return () => {
      latest = false
      clearTimeout(timer)
    }
  }, [ids, on, onLimits, round, every])
  return {
    told: read.told,
    at: read.at,
    checking: read.round !== round,
    check: on ? () => setRound(round + 1) : undefined,
  }
}
