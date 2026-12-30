import { Check, X } from '@phosphor-icons/react'
import { type ReactNode, useState } from 'react'
import { errorText } from '../api/client'
import { CardMore } from '../shell/CardMore'
import { useConfirm } from '../shell/Confirm'

/** A card's yes or no. (This file held the card on opening a sub-agent until 0.2.1.) */
export type CardDecision = 'approve' | 'reject'

interface CardProps {
  kicker: string
  /** Left out where there is nothing to say yes to: only the other answer is offered. */
  approve?: string
  /** What saying no is called here, when it is not "Reject" (Throw it away: it deletes the copy - another act). */
  reject?: string
  /** Asked once more before the no, where it cannot be taken back: what is lost. */
  sure?: string
  /** The no is what is to be expected here: it is the button that stands out. */
  leansNo?: boolean
  /** Neither answer can be given right now: the card itself says what it waits for. */
  off?: boolean
  /** What the card says it waits for now: why an answer failed is shown only until this changes. */
  waits?: string
  onDecide: (decision: CardDecision) => Promise<void>
  children: ReactNode
  /** What only explains the buttons: folded under Details, after them. */
  more?: ReactNode
  /** Look at it, before the answers: what it asks about, shown on the card. `first`: it stands out, not the yes. */
  look?: { open: boolean; first?: boolean; toggle: () => void }
  /** More ways to say yes, beside the first (a branch's Put in uncommitted, Open pull request): locked and answered as it. */
  others?: { label: string; title?: string; onDecide: () => Promise<void> }[]
}

/** One of them stands out. */
const button = (first?: boolean) => `btn btn-small${first ? ' btn-primary' : ''}`

/** A question with two answers; locked while the answer travels, and says why it failed. */
export function DecisionCard({
  kicker,
  approve,
  reject = 'Reject',
  sure,
  leansNo = false,
  off = false,
  waits,
  onDecide,
  children,
  more,
  look,
  others = [],
}: CardProps) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<{ why: string; waits?: string } | null>(null)
  const confirm = useConfirm()

  async function decide(decision: CardDecision | (() => Promise<void>)) {
    setBusy(true)
    setError(null)
    try {
      await (typeof decision === 'function' ? decision() : onDecide(decision))
    } catch (err) {
      setError({ why: errorText(err), waits }) // (`waits` as it was at the click)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">{kicker}</div>
      {children}
      <div className="change-actions">
        {look && (
          <button type="button" className={button(look.first)} aria-expanded={look.open} onClick={look.toggle}>
            Look at it
          </button>
        )}
        {approve && (
          <button
            type="button"
            className={button(!look?.first && !leansNo)}
            disabled={busy || off || confirm.asking}
            onClick={() => decide('approve')}
          >
            <Check size={13} />
            {approve}
          </button>
        )}
        {others.map(other => (
          <button
            key={other.label}
            type="button"
            className="btn btn-small"
            title={other.title}
            disabled={busy || off || confirm.asking}
            onClick={() => decide(other.onDecide)}
          >
            {other.label}
          </button>
        ))}
        <button
          type="button"
          className={button(leansNo)}
          disabled={busy || off}
          onClick={() =>
            sure
              ? confirm.ask(sure, `${reject} for good`, () => void decide('reject'), 'Keep it', true)
              : decide('reject')
          }
        >
          <X size={13} />
          {reject}
        </button>
      </div>
      {confirm.shown(undefined, busy || off)}
      {more && <CardMore>{more}</CardMore>}
      {error && error.waits === waits && (
        <div role="alert" className="alert">
          {error.why}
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
