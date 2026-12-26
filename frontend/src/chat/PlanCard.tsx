import { Check, PencilSimple, X } from '@phosphor-icons/react'
import { type ReactNode, useRef, useState } from 'react'
import { errorText, overWhat } from '../api/client'
import type { Run } from '../api/types'
import { TERMINAL } from '../state/applyEvent'
import { PlanText } from './PlanWords'
import { PlanSteps, usePlanSteps } from './PlanSteps'
import { plannedBy, unlisted } from './planText'

interface Props {
  /** A plan turn (slice 49), or an answer whose Orchestrator put its plan on the card (agree_first, 0.2.3). */
  run: Run
  /** A later turn has started since: it can only be turned down (the server says the same). */
  stale?: boolean
  /** It stands without its answer (Work): the card holds the plan's whole text itself. */
  alone?: boolean
  /** Approve (`text`: the plan as edited) or reject (`text`: why). `overBudget`: the user's word to start the work over the month's budget. */
  onDecide: (decision: 'approve' | 'reject', text?: string, overBudget?: boolean) => Promise<void>
}

/** What the card calls it: Spec and plan puts a design on the same card. */
const nameOf = (plan: NonNullable<Run['plan']>) => (plan.design ? 'design' : 'plan')

/** The plan's whole text in the card, folded unless `open`. */
const whole = (plan: NonNullable<Run['plan']>, open = false) => (
  <details className="card-more" open={open}>
    <summary>The {nameOf(plan)}</summary>
    <div className="markdown">
      <PlanText>{plan.text}</PlanText>
    </div>
  </details>
)

/** A plan that was decided, on record: approved, or rejected with why. */
const decided = (plan: NonNullable<Run['plan']>, children: ReactNode) => (
  <div role="note" className="muted cmd-approval-note">
    {plan.status === 'approved'
      ? `${plan.design ? 'Design' : 'Plan'} approved: its work starts as a new answer.`
      : `${plan.design ? 'Design' : 'Plan'} rejected${plan.why ? `: ${plan.why}` : '.'}`}
    <div className="mono">{plannedBy(plan)}</div>
    {children}
  </div>
)

/**
 * Under a plan turn: the plan it wrote (shown above, as the Lead's answer) put before the
 * user - approved as it is, step by step or edited, or turned down with why. Decided, it stays on record.
 */
export function PlanCard({ run, stale = false, alone = false, onDecide }: Props) {
  const plan = run.plan
  if (!plan) {
    // (Queued, its message says so; ended with no plan, the turn's own notice says why.)
    if (run.status === 'queued' || TERMINAL.has(run.status)) return null
    return (
      <div role="note" className="msg-status mono">
        Writing a plan: this message’s work only reads, and nothing changes before you approve it.
      </div>
    )
  }
  // (A plan turn's plan is its answer, shown above; one put on the card stands nowhere else.)
  const own = !run.plan_turn
  if (plan.status !== 'proposed') return decided(plan, own && whole(plan))
  // (Not to be chosen from while the answer still writes: its messages come under the card and make it anew.)
  if (own && !TERMINAL.has(run.status))
    return (
      <div role="note" className="msg-status mono">
        The {nameOf(plan)} waits for you once this answer ends.
      </div>
    )
  const above = stale ? plan.text : unlisted(plan.text)
  return (
    <>
      {own && !alone && above && (
        <div className="msg msg-assistant markdown">
          <PlanText>{above}</PlanText>
        </div>
      )}
      <Proposed plan={plan} stale={stale} alone={alone} onDecide={onDecide} />
    </>
  )
}

function whatNext(stale: boolean, what: string): string {
  if (stale) return `A later message has started since this ${what}: reject it, or ask again.`
  if (what === 'design') return 'Approve here, or write what you want changed: the design is made anew.'
  return 'Approve here. A new message leaves this plan behind.'
}

