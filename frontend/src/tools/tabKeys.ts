import type { KeyboardEvent } from 'react'

/** The tab an arrow key, Home or End moves to from `at` (WAI-ARIA tabs: one tab stop, chosen as it is reached). */
export function tabReached(event: KeyboardEvent, at: number, count: number): number | undefined {
  const to = ({ ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: count - 1 } as Record<string, number>)[event.key]
  if (to === undefined) return undefined
  event.preventDefault()
  return (to + count) % count
}
