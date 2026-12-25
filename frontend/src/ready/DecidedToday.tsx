import { useEffect, useMemo, useState } from 'react'
import type { DecisionLog } from '../api/types'
import { type Period, since, WHEN } from '../usage/period'
import { periodSentence } from './decisionLog'
import { DECIDED, openWork } from './ready'

/**
 * Usage: the period's decisions in one line, and the Work page, where Decided for you says each (karar defteri).
 * Nothing until the log is read, nor where it cannot be.
 */
export function DecidedToday({
  onLoad,
  period = 'today',
}: {
  onLoad: (since: string) => Promise<DecisionLog>
  period?: Period
}) {
  // The log, and the moment it is from: one of another period is not shown under this one.
  const [read, setRead] = useState<{ from: string; log: DecisionLog } | null>(null)
  // (Once for a period: "7 days" back from now is another moment at each render. All of it: from the first.)
  const from = useMemo(() => since(period) ?? new Date(0).toISOString(), [period])
  useEffect(() => {
    let live = true
    onLoad(from).then(
      log => live && setRead({ from, log }),
      () => live && setRead(null),
    )
    return () => {
      live = false
    }
  }, [onLoad, from])
  if (read?.from !== from) return null
  const { log } = read
  return (
    <p className="decided-today">
      <span>{periodSentence(log, WHEN[period])}</span>{' '}
      <button type="button" className="link-btn" onClick={() => openWork(DECIDED)}>
        Open in Work
      </button>
    </p>
  )
}
