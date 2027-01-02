import { Stop } from '@phosphor-icons/react'
import type { ReactNode } from 'react'
import { begun } from '../agents/liveLine'
import { LiveFacts } from '../agents/LiveFacts'
import { useNow } from '../agents/useNow'
import { answeredOf, leadHealth, missingOf, showFirstSteps } from '../shell/firstRun'
import type { ConvState } from '../state/applyEvent'
import { useApp } from '../state/store'
import { type ChatStatus, statusOf } from './statusLine'

/** While the chat chosen is read: here, and in its empty box. */
export const OPENING = 'Opening the chat…'

interface Props {
  conv: ConvState | null
  /** The chat chosen is still on its way: said, and the model shown is not to be pressed. */
  opening?: boolean
  /** The closed chat's small box: no line. */
  compact: boolean
  running: boolean
  onStop: () => void
  /** The conversation's model: chosen there, whatever the chat does.  */
  model?: ReactNode
}

/**
 * The line over the message box (0.1.5, "Kovan konsolu"): "● Orchestrator is ready" - only where its model is, else what is
 * missing, which leads to the first steps -, or while a turn runs what it does,
 * for how long, the tokens written and the tier, with Stop; or that it waits for your answer; and how many messages are
 * queued. Its clock ticks every second, so it is no live region: a screen reader reads it when it comes to it.
 */
export function ComposerStatus({ conv, opening = false, compact, running, onStop, model }: Props) {
  const status = statusOf(conv)
  const health = useApp(leadHealth)
  const missing = useApp(s => missingOf(health, s.firstRun, answeredOf(s)))
  if (compact) return null
  const ready = status.tone === 'ready' && health?.state === 'ready'
  return (
    <div
      className={`composer-status composer-status-${status.tone === 'ready' && !ready ? 'waits' : status.tone}`}
      inert={opening}
    >
      {!opening && <span className="composer-status-dot" aria-hidden />}
      {opening ? (
        <span className="composer-status-what">{OPENING}</span>
      ) : (
        <Said status={status} ready={ready} missing={missing} />
      )}
      {status.queued > 0 && <span className="composer-status-queued"> · {status.queued} queued</span>}
      {/* (In every tone, in one place: a model's window open as a turn starts stays open, and /model always finds it.) */}
      {model}
      {running && (
        <button
          type="button"
          className="icon-btn composer-stop"
          aria-label="Stop"
          title="Stop the work"
          onClick={onStop}
        >
          <Stop size={12} weight="fill" />
        </button>
      )}
    </div>
  )
}

function Now({ what, since }: { what: string; since: string | null }) {
  return <b className="composer-status-what">{begun(what, useNow(1000), since)}</b>
}

/** The line's words: where the line is too narrow its facts go first, the last first, and only then is what it does cut. */
function Said({ status, ready, missing }: { status: ChatStatus; ready: boolean; missing: string | null }) {
  if (status.tone === 'running')
    return (
      <>
        <Now what={status.what} since={status.since} />
        <LiveFacts since={status.since} wrote={status.wrote} kind={status.kind} />
      </>
    )
  if (status.tone === 'asks')
    return (
      <span className="composer-status-what">
        {status.who} <b>waits for your answer</b>
      </span>
    )
  if (missing)
    return (
      <button type="button" className="link-btn composer-status-what" onClick={showFirstSteps}>
        {missing}
      </button>
    )
  return (
    <span className="composer-status-what">
      <b>{status.who}</b>
      {ready && ' is ready'}
    </span>
  )
}
