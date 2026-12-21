import { Check, X } from '@phosphor-icons/react'
import { type ReactNode, useState } from 'react'
import { errorText } from '../api/client'
import { CardMore } from '../shell/CardMore'

// (The card on opening a sub-agent went in 0.2.1 - no card asks before an agent opens; its row and window say what it
// runs on. The two-answer card and the tool chips it was built from stay here for the cards that use them.)

export type SpawnDecision = 'approve' | 'reject'

interface CardProps {
  kicker: string
  /** Left out where there is nothing to say yes to: only the other answer is offered. */
  approve?: string
  /** What saying no is called here, when it is not "Reject" (Discard: it deletes the copy - another act). */
  reject?: string
  /** Neither answer can be given right now: the card itself says what it waits for. */
  off?: boolean
  onDecide: (decision: SpawnDecision) => Promise<void>
  children: ReactNode
  /** What only explains the buttons: folded under Details, after them. */
  more?: ReactNode
  /** A second way to say yes, beside the first (a branch's Open pull request): locked and answered as the others. */
  second?: { label: string; title?: string; onDecide: () => Promise<void> }
}

/** A question with two answers; locked while the answer travels, and says why it failed. */
export function DecisionCard({
  kicker,
  approve,
  reject = 'Reject',
  off = false,
  onDecide,
  children,
  more,
  second,
}: CardProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function decide(decision: SpawnDecision | (() => Promise<void>)) {
    setBusy(true)
    setError(null)
    try {
      await (typeof decision === 'function' ? decision() : onDecide(decision))
    } catch (err) {
      setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">{kicker}</div>
      {children}
      <div className="change-actions">
        {approve && (
          <button
            type="button"
            className="btn btn-small btn-primary"
            disabled={busy || off}
            onClick={() => decide('approve')}
          >
            <Check size={13} />
            {approve}
          </button>
        )}
        {second && (
          <button
            type="button"
            className="btn btn-small"
            title={second.title}
            disabled={busy || off}
            onClick={() => decide(second.onDecide)}
          >
            {second.label}
          </button>
        )}
        <button type="button" className="btn btn-small" disabled={busy || off} onClick={() => decide('reject')}>
          <X size={13} />
          {reject}
        </button>
      </div>
      {more && <CardMore>{more}</CardMore>}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
    </div>
  )
}

export function ToolChips({ tools }: { tools: string[] }) {
  return (
    <div className="chips">
      {tools.map(tool => (
        <span key={tool} className="tag mono">
          {tool}
        </span>
      ))}
    </div>
  )
}
