import { useEffect, useState } from 'react'
import { errorText } from '../api/client'
import type { Limits, Provider } from '../api/types'

/**
 * What is left of each plan, as its CLI itself says: Codex, agy and Copilot when they are asked (no model is called),
 * Claude Code in its own runs and the user's own sessions. And an API's rate limits, as its last answer said them, and
 * DeepSeek's balance (slice 73). Opening the page shows the last readings; only `check` has them asked afresh - never
 * Claude Code: that runs a turn, which only Read now on its Models card does.
 */
export function useLimits(
  providers: Provider[],
  onLimits?: (providerId: string, afresh: boolean) => Promise<Limits>,
): {
  /** Provider id -> what it said, or why it could not be read. */
  told: Record<string, Limits | string>
  /** When that came: how old each reading was then, not a clock read as the page draws. */
  at: number
  checking: boolean
  /** Asks again; none where nobody says what is left. */
  check?: () => void
} {
  const asked = onLimits
    ? providers.filter(p => p.kind.endsWith('_cli') || p.kind === 'anthropic' || p.kind === 'openai_compat')
    : []
  const ids = asked.map(p => p.id).join(' ')
  const afresh = asked
    .filter(p => p.kind !== 'claude_cli')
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
    void Promise.all(
      ids
        .split(' ')
        .filter(Boolean)
        .map(
          async id => [id, await onLimits(id, round > 0 && afresh.split(' ').includes(id)).catch(errorText)] as const,
        ),
    ).then(told => latest && setRead({ round, told: Object.fromEntries(told), at: Date.now() }))
    return () => {
      latest = false
    }
  }, [ids, afresh, onLimits, round])
  return {
    told: read.told,
    at: read.at,
    checking: read.round !== round,
    check: ids ? () => setRound(round + 1) : undefined,
  }
}