function Proposed({
  plan,
  stale,
  alone,
  onDecide,
}: Pick<Props, 'stale' | 'alone' | 'onDecide'> & { plan: NonNullable<Run['plan']> }) {
  const what = nameOf(plan)
  const steps = usePlanSteps(plan.text)
  const [editing, setEditing] = useState<string | null>(null)
  // Why it is turned down: asked once Reject is pressed; null until then.
  const [why, setWhy] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // The server held the work back over the month's budget: the user is asked to go on.
  const [over, setOver] = useState<string | null>(null)
  const approveButton = useRef<HTMLButtonElement>(null)

  async function decide(decision: 'approve' | 'reject', text?: string, overBudget = false) {
    setBusy(true)
    setError(null)
    setOver(null)
    try {
      await (overBudget ? onDecide(decision, text, true) : onDecide(decision, text))
    } catch (err) {
      const said = decision === 'approve' && !overBudget ? overWhat(err) : null
      if (said) setOver(said)
      else setError(errorText(err))
    } finally {
      setBusy(false)
    }
  }

  /** What Approve sends (`text`; undefined: as proposed) and says: the plan as edited, or by its steps. */
  const approval =
    editing === null ? steps : { text: editing, none: editing.trim() === '', label: `Approve edited ${what}` }

  /** The user's words to a plan: Approve (as it is, or edited), Edit, Reject - a plan gone stale can only be rejected. */
  const words = (text: string) => (
    <div className="change-actions">
      {!stale && (
        <button
          ref={approveButton}
          type="button"
          className="btn btn-small btn-primary"
          disabled={busy || approval.none}
          onClick={() => decide('approve', approval.text)}
        >
          <Check size={13} />
          {approval.label}
        </button>
      )}
      {editing === null && !stale && (
        <button type="button" className="btn btn-small" disabled={busy} onClick={() => setEditing(steps.text ?? text)}>
          <PencilSimple size={13} />
          Edit
        </button>
      )}
      <button
        type="button"
        className="btn btn-small"
        disabled={busy}
        onClick={() => (why === null ? setWhy('') : decide('reject', why.trim() || undefined))}
      >
        <X size={13} />
        {why === null ? 'Reject' : `Reject ${what}`}
      </button>
    </div>
  )

  return (
    <div className="cmd-approval">
      <div className="kicker cmd-approval-kicker">
        {stale ? `This ${what} was not decided` : `Approve this ${what}?`}
      </div>
      <div className="muted mono">{plannedBy(plan)}</div>
      <div className="muted cmd-approval-note">{whatNext(stale, what)}</div>
      {alone && whole(plan, !steps.covers)}
      {editing === null && !stale && <PlanSteps plan={steps} disabled={busy} />}
      {editing !== null && !stale && (
        <textarea
          aria-label={plan.design ? 'Design' : 'Plan'}
          className="input"
          rows={8}
          maxLength={200000}
          value={editing}
          disabled={busy}
          onChange={e => setEditing(e.target.value)}
        />
      )}
      {why !== null && (
        <input
          autoFocus
          className="input"
          aria-label="Why not (optional)"
          placeholder="Why not, in a sentence (optional)"
          maxLength={500}
          value={why}
          disabled={busy}
          onChange={e => setWhy(e.target.value)}
        />
      )}
      {words(plan.text)}
      {error && (
        <div role="alert" className="alert">
          {error}
        </div>
      )}
      {over && (
        <div role="group" aria-label={over} className="composer-warning composer-budget">
          <span role="alert">{over}. Start the work anyway?</span>
          <button
            type="button"
            className="btn btn-small"
            autoFocus
            onClick={() => void decide('approve', approval.text, true)}
          >
            Go on anyway
          </button>
          <button
            type="button"
            className="btn btn-small"
            onClick={() => {
              setOver(null)
              approveButton.current?.focus()
            }}
          >
            Cancel
          </button>
        </div>
      )}
    </div>
  )
}
